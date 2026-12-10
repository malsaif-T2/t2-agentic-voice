"""Nearfield on the speech detector's audio (plan 017, D-160; core/settings/noise.py's
`nearfield`): Ground State Foundry's Nearfield v2.3.1 (Apache-2.0), one small recurrent network
on onnxruntime that keeps the voice nearest the microphone and turns down noise and voices
farther away. It comes with the library's `nearfield` extra; only this module loads it, by its
literal name (harness.toml's owner rule). voice/noise_vad.py's `RoomDetector` runs it on the
detector's audio alone: speech-to-text, Smart Turn and the call's recording hear the caller's
audio as it came.

- `nearfield_installed` says whether the extra is installed.
- `NearVoice.filter` takes PCM16 at `NEARFIELD_RATE` in pieces of any size and gives back as
  many samples as it is given, `delay` samples late (the model's own delay, 48 ms for its
  `MODEL`: it starts with that many zeros), together with the audio as it came delayed alike,
  so the level gate can hear each frame as it was before the filter while the detector hears
  it after.

The model runs with no post-processing of its own (`POST`): over the owner's tries of
2026-12-10, replayed, that kept every phrase of the caller's and the fewest of the colleague's
(plan 017's progress log); its levelling would raise what is left of a farther voice. One model
per call, about a fifth of a core on the owner's laptop, made on the detector's own thread at
the call's first audio (about 50 ms).
"""

from __future__ import annotations

import importlib
import importlib.util
from typing import Final, Protocol

import numpy as np
from numpy.typing import NDArray

# The only rate the model takes, its model ("fast": 48 ms of delay, the most of the colleague
# removed in the replay) and its post-processing (none).
NEARFIELD_RATE: Final = 16_000
MODEL: Final = "fast"
POST: Final = "none"
# PCM16's full scale.
_SCALE: Final = 32768.0


class NearModel(Protocol):
    """The part of Nearfield's streaming model used here (a test's stand-in has it too)."""

    latency_samples: int

    def process(self, audio: NDArray[np.float32]) -> NDArray[np.float32]:
        """The cleaned samples that are ready, for `audio` at 16 kHz in [-1, 1]."""
        ...


def nearfield_installed() -> bool:
    """Whether the library's `nearfield` extra is installed."""
    return importlib.util.find_spec("nearfield") is not None


def load_model() -> NearModel:
    """A new streaming Nearfield model, `MODEL` with `POST`, from the installed extra."""
    nearfield = importlib.import_module("nearfield")
    model: NearModel = nearfield.Nearfield(model=MODEL, post=POST)
    return model


class NearVoice:
    """One call's Nearfield on the detector's audio (the module's docstring)."""

    def __init__(self, model: NearModel) -> None:
        self.delay = int(model.latency_samples)
        self._model = model
        self._filtered: NDArray[np.float32] = np.zeros(self.delay, np.float32)
        self._original: NDArray[np.int16] = np.zeros(self.delay, np.int16)

    def filter(self, pcm16: bytes) -> tuple[bytes, bytes]:
        """`pcm16` filtered, and as it came, each as long as `pcm16` and `delay` samples late."""
        samples = np.frombuffer(pcm16, dtype=np.int16)
        cleaned = self._model.process(samples.astype(np.float32) / _SCALE)
        self._filtered = np.concatenate([self._filtered, cleaned.astype(np.float32)])
        self._original = np.concatenate([self._original, samples])
        filtered, self._filtered = _take(self._filtered, len(samples))
        original, self._original = _take(self._original, len(samples))
        pcm = np.clip(np.round(filtered * _SCALE), -_SCALE, _SCALE - 1).astype(np.int16)
        return pcm.tobytes(), original.tobytes()


def _take[T: np.generic](queue: NDArray[T], count: int) -> tuple[NDArray[T], NDArray[T]]:
    """The first `count` samples of `queue` and the rest. The model gives at least as many
    samples as it was given, less its delay, so the queue never runs short; were it to, the
    missing end is silence, so the length still holds."""
    head, rest = queue[:count], queue[count:]
    if len(head) < count:
        head = np.concatenate([head, np.zeros(count - len(head), queue.dtype)])
    return head, rest
