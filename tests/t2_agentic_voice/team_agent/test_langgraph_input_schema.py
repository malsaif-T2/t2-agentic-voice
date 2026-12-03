"""A graph whose input has no `messages` (R9, agents-from-scratch's and data-enrichment's shape,
adapters/langgraph_repair.py, D-152): LangGraph's start keeps only the input's keys, so the
closing results are written into their thread before the run, as a root step that runs none of
their code when one has no branches, and the input is the team's `inputs` alone. After a cut
with a tool finished, after a pause closed by a stop said alone, after a cut of the run that
answered a pause, and after a write finished inside an agent step that shares the thread, their
model is shown the closing results and their thread keeps them, no call left without a result;
a rollback to a run's start, which already holds them, never writes them again. A write that
fails fails the run, logged by its type. A graph whose input takes `messages` still gets them
in its input, as it always did. The scenes run on real time and threads."""

from __future__ import annotations

import asyncio
import copy
import logging
from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any, Final, Literal, TypedDict

import pytest
from langchain_core.messages import BaseMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Command
from t2_agentic_voice.adapters.langgraph_threads import STOPPED, closing_step
from t2_agentic_voice.domain.ports.brain import BrainPause, TeamTurn

from tests.leaks import holding, shown
from tests.t2_agentic_voice.team_agent.fake_agent import FakeReply
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    collect,
    cut,
    opened,
    said,
    state_of,
    turn,
    until,
)
from tests.t2_agentic_voice.team_agent.write_replicas import (
    BOOK,
    QUESTION,
    SEARCH,
    narrow_graph,
)
from tests.t2_agentic_voice.team_agent.write_support import (
    Rule,
    by_words,
    read_inner,
    repairs,
    until_told,
)

DONE: Final = "Your table at Najd is booked."
FIRST: Final = "book a table for four"
SEARCHED: Final = "tool:Najd has tables. for=call-0-0"


def _request(given: TeamTurn) -> dict[str, object]:
    """The test team's `inputs`: the caller's words as R9's request."""
    return {"request": given.words}


def _checking(held: str = "") -> Rule:
    """A model that searches, then books, then says it is done once the booking has a result (a
    "Stopped" one too), after 10 s when the newest words are `held`."""

    def rule(messages: Sequence[BaseMessage]) -> FakeReply:
        results = [each for each in messages if each.type == "tool"]
        if len(results) < 2:
            return FakeReply(calls=(BOOK if results else SEARCH,))
        newest = [each.text for each in messages if each.type == "human"][-1]
        return FakeReply(text=DONE, after_s=10.0 if newest == held else 0.0)

    return rule


def _spied(call: Any) -> list[Any]:
    """Each input the call's runs streamed their graph with, as it was when the run began."""
    given: list[Any] = []
    astream = call._graph.astream

    def spy(value: Any, config: Any, **options: Any) -> Any:
        given.append(copy.deepcopy(value))
        return astream(value, config, **options)

    call._graph.astream = spy
    return given


def _open_calls(messages: Sequence[Any]) -> set[str]:
    """The tool calls in `messages` with no result."""
    asked = {call["id"] for each in messages if each.type == "ai" for call in each.tool_calls}
    return asked - {each.tool_call_id for each in messages if each.type == "tool"}


async def _cut_at_book(call: Any, r9: Any) -> None:
    """The first run, cut while `book` waits at its gate, after `search` finished; the gate is
    then opened, and the cut run's `book` goes by (fenced)."""
    gate = r9.gates["book"]
    try:
        gate.shut()
        await cut(call, turn(FIRST), lambda seen: gate.reached >= 1)
    finally:
        gate.open()
    await until(lambda: gate.passed >= 1)


def test_a_cut_after_a_tool_finished_writes_the_closing_results_into_their_thread(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    r9 = narrow_graph(_checking())
    call = opened(r9.graph, inputs=_request)
    given = _spied(call)

    async def scene() -> tuple[list[Any], frozenset[str]]:
        await _cut_at_book(call, r9)
        await collect(call, turn("at eight", FIRST))
        return list((await state_of(call)).values["messages"]), call._book.last.before

    kept, before = asyncio.run(scene())
    assert repairs(caplog) == ["team_agent_thread_kept"]
    assert given[-1] == {"request": "at eight"}  # theirs alone: their start drops the rest
    assert len(r9.agent.inputs) == 3  # the step the write made due was dropped by the input
    assert r9.agent.inputs[-1] == (
        f"human:{FIRST}",
        "ai: calls=['call-0-0']",
        SEARCHED,
        "ai: calls=['call-1-0']",
        f"tool:{STOPPED} for=call-1-0",
        "human:at eight",
    )
    assert [each.text for each in kept if each.type == "tool"] == ["Najd has tables.", STOPPED]
    assert _open_calls(kept) == set()
    assert {each.id for each in kept[:5]} <= before  # the run began with them: never said
    assert r9.effects.done == ["booked"]  # the cut run's, which the model was told may have run


def test_a_rollback_to_a_run_that_began_with_closing_results_never_writes_them_again(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    r9 = narrow_graph(_checking(held="at eight"))
    call = opened(r9.graph, inputs=_request)

    async def scene() -> tuple[str, list[Any]]:
        await _cut_at_book(call, r9)
        await cut(call, turn("at eight", FIRST), lambda seen: len(r9.agent.inputs) >= 3)
        answer = said(await collect(call, turn("make it nine", FIRST, "at eight")))
        return answer, list((await state_of(call)).values["messages"])

    answer, kept = asyncio.run(scene())
    assert repairs(caplog) == ["team_agent_thread_kept", "team_agent_rolled_back"]
    assert answer == DONE
    assert r9.agent.inputs[-1] == (
        f"human:{FIRST}",
        "ai: calls=['call-0-0']",
        SEARCHED,
        "ai: calls=['call-1-0']",
        f"tool:{STOPPED} for=call-1-0",
        "human:at eight make it nine",
    )
    assert [each.text for each in kept].count(STOPPED) == 1
    assert _open_calls(kept) == set()


def test_a_pause_closed_by_a_stop_said_alone_gives_the_next_run_the_closing_results() -> None:
    r9 = narrow_graph(by_words({"book": FakeReply(calls=(BOOK,))}, "Alright."), asks=True)
    call = opened(r9.graph, inputs=_request)

    async def scene() -> tuple[list[Any], str, Any]:
        paused = await collect(call, turn(FIRST))
        answer = said(await collect(call, turn("never mind", after_stop=True)))
        return paused, answer, await state_of(call)

    paused, answer, state = asyncio.run(scene())
    assert paused[-1] == BrainPause(line=QUESTION)
    assert answer == "Alright." and r9.effects.done == []
    assert r9.agent.inputs[-1] == (
        f"human:{FIRST}",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:never mind",
    )
    assert _open_calls(state.values["messages"]) == set() and not state.interrupts


def test_a_cut_of_the_run_that_answered_a_pause_gives_the_next_run_the_closing_results() -> None:
    r9 = narrow_graph(by_words({"book": FakeReply(calls=(BOOK,))}, "Alright."), asks=True)
    call = opened(r9.graph, inputs=_request)
    gate = r9.gates["book"]

    async def scene() -> tuple[str, list[Any]]:
        await collect(call, turn(FIRST))
        try:
            gate.shut()
            await cut(call, turn("yes"), lambda seen: gate.reached >= 1)
        finally:
            gate.open()
        answer = said(await collect(call, turn("never mind", "yes")))
        return answer, list((await state_of(call)).values["messages"])

    answer, kept = asyncio.run(scene())
    assert answer == "Alright."
    assert r9.agent.inputs[-1] == (
        f"human:{FIRST}",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:yes never mind",  # the answer never reached their thread as text
    )
    assert _open_calls(kept) == set()


def test_a_write_inside_an_agent_step_that_shares_the_thread_reaches_their_model_once() -> None:
    r9 = narrow_graph(until_told((BOOK, SEARCH), "Booked", DONE), shared=True)
    call = opened(r9.graph, inputs=_request)
    held = r9.gates["search"]

    async def scene() -> str:
        try:
            held.shut()
            booked = lambda seen: held.reached >= 1 and read_inner(call)  # noqa: E731
            await cut(call, turn(FIRST), booked)
        finally:
            held.open()
        return said(await collect(call, turn("at eight", FIRST)))

    assert asyncio.run(scene()) == DONE
    assert r9.effects.done == ["booked"]
    assert r9.agent.inputs[-1] == (
        f"human:{FIRST}",
        "ai: calls=['call-0-0', 'call-0-1']",
        "tool:Booked Najd for 4. for=call-0-0",
        f"tool:{STOPPED} for=call-0-1",
        "human:at eight",
    )


def test_a_graph_whose_input_takes_messages_still_gets_the_closing_results_in_its_input() -> None:
    r9 = narrow_graph(_checking(), messages_in=True)
    call = opened(r9.graph, inputs=_request)
    given = _spied(call)

    async def scene() -> None:
        await _cut_at_book(call, r9)
        await collect(call, turn("at eight", FIRST))

    asyncio.run(scene())
    stopped = {"role": "tool", "tool_call_id": "call-1-0", "content": STOPPED}
    assert given[-1] == {"request": "at eight", "messages": [stopped]}
    assert r9.agent.inputs[-1][-2:] == (f"tool:{STOPPED} for=call-1-0", "human:at eight")


def test_a_write_of_the_closing_results_that_fails_fails_the_run_logged_by_its_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    secret = "the token of caller@example.test"
    r9 = narrow_graph(_checking())
    call = opened(r9.graph, inputs=_request)

    async def refused(*args: object, **options: object) -> None:
        raise RuntimeError(secret)

    async def scene() -> None:
        await _cut_at_book(call, r9)
        call._graph.aupdate_state = refused
        async with asyncio.timeout(5.0):
            with pytest.raises(RuntimeError):
                await collect(call, turn("at eight", FIRST))

    asyncio.run(scene())
    failed = [
        (record.getMessage(), vars(record)["fields"]["error_type"])
        for record in caplog.records
        if record.getMessage() == "team_agent_closing_unwritten"
    ]
    assert failed == [("team_agent_closing_unwritten", "RuntimeError")]
    assert holding(secret, shown(caplog=caplog)) == []


class _Input(TypedDict):
    request: str


class _State(MessagesState):
    request: str


def _step(state: _State) -> dict[str, Any]:
    return {}


def _routed(state: _State) -> str:
    return END


def _commands(state: _State) -> Command[Literal["__end__"]]:
    return Command(goto="__end__")


def _built(
    steps: Sequence[str],
    *,
    edges: Sequence[tuple[str, str]] = (),
    branching: Sequence[str] = (),
    joins: Sequence[tuple[Sequence[str], str]] = (),
    narrow: bool = True,
) -> Any:
    """A graph over `_State` of `steps`, the first after the start, with `edges`, a branch to
    the end from each step in `branching`, and `joins`; its input `_Input` when `narrow`. The
    step named "commands" ends by LangGraph's `Command`."""
    builder: Any = StateGraph(_State, **({"input_schema": _Input} if narrow else {}))
    for name in steps:
        builder.add_node(name, _commands if name == "commands" else _step)
    builder.add_edge(START, steps[0])
    for start, end in edges:
        builder.add_edge(start, end)
    for name in branching:
        builder.add_conditional_edges(name, _routed, [END])
    for starts, end in joins:
        builder.add_edge(list(starts), end)
    return builder.compile()


def _loop(*, narrow: bool = True) -> Any:
    """data-enrichment's loop: a model step that branches, and a tool step back to it."""
    return _built(
        ("model", "tools"), edges=[("tools", "model")], branching=["model"], narrow=narrow
    )


@pytest.mark.parametrize(
    ("graph", "step"),
    [
        (_loop(narrow=False), None),  # its input takes messages
        (SimpleNamespace(), None),  # no schema to read: as it always was
        (_loop(), "tools"),  # data-enrichment's: the step with no branch
        (  # no branches and no edge: nothing is due after it (agents-from-scratch's router)
            _built(
                ("model", "tools", "commands"), edges=[("tools", "commands")], branching=["model"]
            ),
            "commands",
        ),
        (_built(("model", "check"), branching=["model", "check"]), "model"),  # the first
        (  # a step a join starts from counts as one with an edge
            _built(("x", "y", "z"), edges=[(START, "y"), ("z", END)], joins=[(("x", "y"), "z")]),
            "z",
        ),
    ],
    ids=["takes-messages", "unread", "no-branches", "no-edges", "all-branch", "joined"],
)
def test_the_step_the_closing_results_are_written_as(graph: Any, step: str | None) -> None:
    assert closing_step(graph) == step
