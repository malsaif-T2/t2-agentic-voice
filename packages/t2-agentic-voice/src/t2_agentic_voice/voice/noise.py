"""A call's noisy-room steps (plan 017; core/settings/noise.py), as voice/pipeline.py builds them
from the call's `noise` group:

- `noise_detector`: the call's speech detector wrapped (voice/noise_vad.py's `RoomDetector`) by
  the level gate, the cleaner on its audio alone, Nearfield and the strict detector's values, as
  the switches say; the detector itself, the same object, with all four off.
- `noise_cleaner`: under `cleaner = "all"`, `CleanerStep`, the step after the caller's tap that
  cleans all the audio the call hears (the detector, Smart Turn and speech-to-text); none
  otherwise. The tap stays before it, so a recorded call keeps the browser's audio and can be
  replayed through every arm (voice/noise_replay.py).
"""

from __future__ import annotations

from pipecat.audio.vad.vad_analyzer import VADAnalyzer
from pipecat.frames.frames import Frame, InputAudioRawFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise_clean import SteadyNoiseCleaner
from t2_agentic_voice.voice.noise_vad import RoomDetector

log = get_logger(__name__)


def noise_detector(
    detector: VADAnalyzer,
    noise: NoiseSettings,
    turns: TurnSettings,
    *,
    call_id: str | None = None,
) -> VADAnalyzer:
    """The call's speech detector for its `noise` switches and `turns` settings; its summary at
    the call's end names `call_id` when given."""
    wrapped = noise.gate or noise.cleaner == "detector" or noise.nearfield or noise.strict_detector
    if not wrapped:
        return detector
    return RoomDetector(detector, noise, turns, call_id=call_id)


def noise_cleaner(noise: NoiseSettings) -> list[FrameProcessor]:
    """The step that cleans all the call's audio, when `noise.cleaner` is `all`; else none."""
    return [CleanerStep()] if noise.cleaner == "all" else []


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
