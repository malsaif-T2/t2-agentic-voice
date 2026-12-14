"""Nearfield on the caller's audio (voice/noise_near.py, voice/noise_vad.py; plan 017, D-160,
D-161): both tracks keep their length and come out delayed alike, whatever the pieces; the
installed model never falls further behind than its delay; pieces passed on while Nearfield
catches up leave both tracks whole, the model starting afresh after them; the whole call hears
Nearfield's output, the speech detector included, while the detector's volume floor and the
gate hear the audio as it came; the gate does not decide while Nearfield runs; the model is
made once, at the call's first audio; and a replay feeds Nearfield as a call does (the step's
own tests are in test_noise_near_step.py)."""

from __future__ import annotations

import asyncio

import numpy as np
import pytest
from t2_agentic_voice.core.errors import InvalidRequestError
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise import (
    CleanerStep,
    NearfieldStep,
    near_tap,
    noise_detector,
    noise_steps,
)
from t2_agentic_voice.voice.noise_near import (
    NEARFIELD_RATE,
    NearModel,
    NearTap,
    NearVoice,
    load_model,
    nearfield_installed,
)
from t2_agentic_voice.voice.noise_replay import replay
from t2_agentic_voice.voice.noise_vad import RoomDetector
from t2_agentic_voice.voice.turns import vad_params

from tests.t2_agentic_voice.voice.near_support import DELAY, TURNS, Held, late, samples
from tests.t2_agentic_voice.voice.noise_support import (
    PIECE,
    RATE,
    LoudVAD,
    VADState,
    noise_at,
    silence,
)


def _pieces(pcm16: bytes, sizes: list[int]) -> list[bytes]:
    """`pcm16` cut into pieces of `sizes` samples, over and over, the last as long as is left."""
    found, at, turn = [], 0, 0
    while at < len(pcm16):
        size = sizes[turn % len(sizes)] * 2
        found.append(pcm16[at : at + size])
        at, turn = at + size, turn + 1
    return found


def _room(
    noise: NoiseSettings, model: NearModel, turns: TurnSettings = TURNS
) -> tuple[RoomDetector, LoudVAD, NearTap]:
    inner = LoudVAD(vad_params(turns))
    tap = NearTap(lambda: model, call_id="call-1")
    detector = RoomDetector(inner, noise, turns, call_id="call-1", near=tap)
    detector.set_sample_rate(RATE)
    return detector, inner, tap


async def _through(detector: RoomDetector, tap: NearTap | None, pcm16: bytes) -> list[VADState]:
    """`detector`'s state after each 20 ms piece of `pcm16`, each fed to `tap` first (when
    given), as the call's step does before the detector is given it."""
    states, piece = [], PIECE * 2
    for at in range(0, len(pcm16), piece):
        heard = pcm16[at : at + piece]
        if tap is not None and tap.start(RATE):
            heard = tap.feed(heard)
        states.append(await detector.analyze_audio(heard))
    return states


def _starts(states: list[VADState]) -> int:
    settled, starts = VADState.QUIET, 0
    for state in states:
        if state in (VADState.QUIET, VADState.SPEAKING):
            starts += state == VADState.SPEAKING and settled == VADState.QUIET
            settled = state
    return starts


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
    assert b"".join(original) == late(audio)
    assert b"".join(filtered) == late(audio)  # a clear filter gives back the audio itself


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


def test_pieces_passed_on_leave_both_tracks_whole_and_the_model_starts_afresh() -> None:
    model = Held(gain=0.5)
    voice, audio = NearVoice(model), noise_at(-20.0, 0.6, seed=14)
    pieces = list(_pieces(audio, [PIECE]))
    before, passed, after = pieces[:10], pieces[10:15], pieces[15:]
    out: list[bytes] = []
    kept: list[bytes] = []
    for piece in before:
        heard, original = voice.filter(piece)
        out.append(heard)
        kept.append(original)
    for piece in passed:
        heard, original = voice.pass_on(piece)
        assert heard == original  # as it came, as late
        out.append(heard)
        kept.append(original)
    assert model.resets == 0
    for piece in after:
        heard, original = voice.filter(piece)
        out.append(heard)
        kept.append(original)
    assert model.resets == 1  # afresh once, at the first piece after
    assert b"".join(kept) == late(audio)
    # The call hears the model's output, then the audio as it came from the first piece passed
    # on until the model's delay after the last, then the model's output again: no gap, no repeat.
    raw_from, raw_to = len(b"".join(before)) // 2, len(b"".join(before + passed)) // 2 + DELAY
    gain = np.full(len(audio) // 2, 0.5)
    gain[raw_from:raw_to] = 1.0
    assert np.abs(samples(b"".join(out)) - gain * samples(late(audio))).max() <= 1


@pytest.mark.parametrize("sizes", [[320], [100, 7, 1000, 320]], ids=str)
def test_the_tap_gives_the_call_the_filtered_audio_and_keeps_the_audio_for_the_detector(
    sizes: list[int],
) -> None:
    audio = noise_at(-20.0, 1.0, seed=7)
    tap = NearTap(lambda: Held(gain=0.5))
    assert tap.start(NEARFIELD_RATE)
    heard, original = [], []
    for piece in _pieces(audio, sizes):
        heard.append(tap.feed(piece))
        assert len(heard[-1]) == len(piece)
        original.append(tap.take(len(piece)))
    assert b"".join(original) == late(audio)
    delayed = samples(late(audio))
    assert np.abs(samples(b"".join(heard)) - 0.5 * delayed).max() <= 1  # nothing mixed back
    assert tap.take(640) == bytes(640)  # nothing left: silence, the length kept


def test_nearfield_gives_the_call_a_tap_shared_by_its_step_and_its_detector() -> None:
    assert near_tap(NoiseSettings(nearfield=False)) is None
    assert isinstance(near_tap(NoiseSettings()), NearTap)  # on by default (D-161)
    near = NoiseSettings(gate=False, nearfield=True)
    tap = near_tap(near)
    assert isinstance(tap, NearTap)
    wrapped = noise_detector(LoudVAD(vad_params(TURNS)), near, TURNS, near=tap)
    assert isinstance(wrapped, RoomDetector)
    (step,) = noise_steps(near, tap)
    assert isinstance(step, NearfieldStep) and step.tap is tap
    cleaner, nearfield = noise_steps(NoiseSettings(cleaner="all", nearfield=True), tap)
    assert isinstance(cleaner, CleanerStep) and isinstance(nearfield, NearfieldStep)


def test_the_detector_hears_the_filtered_audio_and_the_gate_the_audio_as_it_came() -> None:
    detector, inner, tap = _room(NoiseSettings(nearfield=True), Held(gain=0.0))  # nothing by
    audio = noise_at(-40.0, 2.0) + noise_at(-15.0, 1.0, seed=1)
    states = asyncio.run(_through(detector, tap, audio))
    assert set(states) == {VADState.QUIET}
    assert set(b"".join(inner.heard)) == {0}
    summary = detector.summary()
    assert summary.nearfield
    assert summary.room_db == pytest.approx(-40.0, abs=1.5)  # the gate heard the room itself


def test_the_volume_floor_hears_the_audio_as_it_came() -> None:
    turns = TurnSettings()  # Pipecat's volume floor as a call has it
    audio = silence(0.5) + noise_at(-15.0, 1.5, seed=1) + silence(0.5)
    quiet = (samples(audio) * 0.01).astype(np.int16).tobytes()  # Nearfield's output, -40 dB
    alone = RoomDetector(LoudVAD(vad_params(turns)), NoiseSettings(gate=False), turns)
    alone.set_sample_rate(RATE)  # the strict-free wrapper on that output alone, its floor too
    assert VADState.SPEAKING not in asyncio.run(_through(alone, None, quiet))
    detector, _, tap = _room(NoiseSettings(gate=False, nearfield=True), Held(gain=0.01), turns)
    assert VADState.SPEAKING in asyncio.run(_through(detector, tap, audio))


def test_the_gate_does_not_decide_while_nearfield_runs() -> None:
    room, caller, pause = silence(1.0), noise_at(-20.0, 1.0, seed=1), silence(1.0)
    audio = room + caller + pause + noise_at(-40.0, 1.0, seed=3)  # then a far voice
    gated = RoomDetector(LoudVAD(vad_params(TURNS)), NoiseSettings(gate=True), TURNS)
    gated.set_sample_rate(RATE)
    assert _starts(asyncio.run(_through(gated, None, audio))) == 1  # the gate refuses it
    detector, _, tap = _room(NoiseSettings(gate=True, nearfield=True), Held())
    assert _starts(asyncio.run(_through(detector, tap, audio))) == 2
    summary = detector.summary()
    assert summary.refused_speech_s == 0.0
    assert summary.caller_db is not None and summary.room_db is not None  # it still hears


def test_through_a_clear_filter_the_call_is_heard_as_it_was_48_ms_late() -> None:
    audio = silence(0.5) + noise_at(-15.0, 1.0, seed=1) + silence(1.0)
    alone = RoomDetector(LoudVAD(vad_params(TURNS)), NoiseSettings(), TURNS)
    alone.set_sample_rate(RATE)
    plain = asyncio.run(_through(alone, None, audio))
    detector, inner, tap = _room(NoiseSettings(nearfield=True), Held())
    near = asyncio.run(_through(detector, tap, audio))
    heard = b"".join(inner.heard)
    assert heard == late(audio)[: len(heard)]
    started = [states.index(VADState.SPEAKING) for states in (plain, near)]
    assert 2 <= started[1] - started[0] <= 4  # 48 ms, in 20 ms pieces and 32 ms frames
    assert detector.summary().speech_starts == alone.summary().speech_starts == 1


def test_the_model_is_made_once_at_the_calls_first_audio() -> None:
    made: list[Held] = []

    def model() -> Held:
        made.append(Held())
        return made[-1]

    tap = NearTap(model)
    near = NoiseSettings(nearfield=True)
    detector = RoomDetector(LoudVAD(vad_params(TURNS)), near, TURNS, near=tap)
    detector.set_sample_rate(RATE)
    assert made == []
    asyncio.run(_through(detector, tap, noise_at(-30.0, 0.5)))
    asyncio.run(_through(detector, tap, noise_at(-30.0, 0.5, seed=2)))
    assert len(made) == 1


def test_a_replay_with_nearfield_needs_the_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("t2_agentic_voice.voice.noise_replay.nearfield_installed", lambda: False)
    arms = ("off", "gate+nearfield")
    with pytest.raises(InvalidRequestError, match="nearfield extra"):
        asyncio.run(replay(silence(0.1), arms=arms, turns=TURNS, noise=NoiseSettings()))


def test_a_replay_feeds_nearfield_as_a_call_does() -> None:
    audio = silence(0.5) + noise_at(-15.0, 1.0, seed=1) + silence(0.5)
    found = asyncio.run(
        replay(
            audio,
            arms=("off", "nearfield"),
            turns=TURNS,
            noise=NoiseSettings(),
            detector=lambda: LoudVAD(vad_params(TURNS)),
            near_model=lambda: Held(gain=0.0),  # it lets nothing by
        )
    )
    assert [arm.arm for arm in found] == ["off", "nearfield"]
    assert len(found[0].speech) == 1 and found[1].speech == ()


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
