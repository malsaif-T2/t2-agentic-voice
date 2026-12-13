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
from concurrent.futures import ThreadPoolExecutor

from pipecat.audio.vad.vad_analyzer import VADAnalyzer
from pipecat.frames.frames import Frame, InputAudioRawFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise_clean import SteadyNoiseCleaner
from t2_agentic_voice.voice.noise_near import NEARFIELD_RATE, NearTap
from t2_agentic_voice.voice.noise_vad import RoomDetector

log = get_logger(__name__)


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


def noise_steps(noise: NoiseSettings, near: NearTap | None = None) -> list[FrameProcessor]:
    """The steps after the caller's tap, in order: the cleaner's when `noise.cleaner` is `all`,
    then Nearfield's when the call has one (`near`)."""
    steps: list[FrameProcessor] = [CleanerStep()] if noise.cleaner == "all" else []
    if near is not None:
        steps.append(NearfieldStep(near))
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


class NearfieldStep(FrameProcessor):
    """After the caller's tap (and the cleaner's step): each piece of the caller's audio fed to
    the call's Nearfield (`tap`, D-161) on a thread of the step's own, so the call's loop never
    waits on the model, and its audio replaced in place by what the tap gives back (Nearfield's
    output, as long and 48 ms late), every other field kept; every other frame passed on as it
    came. The tap decides at the first piece whether it can run (16 kHz, one channel, the extra
    installed); when it cannot, or for a piece of another rate or more channels than that, the
    audio passes as it came."""

    def __init__(self, tap: NearTap) -> None:
        super().__init__(name="t2v-nearfield")
        self.tap = tap
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="t2v-nearfield")

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, InputAudioRawFrame) and direction == FrameDirection.DOWNSTREAM:
            await self._filter(frame)
        await self.push_frame(frame, direction)

    async def _filter(self, frame: InputAudioRawFrame) -> None:
        if not self.tap.start(frame.sample_rate, frame.num_channels):
            return
        if frame.sample_rate != NEARFIELD_RATE or frame.num_channels != 1:
            return
        loop = asyncio.get_running_loop()
        frame.audio = await loop.run_in_executor(self._thread, self.tap.feed, frame.audio)

    async def cleanup(self) -> None:
        """Pipecat's cleanup, then the step's thread let go (a piece in hand finishes)."""
        await super().cleanup()  # type: ignore[no-untyped-call]  # Pipecat 1.15.0's, unannotated
        self._thread.shutdown(wait=False, cancel_futures=True)
