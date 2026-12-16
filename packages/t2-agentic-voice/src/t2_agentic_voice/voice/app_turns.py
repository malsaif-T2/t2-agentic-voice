"""A turn the app starts, between voice's entry point and the call's session (plan 020):
`VoiceCalls.app_turn` and `withdraw` hand the session an `AppTurnAsked` or a `WithdrawAsked`
through the call's stream and wait for its answer, or for the call's end, which answers for it: the
stream hands nothing once the call has ended, so an answer may never come from the session.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from t2_agentic_voice.core.app_turns import DROPPED, AppTurnEnd
from t2_agentic_voice.core.errors import InvalidRequestError
from t2_agentic_voice.voice.session.session_events import AppTurnAsked, WithdrawAsked

if TYPE_CHECKING:  # voice's entry point imports this, and no Pipecat with it
    from t2_agentic_voice.voice.pipeline import CallPipeline


async def app_turn(
    pipeline: CallPipeline | None, *, words: str | None = None, urgent: bool = False
) -> AppTurnEnd:
    """The `Calls` protocol's `app_turn`, for the call's `pipeline` (None for a call voice does
    not hold)."""
    if pipeline is None or pipeline.ending:
        return DROPPED
    if words is None and pipeline.setup.agent.board is None:
        raise InvalidRequestError(
            "The call's agent has no board, so its talker has nothing to tell. FIX: declare "
            "VoiceAgent(board=...)."
        )
    asked: asyncio.Future[AppTurnEnd] = asyncio.get_running_loop().create_future()
    now = pipeline.setup.clock.now()
    pipeline.events.hand(AppTurnAsked(at=now, words=words, urgent=urgent, ended=_tells(asked)))
    return await _answered(asked, pipeline, over=DROPPED)


async def withdraw(pipeline: CallPipeline | None) -> bool:
    """The `Calls` protocol's `withdraw`, for the call's `pipeline`."""
    if pipeline is None or pipeline.ending:
        return False
    asked: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
    pipeline.events.hand(WithdrawAsked(at=pipeline.setup.clock.now(), done=_tells(asked)))
    return await _answered(asked, pipeline, over=False)


def _tells[T](asked: asyncio.Future[T]) -> Callable[[T], None]:
    """What hands `asked` its answer, once, and nothing to an asker gone meanwhile."""

    def told(answer: T) -> None:
        if not asked.done():
            asked.set_result(answer)

    return told


async def _answered[T](asked: asyncio.Future[T], pipeline: CallPipeline, *, over: T) -> T:
    """The session's answer, or `over` once the call has finished without one."""
    finished = asyncio.ensure_future(pipeline.finished.wait())
    waiting: set[asyncio.Future[Any]] = {asked, finished}
    try:
        await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
    finally:
        finished.cancel()
    return asked.result() if asked.done() else over
