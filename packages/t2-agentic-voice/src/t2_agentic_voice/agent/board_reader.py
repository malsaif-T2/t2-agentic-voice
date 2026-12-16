"""The agent's board read for one turn (plan 020; domain/board.py holds what it is and how its
text is cleaned): `noted` gives the turn with its note, in square brackets, as `TalkerTurn.note`,
which ends the turn's own message (agent/switch_note.py's `said_now`).

The caller waits while it is read, so it has `READ_LIMIT_S` on the call's clock. One that is late
(its work cancelled; a plain function's thread goes on, its answer thrown away), raises, or gives
back something other than text leaves the turn without a note: logged as `board_unread` by its
kind alone, never its text. The note joins the evidence of the output guard's rule B
(agent/speech_guard.py) for the rest of the call, as the model was given it, so a part that was
cut off vouches for nothing.
"""

from __future__ import annotations

import asyncio
import inspect

from t2_agentic_voice.actions.runner import called, within
from t2_agentic_voice.agent.tool_calls import Memory
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.board import READ_LIMIT_S, Board, BoardContext, clean_note

_log = get_logger(__name__)


async def noted(
    turn: TalkerTurn, board: Board, ctx: BoardContext, *, clock: Clock, memory: Memory
) -> TalkerTurn:
    """`turn` with the note `board` gives for `ctx`, kept in `memory` as evidence; as it is when
    the board has nothing to note or could not be read (the module's docstring)."""
    note = await _read(board, ctx, clock, turn)
    if note is None:
        return turn
    memory.read_board(note)
    return turn.model_copy(update={"note": f"[{note}]"})


async def _read(board: Board, ctx: BoardContext, clock: Clock, turn: TalkerTurn) -> str | None:
    work = asyncio.ensure_future(_asked(board, ctx))
    try:
        await within(work, READ_LIMIT_S, clock)
    finally:
        if not work.done():
            work.cancel()
    failure: str | None = None
    if not work.done() or work.cancelled():
        failure = "late"
    elif (error := work.exception()) is not None:
        failure = type(error).__qualname__
    elif not isinstance(text := work.result(), str | None):
        failure = "not_text"
    else:
        return None if text is None else clean_note(text)
    _log.warning("board_unread", call_id=ctx.call_id, turn_id=turn.turn_id, failure=failure)
    return None


async def _asked(board: Board, ctx: BoardContext) -> object:
    """What `board` gives for `ctx`: a plain function's that returns an awaitable, awaited."""
    given: object = await called(board, ctx)
    return await given if inspect.isawaitable(given) else given
