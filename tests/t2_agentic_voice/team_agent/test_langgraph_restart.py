"""The restart on a team's agent (adapters/langgraph_repair.py, D-150): a run the talker cut is
repaired when the next one starts (a write inside a sub-agent or named in `writes`:
test_langgraph_writes.py). With no tool finished, the thread goes back to the checkpoint
before it and the turns' words go in joined; with a tool finished, its result is kept, never run
again, each call still open gets a result saying it was stopped, and the new words go alone; a
chained restart carries the closing results again; a late write of a cut run is fenced, on no
checkpoint of the thread at all; a stop said alone joins nothing; a failure is raised and the next
turn works."""

from __future__ import annotations

import asyncio
import threading
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from t2_agentic_voice.adapters.langgraph_threads import STOPPED
from t2_agentic_voice.domain.ports.brain import BrainText

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    FakeTool,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Effects,
    a_tool_finished,
    collect,
    cut,
    line_graph,
    opened,
    said,
    stored_text,
    texts_of,
    turn,
    until,
)

WRITE = FakeCall(name="write", args={"x": "a"})
SEARCH = FakeCall(name="search", args={"q": "b"})


def _spoke(events: list[Any]) -> bool:
    return any(isinstance(each, BrainText) and each.text.strip() for each in events)


def test_new_words_mid_answer_roll_back_and_join_the_turns() -> None:
    agent = FakeAgent(
        ["Answer one.", "unheard partial answer two with more words", "Joined answer."],
        words_per_s=40,
    )
    call = opened(fake_graph(agent))

    async def scene() -> str:
        assert said(await collect(call, turn("turn one"))) == "Answer one."
        await cut(call, turn("turn two"), _spoke)
        return said(await collect(call, turn("the new words", "turn two")))

    assert asyncio.run(scene()) == "Joined answer."
    assert agent.inputs[-1] == ("human:turn one", "ai:Answer one.", "human:turn two the new words")
    assert asyncio.run(texts_of(call)) == [
        "human:turn one",
        "ai:Answer one.",
        "human:turn two the new words",
        "ai:Joined answer.",
    ]


def test_a_first_turn_cut_mid_tool_starts_the_thread_again() -> None:
    agent = FakeAgent(
        [FakeReply(text="Let me look. ", calls=(SEARCH,)), "Joined answer."],
        tools={"search": FakeTool(text="found", after_s=5.0)},
        words_per_s=1000,
    )
    call = opened(fake_graph(agent))

    async def scene() -> None:
        await cut(call, turn("first words"), _spoke, after_s=0.05)
        assert said(await collect(call, turn("new words", "first words"))) == "Joined answer."

    asyncio.run(scene())
    assert agent.inputs[-1] == ("human:first words new words",)
    assert agent.seen == ()


def test_a_finished_tool_is_kept_and_only_the_new_words_go() -> None:
    agent = FakeAgent(
        [
            FakeReply(text="Let me look. ", calls=(SEARCH,)),
            "Your answer is long and the caller never hears all of it",
            "After the restart.",
        ],
        tools={"search": "found it"},
        words_per_s=40,
    )
    call = opened(fake_graph(agent))

    async def scene() -> str:
        await cut(call, turn("first words"), lambda seen: "Your" in said(seen))
        return said(await collect(call, turn("new words", "first words")))

    assert asyncio.run(scene()) == "After the restart."
    assert agent.inputs[-1] == (
        "human:first words",
        "ai:Let me look.  calls=['call-0-0']",
        "tool:found it for=call-0-0",
        "human:new words",
    )
    assert agent.seen == (SEARCH,)


def _parallel(*replies: FakeReply | str) -> FakeAgent:
    return FakeAgent(
        [FakeReply(calls=(WRITE, SEARCH)), *replies],
        tools={"write": "WROTE T-1", "search": FakeTool(text="found", after_s=5.0)},
        words_per_s=40,
    )


def test_a_parallel_finished_tool_is_sent_again_and_its_open_sibling_closed() -> None:
    agent = _parallel("After the restart.")
    call = opened(fake_graph(agent))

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
    assert agent.seen == (WRITE,)


def test_a_chained_restart_carries_the_closing_results_again() -> None:
    agent = _parallel("partial unheard answer with some more words", "Joined answer.")
    call = opened(fake_graph(agent))

    async def scene() -> str:
        await cut(call, turn("first words"), a_tool_finished(call))
        await cut(call, turn("second words", "first words"), _spoke)
        third = turn("third words", "first words", "second words")
        return said(await collect(call, third))

    assert asyncio.run(scene()) == "Joined answer."
    assert agent.inputs[-1] == (
        "human:first words",
        "ai: calls=['call-0-0', 'call-0-1']",
        "tool:WROTE T-1 for=call-0-0",
        f"tool:{STOPPED} for=call-0-1",
        "human:second words third words",
    )
    assert agent.seen == (WRITE,)


def test_a_sync_tool_that_ends_after_the_cut_cannot_write_into_the_thread() -> None:
    effects, release = Effects(), threading.Event()
    # An inner graph the tool runs with its own config, as an agent used as a tool runs: it saves
    # its steps on the call's saver, under the tool's namespace, after the cut. (LangGraph drops
    # the cancelled tool's own result, so only such a nested run writes late.)
    inner = line_graph(("note", lambda state: {"turns": ["LATE result"]}))

    def look(q: str, config: RunnableConfig) -> str:
        effects.add("look started")
        release.wait(10)
        inner.invoke({"turns": []}, config)
        effects.add("look ended")
        return "LATE result"

    tool = StructuredTool.from_function(func=look, name="look", description="Looks it up.")
    agent = FakeAgent(
        [
            "Answer one.",
            FakeReply(calls=(FakeCall(name="look", args={"q": "x"}),)),
            "Joined answer.",
        ],
        words_per_s=1000,
    )
    call = opened(create_agent(fake_chat_model(agent), tools=[tool]))

    async def scene() -> tuple[list[str], str]:
        await collect(call, turn("turn one"))
        await cut(call, turn("look it up"), lambda seen: "look started" in effects.done)
        release.set()
        await until(lambda: "look ended" in effects.done)
        await asyncio.sleep(0.1)
        assert "LATE result" not in stored_text(call)  # on no checkpoint, the cut run's own too
        await collect(call, turn("new words", "look it up"))
        return await texts_of(call), stored_text(call)

    texts, stored = asyncio.run(scene())
    assert agent.inputs[-1] == ("human:turn one", "ai:Answer one.", "human:look it up new words")
    assert "LATE result" not in str(texts)
    assert "Joined answer." in stored and "LATE result" not in stored


def test_a_stop_said_alone_joins_nothing() -> None:
    agent = FakeAgent(
        ["Answer one.", "unheard partial answer two with more words", "Fresh answer."],
        words_per_s=40,
    )
    call = opened(fake_graph(agent))

    async def scene() -> None:
        await collect(call, turn("turn one"))
        await cut(call, turn("turn two"), _spoke)
        await collect(call, turn("something else", after_stop=True))

    asyncio.run(scene())
    assert agent.inputs[-1] == ("human:turn one", "ai:Answer one.", "human:something else")


def test_a_failure_is_raised_never_retried_and_the_next_turn_works() -> None:
    agent = FakeAgent([FakeReply(text="", fails=True), "Fine now."], words_per_s=1000)
    call = opened(fake_graph(agent))

    async def scene() -> str:
        with pytest.raises(RuntimeError, match="told to fail"):
            await collect(call, turn("first words"))
        return said(await collect(call, turn("are you there")))

    assert asyncio.run(scene()) == "Fine now."
    assert len(agent.inputs) == 2
    assert agent.inputs[-1] == ("human:are you there",)
