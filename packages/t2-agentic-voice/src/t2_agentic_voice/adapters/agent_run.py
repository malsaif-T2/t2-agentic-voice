"""What one run of a team's agent is to the call's brain (adapters/langgraph_call.py, D-150), so a
run lives apart from whoever reads what it says.

- **`QueuedRun`** is one run: what it says goes on a queue that one reader reads in order
  (`next`), and its own task (`drive`), not the reader, owns the run, so the reader and the run
  stop apart. `abandon` drops every later event and cancels the task at once, never waiting (a
  reply's cancel scope waits 0.1 s); `wait` then waits for the task, at most the seconds given.
  It keeps what the run started from: the checkpoint before it, the ids of the thread's messages
  then (`before`), the messages its input gave before the caller's words (`prefix`), the
  earlier turns' words its thread already held (`kept`), the pause it answers when it resumes
  one (`resumes`), the tool calls the thread had a result for (`answered`), and whether one of
  those results was only a pending write of the step still open (`beside`: a tool that finished
  beside a pause), for the repair a restart makes, and its ledger of what it did at every depth
  (`ledger`, adapters/langgraph_ledger.py, D-152). A run that ends at a pause notes it, with the
  way to ask the caller when there is one (`pause`, `asked`), unless it was abandoned first.
- **`guarded`** runs a run's work: a cancel goes through, any other exception is kept on the run
  for its reader to raise (their failure, never retried) and logged by its type only, never its
  message, and the run always ends.
- **`RunBook`** holds one call's runs: one live run at a time, where a run is live from its start
  until it ends or is abandoned, so the next run follows an abandon at once, even while a task
  that swallowed its cancel runs on, fenced (adapters/langgraph_fence.py).
"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Coroutine
from typing import Any

from t2_agentic_voice.adapters.langgraph_ledger import RunLedger
from t2_agentic_voice.adapters.langgraph_pause import Asked
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import BrainEvent

log = get_logger(__name__)

# A run's tag, which every write of it carries (adapters/langgraph_fence.py).
type RunId = str
# A checkpoint of a thread, by its id (adapters/langgraph_threads.py's `THREAD_START` aside).
type Checkpoint = str


def new_run_id() -> RunId:
    """A new run's tag: `run-` and 16 hex characters."""
    return f"run-{secrets.token_hex(8)}"


class QueuedRun:
    """One run of their agent, read by one reader (the module's docstring)."""

    def __init__(
        self,
        *,
        id: RunId,
        checkpoint: Checkpoint,
        before: frozenset[str] = frozenset(),
        prefix: tuple[object, ...] = (),
        kept: tuple[str, ...] = (),
        resumes: Asked | None = None,
        answered: frozenset[str] = frozenset(),
        beside: bool = False,
        ledger: RunLedger | None = None,
    ) -> None:
        self.id, self.checkpoint, self.before = id, checkpoint, before
        self.prefix, self.kept = prefix, kept
        self.resumes, self.answered, self.beside = resumes, answered, beside
        self.ledger = RunLedger() if ledger is None else ledger
        self._queue: asyncio.Queue[BrainEvent | None] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None
        self._ended = self._abandoned = self._read = self._paused = False
        self._asked: Asked | None = None
        self._error: Exception | None = None

    @property
    def ended(self) -> bool:
        """Whether the run's work has ended (finished, failed or cancelled)."""
        return self._ended

    @property
    def abandoned(self) -> bool:
        return self._abandoned

    @property
    def paused(self) -> bool:
        """Whether their agent ended the run waiting for an answer (a pause, `interrupt()`)."""
        return self._paused

    @property
    def asked(self) -> Asked | None:
        """How the caller is asked the pause the run ended at; None when it cannot be said."""
        return self._asked

    @property
    def clean(self) -> bool:
        """Whether the run was read to its end, with no failure and no abandon."""
        return self._read and self._error is None and not self._abandoned

    def put(self, event: BrainEvent) -> None:
        """Give `event` to the reader; dropped once the run ended or was abandoned."""
        if not (self._ended or self._abandoned):
            self._queue.put_nowait(event)

    def pause(self, asked: Asked | None = None) -> None:
        """Note that their agent waits for an answer, asked by `asked` (None: no way to say
        it); not once the run was abandoned, since its reader never told the caller."""
        if not self._abandoned:
            self._paused, self._asked = True, asked

    def fail(self, error: Exception) -> None:
        """Keep their failure, for the reader to raise once what came before it is read."""
        self._error = error

    def end(self) -> None:
        """End the run: the reader gets the events already given, then the end."""
        if not self._ended:
            self._ended = True
            self._queue.put_nowait(None)

    async def next(self) -> BrainEvent | None:
        """What the run says next; None at its end, or once it was abandoned."""
        if self._abandoned:
            return None
        event = await self._queue.get()
        return None if self._abandoned else event

    def finish(self) -> bool:
        """After `next` gave None: raise their failure, if any; else whether the run was read
        to its end (False once abandoned)."""
        if self._error is not None:
            raise self._error
        self._read = not self._abandoned
        return self._read

    def drive(self, work: Coroutine[Any, Any, None]) -> None:
        """Run `work` as the run's own task on the running loop."""
        self._task = asyncio.get_running_loop().create_task(work)

    def abandon(self) -> None:
        """Drop every later event and cancel the run's task, without waiting for it."""
        if not self._abandoned:
            self._abandoned = True
            self._queue.put_nowait(None)
        if self._task is not None and not self._task.done():
            self._task.cancel()

    async def wait(self, *, wait_s: float) -> bool:
        """Wait up to `wait_s` for the run's task; whether it ended in time (a task that
        swallowed its cancel runs on)."""
        task = self._task
        if task is None or task.done():
            return True
        done, _ = await asyncio.wait({task}, timeout=wait_s)
        return task in done


async def guarded(run: QueuedRun, work: Coroutine[Any, Any, None]) -> None:
    """Run `work` for `run` (the module's docstring)."""
    try:
        await work
    except asyncio.CancelledError:
        raise
    except Exception as error:
        log.warning("team_agent_run_failed", run_id=run.id, error_type=type(error).__name__)
        run.fail(error)
    finally:
        run.end()


class RunBook:
    """The runs of one call (the module's docstring)."""

    def __init__(self) -> None:
        self._runs: list[QueuedRun] = []

    def begin(self, run: QueuedRun) -> None:
        """Keep `run`; RuntimeError while another run is live."""
        if self.live() is not None:
            raise RuntimeError("one run at a time")
        self._runs.append(run)

    def live(self) -> QueuedRun | None:
        """The run that has neither ended nor been abandoned, if any."""
        last = self.last
        return last if last is not None and not (last.ended or last.abandoned) else None

    @property
    def last(self) -> QueuedRun | None:
        return self._runs[-1] if self._runs else None

    def runs(self) -> tuple[QueuedRun, ...]:
        return tuple(self._runs)
