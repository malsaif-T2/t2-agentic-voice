"""The restart during a run that resumed a pause (adapters/langgraph_repair.py, D-152): the pause
is closed, never answered a second time, and the thread is kept. With a tool finished in it (the
approved write ran), only the new words go, so the write has run once; with none, each open call
gets the "Stopped" result and the turns' words go joined (the new words alone after a stop said
alone), so a write begun before the cut never starts again, and a text pause is never answered
twice; a tool that finished beside the pause is never run again; a failed resumed run is closed
the same way."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.tools import StructuredTool
from langgraph.types import interrupt
from t2_agentic_voice import PauseVoice
from t2_agentic_voice.adapters.langgraph_threads import STOPPED
from t2_agentic_voice.domain.ports.brain import BrainPause

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Effects,
    collect,
    cut,
    opened,
    said,
    state_of,
    texts_of,
    turn,
)

CREATE = FakeCall(name="create_ticket", args={"title": "printer"})


def _on_pause(heard: list[str]) -> Callable[[object], PauseVoice]:
    """The test team's `on_pause` for LangChain's approval step of one call, and its own rule:
    words that start with "yes" approve it, others reject it."""

    def answer(words: str) -> object:
        heard.append(words)
        return {"decisions": [{"type": "approve" if words.startswith("yes") else "reject"}]}

    return lambda value: PauseVoice(line="Shall I open it?", answer=answer)


def _approval() -> HumanInTheLoopMiddleware:
    return HumanInTheLoopMiddleware(interrupt_on={"create_ticket": True})


def test_new_words_during_the_confirmation_keep_the_approved_write_run_once() -> None:
    agent = FakeAgent(
        [
            FakeReply(calls=(CREATE,)),
            "Your ticket T nine is open and the team will call you back very soon",
            "You are welcome.",
        ],
        tools={"create_ticket": "created T-9"},
        words_per_s=40,
    )
    heard: list[str] = []
    call = opened(fake_graph(agent, middleware=[_approval()]), on_pause=_on_pause(heard))

    async def scene() -> str:
        assert await collect(call, turn("open a ticket")) == [BrainPause(line="Shall I open it?")]
        await cut(call, turn("yes"), lambda seen: "ticket" in said(seen))
        assert agent.seen == (CREATE,)
        return said(await collect(call, turn("okay thanks", "yes")))

    assert asyncio.run(scene()) == "You are welcome."
    assert agent.seen == (CREATE,) and heard == ["yes"]  # the write has run once
    assert agent.inputs[-1] == (
        "human:open a ticket",
        "ai: calls=['call-0-0']",
        "tool:created T-9 for=call-0-0",
        "human:okay thanks",
    )


def _slow_first_write(effects: Effects) -> StructuredTool:
    """A ticket write that, the first time, is still running when the caller speaks."""

    async def create_ticket(title: str) -> str:
        effects.add("started")
        if effects.done.count("started") == 1:
            await asyncio.sleep(10)
        effects.add("wrote")
        return "created T-9"

    return StructuredTool.from_function(
        coroutine=create_ticket, name="create_ticket", description="Opens a ticket."
    )


@pytest.mark.parametrize("after_stop", [False, True], ids=["new words", "a stop between"])
def test_new_words_before_the_write_finished_close_the_pause(after_stop: bool) -> None:
    effects = Effects()
    heard: list[str] = []
    agent = FakeAgent([FakeReply(calls=(CREATE,)), "Done."], words_per_s=1000)
    graph = create_agent(
        fake_chat_model(agent), tools=[_slow_first_write(effects)], middleware=[_approval()]
    )
    call = opened(graph, on_pause=_on_pause(heard))
    again = turn("something else", after_stop=True) if after_stop else turn("yes go", "yes")

    async def scene() -> tuple[str, Any]:
        await collect(call, turn("open a ticket"))
        await cut(call, turn("yes"), lambda seen: "started" in effects.done)
        return said(await collect(call, again)), await state_of(call)

    answer, state = asyncio.run(scene())
    assert answer == "Done." and not state.interrupts and not state.next
    # the pause is closed: never answered again, the write never started again
    assert heard == ["yes"] and effects.done == ["started"]
    assert agent.inputs[-1] == (
        "human:open a ticket",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:something else" if after_stop else "human:yes yes go",
    )


def test_a_text_pause_restarted_before_its_tool_finished_is_closed_with_the_words_joined() -> None:
    effects = Effects()

    async def weather(day: str) -> str:
        city = interrupt("Which city?")
        effects.add(f"asked {city}")
        if effects.done == [f"asked {city}"]:
            await asyncio.sleep(10)
        return f"Sunny in {city}"

    tool = StructuredTool.from_function(coroutine=weather, name="weather", description="Weather.")
    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="weather", args={"day": "Friday"}),)), "Enjoy it."],
        words_per_s=1000,
    )
    call = opened(create_agent(fake_chat_model(agent), tools=[tool]))

    async def scene() -> tuple[str, list[str]]:
        await collect(call, turn("Weather on Friday?"))
        await cut(call, turn("Riyadh"), lambda seen: "asked Riyadh" in effects.done)
        joined = turn("no I mean Jeddah", "Riyadh")
        return said(await collect(call, joined)), await texts_of(call)

    answer, texts = asyncio.run(scene())
    assert answer == "Enjoy it."
    assert effects.done == ["asked Riyadh"]
    assert texts == [
        "human:Weather on Friday?",
        "ai:",
        f"tool:{STOPPED}",
        "human:Riyadh no I mean Jeddah",
        "ai:Enjoy it.",
    ]


def test_a_tool_that_finished_beside_the_pause_is_never_run_again() -> None:
    effects = Effects()

    async def write(x: str) -> str:
        effects.add("wrote")
        return "WROTE T-1"

    async def ask(day: str) -> str:
        city = interrupt("Which city?")
        effects.add(f"asked {city}")
        await asyncio.sleep(10)
        return f"Sunny in {city}"

    tools = [
        StructuredTool.from_function(coroutine=write, name="write", description="Writes."),
        StructuredTool.from_function(coroutine=ask, name="ask", description="Asks."),
    ]
    calls = (FakeCall(name="write", args={"x": "a"}), FakeCall(name="ask", args={"day": "d"}))
    agent = FakeAgent([FakeReply(calls=calls), "After the restart."], words_per_s=1000)
    call = opened(create_agent(fake_chat_model(agent), tools=tools))

    async def scene() -> tuple[list[Any], str]:
        asked = await collect(call, turn("write it and check the weather"))
        await cut(call, turn("Riyadh"), lambda seen: "asked Riyadh" in effects.done)
        return asked, said(await collect(call, turn("and tomorrow", "Riyadh")))

    asked, answer = asyncio.run(scene())
    assert asked == [BrainPause(line="Which city?")] and answer == "After the restart."
    assert effects.done == ["wrote", "asked Riyadh"]  # the write ran once
    assert agent.inputs[-1] == (
        "human:write it and check the weather",
        "ai: calls=['call-0-0', 'call-0-1']",
        "tool:WROTE T-1 for=call-0-0",
        f"tool:{STOPPED} for=call-0-1",
        "human:Riyadh and tomorrow",
    )


def test_a_failed_resumed_run_closes_the_pause_and_is_never_retried() -> None:
    effects = Effects()

    async def create_ticket(title: str) -> str:
        effects.add("started")
        raise RuntimeError("the ticket system is down")

    tool = StructuredTool.from_function(
        coroutine=create_ticket, name="create_ticket", description="Opens a ticket."
    )
    agent = FakeAgent([FakeReply(calls=(CREATE,)), "Anything else?"], words_per_s=1000)
    graph = create_agent(fake_chat_model(agent), tools=[tool], middleware=[_approval()])
    heard: list[str] = []
    call = opened(graph, on_pause=_on_pause(heard))

    async def scene() -> str:
        await collect(call, turn("open a ticket"))
        with pytest.raises(RuntimeError, match="is down"):
            await collect(call, turn("yes"))
        return said(await collect(call, turn("are you there")))

    assert asyncio.run(scene()) == "Anything else?"
    assert effects.done == ["started"] and heard == ["yes"]
    assert agent.inputs[-1][-2:] == (f"tool:{STOPPED} for=call-0-0", "human:are you there")
