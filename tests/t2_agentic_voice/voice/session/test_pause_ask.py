"""The second look at a pause Smart Turn called unfinished (voice/session/pause_ask.py; plan 018's
Fix 2, D-159), on the fake session I/O, the virtual clock and a fake chat model: words heard as
nothing and words the lists call complete end the turn at once (`EndPause` naming the pause),
with no request; words the lists call open keep waiting, with none; words they leave go to the
model, whose `complete` ends the turn and whose `open`, failure or timeout (1 s on the call's
clock) keep waiting; a failed request keeps waiting; a pause of a turn that is an overlap, or
said while a read-back awaits its answer, is never looked at; the turn's close cancels a request
in flight; each look is logged once, its words only under `logging.content`, saying whether it
asked to end the turn, and the recording says whether that end came."""

from __future__ import annotations

import asyncio
import logging

import pytest
from pydantic import JsonValue
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.errors import ProviderError, ProviderErrorKind
from t2_agentic_voice.core.settings.logs import LoggingSettings
from t2_agentic_voice.domain.ports.speech_to_text import Transcript
from t2_agentic_voice.testing.llm_fakes import Pause, ScriptedLLM, ScriptStep
from t2_agentic_voice.voice.session.commands import EndPause
from t2_agentic_voice.voice.session.recording import CallRecorder
from t2_agentic_voice.voice.session.session_events import PauseWords, Transcribed

from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.voice.session.overlap_support import two_step
from tests.t2_agentic_voice.voice.session.read_back_support import asked
from tests.t2_agentic_voice.voice.session.session_support import greeted
from tests.t2_agentic_voice.voice.session.talker_support import (
    MODEL,
    Step,
    answer,
    settle,
    talked,
    talker_call,
)
from tests.t2_agentic_voice.voice.session.yes_support import FakeJobs, FakeYesRule, confirm_call

UNPLACED = "I want the cheapest flight on Friday"  # neither list's
COMPLETE, OPEN = ScriptedLLM.reply("complete"), ScriptedLLM.reply("open")


def _words(turn_id: int, text: str | None, *, no_speech: float | None = None) -> Transcribed:
    """The kept request's answer: `text`, or a failure when None."""
    transcript = None
    if text is not None:
        transcript = Transcript(text=text, language="en", no_speech_prob=no_speech)
    failure: ProviderErrorKind | None = "timeout" if text is None else None
    return Transcribed(
        turn_id=turn_id,
        at=0.0,
        audio_s=1.0,
        sent_at=0.0,
        transcript=transcript,
        failure=failure,
        part="held",
    )


def _call(
    settings: VoiceSettings, *entries: tuple[ScriptStep, ...]
) -> tuple[FakeSessionIO, ScriptedLLM]:
    llm = ScriptedLLM(entries)
    io, _session, _talker = talker_call(settings, _one_answer, overlap_model=llm)
    llm.clock = io.clock
    return io, llm


def _one_answer(turn: TalkerTurn) -> list[Step]:
    return answer("Made-up answer.")


async def _paused(io: FakeSessionIO, words: Transcribed, *, wait_s: float = 0.0) -> None:
    """The call is greeted; turn 0 opens and pauses, its pause is looked at 1.2 s after the
    detector heard it begin, then `wait_s` passes."""
    await greeted(io)
    await io.turn_opened(0)
    await io.clock.advance(1.0)
    stopped_at = io.clock.now()
    await io.clock.advance(1.2)
    await io.pause_words(0, words, stopped_at=stopped_at)
    await settle()
    await io.clock.advance(wait_s)
    await settle()


def _ended(io: FakeSessionIO) -> list[EndPause]:
    """The `EndPause` the look would give: the one naming its pause."""
    (look,) = [event for event in io.events if isinstance(event, PauseWords)]
    return [EndPause(turn_id=look.turn_id, stopped_at=look.stopped_at)]


def _looks(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    return [getattr(r, "fields", {}) for r in caplog.records if r.getMessage() == "second_look"]


def _look(
    settings: VoiceSettings,
    caplog: pytest.LogCaptureFixture,
    words: Transcribed,
    *entries: tuple[ScriptStep, ...],
    wait_s: float = 0.0,
    level: int = logging.INFO,
) -> tuple[FakeSessionIO, ScriptedLLM, dict[str, object]]:
    io, llm = _call(settings, *entries)

    async def drive() -> None:
        await _paused(io, words, wait_s=wait_s)
        await io.ending()
        await io.close()

    caplog.set_level(level, logger="t2_agentic_voice")
    asyncio.run(drive())
    (look,) = _looks(caplog)
    return io, llm, look


@pytest.mark.parametrize(
    ("text", "no_speech"),
    [("", None), ("   ", None), ("Thank you.", 0.9), ("...", None)],
    ids=["nothing", "spaces", "silence-probability", "no-letters"],
)
def test_words_heard_as_nothing_end_the_turn_with_no_request(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture, text: str, no_speech: float | None
) -> None:
    io, llm, look = _look(settings, caplog, _words(0, text, no_speech=no_speech))
    assert io.commands.of(EndPause) == _ended(io)
    assert (look["way"], look["end_asked"]) == ("empty", True) and not llm.requests


@pytest.mark.parametrize("text", ["Thank you.", "Hello?", "No.", "السلام عليكم.", "تمام، شكرًا."])
def test_words_the_lists_call_complete_end_the_turn_with_no_request(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture, text: str
) -> None:
    io, llm, look = _look(settings, caplog, _words(0, text))
    assert io.commands.of(EndPause) == _ended(io)
    assert (look["way"], look["end_asked"], look["look_ms"]) == ("list", True, 1200)
    assert look["words_late_ms"] == 0 and not llm.requests


@pytest.mark.parametrize("text", ["Um, give me a second.", "I want to fly to", "أبي رحلة إلى"])
def test_words_the_lists_call_open_keep_waiting_with_no_request(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture, text: str
) -> None:
    io, llm, look = _look(settings, caplog, _words(0, text))
    assert not io.commands.of(EndPause) and not llm.requests
    assert (look["way"], look["end_asked"], look["by"]) == ("kept", False, "list")


def test_the_models_complete_ends_the_turn_its_request_the_overlaps_path(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture
) -> None:
    io, llm, look = _look(settings, caplog, _words(0, UNPLACED), COMPLETE)
    assert io.commands.of(EndPause) == _ended(io)
    assert (look["way"], look["end_asked"]) == ("model", True)
    (request,) = llm.requests
    assert (request.model, request.reasoning_effort, request.max_output_tokens) == (
        MODEL,
        "low",
        256,
    )
    said = request.messages[1].content
    assert UNPLACED in said and "Welcome to the test line" in said  # the greeting, last heard


@pytest.mark.parametrize(
    ("entry", "way", "extra"),
    [
        (OPEN, "kept", ("by", "model")),
        (ScriptedLLM.reply("maybe complete"), "kept", ("by", "model")),
        ((ProviderError("server_error", True),), "failed", ("failure", "failed")),
        ((Pause(1.5), *COMPLETE), "failed", ("failure", "timeout")),
    ],
    ids=["open", "not-one-word", "failure", "timeout"],
)
def test_anything_but_the_models_complete_keeps_waiting(
    settings: VoiceSettings,
    caplog: pytest.LogCaptureFixture,
    entry: tuple[ScriptStep, ...],
    way: str,
    extra: tuple[str, str],
) -> None:
    io, llm, look = _look(settings, caplog, _words(0, UNPLACED), entry, wait_s=2.0)
    assert not io.commands.of(EndPause) and len(llm.requests) == 1
    assert (look["way"], look["end_asked"], look[extra[0]]) == (way, False, extra[1])
    assert UNPLACED not in caplog.text  # never the words, outside dev's content logs


def test_the_timeout_is_one_second_on_the_calls_clock(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture
) -> None:
    entry = (Pause(0.9), *COMPLETE)
    io, _llm, look = _look(settings, caplog, _words(0, UNPLACED), entry, wait_s=1.0)
    assert io.commands.of(EndPause) == _ended(io)
    assert (look["way"], look["model_ms"]) == ("model", 900)


def test_a_failed_request_keeps_waiting(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture
) -> None:
    io, llm, look = _look(settings, caplog, _words(0, None))
    assert not io.commands.of(EndPause) and not llm.requests
    assert (look["way"], look["failure"]) == ("failed", "timeout")


def test_a_call_with_no_chat_model_keeps_waiting_on_unplaced_words(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture
) -> None:
    io, _session, _talker = talker_call(settings, _one_answer)

    async def drive() -> None:
        await _paused(io, _words(0, UNPLACED))
        await io.ending()
        await io.close()

    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    asyncio.run(drive())
    assert not io.commands.of(EndPause)
    assert [(look["way"], look["by"]) for look in _looks(caplog)] == [("kept", "no_model")]


def test_the_turns_close_cancels_the_request_in_flight(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture
) -> None:
    io, llm = _call(settings, (Pause(0.8), *COMPLETE))

    async def drive() -> None:
        await _paused(io, _words(0, UNPLACED), wait_s=0.5)
        await io.turn_closed(0)  # the silence limit, first
        await io.clock.advance(1.0)
        await settle()
        await io.ending()
        await io.close()

    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    asyncio.run(drive())
    assert not io.commands.of(EndPause) and len(llm.requests) == 1 and not _looks(caplog)
    assert [r.getMessage() for r in caplog.records].count("second_look_dropped") == 1


def test_an_overlaps_pause_is_never_looked_at(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture
) -> None:
    llm = ScriptedLLM([])
    io, _session, _talker = talker_call(two_step(settings), _one_answer, overlap_model=llm)
    llm.clock = io.clock

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "How do I reset it?")
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.clock.advance(0.2)
        await io.turn_opened(1)  # over the reply: an overlap
        await io.pause_words(1, _words(1, "Thank you."), stopped_at=io.clock.now())
        await settle()
        await io.ending()
        await io.close()

    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    asyncio.run(drive())
    assert not io.commands.of(EndPause) and not llm.requests
    assert [(look["way"], look["by"]) for look in _looks(caplog)] == [("kept", "excluded")]


def test_a_pause_while_a_read_back_awaits_its_answer_is_never_looked_at(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture, yes_rule: FakeYesRule
) -> None:
    io, _session, _talker = confirm_call(settings, FakeJobs())

    async def drive() -> None:
        await asked(io)
        await io.clock.advance(5.0)
        await io.turn_opened(1)
        await io.pause_words(1, _words(1, "Thank you."), stopped_at=io.clock.now())
        await settle()
        await io.ending()
        await io.close()

    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    asyncio.run(drive())
    assert not io.commands.of(EndPause)
    assert [(look["way"], look["by"]) for look in _looks(caplog)] == [("kept", "excluded")]


@pytest.mark.parametrize(
    ("after", "ended"),
    [("closed-at-the-pause", True), ("closed-later", False), ("paused-again", False)],
)
def test_the_recording_says_whether_an_end_asked_for_came(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch, after: str, ended: bool
) -> None:
    """The look's line says only that it asked (`end_asked`); `second_look_end`, once known,
    says whether the turn then closed at that pause, or not: the caller went on, the turn
    closing at a later stop or pausing again first. Never with words."""
    seen: list[dict[str, object]] = []
    line = CallRecorder.line

    def spied(self: CallRecorder, at: float, event: str, **fields: JsonValue) -> None:
        if event.startswith("second_look"):
            seen.append({"event": event, **fields})
        line(self, at, event, **fields)

    monkeypatch.setattr(CallRecorder, "line", spied)
    io, _llm = _call(settings)

    async def drive() -> None:
        await _paused(io, _words(0, "Thank you."))
        (look,) = [event for event in io.events if isinstance(event, PauseWords)]
        await io.clock.advance(0.5)
        if after == "paused-again":
            await io.pause_words(0, _words(0, "I want to fly to"), stopped_at=io.clock.now())
        stop = look.stopped_at if after == "closed-at-the-pause" else io.clock.now()
        await io.turn_closed(0, speech_ended_at=stop)
        await settle()
        await io.ending()
        await io.close()

    asyncio.run(drive())
    assert seen[0] == {"event": "second_look", "turn_id": 0, "way": "list", "end_asked": True}
    ends = [each for each in seen if each["event"] == "second_look_end"]
    assert ends == [{"event": "second_look_end", "turn_id": 0, "ended": ended}]


def test_the_words_are_logged_only_under_content_logs(
    settings: VoiceSettings, caplog: pytest.LogCaptureFixture
) -> None:
    """At DEBUG, only with `logging.content` (dev's); the look's own line never holds them."""
    words = _words(0, "Thank you so much.")
    _look(settings, caplog, words, level=logging.DEBUG)
    assert "Thank you so much." not in caplog.text
    caplog.clear()
    content = settings.model_copy(update={"logging": LoggingSettings(content=True)})
    _look(content, caplog, words, level=logging.DEBUG)
    (logged,) = [r for r in caplog.records if r.getMessage() == "second_look_words"]
    assert logged.levelno == logging.DEBUG
    assert getattr(logged, "fields", {})["words"] == "Thank you so much."
