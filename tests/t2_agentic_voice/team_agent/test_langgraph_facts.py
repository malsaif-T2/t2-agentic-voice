"""What the installed LangGraph and LangChain do, that a team's brain relies on (D-150; plan 014's
"One turn", "The restart" and "Their questions"), each first seen in the plan's probes and kept
here so a new release that changes one fails a test. All on fake models, offline (D-151: the
root's `dev` group pins langgraph 1.2.22, langchain-core 1.6.12, langchain 1.4.6).

- **What streams.** `create_agent`'s model streams at the root (`ns == ()`) from node `model`, the
  text it writes before a tool call included; a tool-call chunk has no text; a tool's result comes
  whole from node `tools`. A model that does not stream gives its whole answer once, marked
  `ls_model_type`; a model tagged `nostream` streams nothing, and its message comes once from the
  node's output, with no such mark. LangChain's own model call in a middleware (the history's
  summary) streams at the root too, marked `lc_internal_call`.
- **Our copy.** `graph.copy(update={"checkpointer": ours})` leaves the team's graph and saver
  alone, and writes the thread only to ours.
- **A cancel.** Cancelling the task that reads `astream` leaves the thread at the last finished
  step: mid-model, the caller's words with no answer; mid-tool, the tool call with no result;
  with two tools at once, a finished one's result only as a task's result, which new input drops.
- **The fork back.** `aupdate_state(saved, None, as_node="__copy__")` puts the thread back to the
  checkpoint saved before the run, and the next run's model sees nothing of the cancelled one.
- **A pause.** `interrupt()` ends the stream with no exception, shows in `updates` and in the
  state, and `Command(resume=...)` gives the tool its answer.
- **At every depth** (plan 015, D-152; with `subgraphs=True`). A sub-agent invoked in a sync node
  with no config streams its `updates` and `tasks` parts under `("<node>:<task id>",)`, its
  tool's message named; a `tasks` part that starts a step has `input`, one that ends it
  `result`. A resumed run replays the update of a step that finished beside the pause, marked
  `__metadata__: {"cached": True}`. New input on a cut resumed thread drops the pause and the
  steps still due. A step that is a graph, cut after its tool finished, keeps its own messages,
  the root's first (same ids), in its task's `state` (`aget_state(subgraphs=True)`), which the
  root's values lack; `create_agent` starts its `tools` step a call with a list holding the call.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Command, interrupt

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    FakeTool,
    fake_chat_model,
    fake_graph,
)

MODES = ["messages", "custom", "updates"]
Part = dict[str, Any]


def _ours(graph: Any) -> Any:
    return graph.copy(update={"checkpointer": InMemorySaver()})


def _config(thread: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread}}


def _user(text: str) -> dict[str, Any]:
    return {"messages": [{"role": "user", "content": text}]}


async def _all(graph: Any, given: Any, config: dict[str, Any]) -> list[Part]:
    return [part async for part in graph.astream(given, config, stream_mode=MODES, version="v2")]


async def _until(
    graph: Any, given: Any, config: dict[str, Any], stop: Callable[[list[Part]], bool], **deep: Any
) -> list[Part]:
    """The parts read until `stop` says so; then the reading task is cancelled and awaited.
    `deep`: more of `astream`'s options (its modes too)."""
    seen: list[Part] = []
    options = {"stream_mode": MODES, "version": "v2", **deep}

    async def read() -> None:
        async for part in graph.astream(given, config, **options):
            seen.append(part)

    task = asyncio.create_task(read())
    while not task.done() and not stop(seen):
        await asyncio.sleep(0.002)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return seen


def _messages(parts: list[Part]) -> list[tuple[Any, dict[str, Any], tuple[str, ...]]]:
    return [(p["data"][0], p["data"][1], p["ns"]) for p in parts if p["type"] == "messages"]


def _texts(state: Any) -> list[str]:
    return [f"{m.type}:{m.text}" for m in state.values["messages"]]


def test_create_agent_streams_its_answer_and_preamble_at_the_root_from_node_model() -> None:
    agent = FakeAgent(
        [
            FakeReply(
                text="Let me check that. ", calls=(FakeCall(name="search", args={"q": "x"}),)
            ),
            "Open Settings.",
        ],
        tools={"search": "The guide says 42."},
    )
    parts = asyncio.run(_all(_ours(fake_graph(agent)), _user("hi"), _config("t")))
    found = _messages(parts)
    assert all(ns == () for _, _, ns in found)
    texts = [(m.type, meta["langgraph_node"], m.text) for m, meta, _ in found]
    said = "".join(
        text for kind, node, text in texts if kind == "AIMessageChunk" and node == "model"
    )
    assert said == "Let me check that. Open Settings."
    tool_chunks = [m for m, _, _ in found if getattr(m, "tool_call_chunks", None)]
    assert tool_chunks and all(m.text == "" for m in tool_chunks)
    assert ("tool", "tools", "The guide says 42.") in texts


def test_a_whole_answer_is_marked_only_when_a_model_that_does_not_stream_gave_it() -> None:
    whole = FakeAgent(["whole answer."], streaming=False)
    found = _messages(asyncio.run(_all(fake_graph(whole), _user("hi"), {})))
    assert [(m.text, meta.get("ls_model_type")) for m, meta, _ in found] == [
        ("whole answer.", "chat")
    ]
    hidden = FakeAgent(["hidden words."])
    tagged = fake_chat_model(hidden).with_config(tags=["nostream"])
    graph = create_agent(tagged, tools=[])  # type: ignore[call-overload]  # as teams write it
    found = _messages(asyncio.run(_all(graph, _user("hi"), {})))
    assert [(m.text, meta.get("ls_model_type")) for m, meta, _ in found] == [
        ("hidden words.", None)
    ]


def test_a_middlewares_own_model_call_streams_at_the_root_marked_internal() -> None:
    summary = FakeAgent(["SUMMARY of the talk so far."])
    middleware = SummarizationMiddleware(
        model=fake_chat_model(summary), trigger=("messages", 4), keep=("messages", 1)
    )
    agent = FakeAgent(["Answer one.", "Answer two.", "Answer three."])
    graph, config = _ours(fake_graph(agent, middleware=[middleware])), _config("t")

    async def scene() -> list[Part]:
        parts: list[Part] = []
        for words in ("one", "two", "three"):
            parts += await _all(graph, _user(words), config)
        return parts

    found = _messages(asyncio.run(scene()))
    internal = [(m.text, ns) for m, meta, ns in found if "lc_internal_call" in meta and m.text]
    assert internal and all(ns == () for _, ns in internal)
    assert "".join(text for text, _ in internal) == "SUMMARY of the talk so far."
    answers = [m.text for m, meta, _ in found if meta.get("langgraph_node") == "model" and m.text]
    assert "".join(answers).endswith("Answer three.")


def test_our_copy_leaves_the_teams_graph_and_saver_alone() -> None:
    theirs = InMemorySaver()
    graph = fake_graph(FakeAgent(["hi"]), checkpointer=theirs)
    ours = InMemorySaver()
    copy = graph.copy(update={"checkpointer": ours})
    asyncio.run(copy.ainvoke(_user("x"), _config("t")))
    assert graph.checkpointer is theirs and copy.checkpointer is ours and copy is not graph
    assert ours.get(_config("t")) is not None and theirs.get(_config("t")) is None


def test_a_run_cancelled_mid_model_leaves_the_callers_words_with_no_answer() -> None:
    graph = _ours(fake_graph(FakeAgent(["one two three four five six"], words_per_s=20)))
    config = _config("t")

    async def scene() -> Any:
        await _until(graph, _user("first words"), config, lambda seen: len(_messages(seen)) >= 2)
        return await graph.aget_state(config)

    state = asyncio.run(scene())
    assert _texts(state) == ["human:first words"] and state.next == ("model",)


def test_a_run_cancelled_mid_tool_leaves_the_tool_call_with_no_result() -> None:
    agent = FakeAgent(
        [
            FakeReply(text="Let me look. ", calls=(FakeCall(name="search", args={"q": "x"}),)),
            "done",
        ],
        tools={"search": FakeTool(text="found", after_s=5.0)},
    )
    graph, config = _ours(fake_graph(agent)), _config("t")

    async def scene() -> Any:
        model_done = lambda seen: any(p["type"] == "updates" and "model" in p["data"] for p in seen)  # noqa: E731
        await _until(graph, _user("first words"), config, model_done)
        return await graph.aget_state(config)

    state = asyncio.run(scene())
    messages = state.values["messages"]
    assert [m.type for m in messages] == ["human", "ai"] and messages[1].tool_calls
    assert state.next == ("tools",) and agent.seen == ()


def test_a_finished_parallel_result_is_only_a_task_result_and_new_input_drops_it() -> None:
    calls = (FakeCall(name="write", args={"x": "a"}), FakeCall(name="search", args={"q": "b"}))
    agent = FakeAgent(
        [FakeReply(calls=calls), "After the restart."],
        tools={"write": "WROTE T-1", "search": FakeTool(text="found", after_s=5.0)},
    )
    graph, config = _ours(fake_graph(agent)), _config("t")

    async def scene() -> tuple[Any, Any]:
        wrote = lambda seen: any(p["type"] == "updates" and "tools" in p["data"] for p in seen)  # noqa: E731
        await _until(graph, _user("first words"), config, wrote)
        state = await graph.aget_state(config)
        await _all(graph, _user("the new words"), config)
        return state, await graph.aget_state(config)

    before, after = asyncio.run(scene())
    results = [m for task in before.tasks if task.result for m in task.result["messages"]]
    assert [m.text for m in results] == ["WROTE T-1"]  # only as a task's result
    assert "tool:WROTE T-1" not in _texts(after)  # the new input dropped it
    assert agent.seen == (FakeCall(name="write", args={"x": "a"}),)


def test_a_fork_back_gives_the_next_run_nothing_of_the_cancelled_one() -> None:
    agent = FakeAgent(
        ["Answer one.", "unheard partial answer two words more", "Joined answer."], words_per_s=20
    )
    graph, config = _ours(fake_graph(agent)), _config("t")

    async def scene() -> None:
        await _all(graph, _user("turn one"), config)
        saved = (await graph.aget_state(config)).config
        await _until(graph, _user("turn two"), config, lambda seen: len(_messages(seen)) >= 2)
        await graph.aupdate_state(saved, None, as_node="__copy__")
        await _all(graph, _user("turn two and the new words"), config)

    asyncio.run(scene())
    assert agent.inputs[-1] == (
        "human:turn one",
        "ai:Answer one.",
        "human:turn two and the new words",
    )


@tool
async def weather(day: str) -> str:
    """The weather on `day`, in the city the caller names."""
    city = interrupt("Which city?")
    return f"Sunny in {city} on {day}"


def test_a_pause_ends_the_stream_quietly_and_resumes_with_the_callers_answer() -> None:
    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="weather", args={"day": "Friday"}),)), "Sunny."]
    )
    graph = _ours(create_agent(fake_chat_model(agent), tools=[weather]))
    config = _config("t")

    async def scene() -> tuple[list[Part], Any, Any]:
        parts = await _all(graph, _user("Weather on Friday?"), config)
        paused = await graph.aget_state(config)
        await _all(graph, Command(resume="Riyadh"), config)
        return parts, paused, await graph.aget_state(config)

    parts, paused, done = asyncio.run(scene())
    marks = [
        p["data"]["__interrupt__"]
        for p in parts
        if p["type"] == "updates" and "__interrupt__" in p["data"]
    ]
    assert [each.value for mark in marks for each in mark] == ["Which city?"]
    assert [each.value for each in paused.interrupts] == ["Which city?"]
    assert "tool:Sunny in Riyadh on Friday" in _texts(done) and not done.interrupts


DEPTH = [*MODES, "tasks"]


async def _deep(graph: Any, given: Any, config: dict[str, Any]) -> list[Part]:
    """Every part of a run, at every depth, with each step's start and result."""
    stream = graph.astream(given, config, stream_mode=DEPTH, subgraphs=True, version="v2")
    return [part async for part in stream]


def test_a_sub_agent_invoked_in_a_sync_node_streams_its_steps_under_the_nodes_namespace() -> None:
    @tool
    def submit_ticket(summary: str) -> str:
        """Submits a ticket."""
        return "T-1"

    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="submit_ticket", args={"summary": "x"}),)), "Ok."]
    )
    nested = create_agent(fake_chat_model(agent), tools=[submit_ticket])

    def operate(state: MessagesState) -> dict[str, Any]:
        done = nested.invoke({"messages": [HumanMessage(content="submit it")]})  # no config
        return {"messages": [AIMessage(content=done["messages"][-1].text)]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("operate", operate)
    builder.add_edge(START, "operate")
    builder.add_edge("operate", END)
    parts = asyncio.run(_deep(_ours(builder.compile()), _user("hi"), _config("t")))
    inner = [p for p in parts if p["ns"]]
    assert {p["ns"][0].split(":")[0] for p in inner} == {"operate"} and len(inner[0]["ns"]) == 1
    tools = [p["data"]["tools"] for p in inner if p["type"] == "updates" and "tools" in p["data"]]
    assert [(m.type, m.name) for update in tools for m in update["messages"]] == [
        ("tool", "submit_ticket")
    ]
    starts = [p["data"] for p in inner if p["type"] == "tasks" and "input" in p["data"]]
    results = [p["data"] for p in inner if p["type"] == "tasks" and "result" in p["data"]]
    assert [each["name"] for each in starts] == ["model", "tools", "model"]
    assert [each["name"] for each in results] == ["model", "tools", "model"]
    assert not any("input" in each for each in results)


def test_a_resumed_run_replays_a_step_that_finished_beside_the_pause_marked_cached() -> None:
    @tool
    async def write(x: str) -> str:
        """Writes."""
        return "WROTE T-1"

    @tool
    async def ask(day: str) -> str:
        """Asks the caller."""
        return f"Sunny in {interrupt('Which city?')}"

    calls = (FakeCall(name="write", args={"x": "a"}), FakeCall(name="ask", args={"day": "d"}))
    agent = FakeAgent([FakeReply(calls=calls), "After."])
    graph, config = _ours(create_agent(fake_chat_model(agent), tools=[write, ask])), _config("t")

    async def scene() -> list[Part]:
        await _deep(graph, _user("go"), config)
        return await _deep(graph, Command(resume="Riyadh"), config)

    tools = [p["data"] for p in asyncio.run(scene()) if p["type"] == "updates"]
    tools = [each for each in tools if "tools" in each]
    assert [each["tools"]["messages"][0].text for each in tools] == ["WROTE T-1", "Sunny in Riyadh"]
    assert [each.get("__metadata__") for each in tools] == [{"cached": True}, None]


def test_new_input_on_a_cut_resumed_thread_drops_the_pause_and_the_due_steps() -> None:
    asked: list[str] = []

    @tool
    async def weather(day: str) -> str:
        """The weather on `day`, in the city the caller names."""
        city = interrupt("Which city?")
        asked.append(city)
        await asyncio.sleep(10)
        return f"Sunny in {city}"

    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="weather", args={"day": "Friday"}),)), "Fresh answer."]
    )
    graph, config = _ours(create_agent(fake_chat_model(agent), tools=[weather])), _config("t")

    async def scene() -> tuple[Any, Any]:
        await _all(graph, _user("Weather on Friday?"), config)
        await _until(graph, Command(resume="Riyadh"), config, lambda seen: bool(asked))
        cut_state = await graph.aget_state(config)
        await _all(graph, _user("never mind"), config)
        return cut_state, await graph.aget_state(config)

    cut_state, done = asyncio.run(scene())
    assert cut_state.interrupts and cut_state.next == ("tools",)
    assert asked == ["Riyadh"] and not done.interrupts and not done.next
    assert _texts(done)[-2:] == ["human:never mind", "ai:Fresh answer."]


def test_a_cut_step_that_is_a_graph_keeps_its_own_messages_in_its_tasks_state() -> None:
    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="book", args={"x": "a"}),)), FakeReply(after_s=5)],
        tools={"book": "BOOKED T-1"},
    )
    builder: Any = StateGraph(MessagesState)
    builder.add_node("agent", fake_graph(agent))
    builder.add_edge(START, "agent")
    builder.add_edge("agent", END)
    graph, config = _ours(builder.compile()), _config("t")

    async def scene() -> tuple[list[Part], Any]:
        went_on = lambda seen: len(agent.inputs) >= 2  # noqa: E731  # the step went past its tool
        parts = await _until(graph, _user("hi"), config, went_on, stream_mode=DEPTH, subgraphs=True)
        return parts, await graph.aget_state(config, subgraphs=True)

    parts, state = asyncio.run(scene())
    [step] = state.tasks
    assert _texts(state) == ["human:hi"] and step.name == "agent"
    assert _texts(step.state) == ["human:hi", "ai:", "tool:BOOKED T-1"]
    assert step.state.values["messages"][0].id == state.values["messages"][0].id
    tools = [p["data"] for p in parts if p["type"] == "tasks" and p["data"]["name"] == "tools"]
    assert [each["input"][0]["id"] for each in tools if "input" in each] == ["call-0-0"]
