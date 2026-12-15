"""Nearfield's step in a call (voice/noise.py's `NearfieldStep`, voice/noise_near.py's `NearTap`;
plan 017, D-161): the step changes only the caller's mono 16 kHz audio frames; the call never
waits on the model, its frames leaving in their turn; the pieces that come while the model is
made go on as they came; the pieces waiting are filtered at once; when Nearfield falls too far
behind, the pieces waiting pass as they came, as late, and it starts again afresh, logged; too
much audio passed so pauses it, the pieces passing as they came, and it comes back afresh after
the pause, each pause twice as long as the one before, the call told of each; a model that
cannot be made stops it for the rest of the call; every piece stays paired with its audio for
the detector; each call logs its waits, catch-ups and pauses; and a call at another rate, or a
server without the extra, runs without it, logged."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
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
from tests.t2_agentic_voice.voice.near_support import DELAY, TURNS, Held, late, samples
from tests.t2_agentic_voice.voice.noise_support import PIECE, RATE, LoudVAD, noise_at

if TYPE_CHECKING:
    from collections.abc import Callable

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


class Pausing(Held):
    """`Held`, whose runs numbered in `pauses` (from 0) each take `pause` seconds: a server that
    stops for a moment."""

    def __init__(self, pauses: set[int], pause: float = 0.3) -> None:
        super().__init__(gain=0.5)
        self.pauses, self.pause, self.runs = pauses, pause, 0

    def process(self, audio: NDArray[np.float32]) -> NDArray[np.float32]:
        if self.runs in self.pauses:
            time.sleep(self.pause)
        self.runs += 1
        return super().process(audio)


def _in_turns(step: NearfieldStep, tail: Tail, groups: list[bytes]) -> None:
    """`groups` of audio through `step`, each once the one before has left."""

    def left(count: int) -> Callable[[], bool]:
        return lambda: len(tail.of(InputAudioRawFrame)) == count

    def begun(before: float, count: int) -> Callable[[], bool]:
        return lambda: step._taken > before or left(count)()

    async def feed(worker: PipelineWorker) -> None:
        out = 0
        for group in groups:
            first, *rest = _frames(group)
            before = step._taken
            await worker.queue_frame(first)
            await until(begun(before, out + 1))  # the first piece taken alone, the rest behind it
            for frame in rest:
                await worker.queue_frame(frame)
            out += len(group) // (PIECE * 2)
            await until(left(out))

    asyncio.run(run_pipeline([step, tail], feed))


def _logged(caplog: pytest.LogCaptureFixture, name: str) -> list[dict[str, object]]:
    return [r.fields for r in caplog.records if r.getMessage() == name]  # type: ignore[attr-defined]


def test_the_audio_waiting_is_filtered_at_once_and_none_passes_as_it_came(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    model = Pausing({0})  # the server stops 0.3 s in the first piece's run; 24 wait behind it
    tap = NearTap(lambda: model, call_id="call-1")
    tap.make()
    step, tail = NearfieldStep(tap), Tail()
    audio = noise_at(-20.0, 0.5, seed=18)
    _in_turns(step, tail, [audio])
    assert model.runs < 10 and model.resets == 0  # a run for what waited, not one for each piece
    assert np.abs(samples(_audio_out(tail)) - 0.5 * samples(late(audio))).max() <= 1
    assert tap.take(len(audio)) == late(audio)  # each piece paired with its own
    (waited,) = _logged(caplog, "noise_nearfield_waited")
    assert (waited["pieces"], waited["catch_ups"], waited["passed_ms"]) == (25, 0, 0)


def test_when_nearfield_falls_behind_the_audio_waiting_passes_and_it_starts_again(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(noise, "NEARFIELD_BEHIND_S", 0.2)
    model = Pausing({0})  # the first piece's run takes 0.3 s; four pieces wait behind it
    tap = NearTap(lambda: model, call_id="call-1")
    tap.make()
    told: list[tuple[str, int | None]] = []
    step, tail = NearfieldStep(tap, stopped=lambda *stop: told.append(stop)), Tail()
    first, rest = noise_at(-20.0, 0.1, seed=12), noise_at(-20.0, 0.2, seed=13)
    _in_turns(step, tail, [first, rest])
    audio, piece = first + rest, PIECE
    # The first piece filtered (inside the model's delay), the four behind it passed as they
    # came, as late, and the rest filtered again by the model started afresh.
    gain = np.full(len(audio) // 2, 0.5)
    gain[piece : len(first) // 2 + DELAY] = 1.0
    assert np.abs(samples(_audio_out(tail)) - gain * samples(late(audio))).max() <= 1
    assert tap.take(len(audio)) == late(audio)  # each piece paired with its own
    assert model.resets == 1 and not step.stopped and told == []
    (caught,) = _logged(caplog, "noise_nearfield_caught_up")
    assert caught["call_id"] == "call-1" and caught["passed_ms"] == 80
    assert 200 < caught["waited_ms"] < 2000  # type: ignore[operator]
    (waited,) = _logged(caplog, "noise_nearfield_waited")
    pieces = len(audio) // (PIECE * 2)
    assert (waited["pieces"], waited["catch_ups"], waited["passed_ms"]) == (pieces - 4, 1, 80)
    assert waited["queued_ms"] >= caught["waited_ms"] and waited["stopped"] is False  # type: ignore[operator]


def test_too_much_audio_unfiltered_pauses_nearfield_and_it_comes_back(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(noise, "NEARFIELD_BEHIND_S", 0.2)
    monkeypatch.setattr(noise, "NEARFIELD_GIVE_UP_S", 0.05)  # past 50 ms unfiltered: a pause
    monkeypatch.setattr(noise, "NEARFIELD_PAUSE_S", 0.2)
    model = Pausing({0})  # the first run takes 0.3 s: the four pieces behind it pass
    tap = NearTap(lambda: model, call_id="call-1")
    tap.make()
    told: list[tuple[str, int | None, int | None]] = []
    back: list[int] = []
    step, tail = NearfieldStep(tap, stopped=lambda *s: told.append(s), resumed=back.append), Tail()
    groups = [noise_at(-20.0, 0.1, seed=14), noise_at(-20.0, 0.2, seed=15)]
    groups.append(noise_at(-20.0, 0.3, seed=16))
    _in_turns(step, tail, groups)
    audio = b"".join(groups)
    assert tap.take(len(audio)) == late(audio)  # each piece paired with its own, none lost
    assert not step.stopped and step.pauses == 1 and model.resets == 1  # afresh once, after it
    (stopped,) = _logged(caplog, "noise_nearfield_stopped")
    assert (stopped["reason"], stopped["back_in_s"]) == ("behind", 0)
    assert told == [("behind", stopped["late_ms"], 0)]
    (resumed,) = _logged(caplog, "noise_nearfield_resumed")
    assert back == [resumed["paused_ms"]] and 160 <= back[0] <= 240
    # The last group, after the pause and the model's delay, is the model's again.
    last = samples(_audio_out(tail))[-(len(groups[2]) // 2 - DELAY) :]
    assert np.abs(last - 0.5 * samples(late(audio))[-len(last) :]).max() <= 1
    (waited,) = _logged(caplog, "noise_nearfield_waited")
    assert (waited["pauses"], waited["paused_ms"], waited["stopped"]) == (1, back[0], False)


def test_each_pause_is_twice_as_long_as_the_one_before_up_to_its_most(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(noise, "NEARFIELD_PAUSE_MAX_S", 30.0)
    told: list[tuple[str, int | None, int | None]] = []
    step = NearfieldStep(NearTap(Held), stopped=lambda *s: told.append(s))
    for _ in range(4):
        step._pause(0.25)
    assert told == [("behind", 250, back) for back in (10, 20, 30, 30)]
    assert step.pauses == 4 and not step.stopped


def test_a_model_that_cannot_be_made_stops_nearfield_for_the_rest_of_the_call(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)

    def broken() -> Held:
        raise RuntimeError("no model")

    told: list[tuple[str, int | None, int | None]] = []
    tap = NearTap(broken, call_id="call-1")
    step, tail = NearfieldStep(tap, stopped=lambda *s: told.append(s)), Tail()
    audio = noise_at(-20.0, 0.1, seed=17)
    _in_turns(step, tail, [audio, audio])
    assert _audio_out(tail) == audio + audio  # as it came, never late
    assert step.stopped and told == [("model", None, None)]  # told once
    (stopped,) = _logged(caplog, "noise_nearfield_stopped")
    assert (stopped["reason"], stopped["late_ms"], stopped["back_in_s"]) == ("model", None, None)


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
