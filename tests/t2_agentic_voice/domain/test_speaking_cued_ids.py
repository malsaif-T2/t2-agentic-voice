"""A run of digits in a team's text (domain/text/speaking.py's `long_ids`; D-156, plan 015's gap
9): with `long_ids=False`, as a brain's call reads its text, a run of five digits or more is an
ID only when a cue says so ("number", "no.", "#", "id" or raqm, then at most one word, then
"is" or huwa, and a colon; or "ticket" right before it), a Latin letter or a hyphen is joined to
it, or it starts with 0; otherwise it is a number. The default, `long_ids=True`, reads every
such run as an ID, as our own talkers always did (test_speaking.py pins it). Every text is made
up."""

from __future__ import annotations

import pytest
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.text.speaking import speak_digits, speak_id, speak_number
from t2_agentic_voice.domain.text.spoken_text import speak_text

ID = "20261202"


def _id(language: LanguageTag = "en") -> str:
    return speak_id(ID, language=language)


@pytest.mark.parametrize(
    ("text", "language", "said"),
    [
        ("12000 units", "en", f"{speak_number(12000, language='en')} units"),
        ("12000 وحدة", "ar", f"{speak_number(12000, language='ar')} وحدة"),
        (
            "Order 20261202 shipped.",
            "en",
            f"Order {speak_number(20261202, language='en')} shipped.",
        ),
    ],
    ids=["en", "ar", "uncued"],
)
def test_an_uncued_long_run_is_a_number(text: str, language: LanguageTag, said: str) -> None:
    assert speak_digits(text, language=language, long_ids=False) == said


@pytest.mark.parametrize(
    ("text", "language", "said"),
    [
        (f"order number: {ID}", "en", f"order number: {_id()}"),
        (f"Order No. {ID}", "en", f"Order No. {_id()}"),
        (f"#{ID}", "en", f"#{_id()}"),
        (f"ID {ID}", "en", f"ID {_id()}"),
        (f"your id: {ID}", "en", f"your id: {_id()}"),
        (f"رقم الطلب {ID}", "ar-SA", f"رقم الطلب {_id('ar-SA')}"),
        (f"رقم الطلب هو {ID}", "ar-SA", f"رقم الطلب هو {_id('ar-SA')}"),  # huwa, is
        (f"رقم طلبك هي {ID}", "ar-SA", f"رقم طلبك هي {_id('ar-SA')}"),  # hiya, is
        (f"Your order number is {ID}.", "en", f"Your order number is {_id()}."),
        (f"Ticket {ID} was created.", "en", f"Ticket {_id()} was created."),
        (f"ticket: {ID}", "en", f"ticket: {_id()}"),
        (f"برقم {ID}", "ar-SA", f"برقم {_id('ar-SA')}"),
        (f"رقمه: {ID}", "ar-SA", f"رقمه: {_id('ar-SA')}"),
        (
            f"T-MOCK-{ID}-0001",
            "en",
            f"T-MOCK-{_id()}-{speak_id('0001', language='en')}",
        ),
        (f"INV{ID}", "en", f"INV {_id()}"),
        ("AB-12345", "en", f"AB-{speak_id('12345', language='en')}"),
        ("042", "en", speak_id("042", language="en")),
        ("ending in 52341", "en", f"ending in {speak_id('52341', language='en')}"),
    ],
    ids=[
        "number-colon",
        "no.",
        "hash",
        "ID",
        "id-word-colon",
        "raqm-word",
        "raqm-word-huwa",
        "raqm-word-hiya",
        "number-is",
        "ticket",
        "ticket-colon",
        "bi-raqm",
        "raqmuh-colon",
        "hyphens",
        "letters",
        "letters-hyphen",
        "leading-zero",
        "ending-in",
    ],
)
def test_a_cued_or_joined_run_is_an_id(text: str, language: LanguageTag, said: str) -> None:
    assert speak_digits(text, language=language, long_ids=False) == said


@pytest.mark.parametrize(
    ("text", "language"),
    [
        (f"number of items for this order {ID}", "en"),  # more than one word between
        (f"number of items is {ID}", "en"),  # two words, then "is"
        (f"ticket costs {ID}", "en"),  # "ticket" names an ID only right before it
        (f"tickets {ID}", "en"),  # another word than "ticket"
        (f"phone {ID}", "en"),  # no name cue
        (f"idea {ID}", "en"),  # a word that starts as a cue does
        (f"ارقام {ID}", "ar"),  # another word than raqm (arqam, numbers)
    ],
)
def test_a_name_cue_too_far_or_another_word_is_no_cue(text: str, language: LanguageTag) -> None:
    said = speak_digits(text, language=language, long_ids=False)
    assert said == text.replace(ID, speak_number(int(ID), language=language))


def test_the_default_reads_every_long_run_as_an_id_as_before() -> None:
    assert speak_digits("12000 units", language="en") == f"{speak_id('12000', language='en')} units"
    assert speak_text("12000 units", language="en") == f"{speak_id('12000', language='en')} units"


def test_speak_text_passes_it_on_with_the_register() -> None:
    saudi = speak_number(12000, language="ar-SA", register="saudi")
    assert speak_text("12000 وحدة", language="ar-SA", long_ids=False) == f"{saudi} وحدة"
    assert speak_text(f"رقم الطلب {ID}", language="ar-SA", long_ids=False) == (
        f"رقم الطلب {_id('ar-SA')}"
    )
    assert speak_text("12000 units", language="en", long_ids=False) == "twelve thousand units"
