"""What `speak="steps"` says (adapters/langgraph_stream.py, D-153): each reply a root step of
theirs adds, whole and ended, in the order the steps' updates come; never a token, a tool call, a
tool's result, a message the thread held before the run, one already said, one wholly JSON, an
inner graph's part or a key of LangGraph's own; a reply is an AI message (a model's pieces
summed too), an assistant mapping (by its role, else its type) or an ("ai", text) pair, in one
message, a list, a list of updates or LangGraph's `Overwrite`. A hand-built graph with `messages`
speaks so by default: its steps' replies, a step's summed pieces among them, and never the text a
model writes inside a tool step (data-enrichment's notes)."""

from __future__ import annotations

import asyncio
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Overwrite
from t2_agentic_voice.adapters.langgraph_stream import StreamReader
from t2_agentic_voice.domain.ports.brain import BrainEvent, BrainProgress, BrainText

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    fake_chat_model,
    fake_graph,
    json_reply,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import collect, opened, said, turn

ALIVE = BrainProgress()


def _updated(step: str, update: object, *, ns: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"type": "updates", "ns": ns, "data": {step: update}}


def _reply(text: str) -> BrainText:
    return BrainText(text=text, ends=True)


def test_steps_says_each_new_reply_of_a_root_step_whole_and_ended() -> None:
    reader = StreamReader(speak="steps", speak_nodes=None, before=frozenset({"old"}))
    calling = AIMessage(content="", id="t-1", tool_calls=[{"name": "x", "args": {}, "id": "c-1"}])
    parts = [
        {"type": "messages", "ns": (), "data": (AIMessageChunk(content="Tok"), {})},
        _updated("router", {"messages": [AIMessage(content='{"route": "billing"}', id="j")]}),
        _updated(
            "answer",
            {"messages": [AIMessage(content="Old.", id="old"), AIMessage(content="Paid.", id="a")]},
        ),
        _updated("again", {"messages": AIMessage(content="Paid.", id="a")}),
        _updated("tools", {"messages": [ToolMessage(content="RESULT", tool_call_id="c-1")]}),
        _updated("model", {"messages": [calling, HumanMessage(content="hi", id="h")]}),
        _updated("model", {"messages": [AIMessage(content="INNER", id="i")]}, ns=("agent:1",)),
        {"type": "updates", "ns": (), "data": {"__interrupt__": ()}},
        _updated(
            "d", {"messages": [{"role": "assistant", "content": "A dict."}, ("ai", "A pair.")]}
        ),
        _updated("u", {"messages": [{"role": "user", "content": "Not ours."}]}),
        _updated("listed", [{"messages": AIMessage(content="In a list.", id="l")}, None]),
        _updated(
            "w",
            {
                "messages": Overwrite(
                    [AIMessage(content="Old.", id="old"), AIMessage(content="Over.", id="o")]
                )
            },
        ),
        _updated("blank", {"messages": [AIMessage(content="  ", id="b")]}),
        _updated("plain", {"answer": "kept in state"}),
        {"type": "custom", "ns": (), "data": {"say": "One moment."}},
    ]
    events: list[BrainEvent] = [event for part in parts for event in reader.read(part)]
    assert events[:2] == [ALIVE, _reply("Paid.")]  # the router's JSON is no reply
    assert [each for each in events if isinstance(each, BrainText)] == [
        _reply("Paid."),
        _reply("A dict."),
        _reply("A pair."),
        _reply("In a list."),
        _reply("Over."),
    ]
    assert events.count(ALIVE) == 9 and reader.end() == []


def test_langchains_other_forms_of_a_reply_are_said_a_summed_piece_and_a_typed_mapping() -> None:
    reader = StreamReader(speak="steps", speak_nodes=None)
    summed = AIMessageChunk(content="Your bill ", id="s") + AIMessageChunk(content="is paid.")
    calling = AIMessageChunk(
        content="", id="t", tool_call_chunks=[{"name": "x", "args": "{}", "id": "c", "index": 0}]
    )
    typed = [
        {"type": "ai", "content": "Typed."},
        {"type": "assistant", "content": "Also typed."},
        {"type": "human", "content": "Not ours."},
        {"role": "user", "type": "ai", "content": "Its role wins."},
        {"type": "ai", "content": "", "tool_calls": [{"name": "x", "args": {}, "id": "d"}]},
    ]
    parts = [
        _updated("a", {"messages": [summed, calling]}),
        _updated("b", {"messages": typed}),
    ]
    events = [event for part in parts for event in reader.read(part)]
    assert events == [_reply("Your bill is paid."), _reply("Typed."), _reply("Also typed.")]


def _summing(agent: FakeAgent) -> Any:
    """A hand-built graph whose one step streams its model inside the step and returns the sum
    of its pieces, an `AIMessageChunk`."""

    async def answer(state: MessagesState) -> dict[str, Any]:
        whole: Any = None
        async for piece in fake_chat_model(agent).astream(state["messages"]):
            whole = piece if whole is None else whole + piece
        return {"messages": [whole]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("answer", answer)
    builder.add_edge(START, "answer")
    builder.add_edge("answer", END)
    return builder.compile()


def test_a_reply_a_step_sums_from_its_models_pieces_is_said_once_whole_and_ended() -> None:
    call = opened(_summing(FakeAgent(["Your bill is paid."], words_per_s=1000)))
    events = asyncio.run(collect(call, turn("Is my bill paid?")))
    assert call._plan.speak == "steps"
    assert events == [_reply("Your bill is paid.")]


def _researching(notes: FakeAgent) -> Any:
    """A hand-built graph whose `research` step calls a model for its notes inside the step, as
    data-enrichment's scrape tool does, and whose `answer` step adds the reply."""

    async def research(state: MessagesState) -> dict[str, Any]:
        found = await fake_chat_model(notes).ainvoke(state["messages"])
        return {"messages": [ToolMessage(content=found.text, tool_call_id="c-1")]}

    async def answer(state: MessagesState) -> dict[str, Any]:
        return {"messages": [AIMessage(content="Acme was founded in 2015.")]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("research", research)
    builder.add_node("answer", answer)
    builder.add_edge(START, "research")
    builder.add_edge("research", "answer")
    builder.add_edge("answer", END)
    return builder.compile()


def test_a_hand_built_graph_says_its_steps_replies_never_a_models_text_inside_a_step() -> None:
    notes = FakeAgent(["Notes: Acme, Austin, 120 staff."], words_per_s=1000)
    call = opened(_researching(notes))
    events = asyncio.run(collect(call, turn("Tell me about Acme.")))
    assert call._plan.speak == "steps"
    assert events == [_reply("Acme was founded in 2015.")]


def _two_replies() -> Any:
    """A hand-built graph whose router writes JSON before two steps each add a reply."""
    router = FakeAgent([json_reply({"steps": ["one", "two"]})], words_per_s=1000)

    async def route(state: MessagesState) -> dict[str, Any]:
        await fake_chat_model(router).ainvoke(state["messages"])
        return {}

    def one(state: MessagesState) -> dict[str, Any]:
        return {"messages": [AIMessage(content="It takes ten minutes.")]}

    def two(state: MessagesState) -> dict[str, Any]:
        return {"messages": [AIMessage(content="Is there anything else?")]}

    builder: Any = StateGraph(MessagesState)
    for name, step in (("route", route), ("one", one), ("two", two)):
        builder.add_node(name, step)
    builder.add_edge(START, "route")
    builder.add_edge("route", "one")
    builder.add_edge("one", "two")
    builder.add_edge("two", END)
    return builder.compile()


def test_two_replies_are_two_clauses_and_the_routers_json_is_never_said() -> None:
    call = opened(_two_replies())
    events = asyncio.run(collect(call, turn("How long does it take?")))
    assert events == [_reply("It takes ten minutes."), _reply("Is there anything else?")]
    assert said(events) == "It takes ten minutes. Is there anything else?"


def _with_sub_agent(agent: FakeAgent) -> Any:
    """A hand-built graph whose one step runs a `create_agent` sub-agent on the whole thread and
    returns every message it holds, the earlier turns' among them."""
    sub = fake_graph(agent)

    async def ask(state: MessagesState) -> dict[str, Any]:
        done = await sub.ainvoke({"messages": state["messages"]})
        return {"messages": done["messages"]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("ask", ask)
    builder.add_edge(START, "ask")
    builder.add_edge("ask", END)
    return builder.compile()


def test_a_sub_agents_new_reply_is_said_and_the_ones_the_thread_held_never_again() -> None:
    agent = FakeAgent(["First answer.", "Second answer."], words_per_s=1000)
    call = opened(_with_sub_agent(agent))

    async def scene() -> list[list[BrainEvent]]:
        return [await collect(call, turn(words)) for words in ("first", "second")]

    first, second = asyncio.run(scene())
    assert first == [_reply("First answer.")] and second == [_reply("Second answer.")]
