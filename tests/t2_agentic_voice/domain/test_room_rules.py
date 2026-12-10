"""Room rules' pure parts (domain/uncertain_overlaps.py, plan 017): the model's instruction,
byte for byte as before with room rules off and one line longer with them on; which of the
rule's stops the model confirms first (on enough words, or on a stop or wait word not said
near-alone) and which still stop at once (a stop or wait word said near-alone, the stop word as
Whisper mishears it, a repeat request); where a transcript holds a stop or wait word; and the
model's go_on. The session's side is voice/session/test_overlap_room.py's. The texts are written
for these tests, none a golden item's."""

from __future__ import annotations

import hashlib

import pytest
from t2_agentic_voice.core.settings.words import LanguageCode
from t2_agentic_voice.domain.interruptions import Overlap, Verdict, holds_stop, judge, stops_at
from t2_agentic_voice.domain.uncertain_overlaps import (
    MODEL_GO_ON,
    MODEL_STOP,
    NEAR_ALONE_WORDS,
    ROOM_LINE,
    UNCERTAIN_OVERLAP_INSTRUCTION,
    is_unconfirmed_stop,
    uncertain_overlap_request,
)
from t2_agentic_voice.domain.words import PRESET_WORDS

# The instruction run U measured, pinned: room rules off must leave it as it was.
INSTRUCTION_SHA256 = "bd71497ca231e5ef0cde5f2da1f4b18d80d0fc59ce56edd78bd4adbcb01a487d"
STOP_AR = "قف"  # qif, stop: qaf, feh
WANT_AR = "ابغى"  # abgha, I want: alef, beh, ghain, alef maksura
JEDDAH_AR = "جدة"  # Jeddah: jeem, dal, teh marbuta
TRIP_AR = "رحلة"  # rihla, a trip: reh, hah, lam, teh marbuta
INSTEAD_AR = "بدالها"  # badaalha, instead of it


def _verdict(text: str, language: LanguageCode = "en") -> Verdict:
    """The rule's verdict on `text` said over a reply that played nothing yet, with the
    preset's words and the `interruptions` group's defaults."""
    overlap = Overlap(text=text, speech_s=2.0, language=language)
    return judge(
        overlap,
        words=PRESET_WORDS[language],
        no_speech_max=None,
        captions=(),
        min_words=2,
        short_words=2,
        short_s=1.2,
    )


def _confirmed(text: str, language: LanguageCode = "en") -> bool:
    return is_unconfirmed_stop(_verdict(text, language), text, words=PRESET_WORDS[language])


def test_with_room_rules_off_the_instruction_is_byte_for_byte_as_before() -> None:
    digest = hashlib.sha256(UNCERTAIN_OVERLAP_INSTRUCTION.encode("utf-8")).hexdigest()
    assert digest == INSTRUCTION_SHA256
    system, _ = uncertain_overlap_request("a reply", "two words").messages
    assert system.content == UNCERTAIN_OVERLAP_INSTRUCTION


def test_room_rules_add_one_line_about_other_voices_and_nothing_else() -> None:
    off = uncertain_overlap_request("a reply", "two words")
    on = uncertain_overlap_request("a reply", "two words", room=True)
    assert on.messages[0].content == f"{UNCERTAIN_OVERLAP_INSTRUCTION}\n{ROOM_LINE}"
    assert len(on.messages[0].content.splitlines()) == 2 and "\n" not in ROOM_LINE
    assert "TV" in ROOM_LINE and "go_on" in ROOM_LINE
    assert on.messages[1] == off.messages[1]
    bounds = ("model", "reasoning_effort", "max_output_tokens", "temperature", "tools")
    assert [getattr(on, b) for b in bounds] == [getattr(off, b) for b in bounds]


@pytest.mark.parametrize(
    ("text", "kind"),
    [("book a hotel too", "new_words"), ("no I meant Jeddah", "correction")],
    ids=["new-words", "correction"],
)
def test_a_stop_on_enough_words_is_the_models_to_confirm(text: str, kind: str) -> None:
    verdict = _verdict(text)
    assert (verdict.action, verdict.kind, verdict.reason) == ("stop", kind, "enough_words")
    assert _confirmed(text)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("stop", "en"),
        ("please stop", "en"),
        ("okay stop now", "en"),  # three words, the stop word second
        ("hold on", "en"),  # a listed phrase is one word
        ("wait wait", "en"),
        (STOP_AR, "ar"),
        (f"{STOP_AR} {WANT_AR} {JEDDAH_AR}", "ar"),  # qif, I want Jeddah: three words, first
    ],
)
def test_a_stop_or_wait_word_said_near_alone_stops_at_once(
    text: str, language: LanguageCode
) -> None:
    assert _verdict(text, language).reason == "stop_word"
    assert not _confirmed(text, language)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("stop I want Jeddah instead", "en"),  # more than three words
        ("I said stop", "en"),  # the stop word third
        ("the bus stop is near the hotel", "en"),
        (f"{STOP_AR} {WANT_AR} {TRIP_AR} {JEDDAH_AR} {INSTEAD_AR}", "ar"),
    ],
)
def test_a_stop_or_wait_word_among_other_words_is_the_models_to_confirm(
    text: str, language: LanguageCode
) -> None:
    assert _verdict(text, language).reason == "stop_word"
    assert _confirmed(text, language)


def test_near_alone_is_three_words_at_most() -> None:
    assert NEAR_ALONE_WORDS == 3  # PROPOSED, plan 017
    assert not _confirmed("okay stop now")
    assert _confirmed("okay stop now please")


def test_the_stop_word_as_whisper_mishears_it_stops_at_once() -> None:
    """A spelling only Whisper writes for the stop word holds no listed stop word: a short
    utterance by step 2's own rule, it is never the model's to confirm."""
    assert _verdict("waqif").reason == "stop_word"
    assert stops_at("waqif", words=PRESET_WORDS["en"]) == ()
    assert not _confirmed("waqif")


def test_a_repeat_request_and_every_verdict_to_go_on_stop_or_go_on_as_before() -> None:
    assert _verdict("repeat that please").reason == "repeat_word"
    assert not _confirmed("repeat that please")
    for text in ("okay", "uh huh go on", "agent", ""):
        assert _verdict(text).action == "go_on" and not _confirmed(text)
    assert not is_unconfirmed_stop(MODEL_STOP, "book a hotel too", words=PRESET_WORDS["en"])


def test_where_a_transcript_holds_a_stop_or_wait_word_as_the_rule_splits_it() -> None:
    words = PRESET_WORDS["en"]
    assert stops_at("please stop now and hold on", words=words) == (1, 4)
    assert stops_at("book a hotel", words=words) == ()
    for text in ("please stop now", "book a hotel", "hold on"):
        assert holds_stop(text, words=words) is bool(stops_at(text, words=words))


def test_the_models_go_on_lets_the_reply_go_on_with_a_reason_of_its_own() -> None:
    assert (MODEL_GO_ON.action, MODEL_GO_ON.kind, MODEL_GO_ON.reason) == ("go_on", "false", "model")
