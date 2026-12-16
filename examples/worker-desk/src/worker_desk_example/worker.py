"""The pretend web agent (`PretendWorker`): no browser and no site, only the rhythm of one. A
`Player` decides each move; the worker keeps the job's state, waits out each step, and numbers
its events.

- **A move** is a step that takes some seconds (`Step`), a question (`Ask`), a step that needs a
  yes first (`NeedsYes`), or the end (`Finish`). Each may give the goal as it now reads.
- **A change** joins the goal at once, and the next move is chosen with it: a step under way ends
  first, a move being chosen is thrown away, and a question or a step that waited is closed, since
  it was asked for the old request (the player asks again when it still needs to).
- **An answer, an approval or a refusal** names the number it is for; any other is `RefusedError`.
- **Pause** holds the next move; an answer, an approval or a change goes on with the work too.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Final, Protocol

from t2_agentic_voice import get_logger

from worker_desk_example.shapes import (
    Clock,
    EventKind,
    JobState,
    Listener,
    MachineClock,
    Open,
    RefusedError,
    Snapshot,
    WorkerEvent,
)

log = get_logger(__name__)
# How the line of an approved step begins in the job's log.
APPROVED: Final = "The person approved it"


@dataclass(frozen=True)
class Step:
    """The worker does `text`, which takes `seconds`."""

    text: str
    seconds: float = 3.0
    goal: str = ""


@dataclass(frozen=True)
class Ask:
    """The worker needs an answer, one of `options` when there are some."""

    text: str
    options: tuple[str, ...] = ()
    goal: str = ""


@dataclass(frozen=True)
class NeedsYes:
    """The worker needs a yes before it does `text` (`text_ar` in Arabic); `pays` when it pays,
    orders or books."""

    text: str
    text_ar: str = ""
    pays: bool = False
    goal: str = ""


@dataclass(frozen=True)
class Finish:
    """The job is done, with this result."""

    text: str
    goal: str = ""


type Move = Step | Ask | NeedsYes | Finish


@dataclass
class Job:
    """The job under way, as a player reads it: the goal, the steps done, and everything that
    happened so far in order (`log`), each line as a player may be told it."""

    goal: str
    began: float
    steps: list[str] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    current: str = ""
    open: Open | None = None
    result: str = ""
    ended: JobState | None = None
    ended_at: float | None = None
    changes: int = 0
    going: asyncio.Event = field(default_factory=asyncio.Event)
    settled: asyncio.Event = field(default_factory=asyncio.Event)


class Player(Protocol):
    """What decides a job's next move."""

    async def move(self, job: Job) -> Move: ...


class ScriptedPlayer:
    """Plays the moves given, in order, for every job in turn (a test's): a list, or a list for
    each job. Past its end a job finishes."""

    def __init__(self, *jobs: Iterable[Move]) -> None:
        self._jobs = [list(moves) for moves in jobs]
        self._playing: tuple[Job, list[Move]] | None = None

    async def move(self, job: Job) -> Move:
        if self._playing is None or self._playing[0] is not job:
            self._playing = (job, self._jobs.pop(0) if self._jobs else [])
        moves = self._playing[1]
        return moves.pop(0) if moves else Finish("Done.")


class PretendWorker:
    """The worker of one job at a time (the module's docstring), a `Worker`."""

    def __init__(self, player: Player, *, clock: Clock | None = None) -> None:
        self._player, self._clock = player, clock or MachineClock()
        self._job: Job | None = None
        self._task: asyncio.Task[None] | None = None
        self._events: list[WorkerEvent] = []
        self._listeners: list[Listener] = []
        self._opened = 0

    @property
    def events(self) -> tuple[WorkerEvent, ...]:
        return tuple(self._events)

    def listen(self, listener: Listener) -> None:
        self._listeners.append(listener)

    def snapshot(self) -> Snapshot | None:
        job = self._job
        if job is None:
            return None
        until = self._clock.now() if job.ended_at is None else job.ended_at
        return Snapshot(
            state=_state(job),
            goal=job.goal,
            steps=tuple(job.steps),
            current=job.current,
            open=job.open,
            result=job.result,
            seconds=max(0.0, until - job.began),
        )

    async def start(self, request: str) -> None:
        if self._job is not None and self._job.ended is None:
            raise RefusedError("a job is already under way")
        job = self._job = Job(goal=request, began=self._clock.now())
        job.going.set()
        self._emit("started", request)
        self._task = asyncio.create_task(self._work(job))

    async def change(self, text: str) -> None:
        job = self._live()
        job.goal = f"{job.goal}. {text}"
        job.changes += 1
        if job.open is not None:
            unmet = "was not answered" if job.open.kind == "question" else "was not done"
            self._close(job, f'"{job.open.text}" {unmet}: the person changed the request instead')
        job.log.append(f"The person changed the request: {text}")
        self._emit("changed", text)
        job.going.set()

    async def answer(self, question_id: int, text: str) -> None:
        job = self._waiting("question", question_id)
        self._close(job, f"The person answered: {text}")

    async def approve(self, step_id: int) -> None:
        job = self._waiting("step", step_id)
        text = "" if job.open is None else job.open.text
        job.steps.append(text)
        self._close(job, f"{APPROVED}, and it is done, never to be asked for again: {text}")

    async def decline(self, step_id: int) -> None:
        job = self._waiting("step", step_id)
        text = "" if job.open is None else job.open.text
        self._close(job, f"The person said no to this step; do not do it: {text}")

    async def pause(self) -> None:
        job = self._live()
        if job.going.is_set():
            job.going.clear()
            self._emit("paused")

    async def resume(self) -> None:
        job = self._live()
        if not job.going.is_set():
            job.going.set()
            self._emit("resumed")

    async def stop(self) -> None:
        job = self._live()
        if self._task is not None:
            self._task.cancel()
        self._end(job, "stopped")

    async def aclose(self) -> None:
        """Let go of the job, with no event: the worker is put away."""
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        self._job = self._task = None

    def _live(self) -> Job:
        if self._job is None or self._job.ended is not None:
            raise RefusedError("no job is under way: it has ended")
        return self._job

    def _waiting(self, kind: str, number: int) -> Job:
        job = self._live()
        if job.open is None or (job.open.kind, job.open.number) != (kind, number):
            raise RefusedError(f"{kind} {number} is no longer open")
        return job

    async def _work(self, job: Job) -> None:
        """The job to its end, a move at a time."""
        try:
            while job.ended is None:
                await job.going.wait()
                seen = job.changes
                move = await self._player.move(job)
                if job.changes != seen or not job.going.is_set():
                    continue  # chosen for a request that has changed, or for a paused job
                job.goal = move.goal or job.goal
                await self._make(job, move)
        except Exception as error:  # a player that failed ends the job, never the desk
            log.error("pretend_job_failed", error=type(error).__name__)
            job.result = "The job stopped on an error before it had a result."
            self._end(job, "failed")

    async def _make(self, job: Job, move: Move) -> None:
        match move:
            case Step(text=text, seconds=seconds):
                job.current = text
                self._emit("step", text)
                await self._clock.sleep(seconds)
                await job.going.wait()
                job.current = ""
                job.steps.append(text)
                job.log.append(f"Step done: {text}")
            case Ask(text=text, options=options):
                await self._wait_for(job, "question", text=text, options=options)
            case NeedsYes(text=text, text_ar=text_ar, pays=pays):
                await self._wait_for(job, "approval", text=text, text_ar=text_ar, pays=pays)
            case Finish(text=text):
                job.result = text
                self._end(job, "done")

    async def _wait_for(
        self,
        job: Job,
        kind: EventKind,
        *,
        text: str,
        text_ar: str = "",
        options: tuple[str, ...] = (),
        pays: bool = False,
    ) -> None:
        self._opened += 1
        job.open = Open(
            number=self._opened,
            kind="question" if kind == "question" else "step",
            text=text,
            text_ar=text_ar,
            options=options,
            pays=pays,
        )
        job.log.append(f"You asked the person: {text}")
        job.settled.clear()
        self._emit(kind, text, ref=job.open.number)
        await job.settled.wait()

    def _close(self, job: Job, line: str) -> None:
        """What was open is settled, as `line` says, and the work goes on."""
        number = None if job.open is None else job.open.number
        job.open = None
        job.log.append(line)
        self._emit("closed", line, ref=number)
        job.settled.set()
        job.going.set()

    def _end(self, job: Job, ended: JobState) -> None:
        number = None if job.open is None else job.open.number
        job.ended, job.ended_at = ended, self._clock.now()
        job.open, job.current = None, ""
        if number is not None:
            self._emit("closed", ref=number)
        kinds: dict[JobState, EventKind] = {"done": "done", "stopped": "stopped"}
        self._emit(kinds.get(ended, "failed"), job.result)

    def _emit(self, kind: EventKind, text: str = "", *, ref: int | None = None) -> None:
        event = WorkerEvent(number=len(self._events) + 1, kind=kind, text=text, ref=ref)
        self._events.append(event)
        for listener in self._listeners:
            listener(event)


def _state(job: Job) -> JobState:
    if job.ended is not None:
        return job.ended
    if not job.going.is_set():
        return "paused"
    return "working" if job.open is None else "waiting"


# What gives a player the last lines of the chat, for the meaning of "the second one".
type Lately = Callable[[], Iterable[str]]
