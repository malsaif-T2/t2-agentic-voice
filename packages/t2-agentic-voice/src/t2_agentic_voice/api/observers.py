"""The runtime's observers' queue (api/runtime.py's "Observers"; the design's 6.6): the events the
runtime queues for its observers (at most `OBSERVER_QUEUE`), handed to each observer of their
kind in order (`_observe`), each with a timeout (`OBSERVER_TIMEOUT_S`); one that raises or runs
over is logged by its type and the next one runs (`_observed`); and, at the stop, the events still
queued handed on within the same bound (`_drained`). The runtime's start (api/runtime_start.py)
and these read both bounds here alone, so one module holds them. api/runtime.py gives each name
too, where it was.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any, Final

from t2_agentic_voice.core.events import Event
from t2_agentic_voice.core.logging import get_logger

# The most events queued for the observers, and how long one observer may take with one event.
OBSERVER_QUEUE: Final = 1000
OBSERVER_TIMEOUT_S: Final = 10.0

Observer = Callable[[Any], Awaitable[None]]

log = get_logger(__name__)


async def _observe(
    observers: list[tuple[type[Event], Observer]], queue: asyncio.Queue[Event]
) -> None:
    """Hand each queued event to each observer of its kind, in order, each with a timeout."""
    while True:
        event = await queue.get()
        try:
            for kind, observer in list(observers):
                if isinstance(event, kind):
                    await _observed(observer, event)
        finally:
            queue.task_done()


async def _observed(observer: Observer, event: Event) -> None:
    """Run one observer with one event, within OBSERVER_TIMEOUT_S; a failure is logged by its
    type, never the event, which holds what was said."""
    name = getattr(observer, "__qualname__", type(observer).__name__)
    try:
        async with asyncio.timeout(OBSERVER_TIMEOUT_S):
            await observer(event)
    except TimeoutError:
        log.warning("observer_timed_out", observer=name, kind=type(event).__name__)
    except Exception as error:
        log.warning(
            "observer_failed", observer=name, kind=type(event).__name__, error=type(error).__name__
        )


async def _drained(queue: asyncio.Queue[Event], task: asyncio.Task[None]) -> None:
    """Give the observers the events still queued, at most OBSERVER_TIMEOUT_S, then stop."""
    try:
        async with asyncio.timeout(OBSERVER_TIMEOUT_S):
            await queue.join()
    except TimeoutError:
        log.warning("observers_not_drained", left=queue.qsize())
    await _cancelled(task)


async def _cancelled(task: asyncio.Task[None]) -> None:
    """Cancel `task`, returning once it has ended."""
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
