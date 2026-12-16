"""A turn the app starts, between voice's entry point and the call's session (plan 020):
`VoiceCalls.app_turn` and `withdraw` hand the session an `AppTurnAsked` or a `WithdrawAsked`
through the call's stream and wait for its answer, or for the call's end, which answers for it: the
stream hands nothing once the call has ended, so an answer may never come from the session.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from t2_agentic_voice.core.app_turns import DROPPED, AppTurnEnd
from t2_agentic_voice.core.errors import InvalidRequestError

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
    raise NotImplementedError("the session does not take an app's turn yet")


async def withdraw(pipeline: CallPipeline | None) -> bool:
    """The `Calls` protocol's `withdraw`, for the call's `pipeline`."""
    if pipeline is None or pipeline.ending:
        return False
    raise NotImplementedError("the session does not take a withdrawal yet")
