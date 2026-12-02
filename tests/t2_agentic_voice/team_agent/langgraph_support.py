"""What the tests of a team's LangGraph agent as a brain share (adapters/team_agent.py, D-150):
the call and its turns, a call's brain opened on a graph, a run read to its end or cut as the
talker cuts it, the thread's messages, side effects a step or a tool records from any thread,
and small graphs."""

from __future__ import annotations

import asyncio
import contextlib
import operator
import threading
from collections.abc import Callable, Sequence
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from t2_agentic_voice import TeamAgent
from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.domain.ports.brain import BrainCall, BrainEvent, BrainText, TeamTurn

CALLER = Caller(subject="made-up")
CALL = BrainCall(call_id="call-1", caller=CALLER, language="en")


def turn(words: str, *earlier: str, after_stop: bool = False) -> TeamTurn:
    """A turn of the heard `words`, after the cancelled turns' `earlier`, oldest first."""
    return TeamTurn(
        words=words,
        earlier=earlier,
        after_stop=after_stop,
        language="en",
        call_id=CALL.call_id,
        caller=CALLER,
    )


def opened(graph: Any, **options: Any) -> Any:
    """The call's brain of `graph`, as `TeamAgent(graph, **options)` opens it for `CALL`."""
    return TeamAgent(graph, **options).for_call(CALL)


async def collect(call: Any, given: TeamTurn) -> list[BrainEvent]:
    """Every event of the run over `given`, read to its end."""
    async with contextlib.aclosing(call.run(given)) as events:
        return [event async for event in events]


async def cut(
    call: Any,
    given: TeamTurn,
    until: Callable[[list[BrainEvent]], bool],
    *,
    after_s: float = 0.0,
    timeout_s: float = 5.0,
) -> list[BrainEvent]:
    """The events of the run over `given` read until `until` says so (and `after_s` more); then
    the task reading it is cancelled, as a reply's cancel scope cancels it, and awaited."""
    seen: list[BrainEvent] = []

    async def read() -> None:
        async with contextlib.aclosing(call.run(given)) as events:
            async for event in events:
                seen.append(event)

    task = asyncio.create_task(read())
    async with asyncio.timeout(timeout_s):
        while not task.done() and not until(seen):
            await asyncio.sleep(0.002)
    await asyncio.sleep(after_s)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return seen


def a_tool_finished(call: Any) -> Callable[[list[BrainEvent]], bool]:
    """For `cut`: whether a tool of the open step of the call's thread finished, its result a
    pending write."""
    config = {"configurable": {"thread_id": call._thread}}
    return lambda seen: any(task.result for task in call._graph.get_state(config).tasks)


def said(events: Sequence[BrainEvent]) -> str:
    """The text of the answer pieces among `events`, a space where a model call's text ended
    with none (`BrainText.ends`), its ends' spaces aside."""
    text = ""
    for each in events:
        if isinstance(each, BrainText):
            text += each.text
            if each.ends and text and not text[-1].isspace():
                text += " "
    return text.strip()


async def state_of(call: Any) -> Any:
    """The state of the call's thread on its copy of their graph."""
    return await call._graph.aget_state({"configurable": {"thread_id": call._thread}})


async def texts_of(call: Any) -> list[str]:
    """The call's thread's messages, as `type:text`."""
    state = await state_of(call)
    return [f"{each.type}:{each.text}" for each in (state.values or {}).get("messages", [])]


async def until(done: Callable[[], bool], timeout_s: float = 5.0) -> None:
    """Wait, on the loop, until `done()`."""
    async with asyncio.timeout(timeout_s):
        while not done():
            await asyncio.sleep(0.005)


class Effects:
    """What a step or a tool did, in order, from any thread."""

    def __init__(self) -> None:
        self._done: list[str] = []
        self._lock = threading.Lock()

    def add(self, what: str) -> None:
        with self._lock:
            self._done.append(what)

    @property
    def done(self) -> list[str]:
        with self._lock:
            return list(self._done)


class Turns(TypedDict):
    """A graph state that keeps every turn it was given and every answer of its steps."""

    turns: Annotated[list[str], operator.add]


def line_graph(*nodes: tuple[str, Callable[..., Any]], checkpointer: Any = None) -> Any:
    """A `StateGraph` over `Turns`: `nodes` one after the other, each a name and its function."""
    builder: Any = StateGraph(Turns)
    previous = START
    for name, function in nodes:
        builder.add_node(name, function)
        builder.add_edge(previous, name)
        previous = name
    builder.add_edge(previous, END)
    return builder.compile(checkpointer=checkpointer)


def blocking_sync(effects: Effects, release: threading.Event, *, name: str) -> Callable[..., Any]:
    """A sync step that records its start, blocks until `release`, then records its end and
    answers."""

    def node(state: Turns) -> dict[str, list[str]]:
        effects.add(f"{name} started")
        release.wait(10)
        effects.add(f"{name} ended")
        return {"turns": [f"{name} answered"]}

    return node


def stored_text(call: Any) -> str:
    """Everything the call's in-memory saver holds of its thread, as text: every value of every
    checkpoint, and every pending write on any checkpoint, one already forked past or deleted
    included (a late write of a cancelled run lands on the checkpoint it started from, which the
    newest state never shows)."""
    saver = call._graph.checkpointer
    found: list[str] = []
    for (thread_id, *_), typed in saver.blobs.items():
        if thread_id == call._thread and typed[0] != "empty":
            found.append(repr(saver.serde.loads_typed(typed)))
    for (thread_id, *_), writes in saver.writes.items():
        if thread_id == call._thread:
            found.extend(repr(saver.serde.loads_typed(typed)) for _, _, typed, _ in writes.values())
    return "\n".join(found)


def stored_threads(saver: Any) -> dict[str, list[str]]:
    """Each thread the in-memory saver holds a checkpoint or a write of, with its namespaces."""
    found: dict[str, set[str]] = {}
    for thread_id, spaces in saver.storage.items():
        for namespace, checkpoints in spaces.items():
            if checkpoints:
                found.setdefault(thread_id, set()).add(namespace)
    for thread_id, namespace, *_ in saver.writes:
        found.setdefault(thread_id, set()).add(namespace)
    for thread_id, namespace, *_ in saver.blobs:
        found.setdefault(thread_id, set()).add(namespace)
    return {thread_id: sorted(spaces) for thread_id, spaces in found.items()}
