"""What a team's hooks see (adapters/langgraph_hooks.py, D-154): every `inputs` runs on a worker
thread, and an awaitable result is awaited. A hook of two parameters, `inputs(turn, values)`,
gets a read-only copy of the thread's values, read after the repair of the last run. R12, a step
state machine whose tools move `current_step` with `Command(update=...)`, is read across turns;
R1 resets the last task's keys. A start cut while `inputs` works sends both turns' words.
`on_pause(value, context)` reads the turn's language, the caller and the values (R2).

R12 copies the design of LangChain's customer-support state machine (its docs): a `create_agent`
agent whose tools record what they learned and the next step in its state, and whose middleware
picks each model call's prompt from that step."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Mapping
from typing import Any, Final, NotRequired

import pytest
from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.tools import ToolRuntime
from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langgraph.types import Command
from t2_agentic_voice import PauseContext, PauseVoice
from t2_agentic_voice.domain.ports.brain import BrainCall, BrainPause, TeamTurn

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    CALL,
    CALLER,
    Effects,
    Gates,
    Turns,
    collect,
    cut,
    line_graph,
    opened,
    said,
    state_of,
    turn,
)
from tests.t2_agentic_voice.team_agent.replicas import PROPOSAL, PlainModel, job_graph, stock_graph

# R12's prompt for each step of its state machine.
PROMPTS: Final = {
    "warranty": "Ask whether the device is under warranty.",
    "classify": "Ask what the issue is.",
    "resolve": "Give the resolution.",
}


class SupportState(AgentState):
    """R12's state: the agent's messages, what its tools recorded, and the step it is at."""

    current_step: NotRequired[str]
    warranty: NotRequired[str]
    issue: NotRequired[str]


def support_graph(agent: FakeAgent) -> Any:
    """R12 (the module's docstring) on `agent`'s fake model."""

    @tool
    def record_warranty(status: str, runtime: ToolRuntime) -> Command:  # type: ignore[type-arg]
        """Record the warranty status and move on to the issue."""
        said = ToolMessage(content=f"Warranty: {status}.", tool_call_id=runtime.tool_call_id)
        return Command(update={"messages": [said], "warranty": status, "current_step": "classify"})

    @tool
    def record_issue(kind: str, runtime: ToolRuntime) -> Command:  # type: ignore[type-arg]
        """Record the kind of issue and move on to its resolution."""
        said = ToolMessage(content=f"Issue: {kind}.", tool_call_id=runtime.tool_call_id)
        return Command(update={"messages": [said], "issue": kind, "current_step": "resolve"})

    @dynamic_prompt
    def step_prompt(request: ModelRequest) -> str:
        return PROMPTS[str(request.state.get("current_step", "warranty"))]

    return create_agent(
        fake_chat_model(agent),
        tools=[record_warranty, record_issue],
        middleware=[step_prompt],
        state_schema=SupportState,
    )


def _asks(text: str) -> dict[str, object]:
    return {"messages": [{"role": "user", "content": text}]}


def test_r12_inputs_reads_the_step_its_tools_moved_to_across_turns() -> None:
    agent = FakeAgent(
        [
            FakeReply(calls=(FakeCall(name="record_warranty", args={"status": "in warranty"}),)),
            "What is the issue?",
            FakeReply(calls=(FakeCall(name="record_issue", args={"kind": "screen"}),)),
            "A technician will call you.",
            "Anything else?",
        ],
        words_per_s=1000,
    )
    steps: list[object] = []

    def inputs(heard: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
        steps.append(values.get("current_step"))
        return _asks(heard.words)

    call = opened(support_graph(agent), inputs=inputs)

    async def scene() -> list[str]:
        words = ("my phone is broken", "the screen", "thanks")
        return [said(await collect(call, turn(each))) for each in words]

    assert asyncio.run(scene()) == [
        "What is the issue?",
        "A technician will call you.",
        "Anything else?",
    ]
    assert steps == [None, "classify", "resolve"]
    prompts = [PROMPTS[each] for each in ("warranty", "classify", "classify", "resolve", "resolve")]
    assert [each[0] for each in agent.inputs] == [f"system:{each}" for each in prompts]


def test_r1_inputs_resets_the_last_tasks_keys_from_values_it_may_only_read() -> None:
    gates = Gates()
    job = job_graph(
        write=False,
        model=PlainModel({"plan": ["open the form"], "answer": ["Done."]}),
        gates=gates,
    )
    seen: list[dict[str, object]] = []

    def inputs(heard: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
        seen.append(dict(values))
        with pytest.raises(TypeError):
            values["answer"] = None  # type: ignore[index]
        return {"task": heard.words, **dict.fromkeys(key for key in values if key != "task")}

    def on_start(call: BrainCall, thread_id: str) -> None:
        job.register(thread_id)

    call = opened(job.graph, inputs=inputs, on_start=on_start)

    async def scene() -> Mapping[str, Any]:
        await collect(call, turn("order paper"))
        gates["plan"].shut()
        reading = asyncio.create_task(collect(call, turn("order ink")))
        try:
            await gates["plan"].arrived(2)
            return dict((await state_of(call)).values)
        finally:
            gates.open_all()
            await reading

    during = asyncio.run(scene())
    assert seen[0] == {}
    assert seen[1] == {
        "task": "order paper",
        "plan": ["open the form"],
        "done": 1,
        "why": "Checking the result.",
        "answer": "Done.",
    }
    assert during == {"task": "order ink", "plan": None, "done": None, "why": None, "answer": None}


def test_every_inputs_runs_on_a_worker_thread_and_an_awaitable_is_awaited() -> None:
    on_loop: list[bool] = []

    def alone(heard: TeamTurn) -> dict[str, object]:
        on_loop.append(threading.current_thread() is threading.main_thread())
        return {"turns": [heard.words]}

    async def later(heard: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
        await asyncio.sleep(0)
        return {"turns": [heard.words, f"after {len(values.get('turns', []))}"]}  # type: ignore[arg-type]

    def answered(state: Turns) -> dict[str, list[str]]:
        return {"turns": ["answered"]}

    async def scene(inputs: Any) -> list[str]:
        call = opened(line_graph(("answer", answered)), inputs=inputs)
        for words in ("one", "two"):
            await collect(call, turn(words))
        return list((await state_of(call)).values["turns"])

    assert asyncio.run(scene(alone)) == ["one", "answered", "two", "answered"]
    assert on_loop == [False, False]
    assert asyncio.run(scene(later)) == [
        "one",
        "after 0",
        "answered",
        "two",
        "after 3",
        "answered",
    ]


def test_a_start_cut_while_inputs_works_sends_both_turns_words() -> None:
    agent = FakeAgent(["First answer.", "Joined answer."], words_per_s=1000)
    release = threading.Event()
    given: list[tuple[str, bool]] = []

    def inputs(heard: TeamTurn) -> dict[str, object]:
        given.append((heard.words, threading.current_thread() is threading.main_thread()))
        if heard.words == "first words":
            release.wait(2)
        return _asks(heard.words)

    call = opened(fake_graph(agent), inputs=inputs)

    async def scene() -> str:
        await collect(call, turn("hello"))
        await cut(call, turn("first words"), lambda seen: len(given) == 2)
        release.set()
        return said(await collect(call, turn("new words", "first words")))

    assert asyncio.run(scene()) == "Joined answer."
    assert given == [("hello", False), ("first words", False), ("first words new words", False)]
    assert agent.inputs[-1] == ("human:hello", "ai:First answer.", "human:first words new words")
    assert len(agent.inputs) == 2  # the cut start never reached their model


def test_inputs_of_two_parameters_reads_the_values_after_the_repair() -> None:
    effects = Effects()

    async def heard(state: Turns) -> dict[str, list[str]]:
        effects.add(f"heard {state['turns'][-1]}")
        if state["turns"][-1] == "slow one":
            await asyncio.sleep(10)
        return {"turns": ["answered"]}

    seen: list[list[str]] = []

    def inputs(heard_turn: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
        seen.append(list(values.get("turns", [])))  # type: ignore[call-overload]
        return {"turns": [heard_turn.words]}

    call = opened(line_graph(("heard", heard)), inputs=inputs)

    async def scene() -> list[str]:
        await collect(call, turn("hello"))
        await cut(call, turn("slow one"), lambda seen: "heard slow one" in effects.done)
        await collect(call, turn("and more", "slow one"))
        return list((await state_of(call)).values["turns"])

    assert asyncio.run(scene()) == ["hello", "answered", "slow one and more", "answered"]
    # the cut run's input was in the thread until the repair rolled it back
    assert seen == [[], ["hello", "answered"], ["hello", "answered"]]


def test_on_pause_reads_the_turns_language_and_says_r2s_arabic_proposal_in_english() -> None:
    contexts: list[PauseContext] = []

    def on_pause(value: Any, context: PauseContext) -> PauseVoice:
        contexts.append(context)
        line = "Shall I apply proposal P-7?" if context.language == "en" else value["message"]
        return PauseVoice(line=line, answer=lambda words: "approved")

    heard: dict[str, object] = {}
    for language in ("en", "ar"):
        analyst = FakeAgent(
            [FakeReply(calls=(FakeCall(name="execute_proposal", args={"proposal_id": "P-7"}),))]
        )
        call = opened(stock_graph(analyst=analyst).graph, speak="final", on_pause=on_pause)
        asked = turn("apply P-7").model_copy(update={"language": language})
        heard[language] = asyncio.run(collect(call, asked))
    assert heard == {
        "en": [BrainPause(line="Shall I apply proposal P-7?")],
        "ar": [BrainPause(line=PROPOSAL)],
    }
    assert [(each.caller, each.call_id) for each in contexts] == [(CALLER, CALL.call_id)] * 2
    assert [each.values["language"] for each in contexts] == ["Arabic"] * 2  # what R2 resolved
