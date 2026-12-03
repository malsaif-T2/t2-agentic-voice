"""How a team's graph speaks (adapters/langgraph_stream.py, adapters/langgraph_replies.py,
adapters/langgraph_drive.py, D-153):

- **The default**, decided once when `TeamAgent` is made: "final" with `answer`, "stream" with
  `speak_nodes`, "stream" on `model` for `create_agent`, "steps" for a graph with `messages`
  (LangGraph's prebuilt `create_react_agent` shape among them, open question 9), else "stream".
- **`final`** says every reply the run added, oldest first, each ended; a reply its step
  replaced by id is said once, as replaced.
- **The `answer` hook** says an answer kept in their state, on a worker thread at the run's end,
  before a pause's question, on a graph with no `messages` too; None says nothing, a raise fails
  the run, and anything but text fails it, logged by its type.
- **Whole JSON** is never said: a reply in steps or final, nor a model call in stream mode, which
  is held while it may be JSON and said whole when it is not; held, it is never their first
  words, so the working line still plays.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Mapping
from typing import Any

import pytest
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import interrupt
from t2_agentic_voice import Language, TeamAgent, VoiceAgent
from t2_agentic_voice.adapters.langgraph_replies import replies, whole_json
from t2_agentic_voice.adapters.langgraph_stream import speak_mode
from t2_agentic_voice.agent.talker import Talker, TalkerCall
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.domain.brain_lines import WAITING_LINES
from t2_agentic_voice.domain.ports.brain import BrainPause, BrainText
from t2_agentic_voice.evals import TextCall

from tests.leaks import holding, shown
from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    fake_chat_model,
    fake_graph,
    json_reply,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Turns,
    collect,
    line_graph,
    opened,
    said,
    turn,
)


def _steps(*steps: tuple[str, Any]) -> Any:
    """A hand-built graph over `messages`: `steps` one after the other, each a name and its
    function."""
    builder: Any = StateGraph(MessagesState)
    previous = START
    for name, step in steps:
        builder.add_node(name, step)
        builder.add_edge(previous, name)
        previous = name
    builder.add_edge(previous, END)
    return builder.compile()


def _adds(text: str) -> Any:
    def step(state: MessagesState) -> dict[str, Any]:
        return {"messages": [AIMessage(content=text)]}

    return step


def test_the_default_is_decided_once_by_the_graphs_shape() -> None:
    def mode(**given: Any) -> tuple[str, frozenset[str] | None]:
        shape = {"speak_nodes": None, "answer": False, "nodes": ("a",), "messages": True}
        return speak_mode(given.pop("speak", None), **{**shape, **given})

    assert mode(answer=True, nodes=("model", "tools")) == ("final", None)
    assert mode(speak_nodes=["answer"]) == ("stream", frozenset({"answer"}))
    assert mode(nodes=("model", "tools")) == ("stream", frozenset({"model"}))
    assert mode(nodes=("agent", "tools")) == ("steps", None)  # create_react_agent's shape
    assert mode() == ("steps", None)
    assert mode(messages=False) == ("stream", None)
    assert mode(speak="final", nodes=("model", "tools")) == ("final", None)
    assert mode(speak="stream") == ("stream", None)
    graph = _steps(("answer", _adds("Done.")))
    assert TeamAgent(graph)._plan.speak == "steps"
    assert TeamAgent(graph, speak_nodes=["answer"])._plan.speak == "stream"
    assert TeamAgent(fake_graph(FakeAgent(["Hi."])))._plan.speak == "stream"


def test_final_says_every_reply_of_the_run_each_ended() -> None:
    graph = _steps(
        ("one", _adds("It takes ten minutes.")), ("two", _adds("Is there anything else?"))
    )
    events = asyncio.run(collect(opened(graph, speak="final"), turn("How long?")))
    assert events == [
        BrainText(text="It takes ten minutes.", ends=True),
        BrainText(text="Is there anything else?", ends=True),
    ]


def test_replies_are_the_new_ai_replies_oldest_first_never_json_or_a_tool_call() -> None:
    old = AIMessage(content="Old.", id="a-1")
    calling = AIMessage(
        content="Let me look.", id="a-2", tool_calls=[{"name": "x", "args": {}, "id": "c"}]
    )
    found = AIMessage(content='```json\n{"found": 2}\n```', id="a-3")
    first, second = AIMessage(content="First.", id="a-4"), AIMessage(content="Second.", id="a-5")
    values = {"messages": [old, calling, found, first, second]}
    assert replies(values, before=frozenset({"a-1"})) == ("First.", "Second.")
    assert replies({"messages": "none"}, before=frozenset()) == ()
    assert replies({}, before=frozenset()) == ()


def test_whole_json_is_a_mapping_or_a_list_alone_fenced_or_not() -> None:
    for text in ('{"a": 1}', " [1, 2] ", '```json\n{"a": [1]}\n```', '```{"a": 1}```', "[]"):
        assert whole_json(text), text
    for text in ("[1] See the guide.", '{"a": 1} and more', "Hello.", "", '"text"', "12", "{"):
        assert not whole_json(text), text


def _kept(state: Turns) -> dict[str, list[str]]:
    return {"turns": ["The order is sent."]}


def _last_turn(values: Mapping[str, object]) -> str | None:
    turns = values.get("turns")
    return str(turns[-1]) if isinstance(turns, list) else None


def test_the_answer_hook_says_an_answer_kept_in_a_graph_with_no_messages() -> None:
    threads: list[threading.Thread] = []

    def answer(values: Mapping[str, object]) -> str | None:
        threads.append(threading.current_thread())
        with pytest.raises(TypeError):
            values["turns"] = []  # type: ignore[index]  # read only
        return _last_turn(values)

    graph = line_graph(("send", _kept))
    call = opened(graph, answer=answer, inputs=lambda given: {"turns": [given.words]})
    assert call._plan.speak == "final"
    events = asyncio.run(collect(call, turn("send the order")))
    assert events == [BrainText(text="The order is sent.", ends=True)]
    assert threads and threads[0] is not threading.main_thread()


def test_an_answer_of_none_says_nothing_and_a_raise_fails_the_run() -> None:
    graph = _steps(("answer", _adds("Not this.")))
    assert asyncio.run(collect(opened(graph, answer=lambda values: None), turn("hi"))) == []
    assert asyncio.run(collect(opened(graph, answer=lambda values: ""), turn("hi"))) == []

    def broken(values: Mapping[str, object]) -> str | None:
        raise LookupError("their state had no answer")

    with pytest.raises(LookupError):
        asyncio.run(collect(opened(graph, answer=broken), turn("hi")))


def test_an_answer_that_is_not_text_fails_the_run_logged_by_its_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    secret = "caller@example.test"
    graph = _steps(("answer", _adds("Done.")))
    with pytest.raises(TypeError):
        asyncio.run(collect(opened(graph, answer=lambda values: {"to": secret}), turn("hi")))
    (logged,) = [r for r in caplog.records if r.getMessage() == "team_agent_answer_not_text"]
    assert vars(logged)["fields"]["answer_type"] == "dict"
    assert holding(secret, shown(caplog=caplog)) == []


def test_the_answer_is_said_before_the_pauses_question() -> None:
    def draft(state: MessagesState) -> dict[str, Any]:
        return {"messages": [AIMessage(content="Draft: the order of paper.")]}

    def approve(state: MessagesState) -> dict[str, Any]:
        interrupt("Shall I send it?")
        return {}

    def answer(values: Mapping[str, object]) -> str | None:
        messages = values.get("messages")
        return str(messages[-1].text) if isinstance(messages, list) else None

    call = opened(_steps(("draft", draft), ("approve", approve)), answer=answer)
    events = asyncio.run(collect(call, turn("order paper")))
    assert events == [
        BrainText(text="Draft: the order of paper.", ends=True),
        BrainPause(line="Shall I send it?"),
    ]


def _router_then_answer(router: FakeAgent, answerer: FakeAgent) -> Any:
    """A hand-built graph whose router step's model streams JSON, and whose answer step's model
    streams the reply."""

    async def route(state: MessagesState) -> dict[str, Any]:
        await fake_chat_model(router).ainvoke(state["messages"])
        return {}

    async def answer(state: MessagesState) -> dict[str, Any]:
        return {"messages": [await fake_chat_model(answerer).ainvoke(state["messages"])]}

    return _steps(("route", route), ("answer", answer))


def _pair() -> tuple[FakeAgent, FakeAgent]:
    route = json_reply({"intent": "billing", "reason": "the caller asks about a bill"})
    return FakeAgent([route], words_per_s=1000), FakeAgent(["Your bill is paid."], words_per_s=1000)


@pytest.mark.parametrize("speak", ["steps", "stream", "final"])
def test_a_routers_json_is_never_said_in_any_mode(speak: str) -> None:
    graph = _router_then_answer(*_pair())
    events = asyncio.run(collect(opened(graph, speak=speak), turn("my bill")))
    assert said(events) == "Your bill is paid."


def test_a_held_call_that_is_not_json_is_said_whole() -> None:
    router = FakeAgent(["[1] See the guide on bills."], words_per_s=1000)
    graph = _router_then_answer(router, FakeAgent(["Paid."], words_per_s=1000))
    events = asyncio.run(collect(opened(graph, speak="stream"), turn("my bill")))
    assert events[0] == BrainText(text="[1] See the guide on bills.")
    assert said(events) == "[1] See the guide on bills. Paid."


class _SlowCall(TextCall):
    """A text call of `TeamAgent(graph, speak=speak)`, its fake models waiting on its clock."""

    def __init__(self, graph: Any, fakes: tuple[FakeAgent, ...], speak: str) -> None:
        brain = TeamAgent(graph, speak=speak)  # type: ignore[arg-type]
        voice = VoiceAgent(name="team", languages=[Language.english(greeting="Hi.")], brain=brain)
        super().__init__(voice, language="en")
        self.fakes = fakes

    def _talker(self, call: TalkerCall, settings: VoiceSettings, clock: Clock) -> Talker:
        for fake in self.fakes:
            fake.sleep = clock.sleep
        return super()._talker(call, settings, clock)


@pytest.mark.parametrize("speak", ["steps", "stream"])
def test_json_is_never_their_first_words_so_the_working_line_plays(speak: str) -> None:
    route = json_reply({"intent": "billing", "reason": "the caller asks about a bill today"})
    router = FakeAgent([route], words_per_s=4.0)  # its JSON streams over about 3 s
    answerer = FakeAgent(["Your bill is paid."], words_per_s=4.0)

    async def scene() -> list[tuple[str, bool]]:
        async with _SlowCall(
            _router_then_answer(router, answerer), (router, answerer), speak
        ) as call:
            asked = await call.user("Is my bill paid?")
            await call.advance(10.0)
            return [(clause.text, clause.phrase) for clause in asked.clauses]

    (working, phrase), answer = asyncio.run(scene())
    assert working in WAITING_LINES["working"]["en"] and phrase
    assert answer == ("Your bill is paid.", False)
