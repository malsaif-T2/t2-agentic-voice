"""Whisper's own detection in the speech-to-text bridge, under `stt.live_language = "detected"`
(voice/stt_requests.py, voice/stt_bridge.py; domain/language_switch.py's rule), against a fake
Whisper that writes each request in the language it is told, or, told none, in the one it
detects: a turn with `detect_from_s` of voiced speech goes twice at once, the second naming no
language and carrying no prompt; an English question in an Arabic call is the turn's words and
moves the call, so the next short turn is sent in English, and so does the language a provider
reports it heard (`heard_language`, D-100); a short reply heard as English moves
nothing; a turn whose voiced speech is short goes once, however long the silence after it (the
classifier's length gate counted silence: D-086's amendment); the held request detects and the
turn's own reuse of it moves the call (a turn said over a reply: test_stt_detect_overlap.py);
a failed detecting request changes nothing and logs no words; and by default (`session`) a long
turn goes once (GP-18)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.settings.stt import SttSettings
from t2_agentic_voice.domain.language_switch import DetectRule
from t2_agentic_voice.voice.session.session_events import Transcribed, Transcribing
from t2_agentic_voice.voice.stt_requests import detect_rule

from tests.leaks import holding, shown
from tests.t2_agentic_voice.session_fakes import AGENT
from tests.t2_agentic_voice.voice.detect_support import (
    QUESTION,
    TRANSLATED,
    YES,
    Whisper,
)
from tests.t2_agentic_voice.voice.detect_support import own as _own
from tests.t2_agentic_voice.voice.detect_support import run as _run
from tests.t2_agentic_voice.voice.detect_support import say as _say
from tests.t2_agentic_voice.voice.detect_support import turn as _turn

if TYPE_CHECKING:
    from pipecat.pipeline.worker import PipelineWorker

    from tests.t2_agentic_voice.voice.kit import Recorder


def test_an_english_question_in_an_arabic_call_moves_it_and_the_next_yes_goes_in_english() -> None:
    port = Whisper(told=[TRANSLATED, "yes"], detected=[(QUESTION, "English")])

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _say(session, worker, _turn(2.0))
        await _say(session, worker, _turn(0.4))

    session = _run(port, body)
    assert port.calls == [("ar", "arabic prompt"), (None, None), ("en", "english prompt")]
    assert port.most == 2  # both of the long turn's requests at once
    first, second = _own(session)
    assert first.switched and first.transcript is not None
    assert (first.transcript.text, first.transcript.language) == (QUESTION, "en")
    assert not second.switched and second.transcript is not None
    assert second.transcript.language == "en"
    sent = [(e.turn_id, e.language, e.language_by) for e in session.of(Transcribing)]
    assert sent == [(0, "ar", "session"), (0, None, "detected"), (1, "en", "session")]


def test_a_provider_that_reports_the_language_it_heard_moves_the_call_by_it() -> None:
    """ElevenLabs and Soniox leave `language` the request's (none) and give `heard_language`."""
    port = Whisper(told=[TRANSLATED, "yes"], detected=[(QUESTION, "en")], reports_heard=True)

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _say(session, worker, _turn(2.0))
        await _say(session, worker, _turn(0.4))

    session = _run(port, body)
    first, _ = _own(session)
    assert first.switched and first.transcript is not None
    assert (first.transcript.text, first.transcript.language) == (QUESTION, "en")
    assert port.calls[-1] == ("en", "english prompt")


def test_a_short_reply_heard_as_the_other_language_moves_nothing() -> None:
    port = Whisper(told=[YES, "next"], detected=[("Yes, okay, sure.", "English")])

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _say(session, worker, _turn(2.0))
        await _say(session, worker, _turn(0.4))

    session = _run(port, body)
    first, _ = _own(session)
    assert not first.switched and first.transcript is not None
    assert (first.transcript.text, first.transcript.language) == (YES, "ar")
    assert port.calls[-1] == ("ar", "arabic prompt")


def test_a_short_word_before_a_long_silence_goes_once() -> None:
    """0.7 s of speech then the 3 s fallback's silence: 1.0 s of voiced speech, under 1.2 s."""
    port = Whisper(told=["okay"])

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _say(session, worker, _turn(0.7, silence_s=3.0))

    _run(port, body)
    assert port.calls == [("ar", "arabic prompt")]


def test_the_held_request_detects_and_the_turns_own_reuse_moves_the_call() -> None:
    port = Whisper(told=[TRANSLATED, "fine"], detected=[(QUESTION, "English")])

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _say(session, worker, _turn(2.0, held=True))
        await _say(session, worker, _turn(0.4))

    session = _run(port, body, early=True)
    held = [e for e in session.of(Transcribed) if e.part == "held"]
    assert [e.switched for e in held] == [True]
    assert _own(session)[0].switched
    assert port.calls[-1] == ("en", "english prompt")


def test_a_failed_detecting_request_changes_nothing_and_logs_no_words(
    caplog: pytest.LogCaptureFixture,
) -> None:
    error = ProviderError("timeout", retryable=True)
    port = Whisper(told=[TRANSLATED], detected=[error])

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _say(session, worker, _turn(2.0))

    session = _run(port, body)
    (own,) = _own(session)
    assert not own.switched and own.failure is None and own.transcript is not None
    assert own.transcript.text == TRANSLATED
    assert [r.getMessage() for r in caplog.records].count("stt_detect_failed") == 1
    assert holding(TRANSLATED, shown(caplog=caplog)) == []


def test_by_default_a_long_turn_goes_once_in_the_calls_language() -> None:
    """GP-18: `session` stays the library's default, and no call of it detects."""
    assert SttSettings().live_language == "session" and SttSettings().detect_from_s == 1.2
    assert detect_rule(AGENT, VoiceSettings(env="test")) is None
    detected = VoiceSettings(env="test", stt=SttSettings(live_language="detected"))
    rule = detect_rule(AGENT, detected)
    assert isinstance(rule, DetectRule) and (rule.from_s, set(rule.codes)) == (1.2, {"ar", "en"})
    port = Whisper(told=[TRANSLATED])

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _say(session, worker, _turn(2.0))

    _run(port, body, detect=None)
    assert port.calls == [("ar", "arabic prompt")]


@pytest.mark.parametrize("provider", ["cohere", "speechmatics"])
def test_a_provider_that_detects_no_language_sends_no_second_request(provider: str) -> None:
    """Cohere's model and Speechmatics' pack report no language they heard: a second request
    would only wait for an answer naming none (or, from Cohere, the Arabic it was sent)."""
    stt = SttSettings(live_language="detected", provider=provider)  # type: ignore[arg-type]
    assert detect_rule(AGENT, VoiceSettings(env="test", stt=stt)) is None


def test_a_detecting_answer_naming_no_language_moves_nothing() -> None:
    """What a provider that hears no language answers a request naming none (Cohere's adapter
    reports none, though it sends Arabic): the turn in the call's language stands."""
    port = Whisper(told=[TRANSLATED, "next"], detected=[(QUESTION, None)])

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _say(session, worker, _turn(2.0))
        await _say(session, worker, _turn(0.4))

    session = _run(port, body)
    first, _ = _own(session)
    assert not first.switched and first.transcript is not None
    assert (first.transcript.text, first.transcript.language) == (TRANSLATED, "ar")
    assert port.calls[-1] == ("ar", "arabic prompt")
