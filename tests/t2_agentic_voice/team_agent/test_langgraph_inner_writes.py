"""A write that finished below the root before a cut is carried into the thread kept after it
(adapters/langgraph_inner.py, adapters/langgraph_ledger.py, D-152), so their model knows it ran
and never runs it again: a step that shares their thread and never ended (R8, langgraph-swarm's
shape) gives its own calls and results, a call of it still open closed; a tool call still open
whose tool runs an agent (R7, deepagents' shape) is closed with `STOPPED` and what finished
inside it, by the call it was run for when the run's `tasks` parts say so, else on every call
still open. `STOPPED` stays as it was when nothing finished inside a call; a long result is cut,
only the newest keep their text and the rest are named; a write the team named keeps its text
however many results came after it, and with no write named it is still named. The scenes run
on real time and threads."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from t2_agentic_voice.adapters.langgraph_inner import MAX_RESULTS, MAX_TEXT, Below, stopped
from t2_agentic_voice.adapters.langgraph_ledger import RunLedger
from t2_agentic_voice.adapters.langgraph_threads import STOPPED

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
    BOOKING,
    NOTIFY,
    SEARCH,
    shared_graph,
    supervisor_graph,
)
from tests.t2_agentic_voice.team_agent.write_support import read_inner, until_told

BOOKED = 'book returned "Booked Najd for 4."'
DONE = "Your table at Najd is booked."


def _updates(data: dict[str, Any], *ns: str) -> dict[str, Any]:
    return {"type": "updates", "ns": ns, "data": data}


def _result(text: str, call: str, name: str = "book") -> ToolMessage:
    return ToolMessage(content=text, tool_call_id=call, name=name)


def test_the_ledger_records_what_finished_below_the_root_and_the_calls_a_step_ran_for() -> None:
    called = AIMessage(content="", tool_calls=[{"name": "book", "args": {}, "id": "i-1"}])
    ledger = RunLedger()
    for part in [
        _updates({"model": {"messages": [called]}}, "tools:t1"),
        _updates({"tools": {"messages": [_result("Booked.", "i-1")]}}, "tools:t1"),
        _updates({"model": {"messages": [AIMessage(content="Booked it.")]}}, "tools:t1"),
        _updates({"tools": {"messages": [_result("root", "r-1")]}}),
        _updates({"tools": {"messages": [_result("old", "i-0")]}, "__metadata__": {"cached": 1}}),
        {
            "type": "tasks",
            "ns": (),
            "data": {"id": "t1", "name": "tools", "input": [{"id": "c", "args": {}}]},
        },
        {"type": "tasks", "ns": ("a:1",), "data": {"id": "t2", "name": "tools", "input": {}}},
    ]:
        ledger.read(part)
    assert [(each.ns, each.result) for each in ledger.inner] == [
        (("tools:t1",), False),
        (("tools:t1",), True),
    ]
    assert dict(ledger.calls) == {("tools:t1",): frozenset({"c"})}


def _below(ledger: RunLedger, *steps: str) -> Below:
    """The root of a thread whose open steps are the `tools` tasks `steps`, read as LangGraph
    reads a tools step (no state of its own)."""
    tasks = [SimpleNamespace(name="tools", id=each, result=None, state=None) for each in steps]
    return Below(None, SimpleNamespace(tasks=tasks), [], ledger)


@pytest.mark.parametrize("writes", [(), ("book",)], ids=["no-writes", "a-named-write"])
def test_stopped_stays_as_it_was_when_nothing_finished_inside_the_call(
    writes: tuple[str, ...],
) -> None:
    ledger = RunLedger(writes)
    called = AIMessage(content="", tool_calls=[{"name": "book", "args": {}, "id": "i-1"}])
    ledger.read(_updates({"model": {"messages": [called]}}, "tools:t1"))  # called, not finished
    ledger.read(_updates({"tools": {"messages": [_result("Booked.", "i-2")]}}, "tools:gone"))
    assert _below(ledger, "t1").closed(["c-1"]) == [
        {"role": "tool", "tool_call_id": "c-1", "content": STOPPED}
    ]
    assert STOPPED == (
        "Stopped: the caller spoke before this returned. It may have run; check before running "
        "it again."
    )


def test_a_long_result_is_cut_and_only_the_newest_results_keep_their_text() -> None:
    ledger = RunLedger()
    for at in range(MAX_RESULTS + 2):
        text = "x" * (MAX_TEXT * 3) if at == MAX_RESULTS + 1 else f"result {at}"
        message = _result(text, f"i-{at}", name=f"search_{at}")
        ledger.read(_updates({"tools": {"messages": [message]}}, "tools:t1", "tools:deeper"))
    [closed] = _below(ledger, "t1").closed(["c-1"])
    assert isinstance(closed, dict)
    first, line = closed["content"].split("\n")
    *named, also = line.removeprefix("Finished inside it: ").split("; ")
    assert first == STOPPED and len(named) == MAX_RESULTS
    assert named[0] == 'search_2 returned "result 2"'
    assert named[-1] == f'search_{MAX_RESULTS + 1} returned "{"x" * MAX_TEXT}…"'
    assert also == "also finished: search_0, search_1"  # the older ones, by name


# What a deepagents sub-agent often does after its write: plans, reads, lists.
READS = ("read_file", "read_file", "ls", "write_todos", "read_file", "read_file")


@pytest.mark.parametrize("writes", [("book",), ()], ids=["a-named-write", "no-writes"])
def test_a_write_before_more_results_than_the_cap_is_still_named(
    writes: tuple[str, ...],
) -> None:
    ledger = RunLedger(writes)
    results = [
        ("book", "Booked Najd for 4."),
        *((name, f"{name} {at}") for at, name in enumerate(READS, 1)),
    ]
    for at, (name, text) in enumerate(results):
        message = _result(text, f"i-{at}", name=name)
        ledger.read(_updates({"tools": {"messages": [message]}}, "tools:t1", "tools:sub"))
    texts = [f'{name} returned "{text}"' for name, text in results]
    if writes:  # the write with its text, then the newest with theirs; the rest by name
        named = [BOOKED, *texts[-(MAX_RESULTS - 1) :], "also finished: read_file (2)"]
    else:  # the newest with their text; the write by name, with the rest
        named = [*texts[-MAX_RESULTS:], "also finished: book, read_file"]
    assert _below(ledger, "t1").closed(["c-1"]) == [
        stopped("c-1", "Finished inside it: " + "; ".join(named))
    ]


def test_r8_a_write_inside_a_step_that_shares_the_thread_cut_before_it_ended_runs_once() -> None:
    r8 = shared_graph(until_told(BOOK, "Booked", DONE, held_s=10))
    call = opened(r8.graph)

    async def scene() -> tuple[str, list[str]]:
        moved_on = lambda seen: read_inner(call) and len(r8.agent.inputs) >= 2  # noqa: E731
        await cut(call, turn("book a table for four"), moved_on)
        config = {"configurable": {"thread_id": call._thread}}
        [step] = (await call._graph.aget_state(config, subgraphs=True)).tasks
        inner = [each.id for each in step.state.values["messages"][1:]]
        answer = said(await collect(call, turn("at eight", "book a table for four")))
        kept = (await state_of(call)).values["messages"]
        return answer, [each.id for each in kept[1:3]] + inner

    answer, ids = asyncio.run(scene())
    assert answer == DONE and r8.effects.done == ["booked"]
    assert r8.agent.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        "tool:Booked Najd for 4. for=call-0-0",
        "human:at eight",
    )
    assert ids[:2] == ids[2:]  # their own messages, with their ids


def test_r8_a_call_still_open_inside_the_shared_step_is_closed_and_the_write_runs_once() -> None:
    r8 = shared_graph(until_told((BOOK, SEARCH), "Booked", DONE))
    call = opened(r8.graph)
    held = r8.gates["search"]

    async def scene() -> list[Any]:
        try:
            held.shut()
            booked = lambda seen: held.reached >= 1 and read_inner(call)  # noqa: E731
            await cut(call, turn("book a table for four"), booked)
        finally:
            held.open()
        assert said(await collect(call, turn("at eight", "book a table for four"))) == DONE
        return list((await state_of(call)).values["messages"])

    kept = asyncio.run(scene())
    assert r8.effects.done == ["booked"]
    assert r8.agent.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0', 'call-0-1']",
        "tool:Booked Najd for 4. for=call-0-0",
        f"tool:{STOPPED} for=call-0-1",
        "human:at eight",
    )
    asked = {call["id"] for each in kept if each.type == "ai" for call in each.tool_calls}
    assert asked <= {each.tool_call_id for each in kept if each.type == "tool"}  # all answered


def test_r7_a_write_inside_a_sub_agent_a_tool_ran_is_named_in_its_result_and_runs_once() -> None:
    r7 = supervisor_graph(supervising=until_told(BOOKING, "Booked", DONE))
    call = opened(r7.graph)
    booked = r7.gates["booked"]

    async def scene() -> str:
        try:
            booked.shut()
            held = lambda seen: booked.reached >= 1 and read_inner(call)  # noqa: E731
            await cut(call, turn("book a table for four"), held)
        finally:
            booked.open()
        await until(lambda: booked.passed >= 1)
        return said(await collect(call, turn("sorry, go on", "book a table for four")))

    assert asyncio.run(scene()) == DONE and r7.effects.done == ["booked"]
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED}\nFinished inside it: {BOOKED} for=call-0-0",
        "human:sorry, go on",
    )


@pytest.mark.parametrize("placed", [True, False], ids=["by-its-step", "on-every-call"])
def test_two_open_calls_each_name_what_finished_inside_it(placed: bool) -> None:
    supervising = until_told((BOOKING, NOTIFY), "Booked", DONE)
    r7 = supervisor_graph(supervising=supervising, with_notify=True)
    call = opened(r7.graph, writes=["book"] if placed else [])  # `writes` streams `tasks`
    gates = r7.gates

    def held(seen: object) -> bool:
        return gates["booked"].reached + gates["notify"].reached >= 2 and read_inner(call)

    async def scene() -> None:
        try:
            gates["booked"].shut()
            gates["notify"].shut()
            await cut(call, turn("book a table for four"), held)
        finally:
            gates.open_all()
        await until(lambda: gates["booked"].passed >= 1)
        assert said(await collect(call, turn("sorry, go on", "book a table for four"))) == DONE

    asyncio.run(scene())
    one = f"Finished inside one of the calls still open: {BOOKED}"
    booking = f"tool:{STOPPED}\n{f'Finished inside it: {BOOKED}' if placed else one}"
    noting = f"tool:{STOPPED}" if placed else f"tool:{STOPPED}\n{one}"
    assert r7.effects.done == ["booked"]
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0', 'call-0-1']",
        f"{booking} for=call-0-0",
        f"{noting} for=call-0-1",
        "human:sorry, go on",
    )
