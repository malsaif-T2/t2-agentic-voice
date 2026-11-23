"""The part-of-day marks a text writes right after a clock time, which decide a 12-hour time's
hour before domain/text/spoken_text.py says it (D-107's rule): "4:30 مساءً" is 16:30, never
«فجرًا» (G19's live text replay of 2026-11-23: 6 of 72 Arabic clinic replies said a 4:30 PM
visit at dawn).

- Evening marks move hours 1 to 11 by 12: "PM", "p.m."; "in the afternoon", "in the evening",
  "at night"; «م» standing alone, «مساءً» («مساءاً», «مساء», «المساء»), «العصر» («عصرًا»,
  «عصراً»); for 12 and 1 to 3 «الظهر» («ظهرًا», «ظهراً»); for 7 to 11 «الليل» («ليلًا»,
  «ليلاً», «بالليل»).
- Morning marks keep it, 12 being 00: "AM", "a.m.", "in the morning"; «ص» standing alone,
  «صباحًا» («صباحاً», «الصبح», «الصباح»), «الفجر» («فجرًا», «فجراً»).

A word is the writer's own part of the day, said in place of the library's; an abbreviation
("PM", "AM", «م», «ص») is dropped and the library's part said. English is matched in any case.
A 24-hour time (0, 13 to 23) keeps its hour, its part said once all the same.
"""

from __future__ import annotations

import re
from typing import Final

# An abbreviation standing alone after a time, with the spaces before it (spoken_text.py's
# time pattern ends with it, so that it is dropped): pm, p.m, am, a.m, mim, sad.
ABBREVIATION: Final = r"\s*(?:(?i:pm|p\.m|am|a\.m)|م|ص)(?![^\W_])"
_EVENING_ABBREVIATIONS: Final = ("pm", "p.m", "م")
_ANY_HOUR: Final = range(1, 13)
# Each word mark: whether it is the evening, the hours of a 12-hour clock it marks, its words.
# masa'an (and its spellings), al-asr, asran; adh-dhuhr, dhuhran; al-lail, lailan, bil-lail;
# sabahan, as-subh, as-sabah, al-fajr, fajran.
_WORDS: Final = (
    (
        True,
        _ANY_HOUR,
        (
            "in the afternoon",
            "in the evening",
            "at night",
            "مساءً",
            "مساءاً",
            "مساء",
            "المساء",
            "العصر",
            "عصرًا",
            "عصراً",
        ),
    ),
    (True, (12, 1, 2, 3), ("الظهر", "ظهرًا", "ظهراً")),
    (True, range(7, 12), ("الليل", "ليلًا", "ليلاً", "بالليل")),
    (
        False,
        _ANY_HOUR,
        ("in the morning", "صباحًا", "صباحاً", "الصبح", "الصباح", "الفجر", "فجرًا", "فجراً"),
    ),
)
_WORD_MARKS: Final = tuple(
    (evening, hours, re.compile(rf"\s*(?:{'|'.join(words)})(?![^\W_])", re.IGNORECASE))
    for evening, hours, words in _WORDS
)


def _on_the_clock(hour: int, evening: bool) -> int:
    """`hour` on a 24-hour clock: a 12-hour one (1 to 12) moved by its mark, else as it is."""
    if not 1 <= hour <= 12:
        return hour
    return hour % 12 + 12 if evening else hour % 12


def marked_hour(hour: int, abbreviation: str | None, text: str, end: int) -> tuple[int, bool]:
    """The hour a time written `hour` means, and whether the text writes its part of the day as
    a word right after it (at `end` in `text`; the module's docstring); `abbreviation` is the one
    the time pattern dropped, if any."""
    for evening, hours, pattern in _WORD_MARKS:
        if (hour % 12 or 12) in hours and pattern.match(text, end):
            return _on_the_clock(hour, evening), True
    if abbreviation:
        evening = abbreviation.strip().lower() in _EVENING_ABBREVIATIONS
        return _on_the_clock(hour, evening), False
    return hour, False
