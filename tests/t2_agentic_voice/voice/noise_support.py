"""What the noisy-room tests share (plan 017; voice/noise*.py): audio at a level and a fake
speech detector.

- `noise_at`, `sine_at`, `silence`: mono PCM16 at 16 kHz, white noise or a tone at an RMS level
  in dBFS, or digital silence;
- `LoudVAD`: a Pipecat `VADAnalyzer` that calls any 32 ms frame louder than `above_db` speech
  (confidence 1.0) and keeps what it was given: each frame, its state as each came, its rates,
  and whether it was cleaned up;
- `states_of`: a detector's state after each 20 ms piece of some audio, through Pipecat's own
  `analyze_audio`.

It imports Pipecat at its top, after switching its loguru namespace off (`quiet_pipecat`).
"""

from __future__ import annotations

import numpy as np

from tests.t2_agentic_voice.fakes import quiet_pipecat

quiet_pipecat()

from pipecat.audio.vad.vad_analyzer import (  # noqa: E402 - after quiet_pipecat()
    VADAnalyzer,
    VADParams,
)
from pipecat.audio.vad.vad_analyzer import (  # noqa: E402 - after quiet_pipecat()
    VADState as VADState,  # the tests take it from here
)

RATE = 16_000
FRAME = 512  # Silero's frame at 16 kHz, in samples
PIECE = 320  # the transport's 20 ms piece, in samples


def _pcm16(samples: np.ndarray) -> bytes:
    return np.clip(np.round(samples * 32768.0), -32768, 32767).astype(np.int16).tobytes()


def noise_at(level_db: float, seconds: float, *, seed: int = 0) -> bytes:
    """`seconds` of white noise at an RMS of `level_db` dBFS."""
    noise = np.random.default_rng(seed).normal(0.0, 1.0, round(seconds * RATE))
    return _pcm16(noise / np.sqrt(np.mean(noise * noise)) * 10 ** (level_db / 20))


def sine_at(level_db: float, seconds: float, hz: float = 440.0) -> bytes:
    """`seconds` of a tone at an RMS of `level_db` dBFS."""
    t = np.arange(round(seconds * RATE)) / RATE
    return _pcm16(np.sqrt(2) * 10 ** (level_db / 20) * np.sin(2 * np.pi * hz * t))


def silence(seconds: float) -> bytes:
    """`seconds` of digital silence."""
    return bytes(round(seconds * RATE) * 2)


def level(pcm16: bytes) -> float:
    """The RMS level of `pcm16` in dBFS."""
    samples = np.frombuffer(pcm16, dtype=np.int16).astype(np.float64) / 32768.0
    return float(10 * np.log10(np.mean(samples * samples) + 1e-20))


class LoudVAD(VADAnalyzer):
    """Speech (1.0) in any frame louder than `above_db` dBFS, else none (0.0), with `params`."""

    def __init__(self, params: VADParams, *, above_db: float = -60.0) -> None:
        super().__init__(params=params)
        self.above_db = above_db
        self.heard: list[bytes] = []
        self.states: list[VADState] = []
        self.rates: list[int] = []
        self.cleaned_up = False

    def num_frames_required(self) -> int:
        return FRAME if self.sample_rate == RATE else FRAME // 2

    def set_sample_rate(self, sample_rate: int) -> None:
        self.rates.append(sample_rate)
        super().set_sample_rate(sample_rate)

    def voice_confidence(self, buffer: bytes) -> float:
        self.heard.append(buffer)
        self.states.append(self._vad_state)
        return 1.0 if level(buffer) > self.above_db else 0.0

    async def cleanup(self) -> None:
        self.cleaned_up = True
        await super().cleanup()  # type: ignore[no-untyped-call]


async def states_of(detector: VADAnalyzer, pcm16: bytes) -> list[VADState]:
    """`detector`'s state after each 20 ms piece of `pcm16`, fed in order."""
    piece = PIECE * 2
    return [await detector.analyze_audio(pcm16[i : i + piece]) for i in range(0, len(pcm16), piece)]
