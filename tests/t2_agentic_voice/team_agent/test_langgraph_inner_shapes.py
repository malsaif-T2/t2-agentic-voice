"""What a cut run finished below the root, carried into the thread kept after it, in the harder
shapes (adapters/langgraph_inner.py, adapters/langgraph_ledger.py, D-152): a step that shares
their thread one graph deeper, read from its state or, when that cannot be read, from the
ledger's record (its own messages once, a sub-agent's named on its call); the state read with
no record; a write that finished before a pause, carried after the run that resumed it
was cut, from the step's state (R8) or from the paused run's ledger (R7); a shared step beside a
step that ended; a pause closed in a shared step, and after a write inside a sub-agent; a reply
the shared step made, never carried; a result below a shared step named on its own call, not
the root's. After a carry, a run cut before anything finished still rolls back and joins the
words (W2). The scenes run on real time and threads."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any

import pytest
from langchain.agents.middleware import AgentMiddleware, HumanInTheLoopMiddleware
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from t2_agentic_voice import PauseVoice
from t2_agentic_voice.adapters.langgraph_inner import Below, stopped
from t2_agentic_voice.adapters.langgraph_ledger import RunLedger
from t2_agentic_voice.adapters.langgraph_threads import STOPPED, closing
from t2_agentic_voice.domain.ports.brain import BrainPause

from tests.t2_agentic_voice.team_agent.fake_agent import FakeReply
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Gates,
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
    TEXTING,
    shared_graph,
    supervisor_graph,
)
from tests.t2_agentic_voice.team_agent.write_support import (
    one_by_one,
    read_inner,
    repairs,
    until_told,
)

DONE = "Your table at Najd is booked."
CARRIED = ("ai: calls=['call-0-0']", "tool:Booked Najd for 4. for=call-0-0")


def _asking(line: str) -> Any:
    """A team's `on_pause` that says `line` and resumes with the caller's words."""
    return lambda value: PauseVoice(line=line, answer=lambda words: words)


def _unreadable(call: Any) -> None:
    """Make the state of the steps of the call's thread unreadable: LangGraph's read with
    `subgraphs=True` raises, the root's alone still reads."""
    read = call._graph.aget_state

    async def shallow(config: Any, *, subgraphs: bool = False) -> Any:
        if subgraphs:
            raise RuntimeError("a step's state is out of reach")
        return await read(config)

    call._graph.aget_state = shallow


def _valid(messages: list[BaseMessage]) -> bool:
    """Whether every tool call of `messages` has one result, after it."""
    asked: list[str] = []
    for each in messages:
        if isinstance(each, AIMessage):
            asked += [str(call["id"]) for call in each.tool_calls]
        elif isinstance(each, ToolMessage) and each.tool_call_id not in asked:
            return False
    answered = [each.tool_call_id for each in messages if isinstance(each, ToolMessage)]
    return sorted(asked) == sorted(answered)


@pytest.mark.parametrize("read", ["state", "ledger"])
@pytest.mark.parametrize("deeper", [False, True], ids=["its-step", "one-graph-deeper"])
def test_r8_a_write_in_a_shared_step_is_carried_from_its_state_or_the_ledger(
    deeper: bool, read: str
) -> None:
    r8 = shared_graph(until_told(BOOK, "Booked", DONE, held_s=10), deeper=deeper)
    call = opened(r8.graph)
    if read == "ledger":
        _unreadable(call)

    async def scene() -> tuple[str, list[BaseMessage]]:
        moved_on = lambda seen: read_inner(call) and len(r8.agent.inputs) >= 2  # noqa: E731
        await cut(call, turn("book a table for four"), moved_on)
        answer = said(await collect(call, turn("at eight", "book a table for four")))
        return answer, list((await state_of(call)).values["messages"])

    answer, kept = asyncio.run(scene())
    assert answer == DONE and r8.effects.done == ["booked"]
    assert r8.agent.inputs[-1] == ("human:book a table for four", *CARRIED, "human:at eight")
    assert _valid(kept)


def test_closing_reads_a_shared_steps_own_state_with_no_record_of_it() -> None:
    r8 = shared_graph(until_told(BOOK, "Booked", DONE, held_s=10))
    call = opened(r8.graph)

    async def scene() -> tuple[object, ...]:
        moved_on = lambda seen: read_inner(call) and len(r8.agent.inputs) >= 2  # noqa: E731
        await cut(call, turn("book a table for four"), moved_on)
        done = await closing(call._graph, call._thread, before=frozenset(), ledger=RunLedger())
        return done.messages

    carried = asyncio.run(scene())
    assert [(type(each).__name__, getattr(each, "text", None)) for each in carried] == [
        ("AIMessage", ""),
        ("ToolMessage", "Booked Najd for 4."),
    ]


def test_r8_a_write_before_a_pause_in_the_shared_step_runs_once_after_its_resume_is_cut() -> None:
    r8 = shared_graph(one_by_one(((BOOK, "Booked"), (NOTIFY, "Texted")), DONE), asks=True)
    call = opened(r8.graph, on_pause=_asking(TEXTING))
    texting = r8.gates["notify"]

    async def scene() -> list[Any]:
        assert await collect(call, turn("book a table for four")) == [BrainPause(line=TEXTING)]
        try:
            texting.shut()
            await cut(call, turn("yes"), lambda seen: texting.reached >= 1)
        finally:
            texting.open()
        await until(lambda: texting.passed >= 1)
        return await collect(call, turn("sorry, go on", "yes"))

    assert asyncio.run(scene()) == [BrainPause(line=TEXTING)]  # it asks to text again
    assert r8.effects.done == ["booked", "texted"]
    assert r8.agent.inputs[-1] == (
        "human:book a table for four",
        *CARRIED,
        "ai: calls=['call-1-0']",
        f"tool:{STOPPED} for=call-1-0",
        "human:yes sorry, go on",
    )


def test_r7_a_write_before_a_pause_in_the_sub_agent_is_named_after_its_resume_is_cut() -> None:
    r7 = supervisor_graph(supervising=until_told(BOOKING, "Booked", DONE), texting=True)
    call = opened(r7.graph, on_pause=_asking(TEXTING))
    booked = r7.gates["booked"]

    async def scene() -> str:
        assert await collect(call, turn("book a table for four")) == [BrainPause(line=TEXTING)]
        try:
            booked.shut()
            await cut(call, turn("yes"), lambda seen: booked.reached >= 1)
        finally:
            booked.open()
        await until(lambda: booked.passed >= 1)
        return said(await collect(call, turn("sorry, go on", "yes")))

    assert asyncio.run(scene()) == DONE and r7.effects.done == ["booked", "texted"]
    inside = 'book returned "Booked Najd for 4."; text_caller returned "Texted."'
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED}\nFinished inside it: {inside} for=call-0-0",
        "human:sorry, go on",
    )


def test_r7_a_pause_closed_after_a_write_in_the_sub_agent_names_the_write() -> None:
    r7 = supervisor_graph(supervising=until_told(BOOKING, "Booked", DONE), texting=True)
    call = opened(r7.graph)  # no `after_stop`: a stop said alone closes the pause

    async def scene() -> str:
        assert await collect(call, turn("book a table for four")) == [BrainPause(line=TEXTING)]
        return said(await collect(call, turn("never mind", after_stop=True)))

    assert asyncio.run(scene()) == DONE and r7.effects.done == ["booked"]
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        f'tool:{STOPPED}\nFinished inside it: book returned "Booked Najd for 4." for=call-0-0',
        "human:never mind",
    )


def test_r8_a_pause_closed_in_the_shared_step_carries_its_calls_and_closes_the_open_one() -> None:
    approval = HumanInTheLoopMiddleware(interrupt_on={"book": True})
    rule = one_by_one(((SEARCH, "has tables"), (BOOK, "Booked")), DONE)
    r8 = shared_graph(rule, middleware=[approval])
    call = opened(r8.graph)

    async def scene() -> list[BaseMessage]:
        assert await collect(call, turn("book a table for four")) == [BrainPause(line=None)]
        assert await collect(call, turn("never mind")) == [BrainPause(line=None)]
        return list((await state_of(call)).values["messages"])

    kept = asyncio.run(scene())
    assert r8.effects.done == []
    assert r8.agent.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        "tool:Najd has tables. for=call-0-0",
        "ai: calls=['call-1-0']",
        f"tool:{STOPPED} for=call-1-0",
        "human:never mind",
    )
    assert _valid(kept)


def test_r8_a_write_in_the_shared_step_beside_a_step_that_ended_runs_once() -> None:
    r8 = shared_graph(until_told(BOOK, "Booked", DONE, held_s=10), beside="Hello there.")
    call = opened(r8.graph)
    config = {"configurable": {"thread_id": call._thread}}

    def greeted() -> bool:
        return any(each.result for each in call._graph.get_state(config).tasks)

    async def scene() -> None:
        both = lambda seen: read_inner(call) and len(r8.agent.inputs) >= 2 and greeted()  # noqa: E731
        await cut(call, turn("book a table for four"), both)
        await collect(call, turn("at eight", "book a table for four"))

    asyncio.run(scene())
    assert r8.effects.done == ["booked"]
    assert r8.agent.inputs[-1] == ("human:book a table for four", *CARRIED, "human:at eight")


class _HeldAfter(AgentMiddleware[Any, Any, Any]):
    """Holds the agent at its gate `after`, once it made its reply."""

    def __init__(self, gates: Gates) -> None:
        super().__init__()
        self._gates = gates

    async def aafter_agent(self, state: Any, runtime: Any) -> None:
        await self._gates["after"].apassing()


def test_r8_a_reply_the_shared_step_made_before_it_ended_is_never_carried() -> None:
    gates = Gates()
    r8 = shared_graph(until_told(BOOK, "Booked", DONE), gates=gates, middleware=[_HeldAfter(gates)])
    call = opened(r8.graph)
    held = gates["after"]

    async def scene() -> None:
        try:
            held.shut()
            await cut(call, turn("book a table for four"), lambda seen: held.reached >= 1)
        finally:
            held.open()
        await until(lambda: held.passed >= 1)
        await collect(call, turn("at eight", "book a table for four"))

    asyncio.run(scene())
    assert r8.effects.done == ["booked"]
    assert r8.agent.inputs[-1] == ("human:book a table for four", *CARRIED, "human:at eight")


def _updates(data: dict[str, Any], *ns: str) -> dict[str, Any]:
    return {"type": "updates", "ns": ns, "data": data}


def test_a_result_below_a_shared_step_is_named_on_its_own_call_not_the_roots() -> None:
    asked = HumanMessage(content="book", id="h-1")
    calls = [{"name": "book", "args": {}, "id": "i-1"}, {"name": "task", "args": {}, "id": "i-2"}]
    called = AIMessage(content="", tool_calls=calls, id="a-1")
    booked = ToolMessage(content="Booked.", tool_call_id="i-1", name="book", id="t-1")
    ledger = RunLedger()
    ledger.read(_updates({"model": {"messages": [called]}}, "booker:b1"))
    ledger.read(_updates({"tools": {"messages": [booked]}}, "booker:b1"))
    sub = ToolMessage(content="Paid.", tool_call_id="s-1", name="pay", id="t-2")
    ledger.read(_updates({"tools": {"messages": [sub]}}, "booker:b1", "tools:t2"))
    root = ToolMessage(content="Found.", tool_call_id="r-1", name="find", id="t-3")
    ledger.read(_updates({"tools": {"messages": [root]}}, "tools:t1"))
    task = SimpleNamespace(name="tools", id="t2", result=None, state=None)
    own = SimpleNamespace(values={"messages": [asked, called, booked]}, tasks=[task])
    shared = SimpleNamespace(name="booker", id="b1", result=None, state=own)
    tools = SimpleNamespace(name="tools", id="t1", result=None, state=None)
    below = Below(None, SimpleNamespace(tasks=[shared, tools]), [asked], ledger)
    assert below.closed(["c-1"]) == [
        stopped("c-1", 'Finished inside it: find returned "Found."'),
        called,
        booked,
        stopped("i-2", 'Finished inside it: pay returned "Paid."'),
    ]


def test_a_shared_steps_record_carries_its_own_messages_once_not_a_sub_agents() -> None:
    r8 = shared_graph(until_told(BOOK, "Booked", DONE))  # its booker is a graph, its tools not
    calls = [{"name": "book", "args": {}, "id": "i-1"}, {"name": "task", "args": {}, "id": "i-2"}]
    called = AIMessage(content="", tool_calls=calls, id="a-1")
    booked = ToolMessage(content="Booked.", tool_call_id="i-1", name="book", id="t-1")
    paying = AIMessage(content="", tool_calls=[{"name": "pay", "args": {}, "id": "s-1"}], id="a-2")
    paid = ToolMessage(content="Paid.", tool_call_id="s-1", name="pay", id="t-2")
    ledger = RunLedger()
    for _ in range(2):  # a part read twice
        ledger.read(_updates({"model": {"messages": [called]}}, "booker:b1"))
        ledger.read(_updates({"tools": {"messages": [booked]}}, "booker:b1"))
    ledger.read(_updates({"model": {"messages": [paying]}}, "booker:b1", "tools:t2"))
    ledger.read(_updates({"tools": {"messages": [paid]}}, "booker:b1", "tools:t2"))
    unread = SimpleNamespace(name="booker", id="b1", result=None, state={"configurable": {}})
    asked = HumanMessage(content="book", id="h-1")
    below = Below(r8.graph, SimpleNamespace(tasks=[unread]), [asked], ledger)
    assert below.closed([]) == [
        called,
        booked,
        stopped("i-2", 'Finished inside it: pay returned "Paid."'),
    ]


def _holding(messages: Sequence[BaseMessage]) -> FakeReply | str:
    """Books until told; holds after the result and after "at eight"; else says it is booked."""
    if not any("Booked" in each.text for each in messages if each.type == "tool"):
        return FakeReply(calls=(BOOK,))
    newest = [each.text for each in messages if each.type == "human"][-1]
    if messages[-1].type == "tool" or newest == "at eight":
        return FakeReply(text="held", after_s=10)
    return DONE


def test_r8_after_a_carry_a_run_cut_before_anything_finished_rolls_back_and_joins_the_words(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    r8 = shared_graph(_holding)
    call = opened(r8.graph)

    async def scene() -> str:
        moved_on = lambda seen: read_inner(call) and len(r8.agent.inputs) >= 2  # noqa: E731
        await cut(call, turn("book a table for four"), moved_on)
        held = lambda seen: len(r8.agent.inputs) >= 3  # noqa: E731
        await cut(call, turn("at eight", "book a table for four"), held)
        return said(await collect(call, turn("at nine", "at eight")))

    assert asyncio.run(scene()) == DONE and r8.effects.done == ["booked"]
    assert repairs(caplog) == ["team_agent_thread_kept", "team_agent_rolled_back"]
    assert r8.agent.inputs[-1] == (
        "human:book a table for four",
        *CARRIED,
        "human:at eight at nine",
    )
