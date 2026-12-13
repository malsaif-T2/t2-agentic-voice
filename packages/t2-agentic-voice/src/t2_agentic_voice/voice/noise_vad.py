"""The call's speech detector in a noisy room (plan 017; voice/noise.py's `noise_detector` builds
it): Silero, or a test's analyzer, wrapped by the level gate (voice/noise_gate.py), the
steady-noise cleaner on the detector's audio alone (voice/noise_clean.py), the call's Nearfield
(voice/noise_near.py's `NearTap`) and the strict detector's values, as the call's `noise`
switches say.

`RoomDetector` is a Pipecat `VADAnalyzer` of its own, with the `turns` settings' parameters
(under `strict_detector`, the confidence and the floor raised to `STRICT_CONFIDENCE` and
`STRICT_MIN_VOLUME`, never lowered), and Pipecat's own state machine over its frames:

- under `nearfield`, the step after the caller's tap has given each piece to the call's
  `NearTap` before this one is given it (D-161), so the inner analyzer hears Nearfield's output,
  48 ms late, as the whole call does; Pipecat's volume floor and the gate hear each frame as it
  came, taken from the tap, delayed alike, since the filter lowers the caller's own level too
  (read filtered, the floor let a start through about 0.14 s late, and the gate lost two of the
  caller's phrases, over the owner's tries); and the gate does not decide while Nearfield runs
  (it refused quiet phrases of the caller's that Nearfield kept, and took none of the
  colleague's that Nearfield let by), though it still hears every frame for the summary's
  levels. A call where Nearfield cannot run (the tap's `running`
  false) is heard as it came;
- under `cleaner = "detector"` the detector's audio is cleaned next (Nearfield's output, under
  `nearfield`); under `all` the step after the caller's tap has cleaned it already;
- each frame goes to the inner analyzer, always, so its model's state follows the audio without
  a gap. Pipecat 1.15.0's Silero resets its model only while its own state is quiet, read from
  its `_vad_state`, so the wrapper gives it its own state first and it resets as it would alone;
- under `gate` (without Nearfield running), a frame the gate refuses has a confidence of 0; the
  gate hears every frame, on or off, for the summary's levels.

It runs on Pipecat 1.15.0's `_run_analyzer`, which `analyze_audio` calls on the analyzer's own
thread. At the call's end the pipeline cleans its processors up, whether it ended or was
cancelled, and the `VADProcessor`'s `VADController` cleans its analyzer up: then the wrapper
cleans the inner one up and logs `noise_summary` once (`NoiseSummary`, numbers and switches,
no audio and no words).
"""

from __future__ import annotations

import numpy as np
from pipecat.audio.vad.vad_analyzer import VADAnalyzer, VADState
from pydantic import BaseModel, ConfigDict

from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.noise import (
    STRICT_CONFIDENCE,
    STRICT_MIN_VOLUME,
    Cleaner,
    NoiseSettings,
)
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise_clean import SteadyNoiseCleaner
from t2_agentic_voice.voice.noise_gate import LevelGate
from t2_agentic_voice.voice.noise_near import NearTap
from t2_agentic_voice.voice.turns import vad_params

log = get_logger(__name__)

_HEARING = (VADState.SPEAKING, VADState.STOPPING)


class NoiseSummary(BaseModel):
    """One call's detector at its end: the seconds of audio it heard, the starts of speech it
    announced, the seconds the gate refused that the inner analyzer called speech, the room's
    median level and the caller's last level (dBFS, None when not known), and the switches
    (`nearfield` true when Nearfield ran for the call; the gate does not decide then)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    call_id: str | None = None
    heard_s: float
    speech_starts: int
    refused_speech_s: float
    room_db: float | None
    caller_db: float | None
    gate: bool
    cleaner: Cleaner
    strict_detector: bool
    nearfield: bool


class RoomDetector(VADAnalyzer):
    """`inner` under the call's `noise` switches, with the `turns` settings' parameters; its
    summary names `call_id` when given; under `nearfield`, `near` is the call's Nearfield (none:
    the call is heard as it came)."""

    def __init__(
        self,
        inner: VADAnalyzer,
        noise: NoiseSettings,
        turns: TurnSettings,
        *,
        call_id: str | None = None,
        near: NearTap | None = None,
    ) -> None:
        params = vad_params(turns)
        if noise.strict_detector:
            raised = {
                "confidence": max(params.confidence, STRICT_CONFIDENCE),
                "min_volume": max(params.min_volume, STRICT_MIN_VOLUME),
            }
            params = params.model_copy(update=raised)
        super().__init__(params=params)
        self.inner = inner
        self.noise = noise
        self.gate: LevelGate | None = None
        self._call_id = call_id
        self._cleaner: SteadyNoiseCleaner | None = None
        self._near = near if noise.nearfield else None
        # What the gate and the volume floor hear, frame by frame, while Nearfield runs: the
        # audio as it came, kept aside, and the frame of it in hand.
        self._gate_audio = bytearray()
        self._heard: bytes | None = None
        self._frames = self._refused = self._starts = 0
        self._settled = VADState.QUIET
        self._summarized = False

    def num_frames_required(self) -> int:
        """The inner analyzer's frame, in samples."""
        return self.inner.num_frames_required()

    def set_sample_rate(self, sample_rate: int) -> None:
        """The inner analyzer's rate first (Silero sets its model up there), then this one's;
        the gate and the cleaner are built for it."""
        self.inner.set_sample_rate(sample_rate)
        rate = self.inner.sample_rate
        super().set_sample_rate(rate)
        self.gate = LevelGate(
            self.num_frames_required() / rate,
            above_room_db=self.noise.gate_above_room_db,
            below_caller_db=self.noise.gate_below_caller_db,
        )
        self._cleaner = SteadyNoiseCleaner(rate) if self.noise.cleaner == "detector" else None

    def nearfield(self) -> bool:
        """Whether the call's Nearfield runs (decided at its first audio, by the step)."""
        return self._near is not None and self._near.running is True

    def _run_analyzer(self, buffer: bytes) -> VADState:
        """Pipecat's state machine over `buffer` (under Nearfield, its output, the audio as it
        came taken aside for the gate and the floor), cleaned first under `cleaner =
        "detector"`; each start of speech counted as the `VADController` announces it."""
        near = self._near
        if near is not None and near.running is True:
            self._gate_audio += near.take(len(buffer))
        if self._cleaner is not None:
            buffer = self._cleaner.clean(buffer)
        state = super()._run_analyzer(buffer)
        if state in (VADState.QUIET, VADState.SPEAKING):
            self._starts += state == VADState.SPEAKING and self._settled == VADState.QUIET
            self._settled = state
        return state

    def voice_confidence(self, buffer: bytes) -> float:
        """The inner analyzer's confidence in one frame, 0 when the gate decides and refuses it;
        under Nearfield the gate hears the same frame as it came, and does not decide."""
        heard = buffer
        near = self.nearfield()
        if near:  # Pipecat takes frames of one size, in order, as given
            heard = bytes(self._gate_audio[: len(buffer)])
            del self._gate_audio[: len(buffer)]
        self._heard = heard
        self.inner._vad_state = self._vad_state  # Silero's reset waits for its own quiet
        # Silero gives a one-element array: its item is the confidence
        confidence = float(np.asarray(self.inner.voice_confidence(buffer)).item())
        self._frames += 1
        if self.gate is None:
            return confidence
        speech = confidence >= self.params.confidence
        passed = self.gate.hear(heard, speech=speech, speaking=self._vad_state in _HEARING)
        if passed or not self.noise.gate or near:
            return confidence
        self._refused += speech
        return 0.0

    def _get_smoothed_volume(self, audio: bytes) -> float:
        """Pipecat's volume floor, on the frame as it came under Nearfield: Pipecat 1.15.0's
        `_run_analyzer` asks it right after `voice_confidence` for the same frame."""
        if self.nearfield() and self._heard is not None:
            audio = self._heard
        return super()._get_smoothed_volume(audio)

    def summary(self) -> NoiseSummary:
        """What the detector heard so far, and its switches."""
        frame_s = self.num_frames_required() / self.sample_rate if self.sample_rate else 0.0
        caller = None if self.gate is None else self.gate.caller_db
        return NoiseSummary(
            call_id=self._call_id,
            heard_s=round(self._frames * frame_s, 1),
            speech_starts=self._starts,
            refused_speech_s=round(self._refused * frame_s, 1),
            room_db=None if self.gate is None else self.gate.room_median_db(),
            caller_db=None if caller is None else round(caller, 1),
            gate=self.noise.gate,
            cleaner=self.noise.cleaner,
            strict_detector=self.noise.strict_detector,
            nearfield=self.nearfield(),
        )

    async def cleanup(self) -> None:
        """Pipecat's cleanup of this analyzer and the inner one, then the summary, once."""
        await super().cleanup()  # type: ignore[no-untyped-call]  # Pipecat 1.15.0's, unannotated
        await self.inner.cleanup()  # type: ignore[no-untyped-call]
        if not self._summarized:
            self._summarized = True
            log.info("noise_summary", **self.summary().model_dump(exclude_none=True))
