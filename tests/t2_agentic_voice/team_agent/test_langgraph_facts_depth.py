"""What the installed LangGraph does below the root that the carry of a cut run relies on
(adapters/langgraph_inner.py, D-152; test_langgraph_facts.py has the rest), each kept here so a
new release that changes one fails a test. On fake models, offline, LangGraph 1.2.22 (D-151).

- **A step one graph deeper**, cut after its tool finished: `aget_state(subgraphs=True)` gives
  the open step's state, and under it its own open step's, with the agent's messages, the root's
  first; each task's `<name>:<id>` is the namespace its parts stream under. Read without
  `subgraphs`, a task's `state` is its config, not a state.
- **A tool step that resumes a pause** keeps its task id: a sub-agent run inside the tool by
  `.invoke` streams its parts under the same namespace in the run that paused and in the run
  that resumed.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from langchain.agents import create_agent
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Command, interrupt

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    fake_graph,
)

Part = dict[str, Any]
MODES = ["messages", "updates", "tasks"]
CONFIG: RunnableConfig = {"configurable": {"thread_id": "t"}}


def _one_step(name: str, step: Any) -> Any:
    builder: Any = StateGraph(MessagesState)
    builder.add_node(name, step)
    builder.add_edge(START, name)
    builder.add_edge(name, END)
    return builder.compile()


def _texts(state: Any) -> list[str]:
    return [f"{m.type}:{m.text}" for m in state.values["messages"]]


def _below(parts: list[Part]) -> set[tuple[str, ...]]:
    """The namespaces below the root that `updates` parts came from."""
    return {tuple(p["ns"]) for p in parts if p["type"] == "updates" and p["ns"]}


async def _until(graph: Any, given: Any, stop: Callable[[], bool]) -> list[Part]:
    """The parts read, at every depth, until `stop()`; then the reading task is cancelled."""
    seen: list[Part] = []

    async def read() -> None:
        stream = graph.astream(given, CONFIG, stream_mode=MODES, subgraphs=True, version="v2")
        async for part in stream:
            seen.append(part)

    task = asyncio.create_task(read())
    async with asyncio.timeout(5):
        while not stop():
            await asyncio.sleep(0.005)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return seen


def test_a_step_one_graph_deeper_keeps_its_own_messages_under_the_outer_steps_state() -> None:
    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="book", args={"x": "a"}),)), FakeReply(after_s=5)],
        tools={"book": "BOOKED T-1"},
    )
    root = _one_step("outer", _one_step("agent", fake_graph(agent)))
    graph = root.copy(update={"checkpointer": InMemorySaver()})

    async def scene() -> tuple[list[Part], Any, Any]:
        given = {"messages": [{"role": "user", "content": "hi"}]}
        parts = await _until(graph, given, lambda: len(agent.inputs) >= 2)
        return parts, await graph.aget_state(CONFIG, subgraphs=True), await graph.aget_state(CONFIG)

    parts, deep, shallow = asyncio.run(scene())
    [outer] = deep.tasks
    [step] = outer.state.tasks
    assert _texts(deep) == ["human:hi"] and _texts(outer.state) == ["human:hi"]
    assert _texts(step.state) == ["human:hi", "ai:", "tool:BOOKED T-1"]
    assert step.state.values["messages"][0].id == deep.values["messages"][0].id
    path = (f"outer:{outer.id}", f"agent:{step.id}")
    assert _below(parts) == {path}
    assert shallow.tasks[0].state == {
        "configurable": {**CONFIG["configurable"], "checkpoint_ns": path[0]}
    }


def test_a_tool_step_that_resumes_a_pause_keeps_its_task_id() -> None:
    @tool
    def ask(question: str) -> str:
        """Ask the caller."""
        return str(interrupt(question))

    asking = FakeAgent(
        [FakeReply(calls=(FakeCall(name="ask", args={"question": "Sure?"}),)), "Ok."]
    )
    sub = create_agent(fake_chat_model(asking), tools=[ask])

    @tool
    def delegate(request: str) -> str:
        """Hand the request to the sub-agent."""
        return str(
            sub.invoke({"messages": [{"role": "user", "content": request}]})["messages"][-1].text
        )

    lead = FakeAgent(
        [FakeReply(calls=(FakeCall(name="delegate", args={"request": "go"}),)), "Done."]
    )
    graph: Any = create_agent(fake_chat_model(lead), tools=[delegate], checkpointer=InMemorySaver())

    async def scene() -> tuple[list[Part], list[Part], Any]:
        given = {"messages": [{"role": "user", "content": "hi"}]}
        paused = await _until(graph, given, lambda: bool(graph.get_state(CONFIG).interrupts))
        stream = graph.astream(
            Command(resume="yes"), CONFIG, stream_mode=MODES, subgraphs=True, version="v2"
        )
        resumed = [part async for part in stream]
        return paused, resumed, await graph.aget_state(CONFIG)

    paused, resumed, done = asyncio.run(scene())
    assert len(_below(paused)) == 1 and _below(paused) == _below(resumed)
    assert _texts(done)[-1] == "ai:Done."
