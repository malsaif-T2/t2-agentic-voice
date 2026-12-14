"""The call's speech detector in a noisy room (voice/noise.py's `noise_detector`,
voice/noise_vad.py; plan 017): the detector itself with every switch off; otherwise a wrapper
that gives the inner detector every frame, its rate and its cleanup, gates its confidence by
level, cleans its audio under `cleaner = "detector"` alone, raises its confidence and floor
under the strict detector, and logs one summary at the call's end."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import pytest
from t2_agentic_voice.core.settings.noise import (
    STRICT_CONFIDENCE,
    STRICT_MIN_VOLUME,
    NoiseSettings,
)
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise import noise_detector
from t2_agentic_voice.voice.noise_vad import RoomDetector
from t2_agentic_voice.voice.turns import vad_params

from tests.t2_agentic_voice.voice.kit import Tail, run_pipeline
from tests.t2_agentic_voice.voice.noise_support import (
    PIECE,
    RATE,
    LoudVAD,
    VADState,
    level,
    noise_at,
    silence,
    states_of,
)

if TYPE_CHECKING:
    from pipecat.pipeline.worker import PipelineWorker

# The volume floor off, so the gate alone decides what the fake's confidence becomes.
TURNS = TurnSettings(vad_min_volume=0.0)
GATE = NoiseSettings(gate=True)


def _wrapped(noise: NoiseSettings, turns: TurnSettings = TURNS) -> tuple[RoomDetector, LoudVAD]:
    inner = LoudVAD(vad_params(turns))
    detector = noise_detector(inner, noise, turns, call_id="call-1")
    assert isinstance(detector, RoomDetector)
    detector.set_sample_rate(RATE)
    return detector, inner


def _starts(states: list[VADState]) -> int:
    settled, starts = VADState.QUIET, 0
    for state in states:
        if state in (VADState.QUIET, VADState.SPEAKING):
            starts += state == VADState.SPEAKING and settled == VADState.QUIET
            settled = state
    return starts


@pytest.mark.parametrize(
    "noise",
    [
        NoiseSettings(gate=False, nearfield=False),
        NoiseSettings(gate=False, nearfield=False, cleaner="all"),
        NoiseSettings(gate=False, nearfield=False, room_rules=True),
    ],
    ids=["all off", "cleaner on all", "room rules"],
)
def test_with_the_detectors_switches_off_the_detector_is_itself(noise: NoiseSettings) -> None:
    inner = LoudVAD(vad_params(TURNS))
    assert noise_detector(inner, noise, TURNS) is inner


def test_by_default_nearfield_wraps_the_detector_and_without_it_the_gate_on_does() -> None:
    inner = LoudVAD(vad_params(TURNS))
    assert isinstance(noise_detector(inner, NoiseSettings(), TURNS), RoomDetector)  # D-161
    assert noise_detector(inner, NoiseSettings(nearfield=False), TURNS) is inner
    gated = NoiseSettings(gate=True, nearfield=False)
    assert isinstance(noise_detector(inner, gated, TURNS), RoomDetector)


def test_the_wrapper_takes_the_turns_parameters_and_the_strict_values_raise_them() -> None:
    turns = TurnSettings(vad_start_ms=300, vad_stop_ms=250)
    gated, _ = _wrapped(GATE, turns)
    assert gated.params == vad_params(turns)
    strict, _ = _wrapped(NoiseSettings(strict_detector=True), turns)
    expected = vad_params(turns).model_copy(
        update={"confidence": STRICT_CONFIDENCE, "min_volume": STRICT_MIN_VOLUME}
    )
    assert strict.params == expected
    higher = TurnSettings(vad_confidence=0.9, vad_min_volume=0.8)
    kept, _ = _wrapped(NoiseSettings(strict_detector=True), higher)
    assert (kept.params.confidence, kept.params.min_volume) == (0.9, 0.8)  # never lowered


def test_the_rate_reaches_the_inner_detector_and_its_frame_is_the_wrappers() -> None:
    detector, inner = _wrapped(GATE)
    assert inner.rates == [RATE]
    assert (inner.sample_rate, detector.sample_rate) == (RATE, RATE)
    assert detector.num_frames_required() == inner.num_frames_required() == 512


def test_the_gate_refuses_a_far_voice_and_passes_the_caller_and_its_tail() -> None:
    detector, inner = _wrapped(GATE)
    room, caller, tail = silence(1.0), noise_at(-20.0, 1.0, seed=1), noise_at(-32.0, 0.5, seed=2)
    pause, far = silence(1.0), noise_at(-40.0, 1.0, seed=3)
    audio = room + caller + tail + pause + far
    states = asyncio.run(states_of(detector, audio))
    piece_s = PIECE / RATE
    caller_state, tail_state = states[round(1.5 / piece_s)], states[round(2.4 / piece_s)]
    assert caller_state == tail_state == VADState.SPEAKING
    assert set(states[round(4.0 / piece_s) :]) == {VADState.QUIET}  # the far voice
    assert _starts(states) == 1
    assert len(inner.heard) == len(audio) // 1024  # every frame, the refused ones too
    assert inner.states[round(1.5 * RATE / 512)] == VADState.SPEAKING  # its state is the wrapper's
    summary = detector.summary()
    assert summary.speech_starts == 1
    assert summary.refused_speech_s == pytest.approx(1.0, abs=0.1)
    assert summary.caller_db == pytest.approx(-20.0, abs=1.5)


def test_without_the_gate_the_far_voice_starts_speech() -> None:
    audio = silence(1.0) + noise_at(-20.0, 1.0, seed=1) + silence(1.0)
    audio += noise_at(-40.0, 1.0, seed=3)
    alone = LoudVAD(vad_params(TURNS))
    alone.set_sample_rate(RATE)
    assert _starts(asyncio.run(states_of(alone, audio))) == 2
    detector, _ = _wrapped(NoiseSettings(gate=True, gate_below_caller_db=0.0))
    assert _starts(asyncio.run(states_of(detector, audio))) == 2  # the room's part alone
    assert detector.summary().refused_speech_s == 0.0


def test_steady_room_noise_never_starts_speech_and_the_caller_still_does() -> None:
    detector, _ = _wrapped(GATE)
    noise = noise_at(-40.0, 5.0)
    states = asyncio.run(states_of(detector, noise))
    assert set(states) == {VADState.QUIET}
    louder = noise_at(-15.0, 1.0, seed=1)
    assert VADState.SPEAKING in asyncio.run(states_of(detector, louder))
    assert detector.summary().room_db == pytest.approx(-40.0, abs=1.5)


def test_the_cleaner_on_the_detector_cleans_what_the_inner_detector_hears() -> None:
    detector, inner = _wrapped(NoiseSettings(cleaner="detector"))
    asyncio.run(states_of(detector, noise_at(-30.0, 4.0)))
    assert level(b"".join(inner.heard[-60:])) < -30.0 - 10.0


def test_under_cleaner_all_the_wrapper_cleans_nothing() -> None:
    detector, inner = _wrapped(NoiseSettings(gate=True, cleaner="all"))
    audio = noise_at(-30.0, 1.0)
    asyncio.run(states_of(detector, audio))
    heard = b"".join(inner.heard)
    assert heard == audio[: len(heard)]


def test_the_summary_is_logged_once_when_the_pipeline_ends(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from pipecat.frames.frames import InputAudioRawFrame
    from pipecat.processors.audio.vad_processor import VADProcessor

    caplog.set_level(logging.INFO)
    detector, inner = _wrapped(NoiseSettings(gate=True, strict_detector=True))
    tail = Tail()
    audio = silence(0.5) + noise_at(-15.0, 1.0, seed=1) + silence(0.5)

    async def feed(worker: PipelineWorker) -> None:
        for at in range(0, len(audio), PIECE * 2):
            piece = audio[at : at + PIECE * 2]
            await worker.queue_frame(
                InputAudioRawFrame(audio=piece, sample_rate=RATE, num_channels=1)
            )
        await asyncio.sleep(0.3)

    asyncio.run(run_pipeline([VADProcessor(vad_analyzer=detector), tail], feed))
    asyncio.run(detector.cleanup())  # a second cleanup logs nothing more
    summaries = [r for r in caplog.records if r.getMessage() == "noise_summary"]
    assert len(summaries) == 1
    fields = summaries[0].fields  # type: ignore[attr-defined]
    assert fields["call_id"] == "call-1"
    assert (fields["gate"], fields["cleaner"], fields["strict_detector"]) == (True, "off", True)
    assert fields["heard_s"] == pytest.approx(2.0, abs=0.1)
    assert fields["speech_starts"] == 1
    assert set(fields) == {
        "call_id",
        "heard_s",
        "speech_starts",
        "refused_speech_s",
        "room_db",
        "caller_db",
        "gate",
        "cleaner",
        "strict_detector",
        "nearfield",
    }
    assert fields["nearfield"] is False  # no Nearfield tap given to this detector
    assert inner.cleaned_up
