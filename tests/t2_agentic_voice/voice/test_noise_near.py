"""Nearfield on the speech detector's audio (voice/noise_near.py, voice/noise_vad.py; plan 017,
D-160): both tracks keep their length and come out delayed alike, whatever the pieces; the
installed model never falls further behind than its delay; the detector and its volume floor
hear the filtered audio while the gate hears the audio as it came; the model is made once, at
the call's first audio; and a call at another rate, or a server without the extra, runs
without it, logged."""

from __future__ import annotations

import asyncio
import logging

import numpy as np
import pytest
from numpy.typing import NDArray
from t2_agentic_voice.core.errors import InvalidRequestError
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice import noise_vad
from t2_agentic_voice.voice.noise import noise_detector
from t2_agentic_voice.voice.noise_near import (
    NEARFIELD_RATE,
    NearModel,
    NearVoice,
    load_model,
    nearfield_installed,
)
from t2_agentic_voice.voice.noise_replay import replay
from t2_agentic_voice.voice.noise_vad import RoomDetector
from t2_agentic_voice.voice.turns import vad_params

from tests.t2_agentic_voice.voice.noise_support import (
    RATE,
    LoudVAD,
    VADState,
    noise_at,
    silence,
    states_of,
)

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

    def process(self, audio: NDArray[np.float32]) -> NDArray[np.float32]:
        self._pending = np.concatenate([self._pending, audio])
        ready = max(0, len(self._pending) - self.hold)
        out, self._pending = self._pending[:ready], self._pending[ready:]
        return out * np.float32(self.gain)


def _pieces(pcm16: bytes, sizes: list[int]) -> list[bytes]:
    """`pcm16` cut into pieces of `sizes` samples, over and over, the last as long as is left."""
    found, at, turn = [], 0, 0
    while at < len(pcm16):
        size = sizes[turn % len(sizes)] * 2
        found.append(pcm16[at : at + size])
        at, turn = at + size, turn + 1
    return found


def _room(near: NoiseSettings, model: NearModel, rate: int = RATE) -> tuple[RoomDetector, LoudVAD]:
    inner = LoudVAD(vad_params(TURNS))
    detector = RoomDetector(inner, near, TURNS, call_id="call-1", near_model=lambda: model)
    detector.set_sample_rate(rate)
    return detector, inner


@pytest.mark.parametrize("sizes", [[320], [512], [100, 7, 1000, 320]], ids=str)
def test_both_tracks_keep_their_length_and_come_out_delayed_alike(sizes: list[int]) -> None:
    audio = noise_at(-20.0, 1.0, seed=4)
    voice = NearVoice(Held())
    filtered, original = [], []
    for piece in _pieces(audio, sizes):
        out, heard = voice.filter(piece)
        assert len(out) == len(heard) == len(piece)
        filtered.append(out)
        original.append(heard)
    late = (bytes(DELAY * 2) + audio)[: len(audio)]
    assert b"".join(original) == late
    assert b"".join(filtered) == late  # a clear filter gives back the audio itself, as late


def test_the_installed_model_never_falls_further_behind_than_its_delay() -> None:
    assert nearfield_installed()
    model = load_model()
    assert model.latency_samples == DELAY
    given = made = 0
    pcm = np.frombuffer(noise_at(-25.0, 2.0, seed=5), np.int16)
    samples = pcm.astype(np.float32) / np.float32(32768)
    for size in [320, 100, 7, 1000, 512] * 20:
        piece, samples = samples[:size], samples[size:]
        given += len(piece)
        made += len(model.process(piece))
        assert given - DELAY <= made <= given
    voice = NearVoice(load_model())
    for chunk in _pieces(noise_at(-25.0, 0.5, seed=6), [320, 77]):
        out, heard = voice.filter(chunk)
        assert len(out) == len(heard) == len(chunk)


def test_nearfield_alone_wraps_the_detector() -> None:
    inner = LoudVAD(vad_params(TURNS))
    wrapped = noise_detector(inner, NoiseSettings(gate=False, nearfield=True), TURNS)
    assert isinstance(wrapped, RoomDetector)


def test_the_detector_hears_the_filtered_audio_and_the_gate_the_audio_as_it_came() -> None:
    detector, inner = _room(NoiseSettings(nearfield=True), Held(gain=0.0))  # it lets nothing by
    audio = noise_at(-40.0, 2.0) + noise_at(-15.0, 1.0, seed=1)
    states = asyncio.run(states_of(detector, audio))
    assert set(states) == {VADState.QUIET}
    assert set(b"".join(inner.heard)) == {0}
    summary = detector.summary()
    assert summary.nearfield
    assert summary.room_db == pytest.approx(-40.0, abs=1.5)  # the gate heard the room itself


def test_through_a_clear_filter_the_call_is_heard_as_it_was_48_ms_late() -> None:
    audio = silence(0.5) + noise_at(-15.0, 1.0, seed=1) + silence(1.0)
    alone, _ = _room(NoiseSettings(), Held())
    plain = asyncio.run(states_of(alone, audio))
    detector, inner = _room(NoiseSettings(nearfield=True), Held())
    near = asyncio.run(states_of(detector, audio))
    heard = b"".join(inner.heard)
    assert heard == (bytes(DELAY * 2) + audio)[: len(heard)]
    started = [states.index(VADState.SPEAKING) for states in (plain, near)]
    assert 2 <= started[1] - started[0] <= 4  # 48 ms, in 20 ms pieces and 32 ms frames
    assert detector.summary().speech_starts == alone.summary().speech_starts == 1


def test_the_model_is_made_once_at_the_calls_first_audio() -> None:
    made: list[Held] = []

    def model() -> Held:
        made.append(Held())
        return made[-1]

    inner = LoudVAD(vad_params(TURNS))
    detector = RoomDetector(inner, NoiseSettings(nearfield=True), TURNS, near_model=model)
    detector.set_sample_rate(RATE)
    assert made == []
    asyncio.run(states_of(detector, noise_at(-30.0, 0.5)))
    asyncio.run(states_of(detector, noise_at(-30.0, 0.5, seed=2)))
    assert len(made) == 1


@pytest.mark.parametrize(
    ("rate", "installed", "reason"),
    [(8_000, True, "rate"), (NEARFIELD_RATE, False, "not_installed")],
)
def test_at_another_rate_or_without_the_extra_the_call_runs_without_it(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    rate: int,
    installed: bool,
    reason: str,
) -> None:
    caplog.set_level(logging.WARNING)
    monkeypatch.setattr(noise_vad, "nearfield_installed", lambda: installed)
    made: list[Held] = []

    def model() -> Held:
        made.append(Held())
        return made[-1]

    inner = LoudVAD(vad_params(TURNS))
    near = NoiseSettings(nearfield=True)
    detector = RoomDetector(inner, near, TURNS, call_id="call-1", near_model=model)
    detector.set_sample_rate(rate)
    audio = noise_at(-20.0, 0.5)
    asyncio.run(states_of(detector, audio))
    heard = b"".join(inner.heard)
    assert heard == audio[: len(heard)]  # as it came, not late
    assert made == [] and not detector.summary().nearfield
    (skipped,) = [r for r in caplog.records if r.getMessage() == "noise_nearfield_skipped"]
    fields = skipped.fields  # type: ignore[attr-defined]
    assert (fields["call_id"], fields["reason"], fields["rate"]) == ("call-1", reason, rate)


def test_a_replay_with_nearfield_needs_the_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("t2_agentic_voice.voice.noise_replay.nearfield_installed", lambda: False)
    arms = ("off", "gate+nearfield")
    with pytest.raises(InvalidRequestError, match="nearfield extra"):
        asyncio.run(replay(silence(0.1), arms=arms, turns=TURNS, noise=NoiseSettings()))


def test_a_replay_runs_the_installed_model() -> None:
    audio = silence(0.5) + noise_at(-15.0, 1.0, seed=1) + silence(0.5)
    (found,) = asyncio.run(
        replay(
            audio,
            arms=("nearfield",),
            turns=TURNS,
            noise=NoiseSettings(),
            detector=lambda: LoudVAD(vad_params(TURNS)),
        )
    )
    assert found.arm == "nearfield"
    assert all(0.0 <= s.start_s <= s.end_s <= len(audio) / 2 / RATE for s in found.speech)
