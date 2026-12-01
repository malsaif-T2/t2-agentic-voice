"""The fence of cancelled runs (adapters/langgraph_fence.py, D-150), on the installed LangGraph: a
closed run's checkpoints and pending writes are dropped before any storage is touched, from a
sync run on a worker thread, from a cancelled stream, from a nested run that carries our tag,
and after the thread was deleted; and our saver loads their state's types with their
serializer."""

from __future__ import annotations

import asyncio
import contextlib
import threading
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langgraph.checkpoint.base import empty_checkpoint
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.config import get_config
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel
from t2_agentic_voice.adapters.langgraph_fence import RUN_TAG, Fence, fenced_saver, run_config

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Effects,
    Turns,
    blocking_sync,
    line_graph,
    stored_threads,
    until,
)


def _echo(state: Turns) -> dict[str, list[str]]:
    return {"turns": [f"answer to {state['turns'][-1]}"]}


def _checkpoint(saver: Any, thread_id: str) -> str:
    latest = saver.get_tuple(run_config(thread_id))
    return str(latest.config["configurable"]["checkpoint_id"])


def test_a_fenced_run_writes_no_checkpoint_and_no_pending_write() -> None:
    fence = Fence()
    saver = fenced_saver(fence)
    fence.close("run-closed")
    closed = run_config("t-1", run_id="run-closed", checkpoint_ns="")
    checkpoint = empty_checkpoint()
    kept = saver.put(closed, checkpoint, {}, {})
    with_id = run_config("t-1", run_id="run-closed", checkpoint_ns="", checkpoint_id="c")
    saver.put_writes(with_id, [("turns", ["x"])], "task-1")
    asyncio.run(saver.aput(closed, empty_checkpoint(), {}, {}))
    asyncio.run(saver.aput_writes(closed, [("turns", ["y"])], "task-2"))
    assert kept["configurable"] == {
        "thread_id": "t-1",
        "checkpoint_ns": "",
        "checkpoint_id": checkpoint["id"],
    }
    assert stored_threads(saver) == {}
    saver.put(run_config("t-1", run_id="run-open", checkpoint_ns=""), empty_checkpoint(), {}, {})
    assert stored_threads(saver) == {"t-1": [""]}


def test_the_fence_reads_only_our_run_tag() -> None:
    fence = Fence()
    fence.close("run-closed")
    assert fence.holds(run_config("t-1", run_id="run-closed"))
    assert not fence.holds(run_config("t-1", run_id="run-open"))
    assert not fence.holds(run_config("t-1"))
    assert not fence.holds(None)
    assert not fence.holds({})
    assert not fence.holds({"configurable": "run-closed"})
    assert not fence.holds({"configurable": {RUN_TAG: ["run-closed"]}})
    assert not fence.holds({"configurable": {"thread_id": "run-closed", "run_id": "run-closed"}})
    assert not fence.holds({"metadata": {RUN_TAG: "run-closed"}})


def test_run_config_leaves_out_what_is_not_given() -> None:
    assert run_config("t-1") == {"configurable": {"thread_id": "t-1"}}
    assert run_config("t-1", run_id="run-1", checkpoint_ns="", checkpoint_id="c-1") == {
        "configurable": {
            "thread_id": "t-1",
            RUN_TAG: "run-1",
            "checkpoint_ns": "",
            "checkpoint_id": "c-1",
        }
    }


def test_an_orphaned_sync_run_cannot_overwrite_the_thread() -> None:
    fence, effects, release = Fence(), Effects(), threading.Event()
    saver = fenced_saver(fence)
    slow = blocking_sync(effects, release, name="slow")

    def answer(state: Turns) -> dict[str, list[str]]:
        if state["turns"][-1] == "turn 2":
            answered: dict[str, list[str]] = slow(state)
            return answered
        return _echo(state)

    graph = line_graph(("answer", answer), checkpointer=saver)
    graph.invoke({"turns": ["turn 1"]}, run_config("t-1", run_id="run-1"))
    after_one = _checkpoint(saver, "t-1")
    orphan = threading.Thread(
        target=graph.invoke, args=({"turns": ["turn 2"]}, run_config("t-1", run_id="run-2"))
    )
    orphan.start()
    asyncio.run(until(lambda: "slow started" in effects.done))
    fence.close("run-2")
    graph.invoke({"turns": ["turn 3"]}, run_config("t-1", run_id="run-3", checkpoint_id=after_one))
    release.set()
    orphan.join(10)
    assert effects.done == ["slow started", "slow ended"]
    state = graph.get_state(run_config("t-1"))
    assert state.values["turns"] == ["turn 1", "answer to turn 1", "turn 3", "answer to turn 3"]
    assert state.next == ()


@pytest.mark.parametrize("node_kind", ["async_node", "sync_node", "sync_tool"])
@pytest.mark.parametrize("ending", ["cancel", "aclose"])
def test_a_cancelled_run_awaited_writes_nothing_after_its_cancel(
    node_kind: str, ending: str
) -> None:
    fence, effects, release = Fence(), Effects(), threading.Event()
    saver = fenced_saver(fence)
    graph, given = _slow_graph(node_kind, effects, release, saver)

    async def run() -> tuple[int, int]:
        config = run_config("t-1", run_id="run-1")
        stream = graph.astream(given, config, stream_mode="tasks")
        task = asyncio.create_task(_read(stream, closing=ending == "aclose"))
        await until(lambda: "slow started" in effects.done)
        fence.close("run-1")
        before = len(list(saver.list(run_config("t-1"))))
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        release.set()
        await until(lambda: "slow ended" in effects.done or node_kind == "async_node")
        await asyncio.sleep(0.2)
        return before, len(list(saver.list(run_config("t-1"))))

    before, after = asyncio.run(run())
    assert after == before
    values = graph.get_state(run_config("t-1")).values
    assert "slow answered" not in str(values)


def test_a_nested_run_carries_the_run_tag_and_is_fenced() -> None:
    seen: list[tuple[object, object]] = []

    def record(state: Turns) -> dict[str, list[str]]:
        configurable = get_config()["configurable"]
        seen.append((configurable.get(RUN_TAG), configurable.get("thread_id")))
        return {"turns": ["inner answered"]}

    inner = line_graph(("record", record))

    def outer_node(state: Turns) -> dict[str, list[str]]:
        return {"turns": inner.invoke({"turns": ["inner"]})["turns"]}

    @tool
    def look(q: str) -> str:
        """Looks it up."""
        configurable = get_config()["configurable"]
        seen.append((configurable.get(RUN_TAG), configurable.get("thread_id")))
        return "found"

    reply = FakeReply(calls=(FakeCall(name="look", args={"q": "vpn"}),))
    agent = create_agent(fake_chat_model(FakeAgent([reply, "Done."])), tools=[look])

    @tool
    def ask_agent(q: str) -> str:
        """Asks the inner agent."""
        out = agent.invoke({"messages": [HumanMessage(q)]})
        return str(out["messages"][-1].text)

    outer_reply = FakeReply(calls=(FakeCall(name="ask_agent", args={"q": "vpn"}),))
    fence = Fence()
    fence.close("run-1")
    saver = fenced_saver(fence)
    graph = line_graph(("outer", outer_node), checkpointer=saver)
    graph.invoke({"turns": ["hello"]}, run_config("t-1", run_id="run-1"))
    supervisor = create_agent(
        fake_chat_model(FakeAgent([outer_reply, "All done."])),
        tools=[ask_agent],
        checkpointer=saver,
    )
    tagged: Any = run_config("t-2", run_id="run-1")
    supervisor.invoke({"messages": [HumanMessage("vpn")]}, tagged)
    assert seen == [("run-1", "t-1"), ("run-1", "t-2")]
    assert stored_threads(saver) == {}


def test_a_late_fenced_write_cannot_recreate_a_deleted_thread() -> None:
    fence, effects, release = Fence(), Effects(), threading.Event()
    saver = fenced_saver(fence)
    inner = line_graph(("slow", blocking_sync(effects, release, name="slow")), checkpointer=True)
    graph = line_graph(("first", _echo), ("inner", inner), checkpointer=saver)

    async def run() -> None:
        config = run_config("t-1", run_id="run-1")
        task = asyncio.create_task(graph.ainvoke({"turns": ["hello"]}, config))
        await until(lambda: "slow started" in effects.done)
        assert stored_threads(saver)["t-1"] == ["", "inner"]
        fence.close("run-1")
        await saver.adelete_thread("t-1")
        release.set()
        with contextlib.suppress(Exception):
            await task
        await until(lambda: "slow ended" in effects.done)

    asyncio.run(run())
    assert stored_threads(saver) == {}


class Ticket(BaseModel):
    """A state value of their own type."""

    number: str


class TicketState(Turns):
    ticket: Ticket | None


def test_their_serializer_loads_their_state_types() -> None:
    serde = JsonPlusSerializer(allowed_msgpack_modules=[(__name__, "Ticket")])
    saver = fenced_saver(Fence(), serde=serde)
    assert saver.serde is serde

    def found(state: TicketState) -> dict[str, Any]:
        return {"ticket": Ticket(number="INC-1"), "turns": ["found"]}

    builder: Any = StateGraph(TicketState)
    builder.add_node("found", found)
    builder.add_edge(START, "found")
    builder.add_edge("found", END)
    graph = builder.compile(checkpointer=saver)
    graph.invoke({"turns": ["hello"], "ticket": None}, run_config("t-1", run_id="run-1"))
    ticket = graph.get_state(run_config("t-1")).values["ticket"]
    assert type(ticket) is Ticket and ticket.number == "INC-1"


def _slow_graph(
    kind: str, effects: Effects, release: threading.Event, saver: Any
) -> tuple[Any, dict[str, Any]]:
    """A graph whose one slow step is an async node, a sync node or a sync tool, and its input."""
    if kind == "sync_node":
        slow_node = blocking_sync(effects, release, name="slow")
        return line_graph(("slow", slow_node), checkpointer=saver), {"turns": ["hello"]}
    if kind == "async_node":

        async def slow(state: Turns) -> dict[str, list[str]]:
            effects.add("slow started")
            await asyncio.sleep(10)
            return {"turns": ["slow answered"]}

        return line_graph(("slow", slow), checkpointer=saver), {"turns": ["hello"]}

    @tool
    def look(q: str) -> str:
        """Looks it up, slowly."""
        effects.add("slow started")
        release.wait(10)
        effects.add("slow ended")
        return "slow answered"

    reply = FakeReply(calls=(FakeCall(name="look", args={"q": "vpn"}),))
    model = fake_chat_model(FakeAgent([reply, "Done."], words_per_s=1000))
    agent = create_agent(model, tools=[look], checkpointer=saver)
    return agent, {"messages": [HumanMessage("vpn")]}


async def _read(stream: Any, *, closing: bool) -> None:
    """Read `stream` to its end; inside `aclosing` when `closing`, so a cancel closes it."""
    if not closing:
        async for _ in stream:
            pass
        return
    async with contextlib.aclosing(stream) as parts:
        async for _ in parts:
            pass
