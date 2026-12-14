"""What the Nearfield tests share (plan 017, D-160, D-161; voice/noise_near.py and voice/noise.py's
`NearfieldStep`): the volume floor off (`TURNS`), the real model's delay (`DELAY`), a stand-in
for the model (`Held`, which counts its restarts), and audio as late as the model gives it
(`late`) or as numbers (`samples`)."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from t2_agentic_voice.core.settings.turns import TurnSettings

# The volume floor off, so the fake detector's level alone decides.
TURNS = TurnSettings(vad_min_volume=0.0)
# The real model's delay ("fast"), in samples.
DELAY = 768


class Held:
    """A stand-in for Nearfield's model: what it was given, times `gain`, holding back its last
    `hold` samples (less than its delay, as the real model does)."""

    def __init__(self, gain: float = 1.0, *, hold: int = 700) -> None:
        self.latency_samples = DELAY
        self.gain, self.hold = gain, hold
        self._pending: NDArray[np.float32] = np.zeros(0, np.float32)
        self.resets = 0

    def reset(self) -> None:
        self._pending, self.resets = np.zeros(0, np.float32), self.resets + 1

    def process(self, audio: NDArray[np.float32]) -> NDArray[np.float32]:
        self._pending = np.concatenate([self._pending, audio])
        ready = max(0, len(self._pending) - self.hold)
        out, self._pending = self._pending[:ready], self._pending[ready:]
        return out * np.float32(self.gain)


def late(pcm16: bytes) -> bytes:
    """`pcm16` as late as the model gives it, as long."""
    return (bytes(DELAY * 2) + pcm16)[: len(pcm16)]


def samples(pcm16: bytes) -> NDArray[np.float64]:
    """`pcm16`'s samples as numbers."""
    return np.frombuffer(pcm16, np.int16).astype(np.float64)
