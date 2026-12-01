"""Their agent's pauses (adapters/langgraph_pause.py, adapters/langgraph_call.py, D-150): a pause
whose value is text, or a mapping with a text `question`, is said and the caller's next words
answer it; any other pause goes to the team's `on_pause`, LangChain's approval step among them,
whose `answer` gives the resume value; with no way to say it (no `on_pause`, one that fails or
gives no `PauseVoice`) the run says `BrainPause(None)` and the next turn closes the pause, as it
does when the team's `answer` fails or a stop said alone came between; several pauses at once are
asked one at a time; and a graph of its own state is asked and answered too."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.tools import tool
from langgraph.types import interrupt
from t2_agentic_voice import PauseVoice
from t2_agentic_voice.adapters.langgraph_threads import STOPPED
from t2_agentic_voice.domain.ports.brain import BrainPause, TeamTurn

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Turns,
    collect,
    line_graph,
    opened,
    said,
    state_of,
    turn,
)

CREATE = FakeCall(name="create_ticket", args={"title": "printer"})


def _asking(value: object) -> Any:
    """`create_agent` over a model that calls `weather`, whose tool pauses with `value`."""

    @tool
    async def weather(day: str) -> str:
        """The weather on `day`, in the city the caller names."""
        city = interrupt(value)
        return f"Sunny in {city} on {day}"

    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="weather", args={"day": "Friday"}),)), "It is sunny."],
        words_per_s=1000,
    )
    return agent, create_agent(fake_chat_model(agent), tools=[weather])


@pytest.mark.parametrize(
    "value", ["Which city?", {"question": "Which city?", "choices": ["Riyadh", "Jeddah"]}]
)
def test_a_text_pause_is_said_and_the_callers_words_answer_it(value: object) -> None:
    agent, graph = _asking(value)
    call = opened(graph)

    async def scene() -> tuple[list[Any], str, Any]:
        asked = await collect(call, turn("Weather on Friday?"))
        answer = said(await collect(call, turn("Riyadh")))
        return asked, answer, await state_of(call)

    asked, answer, state = asyncio.run(scene())
    assert asked == [BrainPause(line="Which city?")]
    assert answer == "It is sunny." and not state.interrupts and not state.next
    assert agent.inputs[-1] == (
        "human:Weather on Friday?",
        "ai: calls=['call-0-0']",
        "tool:Sunny in Riyadh on Friday for=call-0-0",
    )


def test_a_stop_between_closes_the_pause_and_the_words_go_as_a_new_turn() -> None:
    agent, graph = _asking("Which city?")
    call = opened(graph)

    async def scene() -> str:
        await collect(call, turn("Weather on Friday?"))
        return said(await collect(call, turn("something else", after_stop=True)))

    assert asyncio.run(scene()) == "It is sunny."
    assert agent.inputs[-1] == (
        "human:Weather on Friday?",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:something else",
    )


def _decide(count: int, heard: list[str]) -> Callable[[str], object]:
    """The test team's own rule: words that start with "yes" approve each call, else reject."""

    def answer(words: str) -> object:
        heard.append(words)
        kind = "approve" if words.lower().startswith("yes") else "reject"
        return {"decisions": [{"type": kind}] * count}

    return answer


def _approving(asked: list[object], heard: list[str]) -> Callable[[object], PauseVoice]:
    """The team's `on_pause` for LangChain's approval step (one request for the model's calls)."""

    def on_pause(value: object) -> PauseVoice:
        asked.append(value)
        assert isinstance(value, Mapping)
        names = " and ".join(each["name"] for each in value["action_requests"])
        return PauseVoice(
            line=f"Shall I run {names}?", answer=_decide(len(value["action_requests"]), heard)
        )

    return on_pause


def _ticketing(*replies: FakeReply | str, mode: str = "batched", **tools: Any) -> Any:
    agent = FakeAgent(
        [FakeReply(calls=(CREATE,)), *replies],
        tools={"create_ticket": "created T-9", **tools},
        words_per_s=1000,
    )
    names = {"create_ticket": True, **dict.fromkeys(tools, True)}
    approval = HumanInTheLoopMiddleware(interrupt_on=names, interrupt_mode=mode)  # type: ignore[arg-type]
    return agent, fake_graph(agent, middleware=[approval])


def test_an_approval_step_goes_through_on_pause_and_its_answer_resumes_it() -> None:
    agent, graph = _ticketing("Your ticket is T nine.")
    asked: list[object] = []
    heard: list[str] = []
    call = opened(graph, on_pause=_approving(asked, heard))

    async def scene() -> tuple[list[Any], str]:
        paused = await collect(call, turn("open a ticket for the printer"))
        return paused, said(await collect(call, turn("yes please")))

    paused, answer = asyncio.run(scene())
    assert paused == [BrainPause(line="Shall I run create_ticket?")]
    assert answer == "Your ticket is T nine." and heard == ["yes please"]
    (value,) = asked
    assert isinstance(value, Mapping) and set(value) == {"action_requests", "review_configs"}
    assert value["action_requests"][0]["args"] == {"title": "printer"}
    assert agent.seen == (CREATE,)


def test_a_rejected_approval_never_runs_the_write() -> None:
    agent, graph = _ticketing("I will not open it.")
    call = opened(graph, on_pause=_approving([], []))

    async def scene() -> str:
        await collect(call, turn("open a ticket for the printer"))
        return said(await collect(call, turn("no, leave it")))

    assert asyncio.run(scene()) == "I will not open it."
    assert agent.seen == ()


def test_an_approval_step_with_no_on_pause_says_none_and_the_next_turn_closes_it() -> None:
    agent, graph = _ticketing("Anything else?")
    call = opened(graph)

    async def scene() -> tuple[list[Any], str]:
        paused = await collect(call, turn("open a ticket for the printer"))
        return paused, said(await collect(call, turn("hello?")))

    paused, answer = asyncio.run(scene())
    assert paused == [BrainPause(line=None)] and answer == "Anything else?"
    assert agent.inputs[-1] == (
        "human:open a ticket for the printer",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:hello?",
    )
    assert agent.seen == ()


def _raises(value: object) -> PauseVoice:
    raise RuntimeError("the team's hook broke")


@pytest.mark.parametrize(
    "on_pause",
    [
        _raises,
        lambda value: None,
        lambda value: "Approve?",
        lambda value: PauseVoice(line="  ", answer=lambda words: words),
    ],
    ids=["raises", "none", "text", "no line"],
)
def test_an_on_pause_with_no_voice_to_give_is_no_way_to_say_it(
    on_pause: Callable[[object], Any],
) -> None:
    agent, graph = _ticketing("Anything else?")
    call = opened(graph, on_pause=on_pause)

    async def scene() -> tuple[list[Any], str]:
        paused = await collect(call, turn("open a ticket for the printer"))
        return paused, said(await collect(call, turn("yes")))

    assert asyncio.run(scene()) == ([BrainPause(line=None)], "Anything else?")
    assert agent.inputs[-1][-2:] == (f"tool:{STOPPED} for=call-0-0", "human:yes")
    assert agent.seen == ()


def test_an_answer_that_fails_closes_the_pause_and_the_call_goes_on() -> None:
    agent, graph = _ticketing("Anything else?", "Goodbye.")

    def broken(words: str) -> object:
        raise ValueError("the team's rule broke")

    call = opened(graph, on_pause=lambda value: PauseVoice(line="Shall I?", answer=broken))

    async def scene() -> tuple[list[Any], str, str]:
        paused = await collect(call, turn("open a ticket for the printer"))
        answer = said(await collect(call, turn("yes")))
        return paused, answer, said(await collect(call, turn("that is all")))

    assert asyncio.run(scene()) == ([BrainPause(line="Shall I?")], "Anything else?", "Goodbye.")
    assert agent.inputs[1][-2:] == (f"tool:{STOPPED} for=call-0-0", "human:yes")
    assert agent.seen == ()


def _one_by_one(value: object) -> PauseVoice:
    """The team's `on_pause` for a per-call approval: one `ToolApprovalRequest` a call."""
    assert isinstance(value, Mapping) and value["type"] == "tool_approval"

    def answer(words: str) -> object:
        return {"type": "approve" if words.startswith("yes") else "reject"}

    return PauseVoice(line=f"Shall I run {value['name']}?", answer=answer)


def test_several_pauses_at_once_are_asked_one_at_a_time() -> None:
    notify = FakeCall(name="notify", args={"who": "team"})
    agent = FakeAgent(
        [FakeReply(calls=(CREATE, notify)), "Both are done."],
        tools={"create_ticket": "created T-9", "notify": "told them"},
        words_per_s=1000,
    )
    approval = HumanInTheLoopMiddleware(
        interrupt_on={"create_ticket": True, "notify": True}, interrupt_mode="per_call"
    )
    call = opened(fake_graph(agent, middleware=[approval]), on_pause=_one_by_one)

    async def scene() -> list[list[Any]]:
        first = await collect(call, turn("open a ticket and tell the team"))
        second = await collect(call, turn("yes"))
        return [first, second, await collect(call, turn("yes, that too"))]

    first, second, done = asyncio.run(scene())
    assert first == [BrainPause(line="Shall I run create_ticket?")]
    assert second == [BrainPause(line="Shall I run notify?")]
    assert said(done) == "Both are done." and agent.seen == (CREATE, notify)
    assert agent.inputs[-1] == (
        "human:open a ticket and tell the team",
        "ai: calls=['call-0-0', 'call-0-1']",
        "tool:created T-9 for=call-0-0",
        "tool:told them for=call-0-1",
    )


def test_a_graph_of_its_own_state_is_asked_and_answered() -> None:
    def ask(state: Turns) -> dict[str, list[str]]:
        city = interrupt({"question": "Which city?"})
        return {"turns": [f"weather for {city}"]}

    def inputs(heard: TeamTurn) -> dict[str, Any]:
        return {"turns": [heard.words]}

    call = opened(line_graph(("ask", ask)), inputs=inputs)

    async def scene() -> tuple[list[Any], Any]:
        asked = await collect(call, turn("the weather"))
        await collect(call, turn("Jeddah"))
        return asked, (await state_of(call)).values["turns"]

    asked, turns = asyncio.run(scene())
    assert asked == [BrainPause(line="Which city?")]
    assert turns == ["the weather", "weather for Jeddah"]
