"""The second look's timing and words in one call's speech-to-text bridge (voice/stt_bridge.py;
`turns.second_look`, plan 018's Fix 2, D-159): `PauseLooks`.

When Smart Turn calls a pause unfinished (turn_hold.py's `TurnUnfinishedFrame`) and the request
sent at the detector's stop is kept for the turn's close (stt_held.py; Fix 1), a look is due
`seconds` (`turns.second_look_ms`) after that stop, on the call's clock. Then it waits for the
kept request's answer, however long it takes (the silence limit ends the turn first if it comes
first, which drops the look), and hands it to the session as `PauseWords`, still the turn's
answer to come at its close, never handed as the turn's own here. The session judges the words
(voice/session/pause_ask.py) and may ask the turn to end then (`EndPause`). Speech that starts
again drops the look (the detector's start), as do the turn's close and the call's end; a look
whose request is no longer the one kept (speech came, or the turn was marked an overlap) hands
nothing. Awaiting the request never cancels it: it is the turn's own answer at its close.
"""

from __future__ import annotations

import asyncio

from t2_agentic_voice.voice.session.session_events import PauseWords, Transcribed
from t2_agentic_voice.voice.session_bridge import EventStream
from t2_agentic_voice.voice.stt_turn import HeldTurn


class PauseLooks:
    """One call's second looks, `seconds` after the detector's stop, their words handed to
    `events` (the module's docstring)."""

    def __init__(self, events: EventStream, *, seconds: float) -> None:
        self._events, self.seconds = events, seconds
        self._look: asyncio.Task[None] | None = None

    def unfinished(self, turn: HeldTurn, stopped_at: float | None) -> None:
        """Smart Turn called `turn`'s pause unfinished, the detector having heard its speech
        stop at `stopped_at`: a look is due when a request is kept for its close."""
        self.drop()
        ahead = turn.kept()
        if ahead is None or stopped_at is None:
            return
        self._look = asyncio.create_task(self._looked(turn, ahead, stopped_at), name="t2v-look")

    def drop(self) -> None:
        """Speech started again, the turn closed, or the call ended: the look due is dropped."""
        look, self._look = self._look, None
        if look is not None:
            look.cancel()

    async def _looked(
        self, turn: HeldTurn, ahead: asyncio.Task[Transcribed], stopped_at: float
    ) -> None:
        clock = self._events.clock
        await clock.sleep(max(0.0, stopped_at + self.seconds - clock.now()))
        due_at = clock.now()
        answer = await asyncio.shield(ahead)
        self._look = None
        if turn.kept() is not ahead:  # speech since, or marked an overlap
            return
        look = PauseWords(
            turn_id=turn.turn_id, at=clock.now(), stopped_at=stopped_at, due_at=due_at, words=answer
        )
        self._events.hand(look)
