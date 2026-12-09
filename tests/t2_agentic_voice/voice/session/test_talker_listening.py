"""Listening sounds over our own talker's reply in progress (voice/session/interrupter.py's
`_listening`; D-150's rule extended by plan 017): a turn of listening sounds only, said while the
agent is silent and a reply to an earlier turn is in progress, none of it played (kept behind the
turn: kept_reply.py), goes on, not answered; the reply and its search are left running, and what
the reply kept plays after the turn. Its held transcript, under `session.early_over_reply`, starts
nothing early, which would stop that reply in the hold. Words that are not all listening sounds
are answered as before, the search cancelled; and while a read-back is confirming, a listening
sound is answered as before. On the fake session I/O with the tests' fake talker, then on
`TextCall` with the library's talker and a real tool. The texts are written for these tests."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice.actions.tools import tool
from t2_agentic_voice.agent.talker import ProgressDue, ToolBegan
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.events import Interrupted, ToolFinished
from t2_agentic_voice.core.settings.session import SessionSettings
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.ports.chat_model import ChatRequest
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep, TextCall, TextTurn
from t2_agentic_voice.voice.session.read_back import Confirming
from t2_agentic_voice.voice.session.yes_turns import YesTurns

from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.testing.text_call_support import AGENT as TEXT_AGENT
from tests.t2_agentic_voice.voice.session.overlap_support import two_step
from tests.t2_agentic_voice.voice.session.session_support import emitted, greeted, speaks
from tests.t2_agentic_voice.voice.session.talker_support import (
    Step,
    Work,
    answer,
    settle,
    talked,
    talker_call,
)
from tests.t2_agentic_voice.voice.session.test_talker_kept_steps import SEARCHED, _search

TAMAAM = "تمام"  # tamaam, all right: teh, meem, alef, meem
ASKED_AR = "ابغى رحلة"  # abgha rihla, I want a trip
INSTEAD = "wait, Jeddah instead"


async def _searching(io: FakeSessionIO, *, code: str = "en") -> None:
    """The greeting played, turn 0 asked and its reply's search begun; turn 1 opens 0.3 s into
    the search, while nothing of the reply plays."""
    await greeted(io)
    await talked(io, 0, ASKED_AR if code == "ar" else SEARCHED, language=code)
    await io.clock.advance(0.3)
    await io.turn_opened(1)


async def _heard(io: FakeSessionIO, text: str, *, code: str = "en") -> None:
    """Turn 1 closes and its transcript comes; then the search has time to end."""
    await io.turn_closed(1)
    await io.transcribing(1)
    await io.transcribed(1, text, language=code)
    await settle()
    await io.clock.advance(2.0)
    await settle()


@pytest.mark.parametrize(
    ("text", "tag", "code"),
    [("okay", None, "en"), ("uh huh", None, "en"), (TAMAAM, "ar-SA", "ar")],
    ids=["okay", "uh-huh", "tamaam"],
)
def test_a_listening_sound_while_the_search_runs_goes_on_and_leaves_it_running(
    settings: VoiceSettings, text: str, tag: str | None, code: str
) -> None:
    given = {} if tag is None else {"language": tag}
    io, session, talker = talker_call(two_step(settings), _search, **given)

    async def drive() -> None:
        await _searching(io, code=code)
        await _heard(io, text, code=code)

    asyncio.run(drive())
    assert [t.turn_id for t in talker.turns] == [0] and talker.cancelled == []
    assert session._turns.turn(1).fate == "went_on"
    assert [s.text for s in speaks(io, 1)] == ["Found it."]  # the kept reply, after the turn
    assert emitted(io, Interrupted) == []


def test_words_that_are_not_all_listening_sounds_are_answered_as_before(
    settings: VoiceSettings,
) -> None:
    io, session, talker = talker_call(two_step(settings), _search)

    async def drive() -> None:
        await _searching(io)
        await _heard(io, INSTEAD)

    asyncio.run(drive())
    assert [t.words for t in talker.turns] == [SEARCHED, INSTEAD]
    assert talker.cancelled == [0]
    assert speaks(io, 1) == []
    assert [s.text for s in speaks(io, 2)] == ["Exporting is under Tickets."]
    assert session._turns.turn(0).fate == "rolled_back"


def test_while_a_read_back_is_confirming_a_listening_sound_is_answered_as_before(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Confirming, "active", property(lambda self: True))
    monkeypatch.setattr(YesTurns, "takes", lambda self, heard, turn: False)
    io, _session, talker = talker_call(two_step(settings), _search)

    async def drive() -> None:
        await _searching(io)
        await _heard(io, "okay")

    asyncio.run(drive())
    assert [t.words for t in talker.turns] == [SEARCHED, "okay"]
    assert talker.cancelled == [0]


@pytest.mark.parametrize(("held", "goes_on"), [("okay", True), (INSTEAD, False)])
def test_a_held_listening_sound_starts_nothing_early_over_the_reply(
    settings: VoiceSettings, held: str, goes_on: bool
) -> None:
    """Under `session.early_over_reply` held words over a reply in progress stop it in the
    hold and start the talker early; listening sounds do neither, and the turn goes on."""
    over_reply = two_step(settings).model_copy(
        update={"session": SessionSettings(early_over_reply=True)}
    )
    io, session, talker = talker_call(over_reply, _search)
    early: list[list[int]] = []

    async def drive() -> None:
        await _searching(io)
        await io.clock.advance(0.2)
        await io.turn_held(1)
        await io.transcribing(1, part="held")
        await io.transcribed(1, held, language="en", part="held")
        await settle()
        early.append(list(talker.cancelled))
        await io.clock.advance(0.3)
        await io.turn_closed(1)
        await io.transcribed(1, held, language="en")
        await settle()
        await io.clock.advance(2.0)
        await settle()

    asyncio.run(drive())
    if goes_on:
        assert early == [[]] and talker.cancelled == []
        assert [t.turn_id for t in talker.turns] == [0]
        assert session._turns.turn(1).fate == "went_on"
        assert [s.text for s in speaks(io, 1)] == ["Found it."]
    else:
        assert early == [[0]]  # stopped in the hold, as before
        assert [t.words for t in talker.turns] == [SEARCHED, INSTEAD]


SEARCH_ASKED = "Flights to Riyadh tomorrow, please."
FOUND = "The nine thirty flight is open."


def _search_llm() -> FunctionLLM:
    """The model asks for the search on a new request, says what it found once its result is
    in, and answers a turn that names Jeddah at once."""

    def answer(request: ChatRequest) -> list[ScriptStep]:
        users = [n for n, m in enumerate(request.messages) if m.role == "user"]
        if any(m.role == "tool" for m in request.messages[users[-1] :]):
            return list(ScriptedLLM.reply(FOUND))
        if "Jeddah" in request.messages[users[-1]].content:
            return list(ScriptedLLM.reply("Jeddah, then."))
        return list(ScriptedLLM.call_tool("search_flights"))

    return FunctionLLM(answer)


@pytest.mark.parametrize(("said", "goes_on"), [("uh huh", True), (INSTEAD, False)])
def test_on_the_librarys_talker_a_listening_sound_never_cancels_a_running_search(
    said: str, goes_on: bool
) -> None:
    llm, ended = _search_llm(), []

    @tool(description="Search the flights.")  # cancelled when its reply is (the default)
    async def search_flights() -> dict[str, str]:
        assert llm.clock is not None
        await llm.clock.sleep(3.0)
        ended.append("searched")
        return {"flight": "SV 1020 at 9:30"}

    agent = VoiceAgent(
        name="listening-test",
        languages=TEXT_AGENT.languages,
        instructions="Answer.",
        tools=[search_flights],
    )

    async def scene() -> tuple[TextCall, TextTurn, TextTurn]:
        async with TextCall(agent, llm=llm, language="en") as call:
            first = await call.user(SEARCH_ASKED)
            second = await call.user(said, at="tool_running")
            await call.advance(10.0)
            return call, first, second

    call, first, second = asyncio.run(scene())
    finished = [e for e in call.emitted if isinstance(e, ToolFinished)]
    if goes_on:
        assert second.fate == "went_on" and second.clauses == ()
        assert first.fate == "answered"
        first.expect.said(contains="nine thirty")
        assert ended == ["searched"] and [e.ok for e in finished] == [True]
    else:
        assert first.fate == "rolled_back"
        first.expect.cancelled("search_flights")
        second.expect.said(contains="Jeddah")
        assert ended == []


LOOKING = ProgressDue(tool="search_help", key="looking", language="en", after_s=1.5)


def _slow_search(turn: TalkerTurn) -> list[Step]:
    """A search whose progress line is due 1.5 s after the caller stopped, its answer later."""
    return [ToolBegan(call_id="t-1", tool="search_help"), LOOKING, Work(5.0), *answer("Found it.")]


def test_a_progress_line_due_while_a_listening_sound_holds_the_reply_is_said_after_it(
    settings: VoiceSettings,
) -> None:
    """ "okay" said over the line's due time keeps the reply behind its turn; once it goes on,
    the line is said, not lost to the hold (the review of 2026-12-09): no dead air until the
    search's answer."""
    io, session, talker = talker_call(two_step(settings), _slow_search)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, SEARCHED)
        await io.clock.advance(0.5)
        await settle()
        await io.turn_opened(1)
        await io.clock.advance(1.0)  # over the line's due time
        await settle()
        await io.turn_closed(1)
        await io.transcribing(1)
        await io.transcribed(1, "okay", language="en")
        await settle()
        for _ in range(60):
            await io.clock.advance(0.1)
            await settle()

    asyncio.run(drive())
    assert [t.turn_id for t in talker.turns] == [0] and talker.cancelled == []
    assert session._turns.turn(1).fate == "went_on"
    said = [s.text for s in speaks(io, 1)]
    assert len(said) == 2 and said[-1] == "Found it."  # the line, then the answer
