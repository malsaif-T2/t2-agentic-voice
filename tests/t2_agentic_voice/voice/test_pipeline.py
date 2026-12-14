"""One call's pipeline from its start to its end (voice/pipeline.py): each step of the end bounded,
so no call's end hangs on its session, its runner or a pipeline that never started."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any

import pytest
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.events import Event, NearfieldResumed, NearfieldStopped
from t2_agentic_voice.core.identity import Caller, Consent
from t2_agentic_voice.voice import pipeline as pipeline_module
from t2_agentic_voice.voice.pipeline import CallPipeline
from t2_agentic_voice.voice.session.session_events import Ending

from tests.t2_agentic_voice.fakes import Captured, capturing_output
from tests.t2_agentic_voice.session_fakes import AGENT
from tests.t2_agentic_voice.voice.kit import Recorder, ToneVAD, voice_calls


def _end(
    settings: VoiceSettings,
    step: Callable[[CallPipeline, Recorder], Awaitable[None]],
    *,
    emitted: list[Event] | None = None,
) -> Recorder:
    """Build a call's pipeline with a session that never hangs up, run `step`, then end the
    call from outside and wait for its end; the call's public events kept in `emitted`."""
    built = voice_calls(settings)
    session = Recorder()

    async def run() -> None:
        pipeline = built.calls._pipeline(
            "call-1",
            (ToneVAD(), None),
            caller=Caller(subject="made-up"),
            consent=Consent(version=None, record_audio=False),
            language=AGENT.languages[0],
            output=capturing_output(Captured()),
        )
        await step(pipeline, session)
        pipeline.leave("server")
        pipeline.leave("server")  # once ended, a second end does nothing
        pipeline.fail("media")
        await asyncio.wait_for(pipeline.finished.wait(), timeout=20)

    asyncio.run(run())
    if emitted is not None:
        emitted += built.emitted
    return session


def test_a_session_that_does_not_hang_up_is_ended_all_the_same(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(pipeline_module, "HANGUP_WAIT_S", 0.1)

    async def start(pipeline: CallPipeline, session: Recorder) -> None:
        await pipeline.start(session)

    session = _end(settings, start)
    assert [e.reason for e in session.of(Ending)] == ["server"] and session.closed
    assert "session_did_not_hang_up" in caplog.text


def test_a_pipeline_that_never_started_ends_at_once(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipeline_module, "HANGUP_WAIT_S", 0.0)

    async def nothing(pipeline: CallPipeline, session: Recorder) -> None:
        return None

    assert _end(settings, nothing).events == []


def test_a_runner_that_hangs_or_fails_at_the_end_is_given_up(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The runner's end is bounded by `CLOSE_TIMEOUT_S`, and its own failure is logged by type:
    either way the call ends."""
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(pipeline_module, "HANGUP_WAIT_S", 0.0)
    monkeypatch.setattr(pipeline_module, "CLOSE_TIMEOUT_S", 0.1)

    async def fails() -> None:
        raise RuntimeError("the runner's own text")

    async def hangs() -> None:
        await asyncio.sleep(10)

    for odd in (hangs, fails):

        async def swap(
            pipeline: CallPipeline,
            session: Recorder,
            odd: Callable[[], Coroutine[Any, Any, None]] = odd,
        ) -> None:
            await pipeline.start(session)
            await pipeline.worker.cancel()  # the real runner ends; a stand-in takes its place
            pipeline._run = asyncio.create_task(odd())

        _end(settings, swap)
    lines = [r.getMessage() for r in caplog.records]
    assert "pipeline_cancel_timeout" in lines and "pipeline_failed" in lines
    assert "own text" not in caplog.text


def _flat(processors: list[Any]) -> list[Any]:
    """A pipeline's processors, nested pipelines opened in place."""
    from pipecat.pipeline.pipeline import Pipeline

    found: list[Any] = []
    for processor in processors:
        found += _flat(processor.processors) if isinstance(processor, Pipeline) else [processor]
    return found


def test_under_nearfield_one_nearfield_is_heard_after_the_tap_by_the_detector_and_the_rest(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-161: the Nearfield step comes after the caller's tap (the recording keeps the audio as
    it came) and before the speech detector, speech-to-text and Smart Turn, and the detector
    takes from the step's own Nearfield."""
    from pipecat.processors.audio.vad_processor import VADProcessor
    from t2_agentic_voice.core.settings.noise import NoiseSettings
    from t2_agentic_voice.voice.noise import NearfieldStep
    from t2_agentic_voice.voice.noise_vad import RoomDetector
    from t2_agentic_voice.voice.stt_bridge import TurnSTTBridge
    from t2_agentic_voice.voice.transport import CallerTap

    monkeypatch.setattr(pipeline_module, "HANGUP_WAIT_S", 0.0)
    near = settings.model_copy(update={"noise": NoiseSettings(nearfield=True)})
    seen: list[list[Any]] = []

    async def look(pipeline: CallPipeline, session: Recorder) -> None:
        seen.append(_flat(pipeline.worker.pipeline.processors))

    _end(near, look)
    (processors,) = seen
    kinds = [CallerTap, NearfieldStep, VADProcessor, TurnSTTBridge]
    at = [next(i for i, p in enumerate(processors) if isinstance(p, kind)) for kind in kinds]
    assert at == sorted(at) and at[1] == at[0] + 1 and at[2] == at[1] + 1
    step, vad = processors[at[1]], processors[at[2]]
    detector = vad._vad_controller._vad_analyzer
    assert isinstance(detector, RoomDetector) and detector._near is step.tap
    assert [p for p in processors if isinstance(p, NearfieldStep)] == [step]  # one a call


def test_nearfield_paused_back_and_stopped_are_the_calls_events(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-161: a Nearfield that pauses, comes back or stops (voice/noise.py's `NearfieldStep`) is
    the call's public `NearfieldStopped` (with `back_in_s` for a pause) and `NearfieldResumed`,
    which the test console and Agent Lab flag; a stop told twice is emitted once."""
    from t2_agentic_voice.core.settings.noise import NoiseSettings
    from t2_agentic_voice.voice.noise import NearfieldStep, _Piece

    monkeypatch.setattr(pipeline_module, "HANGUP_WAIT_S", 0.0)
    near = settings.model_copy(update={"noise": NoiseSettings(nearfield=True)})

    async def stop(pipeline: CallPipeline, session: Recorder) -> None:
        processors = _flat(pipeline.worker.pipeline.processors)
        (step,) = [p for p in processors if isinstance(p, NearfieldStep)]
        step._pause(0.42)
        step._counted(step_piece, 0.02)  # the first piece filtered after it: back
        step._stop("model", None)
        step._stop("model", None)

    step_piece = _Piece(b"", b"", 0.0, filtered=True, at=1e9)
    emitted: list[Event] = []
    _end(near, stop, emitted=emitted)
    nearfield = [e for e in emitted if isinstance(e, NearfieldStopped | NearfieldResumed)]
    assert [e.call_id for e in nearfield] == ["call-1"] * 3
    told = [
        (e.reason, e.late_ms, e.back_in_s) for e in nearfield if isinstance(e, NearfieldStopped)
    ]
    assert told == [("behind", 420, 10), ("model", None, None)]
    assert isinstance(nearfield[1], NearfieldResumed) and nearfield[1].paused_ms == 0
