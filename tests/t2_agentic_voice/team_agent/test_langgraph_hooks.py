"""A team's per-call hooks (adapters/langgraph_hooks.py, D-154): `on_start(call, thread_id)` runs
once, on its own worker thread, from `for_call`, while our greeting plays; the first run awaits it.
An async one made on the call's loop runs then too, on that loop. What it gives is the thread's
first checkpoint: a mapping written as LangGraph picks the step (`__start__` on an empty thread,
which runs their START branches), a `StateUpdate` with its `as_node`. Every rollback goes back to
the seed, never to an empty thread; a cancel while it is awaited still writes it, once; a failure
fails every turn and is logged once, by its type. R1's context registry works through `on_start`.
`on_end(call, thread_id)` runs once at hang-up, after the thread is deleted and after `on_start`
ended, on a worker thread, even when `on_start` failed.
"""

from __future__ import annotations

import asyncio
import contextvars
import gc
import logging
import threading
from typing import Any, Final

import pytest
from langchain_core.messages import AIMessage
from langgraph.types import StateUpdate
from t2_agentic_voice.domain.ports.brain import BrainCall

from tests.leaks import holding, shown
from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    fake_graph,
    json_reply,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    CALL,
    Gates,
    collect,
    cut,
    opened,
    said,
    stored_threads,
    texts_of,
    turn,
    until,
)
from tests.t2_agentic_voice.team_agent.replicas import (
    GREETING,
    IDENTITY,
    Ticket,
    job_graph,
    job_inputs,
    ticket_graph,
    ticket_seed,
)

DESK: Final = "Hello, the help desk here."
RESET: Final = "Reset it from its Settings page."
_CALLED: contextvars.ContextVar[str] = contextvars.ContextVar("_CALLED", default="unset")


def _desk_seed() -> StateUpdate:
    """A `create_agent` agent's greeting kept in memory, as if its model had said it."""
    return StateUpdate({"messages": [AIMessage(content=DESK)]}, as_node="model")


def _as_finalize(call: BrainCall, thread_id: str) -> StateUpdate:
    """R3's seed, written as its own app writes it: as its `finalize` step."""
    return StateUpdate(ticket_seed(), as_node="finalize")


def _answering(gates: Gates | None = None) -> Ticket:
    """R3 routing a question: its search, then its one reply."""
    return ticket_graph(
        router=FakeAgent([json_reply({"intent": "question"})]),
        responder=FakeAgent([RESET]),
        gates=gates,
    )


def _logged(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str]]:
    return [
        (record.getMessage(), vars(record)["fields"]["error_type"])
        for record in caplog.records
        if record.getMessage().startswith("team_agent_on_")
    ]


def test_on_start_runs_once_on_its_own_thread_from_for_call_and_the_first_run_awaits_it() -> None:
    agent = FakeAgent(["Hi there.", "Again."], words_per_s=1000)
    release = threading.Event()
    seen: list[tuple[BrainCall, str, str, bool, str]] = []

    def on_start(call: BrainCall, thread_id: str) -> StateUpdate:
        current = threading.current_thread()
        seen.append((call, thread_id, current.name, current.daemon, _CALLED.get()))
        release.wait(5)
        return _desk_seed()

    token = _CALLED.set("set before the call")
    try:
        call = opened(fake_graph(agent), on_start=on_start)
    finally:
        _CALLED.reset(token)

    async def scene() -> list[str]:
        await until(lambda: bool(seen), timeout_s=2.0)  # started with no run, as the greeting plays
        reading = asyncio.create_task(collect(call, turn("hi")))
        await asyncio.sleep(0.05)
        assert agent.inputs == ()  # the first run waits for it
        release.set()
        return [said(await reading), said(await collect(call, turn("again")))]

    assert asyncio.run(scene()) == ["Hi there.", "Again."]
    assert seen == [(CALL, call._thread, "t2v-team-start", True, "set before the call")]
    assert agent.inputs[0] == (f"ai:{DESK}", "human:hi")


def test_async_on_start_and_on_end_are_awaited_on_the_calls_loop() -> None:
    agent = FakeAgent(["Hi there."], words_per_s=1000)
    order: list[str] = []

    async def on_start(call: BrainCall, thread_id: str) -> StateUpdate:
        order.append("on_start")
        return _desk_seed()

    async def on_end(call: BrainCall, thread_id: str) -> None:
        order.append("on_end")

    call = opened(fake_graph(agent), on_start=on_start, on_end=on_end)

    async def scene() -> None:
        assert said(await collect(call, turn("hi"))) == "Hi there."
        await call.aclose()

    asyncio.run(scene())
    assert order == ["on_start", "on_end"] and agent.inputs == ((f"ai:{DESK}", "human:hi"),)


def test_an_async_on_start_of_a_brain_made_on_the_calls_loop_runs_as_the_greeting_plays() -> None:
    agent = FakeAgent(["Hi there."], words_per_s=1000)
    order: list[str] = []

    async def on_start(call: BrainCall, thread_id: str) -> StateUpdate:
        order.append("began")
        await asyncio.sleep(0.05)
        order.append("ended")
        return _desk_seed()

    async def scene() -> str:
        call = opened(fake_graph(agent), on_start=on_start)  # as the server makes it
        await until(lambda: order == ["began", "ended"], timeout_s=2.0)  # with no run
        assert agent.inputs == ()
        heard = said(await collect(call, turn("hi")))
        await call.aclose()
        return heard

    assert asyncio.run(scene()) == "Hi there."
    assert agent.inputs == ((f"ai:{DESK}", "human:hi"),)


def test_a_failed_on_start_of_a_call_never_run_nor_ended_is_logged_by_its_type_alone(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    secret = "the token of caller@example.test"

    def on_start(call: BrainCall, thread_id: str) -> None:
        raise RuntimeError(secret)

    async def scene() -> None:
        opened(fake_graph(FakeAgent(["Never."])), on_start=on_start)  # dropped at once
        await until(lambda: bool(_logged(caplog)), timeout_s=2.0)
        gc.collect()  # asyncio logs a dropped task's failure no one saw

    asyncio.run(scene())
    gc.collect()
    assert _logged(caplog) == [("team_agent_on_start_failed", "RuntimeError")]
    assert holding(secret, shown(caplog=caplog)) == []


def test_r3_seeded_as_finalize_is_the_first_checkpoint_and_its_first_model_call_sees_it() -> None:
    ticket = _answering()
    call = opened(ticket.graph, speak="final", on_start=_as_finalize)

    async def scene() -> tuple[str, Any]:
        heard = said(await collect(call, turn("my printer is broken")))
        config = {"configurable": {"thread_id": call._thread}}
        history = [each async for each in call._graph.aget_state_history(config)]
        return heard, history[-1]

    heard, first = asyncio.run(scene())
    assert heard == RESET  # the greeting is memory, never said
    assert ticket.router.inputs[0] == (f"ai:{GREETING}", "human:my printer is broken")
    assert first.metadata["source"] == "update" and first.next == ()  # no START branch ran
    assert [each.text for each in first.values["messages"]] == [GREETING]
    assert first.values["identity"] == IDENTITY


def test_r3_seeded_by_a_mapping_runs_its_start_branch_and_every_turn_fails_logged_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    ticket = ticket_graph()
    started: list[str] = []

    def on_start(call: BrainCall, thread_id: str) -> dict[str, object]:
        started.append(thread_id)
        return ticket_seed()  # as `__start__` on the empty thread: its START branch raises

    call = opened(ticket.graph, speak="final", on_start=on_start)

    async def scene() -> None:
        for words in ("my printer is broken", "hello?"):
            with pytest.raises(ValueError, match="starts with the caller's message"):
                await collect(call, turn(words))
        await call.aclose()

    asyncio.run(scene())
    assert len(started) == 1 and ticket.router.inputs == ()  # never retried, nothing ran
    assert _logged(caplog) == [("team_agent_on_start_failed", "ValueError")]
    assert holding("starts with the caller", shown(caplog=caplog)) == []


def test_r3_a_cut_first_turn_goes_back_to_the_seed_never_to_an_empty_thread() -> None:
    gates = Gates(shut=["search"])
    ticket = _answering(gates)
    call = opened(ticket.graph, speak="final", on_start=_as_finalize)

    async def scene() -> tuple[str, list[str]]:
        try:
            await cut(call, turn("my printer"), lambda seen: gates["search"].reached >= 1)
            gates["search"].open()
            heard = said(await collect(call, turn("is broken", "my printer")))
        finally:
            gates.open_all()
        return heard, await texts_of(call)

    heard, texts = asyncio.run(scene())
    assert heard == RESET
    assert ticket.router.inputs[-1] == (f"ai:{GREETING}", "human:my printer is broken")
    assert texts == [f"ai:{GREETING}", "human:my printer is broken", f"ai:{RESET}"]


def test_a_cancel_while_the_seed_is_awaited_still_writes_it_once() -> None:
    agent = FakeAgent(["Joined answer."], words_per_s=1000)
    release = threading.Event()
    started: list[str] = []

    def on_start(call: BrainCall, thread_id: str) -> dict[str, object]:
        started.append(thread_id)
        release.wait(5)
        return {"messages": [AIMessage(content=DESK)]}

    call = opened(fake_graph(agent), on_start=on_start)
    config = {"configurable": {"thread_id": call._thread}}

    async def scene() -> tuple[str, list[str]]:
        await cut(call, turn("first words"), lambda seen: bool(started), after_s=0.05)
        release.set()
        await until(lambda: bool(call._graph.get_state(config).values))  # with no run waiting
        heard = said(await collect(call, turn("new words", "first words")))
        return heard, await texts_of(call)

    heard, texts = asyncio.run(scene())
    assert heard == "Joined answer." and len(started) == 1
    assert texts == [f"ai:{DESK}", "human:first words new words", "ai:Joined answer."]
    assert agent.inputs == ((f"ai:{DESK}", "human:first words new words"),)


def test_r1_on_start_registers_its_context_and_on_end_gets_the_same_id_once_deleted() -> None:
    job = job_graph(write=False)
    ended: list[tuple[BrainCall, str, bool, dict[str, list[str]]]] = []

    def on_start(call: BrainCall, thread_id: str) -> None:
        job.register(thread_id)

    def on_end(call: BrainCall, thread_id: str) -> None:
        on_loop = threading.current_thread() is threading.main_thread()
        ended.append((call, thread_id, on_loop, stored_threads(brain._graph.checkpointer)))
        del job.contexts[thread_id]

    brain = opened(job.graph, inputs=job_inputs, on_start=on_start, on_end=on_end)

    async def scene() -> None:
        await collect(brain, turn("order paper"))
        await brain.aclose()
        await brain.aclose()  # once per call

    asyncio.run(scene())
    assert job.effects.done == ["did open the form", "did fill in the order"]
    assert ended == [(CALL, brain._thread, False, {})]
    assert job.contexts == {}


def test_on_end_runs_even_when_on_start_failed_and_its_own_failure_is_logged_by_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    secret = "the token of caller@example.test"
    ended: list[str] = []

    def on_start(call: BrainCall, thread_id: str) -> None:
        raise RuntimeError(secret)

    def on_end(call: BrainCall, thread_id: str) -> None:
        ended.append(thread_id)
        raise KeyError(secret)

    agent = FakeAgent(["Never."])
    call = opened(fake_graph(agent), on_start=on_start, on_end=on_end)

    async def scene() -> None:
        with pytest.raises(RuntimeError):
            await collect(call, turn("hi"))
        await call.aclose()  # the failure of on_end never reaches the call's end

    asyncio.run(scene())
    assert ended == [call._thread] and agent.inputs == ()
    assert _logged(caplog) == [
        ("team_agent_on_start_failed", "RuntimeError"),
        ("team_agent_on_end_failed", "KeyError"),
    ]
    assert holding(secret, shown(caplog=caplog)) == []


def test_a_call_ended_before_any_turn_runs_on_end_after_on_start_and_keeps_no_seed() -> None:
    release = threading.Event()
    order: list[str] = []

    def on_start(call: BrainCall, thread_id: str) -> dict[str, object]:
        release.wait(5)
        order.append("on_start ended")
        return {"messages": [AIMessage(content=DESK)]}

    def on_end(call: BrainCall, thread_id: str) -> None:
        order.append("on_end")

    call = opened(fake_graph(FakeAgent(["Never."])), on_start=on_start, on_end=on_end)

    async def scene() -> None:
        closing = asyncio.create_task(call.aclose())
        await asyncio.sleep(0.05)
        assert order == []  # on_end waits for on_start's end
        release.set()
        await closing

    asyncio.run(scene())
    assert order == ["on_start ended", "on_end"]
    assert stored_threads(call._graph.checkpointer) == {}
