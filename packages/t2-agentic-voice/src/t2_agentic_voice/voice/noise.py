"""A call's noisy-room steps (plan 017; core/settings/noise.py), as voice/pipeline.py builds them
from the call's `noise` group:

- `near_tap`: under `nearfield`, the call's Nearfield (voice/noise_near.py's `NearTap`, D-161),
  shared by its step and its speech detector; none otherwise.
- `noise_detector`: the call's speech detector wrapped (voice/noise_vad.py's `RoomDetector`) by
  the level gate, the cleaner on its audio alone, the call's Nearfield and the strict detector's
  values, as the switches say; the detector itself, the same object, with all four off.
- `noise_steps`: the steps after the caller's tap, in order: under `cleaner = "all"`,
  `CleanerStep`, which cleans all the audio the call hears (the detector, Smart Turn and
  speech-to-text); then, with a Nearfield, `NearfieldStep`, through which they all hear
  Nearfield's output. The tap
  stays before them, so a recorded call keeps the browser's audio and can be replayed through
  every arm (voice/noise_replay.py).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Final

from pipecat.audio.vad.vad_analyzer import VADAnalyzer
from pipecat.frames.frames import Frame, InputAudioRawFrame, SystemFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from t2_agentic_voice.core.events import NearfieldStopReason
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise_clean import SteadyNoiseCleaner
from t2_agentic_voice.voice.noise_near import NEARFIELD_RATE, NearTap
from t2_agentic_voice.voice.noise_vad import RoomDetector

log = get_logger(__name__)

# What the call is told when its Nearfield stops: why, and how long the piece waited (ms).
NearfieldStops = Callable[[NearfieldStopReason, int | None], None]

# The most the caller's audio may wait on Nearfield, at the step, before the call goes on
# without it: a model on a busy server that falls behind would make every reply as late as the
# audio it waited for, and the wait would only grow (the owner's calls of 2026-12-13).
NEARFIELD_LATE_S: Final = 0.3


def near_tap(noise: NoiseSettings, *, call_id: str | None = None) -> NearTap | None:
    """The call's Nearfield under `noise.nearfield` (its log naming `call_id`); else none."""
    return NearTap(call_id=call_id) if noise.nearfield else None


def noise_detector(
    detector: VADAnalyzer,
    noise: NoiseSettings,
    turns: TurnSettings,
    *,
    call_id: str | None = None,
    near: NearTap | None = None,
) -> VADAnalyzer:
    """The call's speech detector for its `noise` switches and `turns` settings, hearing the
    call's Nearfield `near` under `nearfield`; its summary at the call's end names `call_id`
    when given."""
    wrapped = noise.gate or noise.cleaner == "detector" or noise.nearfield or noise.strict_detector
    if not wrapped:
        return detector
    return RoomDetector(detector, noise, turns, call_id=call_id, near=near)


def noise_steps(
    noise: NoiseSettings, near: NearTap | None = None, *, stopped: NearfieldStops | None = None
) -> list[FrameProcessor]:
    """The steps after the caller's tap, in order: the cleaner's when `noise.cleaner` is `all`,
    then Nearfield's when the call has one (`near`), telling `stopped` should it stop."""
    steps: list[FrameProcessor] = [CleanerStep()] if noise.cleaner == "all" else []
    if near is not None:
        steps.append(NearfieldStep(near, stopped=stopped))
    return steps


class CleanerStep(FrameProcessor):
    """After the caller's tap: each piece of the caller's audio cleaned in place, as Pipecat's
    own input filters do it, its rate, channels, length and every other field kept; every other
    frame passed on as it came. Audio of more than one channel passes as it is, logged once."""

    def __init__(self) -> None:
        super().__init__(name="t2v-noise-cleaner")
        self._cleaner: SteadyNoiseCleaner | None = None
        self._told = False

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, InputAudioRawFrame) and direction == FrameDirection.DOWNSTREAM:
            self._clean(frame)
        await self.push_frame(frame, direction)

    def _clean(self, frame: InputAudioRawFrame) -> None:
        if frame.num_channels != 1:
            if not self._told:
                self._told = True
                log.warning("noise_cleaner_passed", channels=frame.num_channels)
            return
        if self._cleaner is None or self._cleaner.sample_rate != frame.sample_rate:
            self._cleaner = SteadyNoiseCleaner(frame.sample_rate)
        frame.audio = self._cleaner.clean(frame.audio)


@dataclass
class _Leaving:
    """A frame on its way out of `NearfieldStep`, in its turn: Nearfield's work on it (`job`,
    for the caller's audio it filters), when it came (`time.perf_counter`, finer than the loop's
    clock on Windows), and whether the
    audio it goes with is kept for the detector (`kept`)."""

    frame: Frame
    job: asyncio.Future[tuple[bytes, bytes]] | None = None
    came: float = 0.0
    kept: bool = False


class NearfieldStep(FrameProcessor):
    """After the caller's tap (and the cleaner's step): each piece of the caller's audio filtered
    by the call's Nearfield (`tap`, D-161) on a thread of the step's own, and its audio replaced
    in place by Nearfield's output (as long, and 48 ms late), every other field kept.

    The call never waits on the model: a piece is handed to the thread as it comes and the next
    one taken at once, and the frames leave in the order they came, a frame other than audio
    after the audio before it (a system frame at once, as Pipecat has them). A piece that waits
    on Nearfield longer than `NEARFIELD_LATE_S` stops it for the rest of the call, logged once
    as `noise_nearfield_stopped`, and told to `stopped` (the call's `NearfieldStopped` event, which
    the test console flags): the pieces still waiting and every one after go on as they came.
    So do the pieces that come while the model is being made, at the call's first audio. At the
    call's end the step logs `noise_nearfield_waited`: the pieces Nearfield filtered, the longest
    one waited on it, and whether it stopped.

    The tap decides at the first piece whether Nearfield can run (16 kHz, one channel, the extra
    installed); when it cannot, every frame passes as it came. When it can, the tap keeps, for
    each piece let go, the audio the detector is to pair with it: the audio as it came, as late
    as Nearfield's output for a filtered piece, the piece itself for one let go as it came (a
    piece of another rate or more channels is let go so too)."""

    def __init__(self, tap: NearTap, *, stopped: NearfieldStops | None = None) -> None:
        super().__init__(name="t2v-nearfield")
        self.tap = tap
        self._stopped = stopped
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="t2v-nearfield")
        self._making: asyncio.Future[object] | None = None
        self._leaving: asyncio.Queue[_Leaving] = asyncio.Queue()
        self._waiting = 0  # frames handed to the sender, not let go yet
        self._sender: asyncio.Task[None] | None = None
        # Whether Nearfield stopped for the call (fell behind, or its model was not made).
        self.stopped = False
        self._pieces, self._longest = 0, 0.0  # the pieces filtered, the longest wait (s)

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        audio = isinstance(frame, InputAudioRawFrame)
        if direction != FrameDirection.DOWNSTREAM or (isinstance(frame, SystemFrame) and not audio):
            await self.push_frame(frame, direction)
            return
        leaving = self._filtered(frame) if isinstance(frame, InputAudioRawFrame) else None
        leaving = leaving or _Leaving(frame)
        if leaving.job is None and self._waiting == 0:
            await self._let_go(leaving)
            return
        if self._sender is None:
            self._sender = self.create_task(self._send(), name="t2v-nearfield-sender")
        self._waiting += 1
        self._leaving.put_nowait(leaving)

    def _filtered(self, frame: InputAudioRawFrame) -> _Leaving | None:
        """The piece on its way out: handed to the thread when Nearfield runs and its model is
        made (the making begun at the first piece); None when Nearfield does not run."""
        if not self.tap.start(frame.sample_rate, frame.num_channels):
            return None
        if frame.sample_rate != NEARFIELD_RATE or frame.num_channels != 1:
            return _Leaving(frame, kept=True)
        loop = asyncio.get_running_loop()
        if self._making is None:
            self._making = loop.run_in_executor(self._thread, self.tap.make)
        making = self._making
        if making.done() and not making.cancelled() and making.exception() is not None:
            self._stop("model", None)
        if self.stopped or not self.tap.made:
            return _Leaving(frame, kept=True)
        job = loop.run_in_executor(self._thread, self.tap.filter, frame.audio)
        return _Leaving(frame, job, time.perf_counter(), kept=True)

    async def _send(self) -> None:
        """Lets the frames handed to it go, in their turn, each piece once Nearfield is done."""
        while True:
            leaving = await self._leaving.get()
            await self._let_go(leaving)
            self._waiting -= 1

    async def _let_go(self, leaving: _Leaving) -> None:
        frame, job = leaving.frame, leaving.job
        if job is not None and not self.stopped and isinstance(frame, InputAudioRawFrame):
            filtered, original = await job
            late = time.perf_counter() - leaving.came
            self._pieces, self._longest = self._pieces + 1, max(self._longest, late)
            if late > NEARFIELD_LATE_S:
                self._stop("behind", late)
            frame.audio = filtered
            self.tap.keep(original)
        elif leaving.kept and isinstance(frame, InputAudioRawFrame):
            if job is not None:
                job.cancel()  # Nearfield stopped: one not begun is never run
            self.tap.keep(frame.audio)
        await self.push_frame(frame, FrameDirection.DOWNSTREAM)

    def _stop(self, reason: NearfieldStopReason, late: float | None) -> None:
        if not self.stopped:
            self.stopped = True
            late_ms = None if late is None else round(late * 1000)
            log.warning(
                "noise_nearfield_stopped", call_id=self.tap.call_id, reason=reason, late_ms=late_ms
            )
            if self._stopped is not None:
                self._stopped(reason, late_ms)

    async def cleanup(self) -> None:
        """Pipecat's cleanup, then the step's sender stopped and its thread let go (a piece in
        hand finishes), and what Nearfield's pieces waited logged."""
        await super().cleanup()  # type: ignore[no-untyped-call]  # Pipecat 1.15.0's, unannotated
        if self._sender is not None:
            await self.cancel_task(self._sender)
        self._thread.shutdown(wait=False, cancel_futures=True)
        if self.tap.running:
            log.info(
                "noise_nearfield_waited",
                call_id=self.tap.call_id,
                pieces=self._pieces,
                longest_ms=round(self._longest * 1000),
                stopped=self.stopped,
            )
