"""The team's hooks for a pause work off the call's loop (adapters/langgraph_pause.py,
adapters/langgraph_call.py, D-150): an `on_pause` or an `answer` that waits (a model that judges
the caller's words) never holds the loop, so a cut lands at once while the answer works, and the
words of the turn it cut join the next answer; an `answer` that gives an awaitable is awaited.
These tests run on real time."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable
from typing import Any

import pytest
from langchain.agents.middleware import HumanInTheLoopMiddleware
from t2_agentic_voice import PauseVoice
from t2_agentic_voice.domain.ports.brain import BrainPause

from tests.t2_agentic_voice.team_agent.fake_agent import FakeAgent, FakeCall, FakeReply, fake_graph
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    collect,
    cut,
    opened,
    said,
    turn,
)

CREATE = FakeCall(name="create_ticket", args={"title": "printer"})
# How long a slow hook of the team's waits, and the longest the loop may go without a tick then.
SLOW_S = 0.6
MOST_STALL_S = 0.3


def _ticketing() -> tuple[FakeAgent, Any]:
    agent = FakeAgent(
        [FakeReply(calls=(CREATE,)), "Done."],
        tools={"create_ticket": "created T-9"},
        words_per_s=1000,
    )
    approval = HumanInTheLoopMiddleware(interrupt_on={"create_ticket": True})
    return agent, fake_graph(agent, middleware=[approval])


def _decide(words: str) -> object:
    """The test team's own rule: words that start with "yes" approve the call."""
    return {"decisions": [{"type": "approve" if words.startswith("yes") else "reject"}]}


class _Ticker:
    """The longest the call's loop went without running a 10 ms tick, while it ran."""

    def __init__(self) -> None:
        self.longest = 0.0
        self._task: asyncio.Task[None] | None = None

    async def _tick(self) -> None:
        last = time.monotonic()
        while True:
            await asyncio.sleep(0.01)
            now = time.monotonic()
            self.longest, last = max(self.longest, now - last), now

    def start(self) -> None:
        self._task = asyncio.create_task(self._tick())

    async def stop(self) -> None:
        assert self._task is not None
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)


def _slow_answer(words: str) -> object:
    time.sleep(SLOW_S)  # a blocking model request, as a team's judge makes
    return _decide(words)


def _slow_on_pause(value: object) -> PauseVoice:
    time.sleep(SLOW_S)
    return PauseVoice(line="Shall I open it?", answer=_decide)


@pytest.mark.parametrize(
    "on_pause",
    [lambda value: PauseVoice(line="Shall I open it?", answer=_slow_answer), _slow_on_pause],
    ids=["answer", "on_pause"],
)
def test_a_team_hook_that_waits_never_holds_the_calls_loop(
    on_pause: Callable[[object], PauseVoice],
) -> None:
    agent, graph = _ticketing()
    call = opened(graph, on_pause=on_pause)
    ticker = _Ticker()

    async def scene() -> tuple[list[Any], str]:
        ticker.start()
        paused = await collect(call, turn("open a ticket"))
        answer = said(await collect(call, turn("yes")))
        await ticker.stop()
        return paused, answer

    assert asyncio.run(scene()) == ([BrainPause(line="Shall I open it?")], "Done.")
    assert ticker.longest < MOST_STALL_S, f"the loop stalled {ticker.longest:.2f} s"
    assert agent.seen == (CREATE,)


def test_a_cut_while_the_answer_works_lands_at_once_and_its_words_join_the_next() -> None:
    agent, graph = _ticketing()
    heard: list[str] = []
    started, release, finished = threading.Event(), threading.Event(), threading.Event()

    def answer(words: str) -> object:
        heard.append(words)
        started.set()
        release.wait(2 * SLOW_S)
        finished.set()
        return _decide(words)

    call = opened(graph, on_pause=lambda value: PauseVoice(line="Shall I?", answer=answer))

    async def scene() -> tuple[bool, str]:
        await collect(call, turn("open a ticket"))
        await cut(call, turn("yes"), lambda seen: started.is_set())
        at_once = not finished.is_set()  # the cut did not wait for the team's answer
        release.set()
        return at_once, said(await collect(call, turn("make it urgent", "yes")))

    assert asyncio.run(scene()) == (True, "Done.")
    assert heard == ["yes", "yes make it urgent"]
    assert agent.seen == (CREATE,)
    assert agent.inputs[-1] == (
        "human:open a ticket",
        "ai: calls=['call-0-0']",
        "tool:created T-9 for=call-0-0",
    )


def test_an_answer_that_gives_an_awaitable_is_awaited() -> None:
    agent, graph = _ticketing()
    heard: list[str] = []

    async def answer(words: str) -> object:
        heard.append(words)
        await asyncio.sleep(0)
        return _decide(words)

    call = opened(graph, on_pause=lambda value: PauseVoice(line="Shall I?", answer=answer))

    async def scene() -> str:
        await collect(call, turn("open a ticket"))
        return said(await collect(call, turn("yes please")))

    assert asyncio.run(scene()) == "Done."
    assert heard == ["yes please"] and agent.seen == (CREATE,)
