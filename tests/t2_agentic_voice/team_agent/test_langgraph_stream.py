"""What of a team's agent's stream is said (adapters/langgraph_stream.py, D-150, D-153): their
model's words at the root from a speaking step, as they come, the text before a tool call
included; a non-streaming model's whole answer once; never a tool call, a tool's result, a
message a step returns, a `nostream` model, LangChain's own internal call or an inner agent's
words; a custom `{"say"}` as a line of its own; a model call's text ended at its last piece, its
first tool call's piece or its own step's update, so two model calls' words are kept apart; a
model call that opens with "{", "[" or "`" held to its end, then dropped when it is wholly JSON
and said whole when not; a keep-alive for every part that says nothing but a model's piece; the
team's `on_progress` for each root step's start and each custom part that is no line, its
failure logged by its type and counted as no line; and `speak="final"`, every reply."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from langchain_core.messages.tool import tool_call_chunk
from langchain_core.tools import tool
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, MessagesState, StateGraph
from t2_agentic_voice.adapters.langgraph_stream import StreamReader
from t2_agentic_voice.domain.ports.brain import (
    BrainEvent,
    BrainLine,
    BrainProgress,
    BrainText,
    TeamProgress,
)

from tests.leaks import holding
from tests.leaks import shown as shown_of
from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    collect,
    opened,
    said,
    texts_of,
    turn,
)

MODEL = {"langgraph_node": "model", "langgraph_checkpoint_ns": "model:1"}
ALIVE = BrainProgress()
ENDED = BrainText(text="", ends=True)


def _part(message: object, *, ns: tuple[str, ...] = (), **meta: object) -> dict[str, Any]:
    return {"type": "messages", "ns": ns, "data": (message, {**MODEL, **meta})}


def test_the_reader_says_only_their_models_words_at_the_root() -> None:
    reader = StreamReader(speak="stream", speak_nodes=frozenset({"model"}))
    parts = [
        _part(AIMessageChunk(content="Let me ")),
        _part(AIMessageChunk(content="INNER words")),
        _part(AIMessageChunk(content="SUMMARY"), lc_internal_call=True),
        _part(AIMessageChunk(content="TOOLS words"), langgraph_node="tools"),
        _part(ToolMessage(content="RESULT", tool_call_id="c-1"), langgraph_node="tools"),
        _part(AIMessage(content="RETURNED whole")),
        _part(AIMessageChunk(content="check.", chunk_position="last")),
        _part(AIMessage(content="Whole answer."), ls_model_type="chat"),
        {"type": "custom", "ns": ("tools:1",), "data": {"say": "Searching."}},
        {"type": "custom", "ns": (), "data": {"say": "  "}},
        {"type": "custom", "ns": (), "data": "say"},
        {"type": "updates", "ns": (), "data": {"model": {}}},
        {"type": "messages", "ns": (), "data": "broken"},
    ]
    parts[1]["ns"] = ("tools:1",)
    events = [event for part in parts for event in reader.read(part)]
    assert events == [
        BrainText(text="Let me "),
        BrainText(text="check."),
        ENDED,
        BrainText(text="Whole answer."),
        ENDED,
        BrainLine(text="Searching."),
        ALIVE,  # a blank line
        ALIVE,  # a custom part that is no line
        ALIVE,  # a step's end that ended no model call
    ]


def test_a_model_calls_text_ends_at_its_tool_call_or_its_steps_update() -> None:
    ended = BrainText(text="", ends=True)
    reader = StreamReader(speak="stream", speak_nodes=None)
    chunk = tool_call_chunk(name="search", args="{}", id="c-1", index=0)
    calling = AIMessageChunk(content="", tool_call_chunks=[chunk])
    by_tool_call = [
        _part(AIMessageChunk(content="Let me look that up")),
        _part(calling),
        _part(AIMessageChunk(content="", chunk_position="last")),
    ]
    assert [e for part in by_tool_call for e in reader.read(part)] == [
        BrainText(text="Let me look that up"),
        ended,
    ]
    billing = AIMessageChunk(content="Billing")
    by_update = [
        _part(AIMessageChunk(content="Checking")),  # no last piece: a stream of its own
        _part(billing, langgraph_node="router", langgraph_checkpoint_ns="router:1"),
        {"type": "updates", "ns": (), "data": {"router": {}}},  # another step's end
        {"type": "updates", "ns": ("tools:1",), "data": {"model": {}}},  # an inner graph's
        {"type": "updates", "ns": (), "data": {"model": {}}},
    ]
    assert [e for part in by_update for e in reader.read(part)] == [
        BrainText(text="Checking"),
        BrainText(text="Billing"),
        ended,  # the router's
        ALIVE,  # an inner step's end keeps the run alive
        ended,  # the model step's, at its own update only
    ]


def test_every_root_step_speaks_with_no_speaking_steps_and_none_under_final() -> None:
    every = StreamReader(speak="stream", speak_nodes=None)
    final = StreamReader(speak="final", speak_nodes=None)
    part = _part(AIMessageChunk(content="Routing. "), langgraph_node="router")
    line = {"type": "custom", "ns": (), "data": {"say": "One moment."}}
    assert every.read(part) == [BrainText(text="Routing. ")]
    assert final.read(part) == [] and final.read(line) == [BrainLine(text="One moment.")]


def test_a_call_that_opens_as_json_is_held_then_dropped_or_said_whole() -> None:
    reader = StreamReader(speak="stream", speak_nodes=None)
    parts = [
        _part(AIMessageChunk(content="\n")),  # blank: said as it is, nothing decided
        _part(AIMessageChunk(content='{"route": ')),
        _part(AIMessageChunk(content='"billing"}')),
        _part(AIMessageChunk(content="", chunk_position="last")),
        _part(
            AIMessage(content='```json\n{"a": 1}\n```'),
            ls_model_type="chat",
            langgraph_node="router",
            langgraph_checkpoint_ns="router:1",
        ),
        _part(AIMessageChunk(content="[1] See "), langgraph_checkpoint_ns="model:2"),
        _part(AIMessageChunk(content="the guide."), langgraph_checkpoint_ns="model:2"),
        {"type": "updates", "ns": (), "data": {"model": {}}},
        _part(AIMessageChunk(content="`Reset` it."), langgraph_checkpoint_ns="model:3"),
    ]
    events = [event for part in parts for event in reader.read(part)]
    assert events == [
        BrainText(text="\n"),
        BrainText(text="[1] See the guide."),  # at its step's end; both JSON calls dropped
        ENDED,
    ]
    assert reader.end() == [BrainText(text="`Reset` it."), ENDED]
    assert reader.end() == []


def test_a_held_json_call_ended_by_its_steps_update_says_nothing() -> None:
    reader = StreamReader(speak="stream", speak_nodes=None)
    parts = [
        _part(AIMessageChunk(content="[")),
        _part(AIMessageChunk(content="1, 2]")),
        {"type": "updates", "ns": (), "data": {"model": {}}},
    ]
    assert [event for part in parts for event in reader.read(part)] == [ALIVE]
    assert reader.end() == []


def _start(name: str, *, ns: tuple[str, ...] = (), **data: object) -> dict[str, Any]:
    return {"type": "tasks", "ns": ns, "data": {"id": "t-1", "name": name, "triggers": (), **data}}


def test_on_progress_is_shown_each_root_steps_start_and_each_custom_part_that_is_no_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    shown: list[TeamProgress] = []

    def progress(event: TeamProgress) -> str | None:
        shown.append(event)
        if event.name == "broken":
            raise KeyError("caller@example.test")
        if event.kind == "custom":
            return str(event.data)
        return {"search": "Searching.", "blank": "  "}.get(event.name)

    reader = StreamReader(speak="steps", speak_nodes=None, progress=progress)
    parts = [
        _start("search", input={"q": "vpn"}),
        _start("search", result={"x": 1}, error=None, interrupts=()),  # a result
        _start("inner", ns=("agent:1",), input={}),
        _start("__start__", input={}),
        _start("blank", input={}),
        _start("broken", input={}),
        {"type": "custom", "ns": ("agent:1",), "data": "Reading the sheet."},
        {"type": "custom", "ns": (), "data": {"say": "Said apart."}},
    ]
    events = [event for part in parts for event in reader.read(part)]
    assert events == [
        BrainProgress(line="Searching."),
        BrainProgress(),
        BrainProgress(),
        BrainProgress(line="Reading the sheet."),
        BrainLine(text="Said apart."),
    ]
    assert [(each.kind, each.name) for each in shown] == [
        ("step", "search"),
        ("step", "blank"),
        ("step", "broken"),
        ("custom", ""),
    ]
    assert shown[0].data == {"q": "vpn"}
    with pytest.raises(TypeError):
        shown[0].data["q"] = "other"  # read only
    (failed,) = [r for r in caplog.records if r.getMessage() == "team_agent_progress_failed"]
    assert vars(failed)["fields"]["error_type"] == "KeyError"
    assert holding("caller@example.test", shown_of(caplog=caplog)) == []
    quiet = StreamReader(speak="steps", speak_nodes=None)
    assert quiet.read(_start("search", input={})) == []


def test_the_first_words_come_before_the_run_ends() -> None:
    agent = FakeAgent(["one two three four five six seven eight nine ten."], words_per_s=20)
    call = opened(fake_graph(agent))

    async def scene() -> tuple[BrainEvent, bool]:
        events = call.run(turn("hello"))
        first = await anext(events)
        ended = call._book.last.ended
        rest = [each async for each in events]
        assert said([first, *rest]) == "one two three four five six seven eight nine ten."
        return first, ended

    first, ended = asyncio.run(scene())
    assert first == BrainText(text="one ") and not ended


def test_the_preamble_is_said_and_the_tool_result_is_not() -> None:
    search = FakeCall(name="search", args={"q": "vpn"})
    agent = FakeAgent(
        [FakeReply(text="Let me check that", calls=(search,)), "Open Settings."],
        tools={"search": "The guide says 42."},
        words_per_s=1000,
    )
    events = asyncio.run(collect(opened(fake_graph(agent)), turn("my vpn")))
    assert said(events) == "Let me check that Open Settings."
    assert all(isinstance(each, BrainText) for each in events)


def test_a_model_that_does_not_stream_is_said_once_and_a_nostream_one_never() -> None:
    whole = FakeAgent(["The whole answer."], streaming=False)
    assert said(asyncio.run(collect(opened(fake_graph(whole)), turn("hi")))) == "The whole answer."
    hidden = FakeAgent(["hidden words."])
    tagged = fake_chat_model(hidden).with_config(tags=["nostream"])
    graph = create_agent(tagged, tools=[])  # type: ignore[call-overload]  # as teams write it
    call = opened(graph)
    assert asyncio.run(collect(call, turn("hi"))) == []
    assert asyncio.run(texts_of(call)) == ["human:hi", "ai:hidden words."]


def test_langchains_own_summary_call_is_never_said() -> None:
    summary = FakeAgent(["SUMMARY of the talk so far."])
    middleware = SummarizationMiddleware(
        model=fake_chat_model(summary), trigger=("messages", 4), keep=("messages", 1)
    )
    agent = FakeAgent(["Answer one.", "Answer two.", "Answer three."], words_per_s=1000)
    call = opened(fake_graph(agent, middleware=[middleware]))

    async def scene() -> list[str]:
        return [said(await collect(call, turn(words))) for words in ("one", "two", "three")]

    assert asyncio.run(scene()) == ["Answer one.", "Answer two.", "Answer three."]
    assert summary.inputs  # the summary was written, and not said


def _routed(agent: FakeAgent) -> Any:
    """A hand-built graph whose router step's model names a route before the answer step's
    model answers."""
    model = fake_chat_model(agent)

    async def router(state: MessagesState) -> dict[str, Any]:
        return {"messages": [await model.ainvoke(state["messages"])]}

    async def answer(state: MessagesState) -> dict[str, Any]:
        return {"messages": [await model.ainvoke(state["messages"])]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("router", router)
    builder.add_node("answer", answer)
    builder.add_edge(START, "router")
    builder.add_edge("router", "answer")
    builder.add_edge("answer", END)
    return builder.compile()


def test_speak_nodes_keeps_a_routers_words_unsaid() -> None:
    def replies() -> FakeAgent:
        return FakeAgent(["ROUTE billing", "Your bill is paid."], words_per_s=1000)

    named = asyncio.run(collect(opened(_routed(replies()), speak_nodes=["answer"]), turn("bill")))
    every = asyncio.run(collect(opened(_routed(replies())), turn("bill")))
    assert said(named) == "Your bill is paid."
    assert said(every) == "ROUTE billing Your bill is paid."


@tool
async def search_guides(q: str) -> str:
    """Search the guides."""
    get_stream_writer()({"say": "Searching the guides."})
    return f"The guide on {q} says restart."


def test_a_say_event_is_a_line_of_its_own() -> None:
    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="search_guides", args={"q": "vpn"}),)), "Restart it."],
        words_per_s=1000,
    )
    graph = create_agent(fake_chat_model(agent), tools=[search_guides])
    events = asyncio.run(collect(opened(graph), turn("my vpn")))
    assert events[0] == BrainLine(text="Searching the guides.")
    assert said(events) == "Restart it."


def _drafted(agent: FakeAgent, *, replace: bool) -> Any:
    """A draft step and a check step, each adding its model's message; the check's message
    takes the draft's id when `replace`."""

    async def draft(state: MessagesState) -> dict[str, Any]:
        get_stream_writer()({"say": "Checking."})
        return {"messages": [await fake_chat_model(agent).ainvoke(state["messages"])]}

    async def check(state: MessagesState) -> dict[str, Any]:
        checked = await fake_chat_model(agent).ainvoke(state["messages"])
        if replace:
            checked.id = state["messages"][-1].id
        return {"messages": [checked]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("draft", draft)
    builder.add_node("check", check)
    builder.add_edge(START, "draft")
    builder.add_edge("draft", "check")
    builder.add_edge("check", END)
    return builder.compile()


def test_speak_final_says_every_reply_of_the_run_and_a_replaced_one_once() -> None:
    def agent() -> FakeAgent:
        return FakeAgent(["A draft with a mistake.", "The checked answer."], words_per_s=1000)

    both = asyncio.run(collect(opened(_drafted(agent(), replace=False), speak="final"), turn("hi")))
    assert both == [
        BrainLine(text="Checking."),
        BrainText(text="A draft with a mistake.", ends=True),
        BrainText(text="The checked answer.", ends=True),
    ]
    once = asyncio.run(collect(opened(_drafted(agent(), replace=True), speak="final"), turn("hi")))
    assert once == [BrainLine(text="Checking."), BrainText(text="The checked answer.", ends=True)]
