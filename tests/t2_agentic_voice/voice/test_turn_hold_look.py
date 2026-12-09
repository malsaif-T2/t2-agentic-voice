"""The second look's end of a turn in the hold's strategy (voice/turn_hold.py's `PauseEnd`; plan
018's Fix 2, D-159): the real turn processor of voice/turns.py, driven by the tone detector and a
turn analyzer that needs no model, its frames timed as they leave it. At a pause Smart Turn
judged unfinished, `end` ends the turn at once, long before the stop timeout, and only once;
speech that starts again leaves it nothing to end until the next unfinished pause; a pause
judged complete keeps its hold, and a read-back's longer wait its own end; and a `PauseEnd`
bound to nothing ends nothing."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.turn_hold import LongerWait, PauseEnd
from t2_agentic_voice.voice.turns import turn_processors

from tests.t2_agentic_voice.voice.kit import PauseAnalyzer, ToneVAD, audio_frames, run_pipeline
from tests.t2_agentic_voice.voice.test_turn_hold_longer import _Timed

if TYPE_CHECKING:
    from pipecat.pipeline.worker import PipelineWorker

# A stop timeout far past the look, and the hold after a "complete".
TURNS = TurnSettings(complete_hold_ms=300, max_silence_ms=1500)
UNFINISHED = 1_000  # every pause of a turn judged unfinished
END_S = 0.3  # when the look asks, after the detector's stop


def _look(
    analyzer: PauseAnalyzer, *, longer: LongerWait | None = None, again: bool = False
) -> tuple[float, list[bool]]:
    """From the detector's last stop to the turn's one end, in seconds, a tone of 0.4 s said
    (twice, with `again`, the second begun once the first pause was judged), `end` asked
    `END_S` after each stop, and again at once; with what each `end` said."""
    from pipecat.frames.frames import (
        UserStoppedSpeakingFrame,
        VADUserStartedSpeakingFrame,
        VADUserStoppedSpeakingFrame,
    )

    look = PauseEnd()
    vad, user_turns = turn_processors(
        ToneVAD(), analyzer, TURNS, longer, unfinished=True, look=look
    )
    tail = _Timed()
    said: list[bool] = []

    async def pause(worker: PipelineWorker, stops: int) -> None:
        """The tone, then the silence after it, until the detector's `stops`th stop."""
        for frame in [*audio_frames(0.4), *audio_frames(0.4, loud=False)]:
            await worker.queue_frame(frame)
        while len(tail.of(VADUserStoppedSpeakingFrame)) < stops:
            await asyncio.sleep(0.01)

    async def feed(worker: PipelineWorker) -> None:
        for frame in audio_frames(0.2, loud=False):
            await worker.queue_frame(frame)
        await pause(worker, 1)
        if again:
            await asyncio.sleep(0.05)  # the first pause judged
            for frame in audio_frames(0.4):
                await worker.queue_frame(frame)
            while len(tail.of(VADUserStartedSpeakingFrame)) < 2:
                await asyncio.sleep(0.01)
            said.append(look.end())  # speech again: no pause to end
            await pause(worker, 2)
        await asyncio.sleep(END_S)
        said.extend([look.end(), look.end()])
        while not tail.of(UserStoppedSpeakingFrame):
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)  # no second end follows

    asyncio.run(run_pipeline([vad, user_turns, tail], feed))
    (end,) = tail.when(UserStoppedSpeakingFrame)
    return end - tail.when(VADUserStoppedSpeakingFrame)[-1], said


def test_the_look_ends_an_unfinished_pause_at_once_and_only_once() -> None:
    gap, said = _look(PauseAnalyzer(UNFINISHED))
    assert END_S - 0.03 <= gap < END_S + 0.2  # not the stop timeout's 1.5 s
    assert said == [True, False]


def test_speech_again_leaves_nothing_to_end_until_the_next_unfinished_pause() -> None:
    gap, said = _look(PauseAnalyzer(UNFINISHED), again=True)
    assert said == [False, True, False]
    assert END_S - 0.03 <= gap < END_S + 0.2


def test_a_pause_judged_complete_keeps_its_hold() -> None:
    gap, said = _look(PauseAnalyzer())
    assert said == [False, False]
    assert 0.28 <= gap < 0.55  # the hold's end


def test_a_read_backs_longer_wait_keeps_its_own_end() -> None:
    gap, said = _look(PauseAnalyzer(UNFINISHED), longer=LongerWait(seconds=0.7, on=True))
    assert said == [False, False]
    assert 0.67 <= gap < 0.9


def test_a_pause_end_bound_to_nothing_ends_nothing() -> None:
    assert PauseEnd().end() is False
