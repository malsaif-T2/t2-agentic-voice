"""What the worker-desk example's tests share: a clock that moves only when told (`FakeClock`), a
call that keeps what was asked of it and ends each turn of ours as told (`FakeLive`), the call's
events as the runtime's observers get them, and a desk over a scripted job with all three
(`Scene`)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Iterable
from datetime import UTC, datetime
from functools import wraps

from t2_agentic_voice import AppTurnEnd, BoardContext, CallContext, Caller
from t2_agentic_voice.events import (
    AgentSpeechEnded,
    AppTurnBegan,
    CallStarted,
    Interrupted,
    UserTurnEnded,
)
from worker_desk_example.bell import TICK_S
from worker_desk_example.desk import Desk
from worker_desk_example.worker import Move, PretendWorker, ScriptedPlayer

CALL = "call-1"
CALLER = Caller(subject="made-up")
ERROR_LINE = "Something went wrong."
_AT = datetime(2026, 1, 1, tzinfo=UTC)


def in_a_loop[**P](
    test: Callable[P, Coroutine[None, None, None]],
) -> Callable[P, None]:
    """An async test run to its end on a loop of its own."""

    @wraps(test)
    def run(*args: P.args, **kwargs: P.kwargs) -> None:
        asyncio.run(test(*args, **kwargs))

    return run


async def settle() -> None:
    """Let what is ready run."""
    for _ in range(12):
        await asyncio.sleep(0)


class FakeClock:
    """A clock that `advance` alone moves, in small steps, what is due at each then run."""

    def __init__(self) -> None:
        self.time = 100.0
        self._waits: list[tuple[float, asyncio.Event]] = []

    def now(self) -> float:
        return self.time

    async def sleep(self, seconds: float) -> None:
        due = asyncio.Event()
        self._waits.append((self.time + seconds, due))
        await due.wait()

    async def advance(self, seconds: float) -> None:
        await settle()
        end = self.time + seconds
        while self.time < end:
            self.time = min(end, self.time + 0.25)
            for at, due in self._waits:
                if at <= self.time:
                    due.set()
            self._waits = [each for each in self._waits if each[0] > self.time]
            await settle()


class FakeLive:
    """A connected call: each turn of ours reads the board as the library's talker does, and ends
    as the next of `ends` says (`said` past them)."""

    def __init__(self, scene: Scene) -> None:
        self._scene = scene
        self.ends: list[AppTurnEnd] = []
        self.rung: list[tuple[bool, str]] = []  # each turn of ours: urgent, and its board
        self.words: list[str] = []
        self.withdrawn = 0
        self.held: asyncio.Event | None = None  # set to hold a turn back, as a busy call does

    async def speak_up(self, *, urgent: bool = False) -> AppTurnEnd:
        if self.held is not None:
            await self.held.wait()
        self.rung.append((urgent, self._scene.board(app=True)))
        return self.ends.pop(0) if self.ends else AppTurnEnd(how="said", played=1.0, text="Told.")

    async def typed(self, text: str) -> AppTurnEnd:
        self.words.append(text)
        return AppTurnEnd(how="said", played=1.0, text="Got it.")

    async def withdraw(self) -> bool:
        self.withdrawn += 1
        return True


class Scene:
    """A desk over a job that plays `jobs` (worker.py's `ScriptedPlayer`), with its clock and, once
    `connect`ed, its call."""

    def __init__(self, *jobs: Iterable[Move]) -> None:
        self.clock = FakeClock()
        self.worker = PretendWorker(ScriptedPlayer(*jobs), clock=self.clock)
        self.desk = Desk(self.worker, clock=self.clock, notices=frozenset({ERROR_LINE}))
        self.live = FakeLive(self)
        self._turns = 0

    async def connect(self) -> None:
        self.desk.bell.live = lambda call_id: self.live if call_id == CALL else None
        await self.desk.observed(CallStarted(call_id=CALL, at=_AT))

    def board(self, heard: str = "", *, app: bool = False) -> str:
        """The note as the talker reads it: for the person's turn `heard`, or for one of ours."""
        ctx = BoardContext(caller=CALLER, call_id=CALL, language="en", heard=heard, app_turn=app)
        return self.desk.board(ctx)

    def ctx(self, heard: str) -> CallContext:
        """What a tool sees in the turn `heard`."""
        return CallContext(caller=CALLER, call_id=CALL, language="en", heard=heard)

    async def ended(self, heard: str, *, typed: bool = False) -> int:
        """The person's turn is over; its number."""
        turn_id, self._turns = self._turns, self._turns + 1
        if typed:
            began = AppTurnBegan(call_id=CALL, turn_id=turn_id, at=_AT, source="typed")
            await self.desk.observed(began)
        await self.desk.observed(UserTurnEnded(call_id=CALL, turn_id=turn_id, at=_AT, heard=heard))
        await settle()
        return turn_id

    async def answered(self, turn_id: int, text: str = "Okay.", played: float = 1.0) -> None:
        """The reply to the turn `turn_id` ended."""
        spoke = AgentSpeechEnded(
            call_id=CALL, turn_id=turn_id, at=_AT, text=text, played_fraction=played
        )
        await self.desk.observed(spoke)
        await settle()

    async def cut(self, turn_id: int, *, by: str = "", played: float = 0.0) -> None:
        """The reply to the turn `turn_id` was cut, `played` of it heard: by new words, or by
        `by`, the "stop" said or the page's "button"."""
        await self.answered(turn_id, "" if played == 0 else "It is looking", played)
        at = {"call_id": CALL, "turn_id": turn_id, "at": _AT}
        reason = "stop_word" if by == "stop" else None
        await self.desk.observed(
            Interrupted.model_validate(
                at | {"kind": "stop" if by else "new_words", "reason": reason}
            )
        )
        await settle()

    async def pass_time(self, seconds: float) -> None:
        """Time goes by, the desk looking at it as its server has it do."""
        for _ in range(round(seconds / TICK_S)):
            await self.clock.advance(TICK_S)
            self.desk.bell.tick()
            await settle()
