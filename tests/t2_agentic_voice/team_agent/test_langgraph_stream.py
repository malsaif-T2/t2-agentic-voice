"""What of a team's agent's stream is said (adapters/langgraph_stream.py, D-150): their model's
words at the root from a speaking step, as they come, the text before a tool call included; a
non-streaming model's whole answer once; never a tool call, a tool's result, a message a step
returns, a `nostream` model, LangChain's own internal call or an inner agent's words; a custom
`{"say"}` as a line of its own; a model call's text ended at its last piece, its first tool call's
piece or its own step's update, so two model calls' words are kept apart; and `speak="final"`."""

from __future__ import annotations

import asyncio
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from langchain_core.messages.tool import tool_call_chunk
from langchain_core.tools import tool
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, MessagesState, StateGraph
from t2_agentic_voice.adapters.langgraph_stream import StreamReader, final_answer
from t2_agentic_voice.domain.ports.brain import BrainEvent, BrainLine, BrainText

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
        BrainText(text="", ends=True),
        BrainText(text="Whole answer."),
        BrainText(text="", ends=True),
        BrainLine(text="Searching."),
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
        ended,  # the model step's, at its own update only
    ]


def test_every_root_step_speaks_with_no_speaking_steps_and_none_under_final() -> None:
    every = StreamReader(speak="stream", speak_nodes=None)
    final = StreamReader(speak="final", speak_nodes=None)
    part = _part(AIMessageChunk(content="Routing. "), langgraph_node="router")
    line = {"type": "custom", "ns": (), "data": {"say": "One moment."}}
    assert every.read(part) == [BrainText(text="Routing. ")]
    assert final.read(part) == [] and final.read(line) == [BrainLine(text="One moment.")]


def test_the_final_answer_is_the_last_ai_message_the_run_added() -> None:
    old = AIMessage(content="Old answer.", id="a-1")
    draft = AIMessage(content="Draft.", id="a-2")
    checked = AIMessage(content="Checked answer.", id="a-3")
    calling = AIMessage(content="", id="a-4", tool_calls=[{"name": "x", "args": {}, "id": "c"}])
    assert final_answer({"messages": [old, draft, checked]}, before=frozenset({"a-1"})) == (
        "Checked answer."
    )
    assert final_answer({"messages": [old]}, before=frozenset({"a-1"})) is None
    assert final_answer({"messages": [old, calling]}, before=frozenset({"a-1"})) is None
    assert final_answer({"messages": "none"}, before=frozenset()) is None
    assert final_answer({"messages": []}, before=frozenset()) is None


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


def test_speak_final_says_the_last_answer_whole() -> None:
    agent = FakeAgent(["A draft with a mistake.", "The checked answer."], words_per_s=1000)

    async def draft(state: MessagesState) -> dict[str, Any]:
        get_stream_writer()({"say": "Checking."})
        return {"messages": [await fake_chat_model(agent).ainvoke(state["messages"])]}

    async def check(state: MessagesState) -> dict[str, Any]:
        return {"messages": [await fake_chat_model(agent).ainvoke(state["messages"])]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("draft", draft)
    builder.add_node("check", check)
    builder.add_edge(START, "draft")
    builder.add_edge("draft", "check")
    builder.add_edge("check", END)
    call = opened(builder.compile(), speak="final")
    events = asyncio.run(collect(call, turn("hi")))
    assert events == [BrainLine(text="Checking."), BrainText(text="The checked answer.")]
