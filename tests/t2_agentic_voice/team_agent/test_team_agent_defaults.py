"""`TeamAgent`'s new switches at their defaults (adapters/team_agent.py, D-152 to D-154): a run is
streamed as before, with today's three modes and no runtime context, and its ledger keeps
nothing; `tasks` joins the modes only for named writes or `on_progress`. A hook takes two
parameters when it has two positional ones or `*args`, else one, and one of one parameter keeps
working. A team's `on_pause` of two parameters is shown the run's context: the turn's language,
the caller, the call and the thread's values, read only; a pause keeps the team's `after_stop`.
A fixed runtime `context` reaches every run."""

from __future__ import annotations

import asyncio
import functools
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt
from t2_agentic_voice import PauseContext, PauseVoice, TeamAgent, TeamTurn
from t2_agentic_voice.adapters.agent_run import QueuedRun
from t2_agentic_voice.adapters.langgraph_drive import STREAM_MODES, stream_modes
from t2_agentic_voice.adapters.langgraph_hooks import takes_two
from t2_agentic_voice.adapters.langgraph_ledger import RunLedger
from t2_agentic_voice.adapters.langgraph_pause import asked_of
from t2_agentic_voice.domain.ports.brain import BrainPause

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    CALL,
    CALLER,
    collect,
    opened,
    said,
    turn,
)


def test_the_new_switches_default_to_todays_run() -> None:
    plan = TeamAgent(fake_graph(FakeAgent(["Hi."])))._plan
    assert (plan.speak, plan.speak_nodes, plan.writes, plan.context) == (
        "stream",
        frozenset({"model"}),
        frozenset(),
        None,
    )
    hooks = (plan.answer, plan.on_progress, plan.on_start, plan.on_end, plan.inputs)
    assert hooks == (None,) * 5 and not plan.inputs_two and plan.on_pause is None
    assert stream_modes((), None) == STREAM_MODES == ("messages", "custom", "updates")
    assert stream_modes(["send_email"], None) == (*STREAM_MODES, "tasks")
    assert stream_modes((), lambda event, turn: None) == (*STREAM_MODES, "tasks")
    ledger = RunLedger()
    ledger.read({"type": "updates", "ns": ("tools:1",), "data": {"tools": {}}})
    assert not ledger.keeps and not QueuedRun(id="run-1", checkpoint="thread-start").ledger.keeps


def test_a_run_at_the_defaults_streams_todays_modes_with_no_context() -> None:
    agent = FakeAgent(["Hello there."], words_per_s=1000)
    call = opened(fake_graph(agent))
    streamed: list[dict[str, Any]] = []
    astream = call._graph.astream

    def spied(given: Any, config: Any, **options: Any) -> Any:
        streamed.append(options)
        return astream(given, config, **options)

    call._graph.astream = spied
    assert said(asyncio.run(collect(call, turn("hi")))) == "Hello there."
    assert streamed == [
        {"stream_mode": list(STREAM_MODES), "subgraphs": True, "version": "v2"},
    ]


class _Shaped:
    def __call__(self, turn: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
        return {}


def _alone(turn: TeamTurn) -> dict[str, object]:
    return {}


def test_a_hook_takes_two_parameters_by_its_signature() -> None:
    def both(turn: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
        return {}

    def spread(*given: object) -> dict[str, object]:
        return {}

    def optional(turn: TeamTurn, values: object = None) -> dict[str, object]:
        return {}

    def keyword(turn: TeamTurn, *, values: object = None) -> dict[str, object]:
        return {}

    twos: tuple[Callable[..., object], ...] = (both, spread, optional, _Shaped(), lambda t, v: {})
    for two in twos:
        assert takes_two(two), two
    ones: tuple[Callable[..., object], ...] = (
        _alone,
        keyword,
        functools.partial(both, values={}),
        dict,
    )
    for one in ones:
        assert not takes_two(one), one
    assert TeamAgent(fake_graph(FakeAgent(["Hi."])), inputs=both)._plan.inputs_two
    assert not TeamAgent(fake_graph(FakeAgent(["Hi."])), inputs=_alone)._plan.inputs_two


def _approving() -> tuple[FakeAgent, Any]:
    @tool
    async def order(item: str) -> str:
        """Orders `item` once the caller approves."""
        approved = interrupt({"kind": "approval", "item": item})  # no text to say
        return f"ordered {item}" if approved else "not ordered"

    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="order", args={"item": "paper"}),)), "Ordered."],
        words_per_s=1000,
    )
    return agent, create_agent(fake_chat_model(agent), tools=[order])


def test_on_pause_of_two_parameters_is_shown_the_runs_context_read_only() -> None:
    seen: list[tuple[object, PauseContext]] = []

    def on_pause(value: object, context: PauseContext) -> PauseVoice:
        seen.append((value, context))
        return PauseVoice(line="Order it?", answer=lambda words: words == "yes")

    agent, graph = _approving()
    call = opened(graph, on_pause=on_pause)

    async def scene() -> tuple[list[Any], str]:
        asked = await collect(call, turn("order paper"))
        return asked, said(await collect(call, turn("yes")))

    asked, answer = asyncio.run(scene())
    assert asked == [BrainPause(line="Order it?")] and answer == "Ordered."
    ((value, context),) = seen
    assert value == {"kind": "approval", "item": "paper"}
    assert (context.language, context.caller, context.call_id) == ("en", CALLER, "call-1")
    assert [each.type for each in context.values["messages"]] == ["human", "ai"]  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        context.values["messages"] = []  # type: ignore[index]
    assert "tool:ordered paper for=call-0-0" in agent.inputs[-1]


def test_on_pause_of_one_parameter_gets_the_value_alone() -> None:
    seen: list[object] = []

    def on_pause(value: object) -> PauseVoice:
        seen.append(value)
        return PauseVoice(line="Order it?", answer=lambda words: True)

    _, graph = _approving()
    agent = TeamAgent(graph, on_pause=on_pause)
    assert agent.on_pause is on_pause
    asked = asyncio.run(collect(agent.for_call(CALL), turn("order paper")))
    assert asked == [BrainPause(line="Order it?")]
    assert seen == [{"kind": "approval", "item": "paper"}]


def test_a_pause_keeps_the_teams_after_stop() -> None:
    def after_stop(words: str) -> object:
        return {"text": words}

    context = PauseContext(language="en", caller=CALLER, call_id="call-1", values={})
    pause = SimpleNamespace(value={"kind": "question"}, id="i-1")
    voice = PauseVoice(line="Which one?", answer=lambda words: words, after_stop=after_stop)
    asked = asked_of([pause], lambda value, seen: voice, context)
    assert asked is not None and asked.after_stop is after_stop and asked.line == "Which one?"
    plain = asked_of([pause], lambda value, seen: PauseVoice("Which?", str), context)
    assert plain is not None and plain.after_stop is None
    assert PauseVoice(line="Which?", answer=str).after_stop is None


@dataclass(frozen=True)
class _Settings:
    model: str


def _reading_context() -> Any:
    def answer(state: MessagesState, runtime: Runtime[_Settings]) -> dict[str, Any]:
        return {"messages": [AIMessage(content=f"Model {runtime.context.model}.")]}

    builder: Any = StateGraph(MessagesState, context_schema=_Settings)
    builder.add_node("answer", answer)
    builder.add_edge(START, "answer")
    builder.add_edge("answer", END)
    return builder.compile()


def test_a_fixed_context_reaches_every_run() -> None:
    call = opened(_reading_context(), speak="final", context=_Settings(model="m-1"))

    async def scene() -> list[str]:
        return [said(await collect(call, turn(words))) for words in ("hi", "again")]

    assert asyncio.run(scene()) == ["Model m-1.", "Model m-1."]
    bare = opened(_reading_context(), speak="final")
    with pytest.raises(AttributeError):  # LangGraph's context is None when none is given
        asyncio.run(collect(bare, turn("hi")))
