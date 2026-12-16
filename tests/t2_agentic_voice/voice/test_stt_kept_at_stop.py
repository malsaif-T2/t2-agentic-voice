"""Plan 018's Fix 1 (voice/stt_held.py, amending D-120): under `turns.early_at_stop` a pause Smart
Turn calls unfinished keeps the request sent at the detector's stop, unhanded; a turn the silence
then closes with no speech since takes its answer as its own, marked `kept`, with no second
request, in flight or answered already, and the language that request named is decided again
(under `classified` the stop's decision, never a new one; under `detected` its twin request's
move); speech after the pause still sends again with all of it; a pause called complete is as it
was; with the setting off the close sends its own request, as before; and one that failed before
the close is never reused, the close sending its own (one in flight then is taken as it is)."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.domain.language_switch import DetectRule
from t2_agentic_voice.domain.turn_language import LanguageRule
from t2_agentic_voice.voice.session.io import SYSTEM_CLOCK
from t2_agentic_voice.voice.session.session_events import Transcribed, Transcribing, TurnHeld
from t2_agentic_voice.voice.stt_language import TurnLanguages
from t2_agentic_voice.voice.turn_hold import TurnHeldFrame, TurnUnfinishedFrame

from tests.t2_agentic_voice.language_fakes import FakeLanguageClassifier
from tests.t2_agentic_voice.voice.detect_support import QUESTION, TRANSLATED, Whisper
from tests.t2_agentic_voice.voice.kit import Recorder, until
from tests.t2_agentic_voice.voice.test_stt_at_stop import (
    FULL,
    Step,
    _at,
    _bridge,
    _closed,
    _opened,
    _own,
    _part,
    _resumed,
    _sent,
    _stopped,
    _Watched,
)
from tests.t2_agentic_voice.voice.test_stt_at_stop_languages import _held_turn, _queue, _run

if TYPE_CHECKING:
    from pipecat.pipeline.worker import PipelineWorker


def _unfinished() -> list[Step]:
    """The detector's stop, then Smart Turn's "unfinished" 0.1 s later."""
    return [*_stopped(), 0.1, TurnUnfinishedFrame()]


@pytest.mark.parametrize("delay_s", [0.3, 0.0], ids=["in flight", "answered"])
def test_a_turn_the_silence_closes_after_an_unfinished_pause_makes_one_request(
    delay_s: float,
) -> None:
    port = _Watched([FULL], delay_s=delay_s)
    session = _bridge(port, [*_opened(), *_unfinished(), *_closed()])
    (sent,), (own,) = session.of(Transcribing), _own(session)
    assert len(port.calls) == 1 and sent.part == "held"  # no second request at the close
    assert own.transcript is not None and own.transcript.text == FULL and own.kept
    assert (own.sent_at, own.audio_s) == (sent.at, sent.audio_s)  # that request's answer
    assert _part(session, "held") == [] and session.of(TurnHeld) == []  # never handed as held
    assert (port.finished, port.cancelled) == (1, 0)


def test_speech_after_an_unfinished_pause_still_sends_with_all_the_speech() -> None:
    """The caller goes on: the first request is left unused, the next stop sends the whole turn,
    and the silence's close after that stop's own unfinished pause takes the second."""
    port = _Watched(["I want to", FULL], delay_s=0.1)
    steps: list[Step] = [*_opened(), *_unfinished(), *_resumed(held=False)]
    steps += [*_unfinished(), *_closed()]
    session = _bridge(port, steps)
    (first, second), (own,) = session.of(Transcribing), _own(session)
    assert (first.part, second.part) == ("held", "held") and second.audio_s > first.audio_s
    assert len(port.calls) == 2 and (port.finished, port.cancelled) == (2, 0)
    assert own.transcript is not None and own.transcript.text == FULL  # all of the speech
    assert own.kept and own.sent_at == second.at


def test_a_pause_called_complete_is_as_it_was() -> None:
    port = _Watched([FULL], delay_s=0.1)
    session = _bridge(port, [*_opened(), *_stopped(), 0.1, TurnHeldFrame(), *_closed()])
    (held,), (own,) = _part(session, "held"), _own(session)
    assert _sent(session) == ["held"] and len(port.calls) == 1
    assert own.transcript == held.transcript and not own.kept and not held.kept
    assert _at(session, TurnHeld) < _at(session, Transcribed, "held")


def test_with_the_setting_off_the_close_sends_its_own_request() -> None:
    port = _Watched([FULL])
    session = _bridge(port, [*_opened(), *_unfinished(), *_closed()], at_stop=False)
    (own,) = _own(session)
    assert _sent(session) == ["turn"] and len(port.calls) == 1 and not own.kept


def test_a_request_that_failed_before_the_close_is_not_reused_the_close_sends_its_own() -> None:
    """The stop's request failed (a timeout): the silence's close sends the turn's own request,
    as before Fix 1, and its words are the turn's, never the failure."""
    port = _Watched([ProviderError("timeout", True), FULL])
    session = _bridge(port, [*_opened(), *_unfinished(), *_closed()])
    (own,) = _own(session)
    assert _sent(session) == ["held", "turn"] and len(port.calls) == 2
    assert own.transcript is not None and own.transcript.text == FULL
    assert own.failure is None and not own.kept


def test_a_kept_request_still_in_flight_at_the_close_is_taken_as_it_is() -> None:
    """In flight at the close, it is the turn's own, its failure then the turn's, as a hold's
    request is: no second request."""
    port = _Watched([ProviderError("timeout", True), FULL], delay_s=0.3)
    session = _bridge(port, [*_opened(), *_unfinished(), *_closed()])
    (own,) = _own(session)
    assert _sent(session) == ["held"] and len(port.calls) == 1
    assert own.kept and own.transcript is None and own.failure == "timeout"


@pytest.mark.parametrize("gated", [True, False], ids=["verdict late", "verdict in hand"])
def test_classified_makes_the_kept_requests_decision_again(gated: bool) -> None:
    """The verdict (English) comes after the stop or before it: either way the turn and the
    call keep the language the kept request named, the next turn's request naming it."""
    gate = asyncio.Event()
    classifier = FakeLanguageClassifier([{"ar": 0.1, "en": 0.9}], gate=gate)
    rule = LanguageRule(from_s=2.0, min_share=0.7)
    languages = TurnLanguages(
        clock=SYSTEM_CLOCK, classifier=classifier, codes=("ar", "en"), rule=rule
    )
    if not gated:
        gate.set()

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _queue(worker, *_opened(2.5))
        await until(lambda: len(classifier.calls) == 1)
        if not gated:
            await until(lambda: classifier.answered == 1)
        await _queue(worker, *_stopped())
        await until(lambda: bool(session.of(Transcribing)))
        await _queue(worker, TurnUnfinishedFrame())
        gate.set()
        await until(lambda: classifier.answered == 1)  # in hand by the close
        await _queue(worker, *_closed())
        await until(lambda: len(_own(session)) == 1)
        await _queue(worker, *_opened(0.4))  # too short to classify: the current language
        await _held_turn(session, worker, turns=2)

    port = Whisper(told=["the whole turn", "fine"])
    session = _run(port, body, languages=languages)
    first, second = session.of(Transcribing)
    named = ("ar", "late") if gated else ("en", "classified")
    assert (first.turn_id, first.part, first.language, first.language_by) == (0, "held", *named)
    assert (second.turn_id, second.language) == (1, named[0])  # the call moved as it named
    own = _own(session)[0]
    assert own.kept and own.transcript is not None and own.transcript.text == "the whole turn"
    assert [language for language, _ in port.calls] == [named[0], named[0]]


def test_detected_takes_the_kept_pairs_move_with_no_request_more() -> None:
    """A long turn's request goes twice at the stop, named and detecting; the silence's close
    takes the pair's answer, its detected English, and moves the call to it."""
    port = Whisper(told=[TRANSLATED, "fine"], detected=[(QUESTION, "English")], delay_s=0.2)

    async def body(session: Recorder, worker: PipelineWorker) -> None:
        await _queue(worker, *_opened(2.0), *_stopped())
        await until(lambda: port.held == 2)  # the named and the detecting request, at once
        await _queue(worker, TurnUnfinishedFrame(), *_closed())
        await until(lambda: len(_own(session)) == 1)
        await _queue(worker, *_opened(0.4))
        await _held_turn(session, worker, turns=2)

    session = _run(port, body, detect=DetectRule(from_s=1.2, codes=("ar", "en")))
    own, short = _own(session)
    assert own.kept and own.switched and own.transcript is not None
    assert own.transcript.text == QUESTION
    assert port.calls == [("ar", "arabic prompt"), (None, None), ("en", "english prompt")]
    assert not short.switched and not short.kept
