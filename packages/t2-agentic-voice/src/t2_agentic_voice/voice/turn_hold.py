"""The hold after Smart Turn's "complete" (`turns.complete_hold_ms`, plan 005's amendment (8)):
when the turn analyzer judges a pause the end of the turn, the turn ends only once the hold has
passed with no speech, and speech that resumes within it, as the speech detector hears it start,
cancels the end, the turn going on, Smart Turn judging again at the next pause. It bridges the
caller's pauses inside a request, which Smart Turn v3.2 scores as complete as it scores the true
ends (E1, plan 005's progress log), at the cost of the hold on every turn's end.

`HeldTurnStop` is Pipecat 1.15.0's `TurnAnalyzerUserTurnStopStrategy` with that hold, built by
voice/turns.py only when the hold is above 0, so at 0 a turn's end is Pipecat's own. It acts on
the turn's end alone: the speech detector's `VADUserStoppedSpeakingFrame`, which an overlap's
decision waits on (voice/stt_bridge.py), leaves the `VADProcessor` before the turn processor and
is never delayed. Only the model's verdict is held, the one the strategy reports while it
handles that frame; the analyzer's silence fallback (`turns.smart_turn_stop_ms`), reported as it
handles the caller's audio, ends the turn at once, since a silence that long already bridges any
pause.

What it rests on: it overrides only public members (`process_frame`, `report_user_turn_stopped`,
`decision_scheduled`, `handle_user_turn_stopped` and `cleanup`), but it relies on how 1.15.0's
strategy calls them, which is private: with `wait_for_transcript=False`, its
`_maybe_report_user_turn_stopped` (`turn_analyzer_user_turn_stop_strategy.py`, lines 322-341)
reports the verdict from within `_handle_vad_user_stopped_speaking` (line 269), and the silence
fallback from `_handle_input_audio` (line 210). The controller's stop timeout
(`turns.max_silence_ms`) waits while a hold is scheduled (`decision_scheduled`). Smart Turn keeps
the turn's audio through the hold (smart_turn.py's `keep_turn`), so its next judgement hears the
whole turn, not only the speech after the pause. An upgrade of Pipecat must check those paths
(the tests drive the real strategy through the turn processor).

While a read-back awaits its answer (`ReadBackWait`, voice/session/read_back_wait.py), a pause
Smart Turn judges unfinished ends the turn at `LongerWait.seconds` (`turns.read_back_silence_ms`)
after the detector's stop rather than at the controller's stop timeout, which waits while that
end is due (`decision_scheduled`); speech that starts again drops it, as the turn's end does, and
Smart Turn's own silence fallback still ends the turn. With no `LongerWait`, nothing changes.

The early start (plan 006, Q2) adds two signals, each pushed downstream from the turn processor
as a frame of its own, behind the detector's frame that caused it: the hold began (`hold_began`,
a `TurnHeldFrame`), so the speech-to-text bridge sends the turn's speech so far at once and the
session starts the talker on it, playing nothing before the hold ends; and the caller resumed
within it (`hold_resumed`, a `HoldResumedFrame`, given only when speech dropped a hold), so that
work is cancelled and what follows joins the turn. The bridge hands each to the session as its
event (session_events.py's `TurnHeld` and `HoldResumed`), in a call with a talker only
(stt_bridge.py's `early`). A hold the turn's end dropped otherwise (the stop timeout) or the
cleanup signals nothing. With `tell_unfinished` (`turns.early_at_stop`, plan 010's 2.2, where the
bridge sends the held request at the detector's stop), a pause Smart Turn judges unfinished is
signalled too (`TurnUnfinishedFrame`, behind the detector's stop), so that request is kept for
the turn's close by the silence, with the language decided at the stop undone until then
(stt_held.py; plan 018's Fix 1).

The second look (`turns.second_look`, plan 018's Fix 2, D-159): with a `PauseEnd` given, a pause
Smart Turn judges unfinished, while no read-back awaits its answer, may be ended later from
outside (`PauseEnd.end`, the session's `EndPause` once the pause's words read complete or as
nothing: voice/stt_look.py, voice/session/pause_ask.py), at once, as the longer wait ends it.
Speech that starts again, the turn's end and the cleanup forget the pause, and `end` then does
nothing.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pipecat.frames.frames import (
    Frame,
    SystemFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.turns.user_stop import TurnAnalyzerUserTurnStopStrategy


@dataclass
class TurnHeldFrame(SystemFrame):
    """Smart Turn called the open turn complete, and its hold began."""


@dataclass
class HoldResumedFrame(SystemFrame):
    """The caller spoke again within the open turn's hold, which was dropped."""


@dataclass
class TurnUnfinishedFrame(SystemFrame):
    """Smart Turn called a pause of the open turn unfinished (pushed only with
    `tell_unfinished`)."""


@dataclass
class LongerWait:
    """The fallback end of a turn while a read-back awaits its answer: `seconds` after the
    detector's stop, while `on` (the session's `ReadBackWait`)."""

    seconds: float
    on: bool = False


class PauseEnd:
    """What ends the open turn at a pause Smart Turn judged unfinished (the module's second
    look): bound to the call's `HeldTurnStop`, whose `end` says whether it ended it."""

    def __init__(self) -> None:
        self._end: Callable[[], bool] | None = None

    def bind(self, end: Callable[[], bool]) -> None:
        """The strategy's own end of a pause."""
        self._end = end

    def end(self) -> bool:
        """End the turn at its pause, when one is open to end; whether it did."""
        return self._end is not None and self._end()


# Pipecat 1.15.0 leaves the base's `__init_subclass__`, `handle_user_turn_stopped` and `cleanup`
# unannotated, so subclassing it and calling them are untyped calls to mypy (the ignores below).
class HeldTurnStop(TurnAnalyzerUserTurnStopStrategy):  # type: ignore[no-untyped-call]
    """Pipecat's stop strategy on a turn analyzer, its verdict that a pause ends the turn held
    `hold_s` seconds (above 0) and dropped when the caller speaks again within them, an
    unfinished pause ended at `longer`'s seconds while it is on, signalled with
    `tell_unfinished`, and open to `look`'s end otherwise (the module's docstring); the other
    arguments are Pipecat's."""

    def __init__(
        self,
        *,
        hold_s: float,
        longer: LongerWait | None = None,
        tell_unfinished: bool = False,
        look: PauseEnd | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.hold_s, self.longer, self.tell_unfinished = hold_s, longer, tell_unfinished
        self.look = look
        self._at_stop = False  # handling the detector's stop, where the verdict is reported
        self._hold: asyncio.Task[None] | None = None
        self._late: asyncio.Task[None] | None = None  # a longer end, or the second look's
        self._paused = False  # a pause judged unfinished that the second look may end
        if look is not None:
            look.bind(self._end_pause)

    @property
    def decision_scheduled(self) -> bool:
        """Whether a held or a longer end is due, which the controller's stop timeout waits
        for."""
        return self._hold is not None or self._late is not None

    async def process_frame(self, frame: Frame) -> None:
        """Pipecat's handling of `frame`; speech that starts again drops a held end and a
        longer one first; a pause judged unfinished is signalled with `tell_unfinished`, and
        while `longer` is on ends at its time."""
        if isinstance(frame, VADUserStartedSpeakingFrame):
            self._paused = False
            await self._drop_late()
            if self._hold is not None:
                await self._drop_hold()
                await self.hold_resumed()
        stopped_at = time.monotonic()
        self._at_stop = isinstance(frame, VADUserStoppedSpeakingFrame)
        try:
            await super().process_frame(frame)
        finally:
            self._at_stop = False
        if not isinstance(frame, VADUserStoppedSpeakingFrame):
            return
        longer = self.longer
        unfinished = self._hold is None and self._late is None
        if self.tell_unfinished and self._hold is None:
            await self.push_frame(TurnUnfinishedFrame())
        if longer and longer.on and unfinished:
            left = longer.seconds - (time.monotonic() - stopped_at)
            self._late = self.task_manager.create_task(
                self._end_late(left), f"{self}::read_back_wait"
            )
        self._paused = self.look is not None and unfinished and self._late is None

    async def report_user_turn_stopped(
        self, *, enable_user_speaking_frames: bool | None = None, confirms_speculation: bool = False
    ) -> None:
        """The turn's end: held when it is the analyzer's verdict at a pause, else at once."""
        if not self._at_stop:
            await super().report_user_turn_stopped(
                enable_user_speaking_frames=enable_user_speaking_frames,
                confirms_speculation=confirms_speculation,
            )
        elif self._hold is None:
            self._hold = self.task_manager.create_task(
                self._end_after_hold(enable_user_speaking_frames, confirms_speculation),
                f"{self}::complete_hold",
            )
            await self.hold_began()

    async def hold_began(self) -> None:
        """Smart Turn called the turn complete and the hold began: signal it downstream (a
        `TurnHeldFrame`), so the session starts the turn's transcription and the talker early
        (the module's docstring)."""
        await self.push_frame(TurnHeldFrame())

    async def hold_resumed(self) -> None:
        """The caller spoke again within the hold, which is dropped: signal it downstream (a
        `HoldResumedFrame`), so the early work is cancelled and the turn goes on (the module's
        docstring)."""
        await self.push_frame(HoldResumedFrame())

    async def handle_user_turn_stopped(self) -> None:
        """A turn ended otherwise (the stop timeout, say) holds no end of its own any more."""
        self._paused = False
        await self._drop_hold()
        await self._drop_late()
        await super().handle_user_turn_stopped()  # type: ignore[no-untyped-call]

    async def cleanup(self) -> None:
        """Pipecat's cleanup, a held end and a longer one dropped first."""
        self._paused = False
        await self._drop_hold()
        await self._drop_late()
        await super().cleanup()  # type: ignore[no-untyped-call]

    async def _end_after_hold(
        self, enable_user_speaking_frames: bool | None, confirms_speculation: bool
    ) -> None:
        await asyncio.sleep(self.hold_s)
        self._hold = None  # before the report, whose turn end comes back to `_drop_hold`
        await super().report_user_turn_stopped(
            enable_user_speaking_frames=enable_user_speaking_frames,
            confirms_speculation=confirms_speculation,
        )

    async def _drop_hold(self) -> None:
        hold, self._hold = self._hold, None
        if hold is not None:
            await self.task_manager.cancel_task(hold)

    def _end_pause(self) -> bool:
        """The second look's end of an unfinished pause, at once, when one is open (no speech
        since, no hold, no longer end due); whether it ended it."""
        if not self._paused or self._hold is not None or self._late is not None:
            return False
        self._paused = False
        self._late = self.task_manager.create_task(self._end_late(0.0), f"{self}::second_look")
        return True

    async def _end_late(self, left: float) -> None:
        """End the turn `left` seconds from now, whatever Smart Turn said (the longer wait; at
        once, the second look's end)."""
        await asyncio.sleep(max(0.0, left))
        self._late = None  # before the report, whose turn end comes back to `_drop_late`
        await super().report_user_turn_stopped()

    async def _drop_late(self) -> None:
        late, self._late = self._late, None
        if late is not None:
            await self.task_manager.cancel_task(late)
