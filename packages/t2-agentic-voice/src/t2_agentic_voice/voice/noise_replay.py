"""A recorded caller's track replayed through the speech detector under each server-side noise
arm (plan 017; the command is `uv run poe noise-replay`, scripts/noise_replay.py): offline,
Silero on the CPU, no model provider and nothing written.

- `caller_audio` reads the track: a recorded call's folder (its `caller.wav`,
  voice/session/recording.py) or any WAV of 16 kHz mono 16-bit PCM, refusing anything else.
- `replay` feeds it, in order and in the transport's `PIECE_S` pieces, to a fresh detector
  for each arm of `ARMS`: the detector itself for `off`, as a call with every switch off hears;
  for the others the detector as a call builds it (voice/noise.py's `noise_detector`) with the
  arm's switches on. Each stretch of speech runs from the detector's start to its stop, as the
  call's `VADProcessor` announces them (so a start is `start_secs` after the speech began);
  one still open at the track's end stops there. An arm with Nearfield feeds each piece to a
  fresh `NearTap` first, as a call's step does, and gives the detector what the call would
  (D-161); it needs the library's `nearfield` extra (InvalidRequestError without it), and its
  stretches are 48 ms late, as a call's are.
"""

from __future__ import annotations

import wave
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pipecat.audio.vad.vad_analyzer import VADState
from pydantic import BaseModel, ConfigDict

from t2_agentic_voice.core.errors import InvalidRequestError
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise import noise_detector
from t2_agentic_voice.voice.noise_near import NearModel, NearTap, load_model, nearfield_installed
from t2_agentic_voice.voice.session.recording import CALLER_TRACK
from t2_agentic_voice.voice.turns import speech_detector

if TYPE_CHECKING:
    from pipecat.audio.vad.vad_analyzer import VADAnalyzer

# The server-side arms, each its switches joined by "+": the gate, the cleaner on the detector's
# audio alone, the strict detector and Nearfield.
ARMS: Final = (
    "off",
    "gate",
    "cleaner",
    "strict",
    "gate+cleaner",
    "gate+strict",
    "gate+cleaner+strict",
    "nearfield",
    "gate+nearfield",
)
# The track's rate, and the piece the transport hands the pipeline, in seconds.
RATE: Final = 16_000
PIECE_S: Final = 0.02


class Speech(BaseModel):
    """One stretch of speech the detector announced, in seconds from the track's start."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start_s: float
    end_s: float


class ArmReplay(BaseModel):
    """One arm's stretches of speech over the track, in order."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    arm: str
    speech: tuple[Speech, ...]

    def starts(self, before_s: float | None = None) -> int:
        """How many stretches started, before `before_s` when given."""
        return sum(before_s is None or s.start_s < before_s for s in self.speech)

    def speech_s(self, before_s: float | None = None) -> float:
        """The seconds of speech, of those before `before_s` when given."""
        ends = [s.end_s if before_s is None else min(s.end_s, before_s) for s in self.speech]
        return sum(max(0.0, end - s.start_s) for s, end in zip(self.speech, ends, strict=True))


def arm_switches(arm: str, noise: NoiseSettings) -> NoiseSettings:
    """`noise` with `arm`'s switches on and the others off (its gate's numbers kept)."""
    parts = set(arm.split("+"))
    return noise.model_copy(
        update={
            "gate": "gate" in parts,
            "cleaner": "detector" if "cleaner" in parts else "off",
            "strict_detector": "strict" in parts,
            "nearfield": "nearfield" in parts,
        }
    )


def caller_audio(path: Path) -> bytes:
    """The caller's track at `path` (a recorded call's folder or a WAV) as mono PCM16 at
    `RATE`; InvalidRequestError when it is missing or not 16 kHz mono 16-bit PCM."""
    track = path / CALLER_TRACK if path.is_dir() else path
    try:
        with wave.open(str(track), "rb") as wav:
            shape = (wav.getframerate(), wav.getnchannels(), wav.getsampwidth())
            if shape != (RATE, 1, 2) or wav.getcomptype() != "NONE":
                raise InvalidRequestError("The track is not 16 kHz mono 16-bit PCM.")
            return wav.readframes(wav.getnframes())
    except (OSError, EOFError, wave.Error) as error:
        raise InvalidRequestError("The track could not be read as a WAV file.") from error


async def replay(
    pcm16: bytes,
    *,
    arms: Sequence[str] = ARMS,
    turns: TurnSettings,
    noise: NoiseSettings,
    detector: Callable[[], VADAnalyzer] | None = None,
    near_model: Callable[[], NearModel] = load_model,
) -> list[ArmReplay]:
    """Each of `arms` over the track `pcm16`, with the `turns` settings and `noise`'s gate
    numbers, each on a fresh detector from `detector` (Silero with the `turns` settings unless
    given) and, for an arm with Nearfield, a fresh Nearfield with its model from `near_model`;
    InvalidRequestError when an arm needs Nearfield and the extra is not installed."""
    if any("nearfield" in arm.split("+") for arm in arms) and not nearfield_installed():
        raise InvalidRequestError(
            "Nearfield is not installed: install the library's nearfield extra."
        )
    found = []
    for arm in arms:
        inner = (detector or (lambda: speech_detector(turns)))()
        switches = arm_switches(arm, noise)
        near = NearTap(near_model) if arm != "off" and switches.nearfield else None
        hearing = inner if arm == "off" else noise_detector(inner, switches, turns, near=near)
        found.append(ArmReplay(arm=arm, speech=await _speech(hearing, pcm16, near)))
    return found


async def _speech(
    detector: VADAnalyzer, pcm16: bytes, near: NearTap | None = None
) -> tuple[Speech, ...]:
    """The stretches of speech `detector` announces over `pcm16`, fed in pieces in order, each
    through `near` first when given."""
    detector.set_sample_rate(RATE)
    feeding = near if near is not None and near.start(RATE) else None
    piece = round(PIECE_S * RATE) * 2
    found: list[Speech] = []
    started: float | None = None
    try:
        for at in range(0, len(pcm16), piece):
            heard = pcm16[at : at + piece]
            if feeding is not None:
                heard = feeding.feed(heard)
            state = await detector.analyze_audio(heard)
            now = min(at + piece, len(pcm16)) / 2 / RATE
            if state == VADState.SPEAKING and started is None:
                started = now
            elif state == VADState.QUIET and started is not None:
                found.append(Speech(start_s=started, end_s=now))
                started = None
        if started is not None:
            found.append(Speech(start_s=started, end_s=len(pcm16) / 2 / RATE))
    finally:
        await detector.cleanup()  # type: ignore[no-untyped-call]  # Pipecat 1.15.0's, unannotated
    return tuple(found)
