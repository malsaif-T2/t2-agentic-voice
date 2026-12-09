"""The second look's side in the speech-to-text bridge (voice/stt_look.py; plan 018's Fix 2,
D-159), in real time on short delays: `look_s` after the detector's stop of a pause Smart Turn
calls unfinished, the kept request's answer is handed as `PauseWords`, once it came, never as a
`Transcribed`, and the close still takes it as the turn's own with no request more; while the
turn is at that pause the bridge says it may end (`paused`); speech before the look drops it and
the next unfinished pause looks again at all the words; the close drops it; and a pause called
complete, a turn marked an overlap, or the look off hands none."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import TYPE_CHECKING

from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.pipecat_events import FailureReport
from t2_agentic_voice.voice.session.io import SYSTEM_CLOCK
from t2_agentic_voice.voice.session.session_events import (
    PauseWords,
    SessionEvent,
    Transcribed,
    Transcribing,
    TurnClosed,
)
from t2_agentic_voice.voice.session_bridge import EventStream
from t2_agentic_voice.voice.stt_bridge import TurnSTTBridge
from t2_agentic_voice.voice.turn_hold import PauseEnd, TurnHeldFrame, TurnUnfinishedFrame
from t2_agentic_voice.voice.turns import turn_processors

from tests.t2_agentic_voice.voice.kit import (
    START_S,
    PauseAnalyzer,
    Recorder,
    Tail,
    ToneVAD,
    audio_frames,
    run_pipeline,
    until,
)
from tests.t2_agentic_voice.voice.test_stt_at_stop import (
    FULL,
    Step,
    _closed,
    _opened,
    _own,
    _resumed,
    _stopped,
    _Watched,
)

if TYPE_CHECKING:
    from pipecat.pipeline.worker import PipelineWorker

LOOK_S = 0.3


def _unfinished() -> list[Step]:
    return [*_stopped(), 0.05, TurnUnfinishedFrame()]


def _looked(
    port: _Watched, steps: Sequence[Step], *, look_s: float | None = LOOK_S
) -> tuple[Recorder, list[bool]]:
    """The bridge of a talker call, its request at the stop and its look `look_s` after it, fed
    `steps`, then left 0.5 s for a look to come and the turn closed; with what `paused` said of
    turn 0 at each look's pause, asked once its words came (the step `"paused"`)."""
    events, session = EventStream(SYSTEM_CLOCK), Recorder()
    report = FailureReport(call_id="call-1", emit=lambda event: None, clock=SYSTEM_CLOCK)
    stt = TurnSTTBridge(
        stt=port,
        events=events,
        report=report,
        start_s=START_S,
        early=True,
        at_stop=True,
        look_s=look_s,
    )
    paused: list[bool] = []

    async def feed(worker: PipelineWorker) -> None:
        events.start(session)
        for step in steps:
            if isinstance(step, float):
                await asyncio.sleep(step)
            elif callable(step):
                step(stt)
            else:
                await worker.queue_frame(step)
        await asyncio.sleep(0.5)
        for look in session.of(PauseWords):
            paused.append(stt.paused(look.turn_id, look.stopped_at))
        for frame in _closed():
            await worker.queue_frame(frame)
        await asyncio.sleep(0.4)
        paused.extend(stt.paused(look.turn_id, look.stopped_at) for look in session.of(PauseWords))
        await events.close()

    asyncio.run(run_pipeline([stt], feed))
    return session, paused


def test_the_look_hands_the_kept_words_after_its_time_and_the_close_still_takes_them() -> None:
    port = _Watched([FULL], delay_s=0.05)
    session, paused = _looked(port, [*_opened(), *_unfinished()])
    (look,) = session.of(PauseWords)
    assert look.words.transcript is not None and look.words.transcript.text == FULL
    assert look.due_at - look.stopped_at >= LOOK_S - 0.01 and look.at >= look.due_at
    assert look.turn_id == 0 and look.words.part == "held"
    (own,) = _own(session)
    assert own.kept and own.transcript == look.words.transcript and len(port.calls) == 1
    assert [e.part for e in session.of(Transcribed)] == ["turn"]  # the look's never handed
    assert paused == [True, False]  # at its pause until the close


def test_words_that_come_after_the_look_is_due_are_handed_when_they_come() -> None:
    port = _Watched([FULL], delay_s=0.6)
    session, _ = _looked(port, [*_opened(), *_unfinished(), 0.3])
    (look,) = session.of(PauseWords)
    assert look.at - look.due_at >= 0.2  # waited for the request
    assert look.words.transcript is not None and look.words.transcript.text == FULL


def test_speech_before_the_look_drops_it_and_the_next_pause_looks_at_all_the_words() -> None:
    port = _Watched(["I want to", FULL], delay_s=0.05)
    steps: list[Step] = [*_opened(), *_unfinished(), 0.1, *_resumed(held=False), *_unfinished()]
    session, paused = _looked(port, steps)
    (look,) = session.of(PauseWords)
    assert look.words.transcript is not None and look.words.transcript.text == FULL
    second_stop = session.of(Transcribing)[1].at
    assert abs(look.stopped_at - second_stop) < 0.05 and paused == [True, False]


def test_speech_after_the_words_came_leaves_the_pause_no_longer_open() -> None:
    port = _Watched(["I want to", FULL], delay_s=0.05)
    steps: list[Step] = [*_opened(), *_unfinished(), LOOK_S + 0.2, *_resumed(held=False)]
    session, paused = _looked(port, steps)
    (look,) = session.of(PauseWords)
    assert look.words.transcript is not None and look.words.transcript.text == "I want to"
    assert paused == [False, False]  # speech since: the look may no longer end the turn


def test_the_close_before_the_look_drops_it() -> None:
    port = _Watched([FULL], delay_s=0.05)
    session, _ = _looked(port, [*_opened(), *_unfinished(), 0.05, *_closed()])
    assert session.of(PauseWords) == [] and len(_own(session)) == 1


def test_a_pause_called_complete_an_overlap_or_the_look_off_hands_none() -> None:
    complete: list[Step] = [*_opened(), *_stopped(), 0.05, TurnHeldFrame()]
    overlap: list[Step] = [*_opened(), 0.1, lambda stt: stt.hear_overlap(0, 750), *_unfinished()]
    for steps, look_s in [(complete, LOOK_S), (overlap, LOOK_S), (_unfinished_turn(), None)]:
        session, _ = _looked(_Watched([FULL, FULL, FULL]), steps, look_s=look_s)
        assert session.of(PauseWords) == []


def _unfinished_turn() -> list[Step]:
    return [*_opened(), *_unfinished()]


class _Ending(Recorder):
    """A session that, as the pipeline does on its `EndPause`, ends each turn at a pause looked
    at, while it is still there."""

    def __init__(self, stt: TurnSTTBridge, look: PauseEnd) -> None:
        super().__init__()
        self.stt, self.look = stt, look
        self.ended: list[bool] = []

    async def handle(self, event: SessionEvent) -> None:
        await super().handle(event)
        if isinstance(event, PauseWords):
            paused = self.stt.paused(event.turn_id, event.stopped_at)
            self.ended.append(paused and self.look.end())


def test_the_turn_processors_end_the_turn_at_the_look_with_the_kept_words() -> None:
    """The real turn processors, every pause unfinished, the stop timeout at 3 s: the look's
    end closes the turn about `LOOK_S` after the stop, its own words the kept request's."""
    from pipecat.frames.frames import VADUserStoppedSpeakingFrame

    port = _Watched([FULL], delay_s=0.05)
    look = PauseEnd()
    turns = TurnSettings(early_at_stop=True, max_silence_ms=3000)
    vad, user_turns = turn_processors(
        ToneVAD(), PauseAnalyzer(incomplete=1_000), turns, unfinished=True, look=look
    )
    events = EventStream(SYSTEM_CLOCK)
    report = FailureReport(call_id="call-1", emit=lambda event: None, clock=SYSTEM_CLOCK)
    stt = TurnSTTBridge(
        stt=port,
        events=events,
        report=report,
        start_s=START_S,
        early=True,
        at_stop=True,
        look_s=LOOK_S,
    )
    session, tail = _Ending(stt, look), Tail()

    async def feed(worker: PipelineWorker) -> None:
        events.start(session)
        frames = [*audio_frames(0.2, loud=False), *audio_frames(0.4)]
        for frame in [*frames, *audio_frames(0.6, loud=False)]:
            await worker.queue_frame(frame)
        await until(lambda: bool(_own(session)), timeout=2.0)
        await events.close()

    asyncio.run(run_pipeline([vad, user_turns, stt, tail], feed))
    (own,), (closed,) = _own(session), session.of(TurnClosed)
    assert session.ended == [True] and own.kept and len(port.calls) == 1
    assert own.transcript is not None and own.transcript.text == FULL
    assert LOOK_S - 0.03 <= closed.at - closed.speech_ended_at < LOOK_S + 0.25
    assert len(tail.of(VADUserStoppedSpeakingFrame)) == 1
