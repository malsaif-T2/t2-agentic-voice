"""The part-of-day marks a text writes after a clock time, which decide a 12-hour time's hour
before domain/text/spoken_text.py says it (D-107's rule): "4:30 مساءً" is 16:30, never «فجرًا»
(G19's live text replay of 2026-11-23: 6 of 72 Arabic clinic replies said a 4:30 PM visit at
dawn).

A word, right after the time or glued to it, is the writer's own part of the day, said in place
of the library's whatever the hour; it decides the hour of a time of 1 to 12:

- the evening words move it by 12: "afternoon" and "evening", with "in the", "this",
  "tomorrow", "on Thursday" or "Thursday" before them; «مساء» and «عصر» with any ending
  («مساءً», «مساءاً», «مساءا», «عصرًا»), with «ال», «في ال» or «بال» before them or not;
  «المغرب»; «بعد الظهر»;
- the noon words, for 12 and 1 to 5: "noon"; «ظهر» in the same forms («الظهر», «ظهرًا»);
- the night words, for 6 to 11 (12 and 1 to 5 being past midnight): "at night", "tonight",
  "midnight", "night" after the words above; «ليل» in the same forms («بالليل», «ليلًا»),
  «منتصف الليل», «العشاء»;
- the morning words keep it, 12 being 00: "morning" after the words above; «صباح» and «فجر» in
  the same forms («صباح الغد», «فجرا»), «الصبح».

Two skeptics' readings of 2026-11-23 heard each of these forms said with the library's part as
well, most at the wrong part of the day. An abbreviation standing alone after the time ("PM",
"p.m.", "p. m.", "AM", «م», «ص») decides the hour the same way and is dropped, the library's
part said; a «م» or «ص» carrying a short vowel begins a word and is no mark ("10:00 مُباشرةً").
A word mark is read through its short vowels («مَساءً» as «مساءً»). English is matched in any
case. A 24-hour time (0, 13 to 23) keeps its hour, its part said once all the same.
"""

from __future__ import annotations

import re
from typing import Final

from t2_agentic_voice.domain.text.spoken_words import WEEKDAYS_EN

# Arabic's short vowels and its other marks over or under a letter (not word characters to
# `re`): a letter carrying one goes on into a word, and a word mark is read without them.
_VOWELS: Final = "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]"
_HARAKAT: Final = re.compile(_VOWELS)
# An abbreviation standing alone after a time, with the spaces before it (spoken_text.py's
# time pattern ends with it, so that it is dropped): pm, p.m, p. m, am, a.m, a. m, mim, sad.
ABBREVIATION: Final = rf"\s*(?:(?i:pm|p\.\s?m|am|a\.\s?m)|م|ص)(?![^\W_]|{_VOWELS})"
_EVENING_ABBREVIATIONS: Final = ("p", "م")
# What English writes before a part of the day: in the, this, tomorrow, (on) a weekday.
_WHEN: Final = rf"(?:(?:in\s+the|this|tomorrow|(?:on\s+)?(?:{'|'.join(WEEKDAYS_EN)}))\s+)?"
# The Arabic article, with fi or bi before it; a word's endings: its tanween before the alef,
# after it, the alef alone or the tanween alone.
_THE: Final = r"(?:(?:في\s+|ب)?ال)"
_ENDING: Final = "(?:\u064b\u0627|\u0627\u064b|\u0627|\u064b)?"
# Each word mark: the hours of a 12-hour clock it marks as the evening (it marks the others as
# the morning), and its words (the module's docstring): masa', asr, al-maghrib, ba'd adh-dhuhr;
# dhuhr; lail, muntasaf al-lail, al-isha; sabah, fajr, as-subh.
_WORDS: Final = (
    (
        range(1, 13),
        (
            rf"{_WHEN}(?:afternoon|evening)",
            rf"{_THE}?(?:مساء|عصر){_ENDING}",
            rf"{_THE}مغرب",
            r"بعد\s+الظهر",
        ),
    ),
    ((12, 1, 2, 3, 4, 5), ("noon", rf"{_THE}?ظهر{_ENDING}")),
    (
        range(6, 12),
        (
            r"at\s+night",
            "tonight",
            "midnight",
            rf"{_WHEN}night",
            rf"{_THE}?ليل{_ENDING}",
            r"منتصف\s+الليل",
            rf"{_THE}عشاء",
        ),
    ),
    ((), (rf"{_WHEN}morning", rf"{_THE}?(?:صباح|فجر){_ENDING}", rf"{_THE}صبح")),
)
# How far after a time a word mark is looked for: more than its longest form's characters.
_LOOK: Final = 60
_WORD_MARKS: Final = tuple(
    (evening, re.compile(rf"\s*(?:{'|'.join(words)})(?![^\W_])", re.IGNORECASE))
    for evening, words in _WORDS
)


def on_the_clock(hour: int, *, evening: bool) -> int:
    """`hour` on a 24-hour clock: a 12-hour one (1 to 12) moved by its mark, else as it is."""
    if not 1 <= hour <= 12:
        return hour
    return hour % 12 + 12 if evening else hour % 12


def marked_hour(hour: int, abbreviation: str | None, text: str, end: int) -> tuple[int, bool]:
    """The hour a time written `hour` means, and whether the text writes its part of the day as
    a word right after it (at `end` in `text`; the module's docstring); `abbreviation` is the one
    the time pattern dropped, if any."""
    after = _HARAKAT.sub("", text[end : end + _LOOK])
    for evening, pattern in _WORD_MARKS:
        if pattern.match(after):
            return on_the_clock(hour, evening=(hour % 12 or 12) in evening), True
    if abbreviation:
        evening_mark = abbreviation.strip()[:1].lower() in _EVENING_ABBREVIATIONS
        return on_the_clock(hour, evening=evening_mark), False
    return hour, False
