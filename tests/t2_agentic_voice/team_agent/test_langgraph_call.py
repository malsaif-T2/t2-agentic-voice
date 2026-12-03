"""One call's brain on a team's graph (adapters/langgraph_call.py, D-150): a pause of theirs it
cannot say, an `interrupt()` whose value is no text and goes to no `on_pause`, or a static
interrupt, says `BrainPause(None)` and the next turn closes it (the pauses it says:
test_langgraph_pause.py); a run that swallows its cancel is left fenced while the next starts
within the wait; a graph with a state of its own gets its `inputs` and rolls back when nothing
wrote (adapters/langgraph_repair.py, D-152), and on a graph with messages its input follows a
kept restart's closing results; a run its reader never closed is cut when the next
starts; a start cut before its run began, after a clean run, has its words sent with the next
turn's (`TeamTurn.text`); the team's config reaches each run with our thread and tag; `aclose`
cancels a live run and deletes the call's thread; and the team's own graph, saver and store are
never touched."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_config
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.store.memory import InMemoryStore
from langgraph.types import interrupt
from t2_agentic_voice import TeamAgent
from t2_agentic_voice.adapters.langgraph_fence import RUN_TAG
from t2_agentic_voice.adapters.langgraph_repair import ABANDON_WAIT_S
from t2_agentic_voice.adapters.langgraph_threads import STOPPED
from t2_agentic_voice.domain.ports.brain import BrainPause, TeamTurn

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    FakeTool,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    CALL,
    Effects,
    Turns,
    a_tool_finished,
    collect,
    cut,
    line_graph,
    opened,
    said,
    state_of,
    stored_text,
    stored_threads,
    texts_of,
    turn,
    until,
)


@tool
async def weather(day: str) -> str:
    """The weather on `day`, in the city the caller picks."""
    city = interrupt({"pick": "city", "options": ["Riyadh", "Jeddah"]})  # no text to say
    return f"Sunny in {city} on {day}"


def test_a_pause_it_cannot_say_says_none_and_the_next_turn_closes_it() -> None:
    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="weather", args={"day": "Friday"}),)), "Sorry, again?"],
        words_per_s=1000,
    )
    call = opened(create_agent(fake_chat_model(agent), tools=[weather]))

    async def scene() -> tuple[list[Any], str, Any]:
        paused = await collect(call, turn("Weather on Friday?"))
        answer = said(await collect(call, turn("Riyadh")))
        return paused, answer, await state_of(call)

    paused, answer, state = asyncio.run(scene())
    assert paused == [BrainPause(line=None)]
    assert answer == "Sorry, again?" and not state.interrupts
    assert agent.inputs[-1] == (
        "human:Weather on Friday?",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:Riyadh",
    )


def test_a_static_interrupt_is_a_pause_and_the_next_turn_closes_it() -> None:
    agent = FakeAgent(
        [
            FakeReply(text="Let me look. ", calls=(FakeCall(name="search", args={"q": "x"}),)),
            "Second answer.",
        ],
        tools={"search": "found"},
        words_per_s=1000,
    )
    call = opened(fake_graph(agent, interrupt_before=["tools"]))

    async def scene() -> tuple[list[Any], str]:
        paused = await collect(call, turn("look it up"))
        return paused, said(await collect(call, turn("hello?")))

    paused, answer = asyncio.run(scene())
    assert paused[-1] == BrainPause(line=None) and said(paused) == "Let me look."
    assert answer == "Second answer." and agent.seen == ()
    assert agent.inputs[-1] == (
        "human:look it up",
        "ai:Let me look.  calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:hello?",
    )


def _swallowing(effects: Effects) -> Any:
    """A graph over messages whose step, on the first turn, swallows its cancel and answers
    late."""

    async def answer(state: MessagesState) -> dict[str, Any]:
        if state["messages"][-1].text != "first words":
            return {"messages": [AIMessage(content="Fresh answer.")]}
        effects.add("started")
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            effects.add("swallowed")
            await asyncio.sleep(2.5)
        effects.add("wrote late")
        return {"messages": [AIMessage(content="LATE answer.")]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("answer", answer)
    builder.add_edge(START, "answer")
    builder.add_edge("answer", END)
    return builder.compile()


def test_a_run_that_swallows_its_cancel_is_fenced_and_the_next_starts_in_the_wait() -> None:
    effects = Effects()
    call = opened(_swallowing(effects), speak="final")

    async def scene() -> tuple[float, list[str], str]:
        await cut(call, turn("first words"), lambda seen: "started" in effects.done)
        began = time.monotonic()
        assert said(await collect(call, turn("new words", "first words"))) == "Fresh answer."
        took = time.monotonic() - began
        await until(lambda: "wrote late" in effects.done)
        await asyncio.sleep(0.1)
        return took, await texts_of(call), stored_text(call)

    took, texts, stored = asyncio.run(scene())
    assert ABANDON_WAIT_S - 0.05 <= took < 2.0  # the wait, never the 2.5 s the step swallows
    assert texts == ["human:first words new words", "ai:Fresh answer."]
    assert effects.done == ["started", "swallowed", "wrote late"]
    assert "Fresh answer." in stored and "LATE answer." not in stored  # on no checkpoint at all


def test_a_graph_of_its_own_state_gets_its_inputs_and_rolls_back_when_nothing_wrote() -> None:
    effects = Effects()

    async def heard(state: Turns) -> dict[str, list[str]]:
        effects.add(f"heard {state['turns'][-1]}")
        if state["turns"][-1] == "slow one":
            await asyncio.sleep(10)
        return {"turns": ["answered"]}

    given: list[TeamTurn] = []

    def inputs(heard_turn: TeamTurn) -> dict[str, Any]:
        given.append(heard_turn)
        return {"turns": [heard_turn.words]}

    call = opened(line_graph(("heard", heard)), inputs=inputs)

    async def scene() -> Any:
        assert await collect(call, turn("hello")) == []
        await cut(call, turn("slow one"), lambda seen: "heard slow one" in effects.done)
        await collect(call, turn("and more", "slow one"))
        return (await state_of(call)).values["turns"]

    assert asyncio.run(scene()) == ["hello", "answered", "slow one and more", "answered"]
    assert [(each.words, each.earlier) for each in given][-1] == ("slow one and more", ())


def test_each_run_gets_the_teams_config_with_our_thread_and_tag() -> None:
    seen: list[dict[str, Any]] = []

    async def answer(state: MessagesState) -> dict[str, Any]:
        seen.append(dict(get_config()["configurable"]))
        return {"messages": [AIMessage(content="Done.")]}

    builder: Any = StateGraph(MessagesState)
    builder.add_node("answer", answer)
    builder.add_edge(START, "answer")
    builder.add_edge("answer", END)
    config = {"configurable": {"user_id": "u-1", "thread_id": "theirs"}, "tags": ["team"]}
    call = opened(builder.compile(), speak="final", config=config)
    assert said(asyncio.run(collect(call, turn("hi")))) == "Done."
    (configurable,) = seen
    assert configurable["user_id"] == "u-1"
    assert configurable["thread_id"] == call._thread != "theirs"
    assert configurable[RUN_TAG].startswith("run-")


def test_aclose_cancels_a_live_run_and_deletes_the_thread() -> None:
    agent = FakeAgent(
        ["Answer one.", FakeReply(calls=(FakeCall(name="search", args={"q": "x"}),)), "Never."],
        tools={"search": FakeTool(text="found", after_s=5.0)},
        words_per_s=1000,
    )
    call = opened(fake_graph(agent))

    async def scene() -> None:
        await collect(call, turn("turn one"))
        reading = asyncio.create_task(collect(call, turn("look it up")))
        await until(lambda: len(agent.inputs) == 2)
        await asyncio.sleep(0.05)
        began = time.monotonic()
        await call.aclose()
        assert time.monotonic() - began < 0.5
        assert await reading == []
        assert stored_threads(call._graph.checkpointer) == {}

    asyncio.run(scene())
    assert agent.seen == ()


def test_the_teams_graph_saver_and_store_are_never_touched() -> None:
    theirs, store = InMemorySaver(), InMemoryStore()
    graph = fake_graph(FakeAgent(["Hi there."], words_per_s=1000), checkpointer=theirs, store=store)
    agent = TeamAgent(graph)
    first: Any = agent.for_call(CALL)
    second: Any = agent.for_call(CALL)

    async def scene() -> None:
        await collect(first, turn("hello"))
        await collect(second, turn("hello"))

    asyncio.run(scene())
    assert graph.checkpointer is theirs and not stored_threads(theirs)
    assert first._graph is not graph and first._graph.store is store
    assert first._thread != second._thread
    assert first._graph.checkpointer is not second._graph.checkpointer


def test_the_teams_inputs_on_messages_follow_a_kept_restarts_closing_results() -> None:
    write, search = (
        FakeCall(name="write", args={"x": "a"}),
        FakeCall(name="search", args={"q": "b"}),
    )
    agent = FakeAgent(
        [FakeReply(calls=(write, search)), "After the restart."],
        tools={"write": "WROTE T-1", "search": FakeTool(text="found", after_s=5.0)},
        words_per_s=1000,
    )
    given: list[TeamTurn] = []

    def inputs(heard: TeamTurn) -> dict[str, Any]:
        given.append(heard)
        return {"messages": [{"role": "user", "content": heard.words}]}

    call = opened(fake_graph(agent), inputs=inputs)

    async def scene() -> str:
        await cut(call, turn("first words"), a_tool_finished(call))
        return said(await collect(call, turn("the new words", "first words")))

    assert asyncio.run(scene()) == "After the restart."
    assert agent.inputs[-1] == (
        "human:first words",
        "ai: calls=['call-0-0', 'call-0-1']",
        "tool:WROTE T-1 for=call-0-0",
        f"tool:{STOPPED} for=call-0-1",
        "human:the new words",
    )
    assert [(each.words, each.earlier) for each in given] == [
        ("first words", ()),
        ("the new words", ()),
    ]


def test_a_run_its_reader_never_closed_is_cut_when_the_next_starts() -> None:
    agent = FakeAgent(
        ["one two three four five six seven eight nine ten", "Joined answer."], words_per_s=20
    )
    call = opened(fake_graph(agent))

    async def scene() -> list[Any]:
        events = call.run(turn("first words"))
        await anext(events)
        assert said(await collect(call, turn("new words", "first words"))) == "Joined answer."
        return [each async for each in events]

    assert asyncio.run(scene()) == []
    assert agent.inputs[-1] == ("human:first words new words",)


def test_a_start_cut_before_its_run_began_sends_its_words_with_the_next_turn() -> None:
    agent = FakeAgent(["First answer.", "Joined answer."], words_per_s=1000)
    call = opened(fake_graph(agent))
    read = call._graph.aget_state
    entered: list[bool] = []

    async def held(*given: Any, **options: Any) -> Any:  # the start's read of the thread
        entered.append(True)
        await asyncio.sleep(10)

    async def scene() -> str:
        await collect(call, turn("hello"))
        call._graph.aget_state = held
        await cut(call, turn("first words"), lambda seen: bool(entered))
        call._graph.aget_state = read
        return said(await collect(call, turn("new words", "first words")))

    assert asyncio.run(scene()) == "Joined answer."
    assert len(agent.inputs) == 2  # the cut start never reached their model
    assert agent.inputs[-1] == ("human:hello", "ai:First answer.", "human:first words new words")
