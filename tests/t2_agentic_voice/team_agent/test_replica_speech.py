"""What the design replicas say, and how their long runs stay alive, through `TeamAgent` (plan
015, track B; D-153), at its defaults or with the switches a team would write:

- **R1** (a job with no `messages`): its answer, kept in its state, said through `answer` after
  150 s of sync steps, each step's end keeping the run alive; each step's `why` a status line of
  the team's own (`on_progress`), said in our waiting slots; a second job that stops at its
  approval never says the first job's answer, since its `inputs` clears it.
- **R2** (a translator pipeline): both replies, in order, never its resolver's JSON; its
  plain-string progress given to `on_progress`.
- **R3** (draft, validate, finalize): only finalize's reply, never its router's or its check's
  JSON nor its drafts; a sub-agent's inner steps keep a 120 s run alive; its own label for the
  search («أبحث…») said 2.5 s after the caller's turn, and a 120 s search outlasting the default
  timeout under `timeout_s=300`.
- **R10** (the functional API): a model in an `@task` said once across a resume, one in the
  entrypoint's body said again (pinned, today's behaviour).
- **R11** (a question asked by ending the run): the clarifying message is said, never its JSON.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.func import entrypoint, task
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Command, interrupt
from t2_agentic_voice import (
    Language,
    PauseVoice,
    TeamAgent,
    TeamProgress,
    TeamTurn,
    VoiceAgent,
)
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.brain_lines import WAITING_LINES
from t2_agentic_voice.domain.ports.brain import (
    BrainCall,
    BrainEvent,
    BrainPause,
    BrainProgress,
    BrainText,
    CallBrain,
)
from t2_agentic_voice.evals import TextCall, TextTurn

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    json_chat_model,
    json_reply,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Gates,
    collect,
    opened,
    said,
    turn,
    until,
)
from tests.t2_agentic_voice.team_agent.replicas import (
    APPROVAL,
    ASK,
    DRAFTED,
    WORKING_ON,
    PlainModel,
    isolated,
    job_graph,
    job_inputs,
    stock_graph,
    ticket_graph,
    ticket_inputs,
)

ERROR = "Something went wrong on our side. Could you say that again?"
LANGUAGES = [Language.english(greeting="Hello."), Language.saudi_arabic(greeting="هلا.")]


class _Watched:
    """`brain`, a `TeamAgent`, whose calls' runs are watched: how many keep-alives, status lines
    and texts came (`alive`, `lines`, `texts`); `opening`, what the team's own setup does with
    each call's brain (R1 registers its context by thread id)."""

    def __init__(self, brain: TeamAgent, opening: Callable[[Any], object] | None = None) -> None:
        self._brain, self._opening = brain, opening
        self.timeout_s = brain.timeout_s
        self.alive = self.lines = self.texts = 0

    def for_call(self, call: BrainCall) -> CallBrain:
        inner = self._brain.for_call(call)
        if self._opening is not None:
            self._opening(inner)
        return _WatchedCall(self, inner)


class _WatchedCall:
    def __init__(self, watched: _Watched, inner: CallBrain) -> None:
        self._watched, self._inner = watched, inner

    async def run(self, given: TeamTurn) -> AsyncIterator[BrainEvent]:
        events = self._inner.run(given)
        try:
            async for event in events:
                if isinstance(event, BrainProgress):
                    self._watched.alive += 1
                    self._watched.lines += event.line is not None
                elif isinstance(event, BrainText) and event.text.strip():
                    self._watched.texts += 1
                yield event
        finally:
            close = getattr(events, "aclose", None)  # an async generator's, as a run's is
            if close is not None:
                await close()

    async def aclose(self) -> None:
        await self._inner.aclose()


def _call(brain: _Watched, language: LanguageTag) -> TextCall:
    return TextCall(VoiceAgent(name="team", languages=LANGUAGES, brain=brain), language=language)


def _at_least(watched: _Watched, lines: int) -> Callable[[], bool]:
    """For `until`: whether `watched`'s calls gave `lines` status lines."""
    return lambda: watched.lines >= lines


def _heard(asked: TextTurn) -> list[str]:
    return [clause.text for clause in asked.clauses]


# ------------------------------------------------------------------ R1


def _why(event: TeamProgress, given: TeamTurn) -> str | None:
    """R1's status lines: each act step's `why`, what it does."""
    if event.kind != "step" or event.name != "act" or not isinstance(event.data, Mapping):
        return None
    why = event.data.get("why")
    return why if isinstance(why, str) else None


def test_r1_says_its_answer_after_150_s_of_sync_steps_and_its_steps_why() -> None:
    gates = Gates(shut=["act"])
    model = PlainModel(
        {
            "plan": ["open the form; fill in the order; check the total; save it"],
            "answer": ["The order form is saved."],
        }
    )
    job = job_graph(model=model, write=False, gates=gates)
    brain = TeamAgent(job.graph, inputs=job_inputs, answer=_answer_of, on_progress=_why)
    watched = _Watched(brain, opening=lambda inner: job.register(inner._thread))
    (still,) = WAITING_LINES["still"]["en"]

    async def scene() -> list[str]:
        async with _call(watched, "en") as call:
            asked = await call.user("Fill in the order form.")
            await until(lambda: watched.lines >= 1)
            for started in (2, 3, 4):  # each act's end, then the next act's start
                await call.advance(37.5)
                gates["act"].let_through()
                await until(_at_least(watched, started))
            await call.advance(37.5)
            gates["act"].let_through()
            await until(lambda: watched.texts >= 1)
            await call.advance(5.0)
            return _heard(asked)

    heard = asyncio.run(scene())
    assert heard == [
        "Doing: open the form.",  # in the working line's slot
        still,
        still,
        "Doing: fill in the order.",
        "Doing: check the total.",
        still,
        still,
        "The order form is saved.",
    ]
    assert job.effects.done[-1] == "did save it"


def _answer_of(values: Mapping[str, object]) -> str | None:
    answer = values.get("answer")
    return answer if isinstance(answer, str) else None


def test_r1_a_second_job_that_stops_at_its_approval_never_says_the_first_jobs_answer() -> None:
    model = PlainModel(
        {
            "plan": ["open the form; fill it"],
            "answer": ["The order form is sent.", "The invoice is sent."],
        }
    )
    job = job_graph(model=model, write=True)

    def on_pause(value: object) -> PauseVoice | None:
        if not isinstance(value, Mapping):
            return None
        return PauseVoice(line=str(value["message"]), answer=lambda words: {"approved": True})

    call = opened(job.graph, inputs=job_inputs, answer=_answer_of, on_pause=on_pause)
    job.register(call._thread)

    async def scene() -> list[list[BrainEvent]]:
        return [
            await collect(call, turn(words))
            for words in ("Send the order form.", "yes", "Now send the invoice.")
        ]

    first, second, third = asyncio.run(scene())
    approval = BrainPause(line=str(APPROVAL["message"]))
    assert first == [approval]
    assert said(second) == "The order form is sent."
    assert third == [approval]  # never "The order form is sent." again


# ------------------------------------------------------------------ R2


def test_r2_says_both_replies_in_order_never_its_json_and_gives_its_progress() -> None:
    resolver = FakeAgent([json_reply({"language": "Arabic", "steps": ["analysis", "email"]})])
    stock = stock_graph(resolver=resolver)
    seen: list[tuple[str, str]] = []

    def on_progress(event: TeamProgress, given: TeamTurn) -> str | None:
        seen.append((event.kind, event.name))
        return event.data if event.kind == "custom" and isinstance(event.data, str) else None

    call = opened(stock.graph, on_progress=on_progress)
    events = asyncio.run(collect(call, turn("stock?"), keep_alive=True))
    assert [each for each in events if isinstance(each, BrainText)] == [
        BrainText(text=isolated("Stock in Riyadh is 12000 units."), ends=True),
        BrainText(text=DRAFTED, ends=True),
    ]
    lines = [each.line for each in events if isinstance(each, BrainProgress) and each.line]
    assert lines == [WORKING_ON["resolve"], WORKING_ON["analysis"], WORKING_ON["email"]]
    steps = [name for kind, name in seen if kind == "step"]
    assert steps == ["resolve", "analysis", "email"]


# ------------------------------------------------------------------ R3


def test_r3_says_only_finalizes_reply() -> None:
    ticket = ticket_graph()
    call = opened(ticket.graph, inputs=ticket_inputs)

    async def scene() -> list[list[BrainEvent]]:
        return [await collect(call, turn(words)) for words in ("my printer is broken", "ايه")]

    asked, done = asyncio.run(scene())
    assert asked == [BrainText(text=ASK, ends=True)]
    assert done == [BrainText(text="تم رفع الطلب T-MOCK-20261202-0001.", ends=True)]


SUBMIT = FakeCall(name="submit_ticket", args={"summary": "the printer"})
SUBMITTED = "تم رفع الطلب T-MOCK-20261202-0001."


def test_r3_a_sub_agents_inner_steps_keep_a_120_s_run_alive() -> None:
    gates = Gates(shut=["submit", "operated"])
    ticket = ticket_graph(
        operator=FakeAgent([FakeReply(calls=(SUBMIT,)), "Submitted."]),
        responder=FakeAgent([SUBMITTED]),
        gates=gates,
    )
    watched = _Watched(TeamAgent(ticket.graph, inputs=ticket_inputs))

    async def scene() -> list[str]:
        async with _call(watched, "ar-SA") as call:
            asked = await call.user("اطبع لي تذكرة للطابعة")
            await gates["submit"].arrived()
            await call.advance(60.0)
            alive = watched.alive
            gates["submit"].open()
            await gates["operated"].arrived()
            await until(lambda: watched.alive >= alive + 2)  # the inner tool's and model's ends
            await call.advance(60.0)
            gates["operated"].open()
            await until(lambda: watched.texts >= 1)
            await call.advance(5.0)
            return _heard(asked)

    heard = asyncio.run(scene())
    assert ERROR not in heard and heard[-1] == SUBMITTED
    assert ticket.effects.done == ["submitted T-MOCK-20261202-0001"]


LABELS = {"router": "أفهم طلبك…", "search": "أبحث…", "respond": "أجهز الرد…"}


def _labels(event: TeamProgress, given: TeamTurn) -> str | None:
    return LABELS.get(event.name) if event.kind == "step" else None


def test_r3_says_its_search_label_at_the_working_line_and_waits_past_90_s() -> None:
    gates = Gates(shut=["search"])
    ticket = ticket_graph(
        router=FakeAgent([json_reply({"intent": "question"})]),
        responder=FakeAgent(["أعد تشغيل الطابعة من صفحة الإعدادات."]),
        gates=gates,
    )
    brain = TeamAgent(ticket.graph, inputs=ticket_inputs, on_progress=_labels, timeout_s=300.0)
    watched = _Watched(brain)

    async def scene() -> tuple[list[str], list[str]]:
        async with _call(watched, "ar-SA") as call:
            asked = await call.user("كيف أصلح الطابعة؟")
            await gates["search"].arrived()
            await until(lambda: watched.lines >= 2)
            await call.advance(3.0)
            first = _heard(asked)
            await call.advance(117.0)
            gates["search"].open()
            await until(lambda: watched.texts >= 1)
            await call.advance(5.0)
            return first, _heard(asked)

    first, heard = asyncio.run(scene())
    assert first == [LABELS["search"].replace("…", "...")]  # said as made speakable
    assert ERROR not in heard and heard[-1] == "أعد تشغيل الطابعة من صفحة الإعدادات."


# ------------------------------------------------------------------ R10


def _functional(model: FakeAgent) -> Any:
    """R10: an `@entrypoint` whose `@task` calls a model, whose body calls a model, then
    pauses with a question before it ends."""
    chat = fake_chat_model(model)

    @task
    def draft(question: str) -> str:
        return str(chat.invoke([HumanMessage(content=question)]).text)

    @entrypoint(checkpointer=InMemorySaver())
    def flow(given: dict[str, str]) -> str:
        drafted = draft(given["question"]).result()
        body = str(chat.invoke([HumanMessage(content=drafted)]).text)
        go_on = interrupt("Shall I go on?")
        return f"{body} {go_on}"

    return flow


def test_r10_a_tasks_model_is_said_once_across_a_resume_the_bodys_again() -> None:
    model = FakeAgent(["The task's draft.", "The body's line."], streaming=False)
    call = opened(_functional(model), inputs=lambda given: {"question": given.words})

    async def scene() -> list[list[BrainEvent]]:
        return [await collect(call, turn(words)) for words in ("Write it.", "yes")]

    asked, resumed = asyncio.run(scene())
    assert said(asked) == "The task's draft. The body's line."
    assert asked[-1] == BrainPause(line="Shall I go on?")
    assert said(resumed) == "The body's line."  # the body runs again on a resume (pinned)
    assert len(model.inputs) == 3  # the task's model once, the body's twice


# ------------------------------------------------------------------ R11


def _clarifying(model: FakeAgent) -> Any:
    """R11: a step that asks a JSON model whether to clarify, and ends the run with the question
    as its message (open_deep_research's design)."""

    def clarify(state: MessagesState) -> Command[Any]:
        bound = json_chat_model(model).bind(response_format={"type": "json_object"})
        found = bound.invoke(state["messages"])
        question = str(found.text).split('"question": "')[1].split('"')[0]
        return Command(goto=END, update={"messages": [AIMessage(content=question)]})

    builder: Any = StateGraph(MessagesState)
    builder.add_node("clarify", clarify, destinations=(END,))
    builder.add_edge(START, "clarify")
    return builder.compile()


def test_r11_a_question_asked_by_ending_the_run_is_said_never_its_json() -> None:
    model = FakeAgent([json_reply({"need": True, "question": "Which country do you mean?"})])
    events = asyncio.run(collect(opened(_clarifying(model)), turn("Research the market.")))
    assert events == [BrainText(text="Which country do you mean?", ends=True)]
