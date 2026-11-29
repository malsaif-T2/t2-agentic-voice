"""The fakes and frames of the bridge's detection tests (test_stt_detect.py,
test_stt_detect_overlap.py, and beside them test_stt_hinted.py, test_stt_single.py and
test_stt_at_stop_languages.py), under `stt.live_language = "detected"`: a fake Whisper that writes
each request in the language it is told, or, told none, in the one it detects; a session that
marks chosen turns overlaps as they open, as the session does for a turn begun over a reply; the
bridge run with them, the call named Arabic; and a turn's frames."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.domain.language_switch import DetectRule
from t2_agentic_voice.domain.ports.speech_to_text import AudioClip, Transcript
from t2_agentic_voice.voice.pipecat_events import FailureReport
from t2_agentic_voice.voice.session.io import SYSTEM_CLOCK
from t2_agentic_voice.voice.session.session_events import SessionEvent, Transcribed, TurnOpened
from t2_agentic_voice.voice.session_bridge import EventStream
from t2_agentic_voice.voice.stt_bridge import TurnSTTBridge
from t2_agentic_voice.voice.turn_hold import TurnHeldFrame

from tests.t2_agentic_voice.fakes import FAKE_FLOW
from tests.t2_agentic_voice.voice.kit import (
    START_S,
    STOP_S,
    Recorder,
    audio_frames,
    run_pipeline,
    until,
)

if TYPE_CHECKING:
    from pipecat.frames.frames import Frame
    from pipecat.pipeline.worker import PipelineWorker

RULE = DetectRule(from_s=1.2, codes=("ar", "en"))
PROMPTS = {"ar": "arabic prompt", "en": "english prompt"}
QUESTION = "Which flights go to Dubai tomorrow?"
# The same question, told Arabic: fluent Arabic, wrongly (what Whisper does).
TRANSLATED = "ما هي الرحلات الى دبي"
YES = "ايه"  # eh, yes: alef, yeh, heh
WINDOW_MS = 750  # an overlap's window, as the session asks for it


@dataclass
class Whisper:
    """A fake Whisper: told a language, it writes the next of `told`; told none, the next of
    `detected` (text and the language it heard, or an error), each after `delay_s`, the language
    heard in `heard_language` with `language` None when `reports_heard` (as ElevenLabs and Soniox
    give it); it records each request's language and prompt, and the most requests it held at
    once."""

    told: list[str]
    detected: list[tuple[str, str | None] | ProviderError] = field(default_factory=list)
    delay_s: float = 0.1
    calls: list[tuple[str | None, str | None]] = field(default_factory=list)
    held: int = 0
    most: int = 0
    reports_heard: bool = False
    name: str = "fake"
    data_flow = FAKE_FLOW

    async def transcribe(
        self, clip: AudioClip, *, language: str | None, prompt: str | None
    ) -> Transcript:
        self.calls.append((language, prompt))
        self.held += 1
        self.most = max(self.most, self.held)
        try:
            await asyncio.sleep(self.delay_s)
        finally:
            self.held -= 1
        if language is not None:
            return Transcript(text=self.told.pop(0), language=language, billed_seconds=10.0)
        entry = self.detected.pop(0)
        if isinstance(entry, ProviderError):
            raise entry
        if self.reports_heard:
            return Transcript(text=entry[0], language=None, heard_language=entry[1])
        return Transcript(text=entry[0], language=entry[1], billed_seconds=10.0)

    async def aclose(self) -> None:
        return None


Body = Callable[["OverReply", "PipelineWorker"], Awaitable[None]]


class OverReply(Recorder):
    """A session that marks the turns `over` overlaps as they open (their `HearOverlap`,
    `WINDOW_MS`), as the session does for a turn begun over a reply."""

    def __init__(self, over: set[int]) -> None:
        super().__init__()
        self.over, self.marked = over, set[int]()
        self.stt: TurnSTTBridge | None = None

    async def handle(self, event: SessionEvent) -> None:
        await super().handle(event)
        if self.stt is not None and isinstance(event, TurnOpened) and event.turn_id in self.over:
            self.stt.hear_overlap(event.turn_id, WINDOW_MS)
            self.marked.add(event.turn_id)


def run(
    port: Whisper,
    body: Body,
    *,
    detect: DetectRule | None = RULE,
    early: bool = False,
    over: set[int] | None = None,
) -> OverReply:
    """The bridge with `port`, the call named Arabic, fed by `body`; the turns `over` said over a
    reply."""
    events, session = EventStream(SYSTEM_CLOCK), OverReply(over or set())
    report = FailureReport(call_id="call-1", emit=lambda event: None, clock=SYSTEM_CLOCK)
    stt = TurnSTTBridge(
        stt=port,
        events=events,
        report=report,
        start_s=START_S,
        early=early,
        prompts=PROMPTS,
        detect=detect,
    )
    session.stt = stt

    async def feed(worker: PipelineWorker) -> None:
        events.start(session)
        stt.listen_in("ar")
        await body(session, worker)
        await asyncio.sleep(0.1)
        await events.close()

    asyncio.run(run_pipeline([stt], feed))
    return session


def turn(speech_s: float, *, silence_s: float = 0.2, held: bool = False) -> list[Frame]:
    """A turn: a pre-roll of silence, `speech_s` of speech, the detector's stop, `silence_s` of
    silence (the fallback's, when long), then its end; held first when `held`."""
    return [*opening(), *rest(speech_s, silence_s=silence_s, held=held)]


def opening() -> list[Frame]:
    """A turn's opening: a pre-roll of silence, the detector's start delay of speech, its start
    and the turn's start."""
    from pipecat.frames.frames import UserStartedSpeakingFrame, VADUserStartedSpeakingFrame

    return [
        *audio_frames(1.0, loud=False),
        *audio_frames(START_S),
        VADUserStartedSpeakingFrame(start_secs=START_S),
        UserStartedSpeakingFrame(),
    ]


def speech(speech_s: float) -> list[Frame]:
    """`speech_s` of speech, then the detector's stop delay of silence and its stop."""
    from pipecat.frames.frames import VADUserStoppedSpeakingFrame

    stop = VADUserStoppedSpeakingFrame(stop_secs=STOP_S)
    return [*audio_frames(speech_s), *audio_frames(STOP_S, loud=False), stop]


def rest(speech_s: float, *, silence_s: float = 0.2, held: bool = False) -> list[Frame]:
    """A turn after its opening: `speech_s` of speech, the detector's stop, `silence_s` of
    silence, then its end; held first when `held`."""
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    return [
        *speech(speech_s),
        *([TurnHeldFrame()] if held else []),
        *audio_frames(silence_s, loud=False),
        UserStoppedSpeakingFrame(),
    ]


async def say(session: Recorder, worker: PipelineWorker, frames: Sequence[Frame]) -> None:
    """Queue a turn's frames and wait for its own transcript."""
    count = len(own(session))
    for frame in frames:
        await worker.queue_frame(frame)
    await until(lambda: len(own(session)) > count)


async def say_over(session: OverReply, worker: PipelineWorker, rest: Sequence[Frame]) -> None:
    """A turn begun over a reply: its opening, then, once the session marked it an overlap, the
    `rest` of its frames; wait for its own transcript."""
    marked = len(session.marked)
    for frame in opening():
        await worker.queue_frame(frame)
    await until(lambda: len(session.marked) > marked)
    await say(session, worker, rest)


def own(session: Recorder) -> list[Transcribed]:
    return [e for e in session.of(Transcribed) if e.part == "turn"]
