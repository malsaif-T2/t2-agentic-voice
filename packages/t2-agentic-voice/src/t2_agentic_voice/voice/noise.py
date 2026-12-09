"""A call's noisy-room steps (plan 017; core/settings/noise.py), as voice/pipeline.py builds them
from the call's `noise` group:

- `noise_detector`: the call's speech detector, wrapped by the level gate, the cleaner on its
  audio alone and the strict detector's values, as the switches say; the detector itself, with
  all of them off.
- `noise_cleaner`: the step after the caller's tap that cleans all the audio the call hears
  (`cleaner = "all"`); none otherwise. The tap stays before it, so a recorded call keeps the
  browser's audio and can be replayed through every arm.

For now both return today's detector and no step (plan 017 fills them).
"""

from __future__ import annotations

from pipecat.audio.vad.vad_analyzer import VADAnalyzer
from pipecat.processors.frame_processor import FrameProcessor

from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings


def noise_detector(detector: VADAnalyzer, noise: NoiseSettings, turns: TurnSettings) -> VADAnalyzer:
    """The call's speech detector for its `noise` switches and `turns` settings."""
    return detector


def noise_cleaner(noise: NoiseSettings) -> list[FrameProcessor]:
    """The step that cleans all the call's audio, when `noise.cleaner` is `all`; else none."""
    return []
