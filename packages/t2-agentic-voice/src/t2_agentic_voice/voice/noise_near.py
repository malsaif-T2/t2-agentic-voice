"""Nearfield on the caller's audio (plan 017, D-160, D-161; core/settings/noise.py's `nearfield`):
Ground State Foundry's Nearfield v2.3.1 (Apache-2.0), one small recurrent network on onnxruntime
that keeps the voice nearest the microphone and turns down noise and voices farther away. It
comes with the library's `nearfield` extra; only this module loads it, by its literal name
(harness.toml's owner rule).

- `nearfield_installed` says whether the extra is installed.
- `NearVoice.filter` takes PCM16 at `NEARFIELD_RATE` in pieces of any size and gives back as
  many samples as it is given, `delay` samples late (the model's own delay, 48 ms for its
  `MODEL`: it starts with that many zeros), together with the audio as it came delayed alike;
  `NearVoice.pass_on` gives a piece back as it came, as late, without the model (a call's
  Nearfield catching up), and the next piece filtered starts the model afresh, the audio as it
  came bridging its delay, so the stream has no gap and no repeat.
- `NearTap` is one call's Nearfield, shared (D-161): voice/noise.py's `NearfieldStep` has it
  filter each piece of the caller's audio after the call's tap and gives the call its output in
  place of the piece, so the speech detector, speech-to-text and Smart Turn all hear the caller
  with the voices farther away turned down; for each piece the step lets go, filtered or not, it
  keeps the audio the detector is to pair with it (the audio as it came, as late as the piece),
  and the detector (voice/noise_vad.py's `RoomDetector`) takes that for its volume floor and the
  gate. The call's recording keeps the audio as it came (the tap is before). Nothing of the
  audio as it came is mixed back: the owner listened to the four tries' turns both ways
  (2026-12-13) and found Nearfield's output alone better than with it mixed back at -20 dB.

The model runs with no post-processing of its own (`POST`): over the owner's tries of
2026-12-10, replayed, that kept every phrase of the caller's and the fewest of the colleague's
(plan 017's progress log); its levelling would raise what is left of a farther voice. One model
per call, made at the call's first audio (about 75 ms) on the step's own thread; it takes from a
fifth to half of a core on the owner's laptop, as busy as the laptop is, nearly all of it in the
model's own run (2026-12-13).
"""

from __future__ import annotations

import importlib
import importlib.util
import threading
from collections.abc import Callable
from typing import Final, Protocol

import numpy as np
from numpy.typing import NDArray

from t2_agentic_voice.core.logging import get_logger

log = get_logger(__name__)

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

    def reset(self) -> None:
        """Starts the stream afresh, as when made."""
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
    """One stream through Nearfield's model (the module's docstring)."""

    def __init__(self, model: NearModel) -> None:
        self.delay = int(model.latency_samples)
        self._model = model
        self._filtered: NDArray[np.float32] = np.zeros(self.delay, np.float32)
        self._original: NDArray[np.int16] = np.zeros(self.delay, np.int16)
        self._afresh = False  # pieces were passed on: the next filtered starts the model afresh

    def filter(self, pcm16: bytes) -> tuple[bytes, bytes]:
        """`pcm16` filtered, and as it came, each as long as `pcm16` and `delay` samples late."""
        if self._afresh:
            # The model starts afresh; the `delay` samples not given back yet, as they came,
            # stand for what it would have given for them.
            self._afresh = False
            self._model.reset()
            self._filtered = self._original.astype(np.float32) / _SCALE
        samples = np.frombuffer(pcm16, dtype=np.int16)
        cleaned = self._model.process(samples.astype(np.float32) / _SCALE)
        self._filtered = np.concatenate([self._filtered, cleaned.astype(np.float32)])
        self._original = np.concatenate([self._original, samples])
        filtered, self._filtered = _take(self._filtered, len(samples))
        original, self._original = _take(self._original, len(samples))
        pcm = np.clip(np.round(filtered * _SCALE), -_SCALE, _SCALE - 1).astype(np.int16)
        return pcm.tobytes(), original.tobytes()

    def pass_on(self, pcm16: bytes) -> tuple[bytes, bytes]:
        """`pcm16` as it came, `delay` samples late, twice (what the call hears and what the
        detector pairs with it), without the model, which starts afresh at the next `filter`."""
        self._afresh = True
        self._original = np.concatenate([self._original, np.frombuffer(pcm16, dtype=np.int16)])
        original, self._original = _take(self._original, len(pcm16) // 2)
        return original.tobytes(), original.tobytes()


class NearTap:
    """One call's Nearfield, shared by the step that has it filter and the speech detector that
    takes from it (the module's docstring); its log names `call_id`, its model comes from
    `model`. The model is made and run on the step's thread, what the detector is to pair with
    each piece is kept on the call's loop and taken on the analyzer's thread, so that is behind
    a lock."""

    def __init__(
        self, model: Callable[[], NearModel] = load_model, *, call_id: str | None = None
    ) -> None:
        self._model = model
        self.call_id = call_id
        self._voice: NearVoice | None = None
        # Whether Nearfield runs for the call: None until its first audio decides.
        self.running: bool | None = None
        self._original = bytearray()
        self._lock = threading.Lock()

    def start(self, rate: int, channels: int = 1) -> bool:
        """Whether Nearfield runs for the call, decided once, at its first audio (`rate`,
        `channels`): at another rate than `NEARFIELD_RATE`, with more than one channel, or on a
        server without the `nearfield` extra, the call runs without it, logged with the reason."""
        if self.running is None:
            reason = None
            if channels != 1:
                reason = "channels"
            elif rate != NEARFIELD_RATE:
                reason = "rate"
            elif not nearfield_installed():
                reason = "not_installed"
            if reason is not None:
                log.warning(
                    "noise_nearfield_skipped", call_id=self.call_id, reason=reason, rate=rate
                )
            self.running = reason is None
        return self.running

    @property
    def made(self) -> bool:
        """Whether the call's model is made."""
        return self._voice is not None

    def make(self) -> NearVoice:
        """The call's stream through its model, the model made the first time."""
        if self._voice is None:
            self._voice = NearVoice(self._model())
        return self._voice

    def filter(self, pcm16: bytes) -> tuple[bytes, bytes]:
        """`pcm16` through Nearfield (`NearVoice.filter`): what the call hears, and the audio as
        it came, each as long as `pcm16` and the model's delay late."""
        return self.make().filter(pcm16)

    def pass_on(self, pcm16: bytes) -> tuple[bytes, bytes]:
        """`pcm16` as it came, as late, without the model (`NearVoice.pass_on`)."""
        return self.make().pass_on(pcm16)

    def keep(self, original: bytes) -> None:
        """What the detector is to pair with the next piece let go, after those before it."""
        with self._lock:
            self._original += original

    def feed(self, pcm16: bytes) -> bytes:
        """`pcm16` filtered, its audio as it came kept for the detector, in one go (a replay)."""
        filtered, original = self.filter(pcm16)
        self.keep(original)
        return filtered

    def take(self, size: int) -> bytes:
        """The next `size` bytes kept for the detector. In a call the step keeps a piece's before
        the detector is given the piece, so nothing is ever missing; were it to be, the missing
        end is silence, so the length still holds."""
        with self._lock:
            original = bytes(self._original[:size])
            del self._original[:size]
        return original.ljust(size, b"\0")


def _take[T: np.generic](queue: NDArray[T], count: int) -> tuple[NDArray[T], NDArray[T]]:
    """The first `count` samples of `queue` and the rest. The model gives at least as many
    samples as it was given, less its delay, so the queue never runs short; were it to, the
    missing end is silence, so the length still holds."""
    head, rest = queue[:count], queue[count:]
    if len(head) < count:
        head = np.concatenate([head, np.zeros(count - len(head), queue.dtype)])
    return head, rest
