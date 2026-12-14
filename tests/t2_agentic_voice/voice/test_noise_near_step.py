"""Nearfield's step in a call (voice/noise.py's `NearfieldStep`, voice/noise_near.py's `NearTap`;
plan 017, D-161): the step changes only the caller's mono 16 kHz audio frames; the call never
waits on the model, its frames leaving in their turn; the pieces that come while the model is
made, and every one after a piece kept waiting too long, go on as they came, each still paired
with its audio for the detector, the call told of the stop once; each call logs the longest wait;
and a call at another rate, or a server without the extra, runs without it, logged."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import TYPE_CHECKING

import numpy as np
import pytest
from numpy.typing import NDArray
from pipecat.frames.frames import InputAudioRawFrame, SystemFrame, TextFrame
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.voice import noise, noise_near
from t2_agentic_voice.voice.noise import NearfieldStep
from t2_agentic_voice.voice.noise_near import NEARFIELD_RATE, NearTap
from t2_agentic_voice.voice.noise_vad import RoomDetector
from t2_agentic_voice.voice.turns import vad_params

from tests.t2_agentic_voice.voice.kit import Tail, run_pipeline, until
from tests.t2_agentic_voice.voice.near_support import TURNS, Held, late, samples
from tests.t2_agentic_voice.voice.noise_support import PIECE, RATE, LoudVAD, noise_at

if TYPE_CHECKING:
    from pipecat.pipeline.worker import PipelineWorker


class Gated(Held):
    """`Held`, whose first piece waits until `go` is set: a model the call must not wait on."""

    def __init__(self, gain: float = 1.0) -> None:
        super().__init__(gain)
        self.go = threading.Event()
        self._first = True

    def process(self, audio: NDArray[np.float32]) -> NDArray[np.float32]:
        if self._first:
            self._first = False
            assert self.go.wait(10)
        return super().process(audio)


class Marker(SystemFrame):
    """A system frame of the test's own."""


def _frames(pcm16: bytes, *, rate: int = RATE, channels: int = 1) -> list[InputAudioRawFrame]:
    sent, size = [], PIECE * 2 * channels
    for at in range(0, len(pcm16), size):
        audio = pcm16[at : at + size]
        frame = InputAudioRawFrame(audio=audio, sample_rate=rate, num_channels=channels)
        frame.pts, frame.transport_source, frame.metadata = at, "mic", {"n": at}
        sent.append(frame)
    return sent


def _stepped(
    tap: NearTap, frames: list[InputAudioRawFrame], *, made: bool = True
) -> list[InputAudioRawFrame]:
    """`frames` and a text frame through a pipeline of `tap`'s step, its model made before when
    `made` (every piece filtered then); the audio frames out."""
    if made:
        tap.make()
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
    call = samples(b"".join(f.audio for f in heard))
    assert np.abs(call - 0.5 * samples(late(audio))).max() <= 1
    assert tap.take(len(audio)) == late(audio)  # kept for the detector


def _audio_out(tail: Tail) -> bytes:
    return b"".join(f.audio for f in tail.of(InputAudioRawFrame))


def test_the_call_never_waits_on_nearfield_and_its_frames_leave_in_their_turn(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    model = Gated(gain=0.5)
    tap = NearTap(lambda: model, call_id="call-1")
    tap.make()
    step, tail = NearfieldStep(tap), Tail()
    audio = noise_at(-20.0, 0.4, seed=9)
    sent, text = _frames(audio), TextFrame(text="after the audio")

    async def feed(worker: PipelineWorker) -> None:
        for frame in [*sent, text, Marker()]:
            await worker.queue_frame(frame)
        # the system frame came after every piece and passed them while the first still waits
        await until(lambda: bool(tail.of(Marker)))
        assert not tail.of(InputAudioRawFrame) and not tail.of(TextFrame)
        model.go.set()
        await until(lambda: bool(tail.of(TextFrame)))

    asyncio.run(run_pipeline([step, tail], feed))
    heard = tail.of(InputAudioRawFrame)
    assert all(a is b for a, b in zip(heard, sent, strict=True))  # in their turn
    assert tail.of(TextFrame) == [text]
    call = samples(_audio_out(tail))
    assert np.abs(call - 0.5 * samples(late(audio))).max() <= 1
    assert tap.take(len(audio)) == late(audio)
    assert not step.stopped
    (waited,) = [r for r in caplog.records if r.getMessage() == "noise_nearfield_waited"]
    fields = waited.fields  # type: ignore[attr-defined]
    assert (fields["call_id"], fields["pieces"], fields["stopped"]) == ("call-1", len(sent), False)
    assert fields["longest_ms"] > 0


def test_the_pieces_that_come_while_the_model_is_made_go_on_as_they_came() -> None:
    go = threading.Event()

    def model() -> Held:
        assert go.wait(10)
        return Held(gain=0.5)

    tap = NearTap(model)
    step, tail = NearfieldStep(tap), Tail()
    early, later = noise_at(-20.0, 0.1, seed=10), noise_at(-20.0, 0.2, seed=11)
    pieces = (len(early) + len(later)) // (PIECE * 2)

    async def feed(worker: PipelineWorker) -> None:
        for frame in _frames(early):
            await worker.queue_frame(frame)
        await until(lambda: len(_audio_out(tail)) == len(early))
        go.set()
        await until(lambda: tap.made)
        for frame in _frames(later):
            await worker.queue_frame(frame)
        await until(lambda: len(tail.of(InputAudioRawFrame)) == pieces)

    asyncio.run(run_pipeline([step, tail], feed))
    heard = _audio_out(tail)
    assert heard[: len(early)] == early  # as they came, not late
    call = samples(heard[len(early) :])
    assert np.abs(call - 0.5 * samples(late(later))).max() <= 1
    assert tap.take(len(heard)) == early + late(later)  # each piece paired with its own


def test_a_piece_kept_waiting_too_long_stops_nearfield_for_the_rest_of_the_call(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING)
    monkeypatch.setattr(noise, "NEARFIELD_LATE_S", 0.05)
    model = Gated(gain=0.5)
    tap = NearTap(lambda: model, call_id="call-1")
    tap.make()
    told: list[tuple[str, int | None]] = []
    step, tail = NearfieldStep(tap, stopped=lambda *stop: told.append(stop)), Tail()
    first, rest = noise_at(-20.0, 0.1, seed=12), noise_at(-20.0, 0.2, seed=13)
    pieces, piece = (len(first) + len(rest)) // (PIECE * 2), PIECE * 2

    async def feed(worker: PipelineWorker) -> None:
        for frame in _frames(first):
            await worker.queue_frame(frame)
        await asyncio.sleep(0.15)  # the first piece waits on the model past the limit
        model.go.set()
        await until(lambda: step.stopped)
        for frame in _frames(rest):
            await worker.queue_frame(frame)
        await until(lambda: len(tail.of(InputAudioRawFrame)) == pieces)

    asyncio.run(run_pipeline([step, tail], feed))
    heard = _audio_out(tail)
    assert heard[:piece] == bytes(piece)  # the first, filtered: still inside the model's delay
    assert heard[piece:] == first[piece:] + rest  # those waiting and every one after, as they came
    assert tap.take(len(heard)) == heard  # each piece paired with its own
    (stopped,) = [r for r in caplog.records if r.getMessage() == "noise_nearfield_stopped"]
    fields = stopped.fields  # type: ignore[attr-defined]
    assert (fields["call_id"], fields["reason"]) == ("call-1", "behind")
    assert fields["late_ms"] >= 50
    assert told == [("behind", fields["late_ms"])]  # the call told once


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
    heard = _stepped(tap, _frames(audio, rate=rate, channels=channels), made=False)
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
