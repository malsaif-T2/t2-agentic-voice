"""Whisper's own detection of a turn said over a reply, under `stt.live_language = "detected"`
(voice/stt_bridge.py, voice/stt_requests.py; D-103's amendment of 2026-11-26, the owner after
Agent Lab's try 5): such a turn is detected as any turn. An English question said over an Arabic
reply moves the call by its whole overlap, the turn's own transcript reusing it, its window going
in the call's language alone; a short word said over a reply goes once; and when the caller went
on after a short overlap part, the turn's own request detects."""

from __future__ import annotations

from typing import TYPE_CHECKING

from t2_agentic_voice.voice.session.session_events import Transcribed

from tests.t2_agentic_voice.voice.detect_support import (
    QUESTION,
    TRANSLATED,
    YES,
    OverReply,
    Whisper,
)
from tests.t2_agentic_voice.voice.detect_support import own as _own
from tests.t2_agentic_voice.voice.detect_support import rest as _rest
from tests.t2_agentic_voice.voice.detect_support import run as _run
from tests.t2_agentic_voice.voice.detect_support import say as _say
from tests.t2_agentic_voice.voice.detect_support import say_over as _say_over
from tests.t2_agentic_voice.voice.detect_support import speech as _speech
from tests.t2_agentic_voice.voice.detect_support import turn as _turn
from tests.t2_agentic_voice.voice.kit import START_S, audio_frames

if TYPE_CHECKING:
    from pipecat.pipeline.worker import PipelineWorker


def test_an_english_question_said_over_a_reply_moves_the_call_by_its_whole_overlap() -> None:
    """The owner after try 5 of plan 012: a turn begun over a reply is detected as any turn. Its
    window, the start of its speech, goes in the call's language alone; its whole overlap goes
    twice at once and moves the call, the turn's own transcript reusing it, so the next short
    turn goes in English."""
    port = Whisper(told=["ما هي", TRANSLATED, "yes"], detected=[(QUESTION, "English")])

    async def body(session: OverReply, worker: PipelineWorker) -> None:
        await _say_over(session, worker, _rest(2.0))
        await _say(session, worker, _turn(0.4))

    session = _run(port, body, over={0})
    window, whole, detecting, after = port.calls
    assert window == whole == ("ar", "arabic prompt") and detecting == (None, None)
    assert after == ("en", "english prompt")
    heard = [(e.turn_id, e.part, e.switched) for e in session.of(Transcribed)]
    assert heard == [
        (0, "window", False),
        (0, "overlap", True),
        (0, "turn", True),
        (1, "turn", False),
    ]
    own = _own(session)[0].transcript
    assert own is not None and (own.text, own.language) == (QUESTION, "en")


def test_a_short_word_said_over_a_reply_goes_in_the_calls_language_alone() -> None:
    """A listening sound over a reply, under `detect_from_s` of voiced speech: its window and its
    whole overlap each go once, so the overlap's verdict waits on no second request."""
    port = Whisper(told=[YES, YES])

    async def body(session: OverReply, worker: PipelineWorker) -> None:
        await _say_over(session, worker, _rest(0.4))

    _run(port, body, over={0})
    assert port.calls == [("ar", "arabic prompt")] * 2


def test_speech_after_a_short_overlap_part_detects_with_the_turns_own_request() -> None:
    """A short start over a reply, then the caller goes on in the same turn: the overlap part
    goes once, and the turn's own request, holding all of it, goes twice and moves the call."""
    from pipecat.frames.frames import VADUserStartedSpeakingFrame

    port = Whisper(told=["ما", TRANSLATED, "yes"], detected=[(QUESTION, "English")])
    again = [*audio_frames(START_S), VADUserStartedSpeakingFrame(start_secs=START_S)]

    async def body(session: OverReply, worker: PipelineWorker) -> None:
        resumed = [*_speech(0.1), *audio_frames(0.2, loud=False), *again, *_rest(1.5)]
        await _say_over(session, worker, resumed)
        await _say(session, worker, _turn(0.4))

    session = _run(port, body, over={0})
    assert port.calls == [
        ("ar", "arabic prompt"),  # the overlap part: 0.4 s of voiced speech, and no window
        ("ar", "arabic prompt"),  # the turn's own, and naming none at once
        (None, None),
        ("en", "english prompt"),
    ]
    assert [e.switched for e in _own(session)] == [True, False]
