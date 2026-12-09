"""The level gate (plan 017; core/settings/noise.py's `gate`): which of the speech detector's
frames may be the caller's, by their level alone.

A voice farther from the microphone than the caller's (a TV, a phone, people nearby) and
clatter reach it quieter than the caller does, so a frame passes only when its level is
clearly above the room's own and not far below the caller's own speaking level:

- a frame's level is its RMS in dBFS (`level_db`), smoothed as the loudest of the last
  `SMOOTH_S` of frames, so a dip inside a syllable does not flip the gate;
- the room's level is the `ROOM_PERCENTILE`th percentile of the last `ROOM_SPAN_S` of frame
  levels, so it follows steady noise up and down;
- the caller's level follows the frames that passed and that the detector called speech: it
  starts at the first such frame, rises toward a louder one by at most `CALLER_RISE_DB_PER_S`
  and falls by `CALLER_RELEASE_DB_PER_S` for each second of them, so one raised phrase (a shout
  over the room) barely moves it and a long silence keeps it. While
  the detector hears speech the gate refuses, or passes by less than `HYSTERESIS_DB`, it falls
  back by `CALLER_FALLBACK_DB_PER_S` for each second of it, until the caller's part no longer
  decides: a first voice louder than the
  rest (a phone at the microphone) does not lock a quieter caller out for the call, and a device
  handed to a quieter person hears them after a while (the owner's ruling of 2026-12-09: whoever
  holds the device must be heard);
- the threshold is `gate_above_room_db` above the room's level and, once the caller's level
  is known, no lower than `gate_below_caller_db` below it; while the detector hears speech it
  is `HYSTERESIS_DB` lower, so the caller's quieter tail is kept.

Every number here is PROPOSED by the agent (plan 017), not measured; the owner's tries judge
them. The gate keeps the room's levels it saw (`room_median_db`) for the call's summary.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Final

import numpy as np

# The level of digital silence, and the lowest any frame is given, in dBFS.
FLOOR_DB: Final = -100.0
# The room's level: this percentile of the frame levels of the last this many seconds.
ROOM_PERCENTILE: Final = 20
ROOM_SPAN_S: Final = 4.0
# A frame's level is the loudest of the last this many seconds of frames (about three frames
# of Silero's 32 ms), so a dip inside a syllable does not flip the gate.
SMOOTH_S: Final = 0.1
# The caller's level: how many decibels it rises toward a louder frame, and falls, for each
# second of the frames it follows. The rise is slow so one raised phrase does not set it: a
# caller's normal voice after a shout 12 dB louder must still pass.
CALLER_RISE_DB_PER_S: Final = 2.0
CALLER_RELEASE_DB_PER_S: Final = 0.15
# How many decibels the caller's level falls for each second of speech the gate refuses, so a
# quieter voice at the device is heard after a while (6 dB in 12 s of its speech).
CALLER_FALLBACK_DB_PER_S: Final = 0.5
# How much lower the threshold is while the detector hears speech, in decibels.
HYSTERESIS_DB: Final = 6.0


def level_db(pcm16: bytes) -> float:
    """The RMS level of mono PCM16 audio in dBFS, `FLOOR_DB` for silence or no audio."""
    samples = np.frombuffer(pcm16, dtype=np.int16).astype(np.float64) / 32768.0
    if samples.size == 0:
        return FLOOR_DB
    power = float(np.mean(samples * samples))
    return max(FLOOR_DB, 10.0 * math.log10(power)) if power > 0 else FLOOR_DB


class LevelGate:
    """The gate over one call's detector frames, each `frame_s` seconds long: a sound passes
    when it is `above_room_db` louder than the room and, once the caller's level is known and
    `below_caller_db` is above 0, no more than that below the caller's."""

    def __init__(self, frame_s: float, *, above_room_db: float, below_caller_db: float) -> None:
        self.frame_s = frame_s
        self.above_room_db = above_room_db
        self.below_caller_db = below_caller_db
        self._levels: deque[float] = deque(maxlen=max(1, round(ROOM_SPAN_S / frame_s)))
        self._recent: deque[float] = deque(maxlen=max(1, round(SMOOTH_S / frame_s)))
        self._rise_db = CALLER_RISE_DB_PER_S * frame_s
        self._release_db = CALLER_RELEASE_DB_PER_S * frame_s
        self._fallback_db = CALLER_FALLBACK_DB_PER_S * frame_s
        self.room_db = FLOOR_DB
        self.caller_db: float | None = None
        # How many frames saw each room level, by whole decibels below 0 dBFS.
        self._rooms = np.zeros(round(-FLOOR_DB) + 1, dtype=np.int64)

    def threshold_db(self, *, speaking: bool) -> float:
        """The level a frame must reach to pass now, lower while the detector hears speech."""
        threshold = self.room_db + self.above_room_db
        if self.caller_db is not None and self.below_caller_db > 0:
            threshold = max(threshold, self.caller_db - self.below_caller_db)
        return threshold - HYSTERESIS_DB if speaking else threshold

    def hear(self, pcm16: bytes, *, speech: bool, speaking: bool) -> bool:
        """Whether one frame passes: its level against the threshold, `speaking` when the
        detector hears speech now; the room's level and, when it passes and the detector called
        it `speech`, the caller's follow it."""
        level = level_db(pcm16)
        self._levels.append(level)
        self._recent.append(level)
        self.room_db = float(np.percentile(np.fromiter(self._levels, float), ROOM_PERCENTILE))
        self._rooms[min(len(self._rooms) - 1, max(0, round(-self.room_db)))] += 1
        smoothed = max(self._recent)
        passed = smoothed >= self.threshold_db(speaking=speaking)
        if passed and speech:
            self._follow(smoothed)
            if smoothed < self.threshold_db(speaking=False) + HYSTERESIS_DB:
                self._fall_back()  # it only just passed: room for the voice at the device
        elif speech:
            self._fall_back()
        return passed

    def _follow(self, level: float) -> None:
        if self.caller_db is None:
            self.caller_db = level
            return
        if level > self.caller_db:
            self.caller_db = min(level, self.caller_db + self._rise_db)
        else:
            self.caller_db -= self._release_db

    def _fall_back(self) -> None:
        """The caller's level, a frame of refused speech later: lower by `_fallback_db`, never
        below the level at which the room's part of the threshold decides alone."""
        if self.caller_db is None or self.below_caller_db <= 0:
            return
        lowest = self.room_db + self.above_room_db + self.below_caller_db
        if self.caller_db > lowest:
            self.caller_db = max(lowest, self.caller_db - self._fallback_db)

    def room_median_db(self) -> float | None:
        """The median of the room levels of every frame heard, to a decibel; None before one."""
        total = int(self._rooms.sum())
        if total == 0:
            return None
        middle = int(np.searchsorted(np.cumsum(self._rooms), (total + 1) / 2))
        return -float(middle)
