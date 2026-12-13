"""Nearfield on the caller's audio (voice/noise_near.py, voice/noise.py's `NearfieldStep`,
voice/noise_vad.py; plan 017, D-160, D-161): both tracks keep their length and come out delayed
alike, whatever the pieces; the installed model never falls further behind than its delay; the
whole call hears Nearfield's output, the speech detector included, while the detector's volume
floor and the gate hear the audio as it came; the gate
does not decide while Nearfield runs; the model is made once, at the call's first audio; the
step changes only the caller's mono 16 kHz audio frames; and a call at another rate, or a server
without the extra, runs without it, logged."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import numpy as np
import pytest
from numpy.typing import NDArray
from t2_agentic_voice.core.errors import InvalidRequestError
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice import noise_near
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

from tests.t2_agentic_voice.voice.kit import Tail, run_pipeline, until
from tests.t2_agentic_voice.voice.noise_support import (
    PIECE,
    RATE,
    LoudVAD,
    VADState,
    noise_at,
    silence,
)

if TYPE_CHECKING:
    from pipecat.frames.frames import InputAudioRawFrame
    from pipecat.pipeline.worker import PipelineWorker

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


def _late(pcm16: bytes) -> bytes:
    return (bytes(DELAY * 2) + pcm16)[: len(pcm16)]


def _samples(pcm16: bytes) -> NDArray[np.float64]:
    return np.frombuffer(pcm16, np.int16).astype(np.float64)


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
    assert b"".join(original) == _late(audio)
    assert b"".join(filtered) == _late(audio)  # a clear filter gives back the audio itself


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
    assert b"".join(original) == _late(audio)
    late = _samples(_late(audio))
    assert np.abs(_samples(b"".join(heard)) - 0.5 * late).max() <= 1  # nothing mixed back
    assert tap.take(640) == bytes(640)  # nothing left: silence, the length kept


def test_nearfield_gives_the_call_a_tap_shared_by_its_step_and_its_detector() -> None:
    assert near_tap(NoiseSettings()) is None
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
    quiet = (_samples(audio) * 0.01).astype(np.int16).tobytes()  # Nearfield's output, -40 dB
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
    assert heard == _late(audio)[: len(heard)]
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


def _frames(pcm16: bytes, *, rate: int = RATE, channels: int = 1) -> list[InputAudioRawFrame]:
    from pipecat.frames.frames import InputAudioRawFrame

    sent, size = [], PIECE * 2 * channels
    for at in range(0, len(pcm16), size):
        audio = pcm16[at : at + size]
        frame = InputAudioRawFrame(audio=audio, sample_rate=rate, num_channels=channels)
        frame.pts, frame.transport_source, frame.metadata = at, "mic", {"n": at}
        sent.append(frame)
    return sent


def _stepped(tap: NearTap, frames: list[InputAudioRawFrame]) -> list[InputAudioRawFrame]:
    """`frames` and a text frame through a pipeline of `tap`'s step; the audio frames out."""
    from pipecat.frames.frames import InputAudioRawFrame, TextFrame

    tail, text = Tail(), TextFrame(text="not audio")

    async def feed(worker: PipelineWorker) -> None:
        for frame in [*frames, text]:
            await worker.queue_frame(frame)
        await until(lambda: bool(tail.of(TextFrame)))

    asyncio.run(run_pipeline([NearfieldStep(tap), tail], feed))
    assert tail.of(TextFrame) == [text] and text.text == "not audio"
    return tail.of(InputAudioRawFrame)


def test_the_step_changes_only_the_audio_of_the_callers_audio_frames() -> None:
    audio = noise_at(-20.0, 1.0, seed=8)
    sent = _frames(audio)
    tap = NearTap(lambda: Held(gain=0.5))  # the call hears half the audio, 48 ms late
    heard = _stepped(tap, sent)
    assert all(a is b for a, b in zip(heard, sent, strict=True))  # the same frames, in order
    for at, frame in zip(range(0, len(audio), PIECE * 2), heard, strict=True):
        assert (frame.pts, frame.transport_source, frame.metadata) == (at, "mic", {"n": at})
        assert (frame.sample_rate, frame.num_channels, frame.num_frames) == (RATE, 1, PIECE)
    call = _samples(b"".join(f.audio for f in heard))
    assert np.abs(call - 0.5 * _samples(_late(audio))).max() <= 1
    assert tap.take(len(audio)) == _late(audio)  # kept for the detector


@pytest.mark.parametrize(
    ("rate", "channels", "installed", "reason"),
    [
        (8_000, 1, True, "rate"),
        (NEARFIELD_RATE, 2, True, "channels"),
        (NEARFIELD_RATE, 1, False, "not_installed"),
    ],
)
def test_at_another_rate_or_without_the_extra_the_call_runs_without_it(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    rate: int,
    channels: int,
    installed: bool,
    reason: str,
) -> None:
    caplog.set_level(logging.WARNING)
    monkeypatch.setattr(noise_near, "nearfield_installed", lambda: installed)
    made: list[Held] = []

    def model() -> Held:
        made.append(Held())
        return made[-1]

    tap = NearTap(model, call_id="call-1")
    audio = noise_at(-20.0, 0.5)
    heard = _stepped(tap, _frames(audio, rate=rate, channels=channels))
    assert b"".join(f.audio for f in heard) == audio  # as it came, not late
    assert made == [] and tap.running is False
    inner = LoudVAD(vad_params(TURNS))
    detector = RoomDetector(inner, NoiseSettings(nearfield=True), TURNS, near=tap)
    detector.set_sample_rate(rate)
    asyncio.run(detector.analyze_audio(audio))
    given = b"".join(inner.heard)
    assert given == audio[: len(given)]  # the detector hears it as it came too
    assert not detector.summary().nearfield
    (skipped,) = [r for r in caplog.records if r.getMessage() == "noise_nearfield_skipped"]
    fields = skipped.fields  # type: ignore[attr-defined]
    assert (fields["call_id"], fields["reason"], fields["rate"]) == ("call-1", reason, rate)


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
