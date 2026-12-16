"""The talker and its tools in text calls (`TextCall`), on a scripted model and a scripted job: the
words carried in each of the three ways; an order sent at the turn's end; a step read back and done
on a spoken yes, in English and in Saudi Arabic; a step that spends money refused; and the prompt,
the tools and the settings as declared."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest
from t2_agentic_voice import Tool, VoiceSettings, render_prompt
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, TextCall
from t2_agentic_voice.ports import ChatEvent, ChatRequest
from worker_desk_example.agent import PROMPT, notices, talker
from worker_desk_example.desk import Desk
from worker_desk_example.profile import load, with_profile
from worker_desk_example.words import WAYS, Words, carried
from worker_desk_example.worker import Ask, Finish, Move, NeedsYes, PretendWorker, ScriptedPlayer

from tests.worker_desk_example.desk_support import in_a_loop, settle

ASKED = "find me a lamp under two hundreds"
MEANT = "Find a lamp under 200 riyals"


def _desk(*moves: Move) -> Desk:
    return Desk(PretendWorker(ScriptedPlayer(moves)), notices=notices())


class _Fed:
    """The call's events handed to the desk as the runtime's observers would."""

    def __init__(self, call: TextCall, desk: Desk) -> None:
        self._call, self._desk, self._seen = call, desk, 0

    async def __call__(self) -> None:
        events = self._call.emitted[self._seen :]
        self._seen += len(events)
        for event in events:
            await self._desk.observed(event)
        await settle()


@pytest.mark.parametrize(
    ("words", "sent"),
    [
        ("caller", ASKED),
        ("talker", MEANT),
        ("both", f"{ASKED} (The talker understood: {MEANT})"),
    ],
)
@in_a_loop
async def test_a_request_starts_the_job_with_the_words_carried_as_chosen(
    words: Words, sent: str
) -> None:
    desk = _desk(Ask("Which colour?"))
    given = {"say": "I'm looking now."} | ({} if words == "caller" else {"message": MEANT})
    llm = ScriptedLLM([ScriptedLLM.call_tool("start_task", **given)])  # one request, no more
    async with TextCall(talker(desk, words), llm=llm, language="en") as call:
        fed = _Fed(call, desk)
        turn = await call.user(ASKED)
        turn.expect.tool_call("start_task", **given)
        turn.expect.said(contains="looking now")
        await fed()
        job = desk.worker.snapshot()
        assert job is not None and job.goal == sent
        [order] = desk.orders.kept
        assert (order.heard, order.sent, order.status) == (ASKED, sent, "sent")


def test_the_tools_take_text_only_when_the_talker_words_it() -> None:
    for words in WAYS:
        tools = {tool.name: tool for tool in talker(_desk(), words).tools if isinstance(tool, Tool)}
        worded = {name for name, tool in tools.items() if "message" in tool.parameters.model_fields}
        carrying = {"start_task", "change_task", "answer_question"}
        assert worded == (set() if words == "caller" else carrying)
        assert tools.pop("task_status").read_only
        assert tools.pop("just_talk").on_interrupt == "cancel"
        assert {tool.on_interrupt for tool in tools.values()} == {"finish"}  # each one writes


def test_the_same_words_are_not_sent_twice() -> None:
    assert carried("both", "only Lenovo", "Only Lenovo.") == "only Lenovo"
    assert carried("both", "لينوفو بس", "Lenovo only") == (
        "لينوفو بس (The talker understood: Lenovo only)"
    )


YESES = [
    ("en", "Yes, go ahead.", "send the form to the clinic"),
    ("ar-SA", "نعم كمل", "إرسال النموذج"),
]


@pytest.mark.parametrize(("tag", "yes", "step"), YESES)
@in_a_loop
async def test_a_spoken_yes_to_the_read_back_approves_the_step(
    tag: str, yes: str, step: str
) -> None:
    desk = _desk(
        NeedsYes("send the form to the clinic", text_ar="إرسال النموذج"), Finish("It was sent.")
    )
    await desk.worker.start("fill the form")
    await settle()
    # The talker cannot word the step: whatever it gives, the desk's is read back.
    llm = ScriptedLLM([ScriptedLLM.call_tool("approve_step", number=9, what="buy a car")])
    agent = talker(desk)
    language = next(each.tag for each in agent.languages if each.tag == tag)
    async with TextCall(agent, llm=llm, language=language) as call:
        asked = await call.user("كمل الشغل" if tag != "en" else "what is next")
        asked.expect.read_back(contains=step, number=1)
        job = desk.worker.snapshot()
        assert job is not None and job.state == "waiting"
        await call.advance(20)
        agreed = await call.user(yes)
        await call.advance(20)
        agreed.expect.action_completed("approve_step")
        await settle()
        job = desk.worker.snapshot()
        assert job is not None and job.state == "done"
        assert call.violations == ()


@in_a_loop
async def test_a_step_that_spends_money_is_never_read_back() -> None:
    desk = _desk(NeedsYes("order the lamp", pays=True))
    await desk.worker.start("buy a lamp")
    await settle()

    def answer(request: ChatRequest) -> Sequence[ChatEvent]:
        if request.messages[-1].role == "user":
            return ScriptedLLM.call_tool("approve_step")
        told = " ".join(message.content for message in request.messages if message.role == "tool")
        assert "only the Approve button" in told
        return ScriptedLLM.reply("Please press Approve for that one.")

    async with TextCall(talker(desk), llm=FunctionLLM(answer), language="en") as call:
        turn = await call.user("yes buy it")
        turn.expect.no_read_back()
        turn.expect.said(contains="press Approve")


def test_the_prompt_is_short_and_both_languages_have_one() -> None:
    assert len(PROMPT.split()) < 400
    agent = talker(_desk())
    for tag in ("ar-SA", "en"):
        language = next(each.tag for each in agent.languages if each.tag == tag)
        assert PROMPT in render_prompt(agent, language)
    assert agent.board is not None


def test_the_settings_are_the_profiles_unless_the_environment_sets_them(tmp_path: Path) -> None:
    given = tmp_path / "made-up.env"
    given.write_text("T2V_ENV=dev\nT2V_LIMITS__IDLE_S=60\nT2V_TTS__PROVIDER=elevenlabs\n")
    settings = load(given)
    assert (settings.limits.idle_s, settings.limits.max_call_s) == (60.0, 3600.0)
    assert settings.tts.provider == "elevenlabs"
    assert settings.storage.var_dir.name == "worker-desk"
    ours = with_profile(VoiceSettings(env="test"))
    assert ours.turns.second_look and ours.turns.early_at_stop and ours.noise.nearfield
    assert ours.interruptions.yes_over_read_back and ours.stt.live_language == "detected"
    assert ours.llm.reply_line_always and ours.llm.switch_note
    assert (ours.tts.provider, ours.llm.reasoning_effort) == ("groq", "medium")
