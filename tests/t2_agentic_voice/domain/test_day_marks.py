"""The part-of-day marks after a clock time (domain/text/day_marks.py, D-107's rule) with the
short vowels a reply may write: a letter that carries one begins a word, never the abbreviation
«م» or «ص» (the lead's spot check of 2026-11-23 heard "10:00 مُباشرةً" said
«العاشرة مساءًُباشرةً», a letter lost and the morning turned to the evening), and a word mark is
read through its short vowels as without them («مَساءً» as «مساءً»)."""

from __future__ import annotations

import pytest
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.text.arabic_numbers import Register
from t2_agentic_voice.domain.text.spoken_text import speak_text


@pytest.mark.parametrize(
    ("text", "language", "register", "said"),
    [
        # A voweled «م» or «ص» begins a word: no mark, said as a time with no mark always was.
        ("الساعة 10:00 مُباشرةً", "ar", "msa", "الساعة العاشرة صباحًا مُباشرةً"),
        ("4:30 مِن يوم الخميس", "ar", "msa", "الرابعة والنصف فجرًا مِن يوم الخميس"),
        ("10:00 صُوَر الموعد", "ar-SA", "saudi", "عشر الصبح صُوَر الموعد"),
        # A voweled word mark decides the hour and is said once, as written.
        ("9:00 صَباحًا", "ar", "msa", "التاسعة صَباحًا"),
        ("9:00 صَباحاً", "ar-SA", "saudi", "تسع صَباحاً"),
        ("4:30 مَساءً", "ar", "msa", "الرابعة والنصف مَساءً"),
        ("4:30 مَساءً", "ar-SA", "saudi", "أربع ونص مَساءً"),
        ("8:00 لَيلًا", "ar", "msa", "الثامنة لَيلًا"),
        # The marks with no vowels read as before.
        ("4:30 م", "ar-SA", "saudi", "أربع ونص العصر"),
        ("4:30 مساءً", "ar", "msa", "الرابعة والنصف مساءً"),
    ],
)
def test_a_voweled_letter_begins_a_word_and_a_voweled_mark_is_read(
    text: str, language: LanguageTag, register: Register | None, said: str
) -> None:
    assert speak_text(text, language=language, register=register) == said
