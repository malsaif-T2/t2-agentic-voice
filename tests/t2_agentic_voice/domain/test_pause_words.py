"""The second look's word lists (domain/pause_words.py; plan 018's Fix 2, D-159), on words as
Whisper writes them, many from the plan's study of the owner's recorded calls: a question, or a
greeting, thanks, a yes or no or a goodbye said whole, is complete; words that trail off, or end
in a comma, a hyphen, a hesitation, "and", "well", "oh", a preposition, an article or digits (a
question mark after them or not), or ask to wait, are open; everything else is the model's
(None). Saudi and Modern Standard Arabic both, and each list is in the rule's form."""

from __future__ import annotations

import pytest
from t2_agentic_voice.domain.pause_words import PRESET_PAUSE, PauseLists, pause_verdict
from t2_agentic_voice.domain.words import rule_form


@pytest.mark.parametrize(
    "text",
    [
        "Thank you.",
        "Okay, thank you.",
        "Thanks a lot, bye!",
        "Yes, please.",
        "No.",
        "Hi.",
        "Hello?",
        "Who are you?",
        "What?!",
        "Can you book it for Friday?",
        "Um, thank you.",
        "Okay, okay, that's enough. Thank you.",
        "Well, yes",  # "well" and "oh" lead a complete text too
        "Oh, okay",
        "السلام عليكم.",
        "السلام عليكم. السلام عليكم.",
        "تمام، شكرًا.",
        "إي نعم.",
        "مشكور، الله يعطيك العافية",
        "مع السلامة",
        "كم سعر الرحلة؟",
        "‏شكرا‏",  # direction marks around it, as Whisper may write
    ],
)
def test_plain_ends_are_complete(text: str) -> None:
    assert pause_verdict(text) == "complete"


@pytest.mark.parametrize(
    "text",
    [
        "Um, give me a second.",
        "Okay, wait.",
        "Hold on",
        "Oakland and you took it for-",
        "I want to fly to",
        "I want to go...",
        "I want to go…",
        "My number is 0555 123",
        "My number is 055?",  # digits being read, whatever mark Whisper ends them with
        "0 5 5?",
        "055 123?",
        "Okay, well.",  # a thought "well" or "oh" leads, left there
        "Yes, well",
        "No, oh",
        "The flight from Riyadh,",
        "Thank you, um.",
        "Hmm.",
        "اممم.",
        "أبي أروح الرياض و",
        "أبي رحلة إلى",
        "نعم، لحظة",
        "عطني ثانية",
        "رقم الحجز ١٢٣",
        "رقمي ٠٥٥؟",
    ],
)
def test_words_left_mid_thought_are_open(text: str) -> None:
    assert pause_verdict(text) == "open"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "I want the cheapest flight on Friday.",
        "Yes, we are too.",
        "All right, go on.",
        "Hello. Hi, Cindy.",
        "لو سمحت",  # "please" alone may open a request
        "قل لهم يخلون الوجبة كبيرة بدل وسط وبس.",
        "أعد.",
    ],
)
def test_everything_else_is_the_models(text: str) -> None:
    assert pause_verdict(text) is None


def test_each_list_is_in_the_rules_form_once() -> None:
    for lists in PRESET_PAUSE.values():
        for words in (lists.complete, lists.wait, lists.ends, lists.fillers):
            assert words and list(words) == list(dict.fromkeys(words))
            assert all(word == rule_form(word) for word in words)


def test_a_list_is_brought_to_the_rules_form_as_it_is_built() -> None:
    lists = PauseLists(complete=("Thank  You", "thank you", "؟"), wait=(), ends=(), fillers=())
    assert lists.complete == ("thank you",)
