"""A text's numbers, times and dates said by register, as the `tts.spoken_numbers` setting's
`by_register` asks: what a clause of the talker's, or an action's line, says once the output
guard has read its digits (the design's 8.2).

Its register is the reply's: Saudi or MSA, the caller's (agent/language.py's `call_register`,
which the talker gives each clause), or with none the tag's (`ar-SA` Saudi, `ar` MSA); English
has one form. In that register:

- a time written as a clock writes it, "09:10" or "21:30" (hours 0 to 23, two digits of
  minutes, standing free), is said with its part of the day: «تسع وعشر دقايق الصبح», "nine ten
  in the morning"; the part is left out when the text already says it right after the time, in
  either register's word and either spelling of an MSA word's tanween ("09:10 الصبح",
  "09:10 صباحًا" and "09:10 صباحاً" each say the part once, in either register: G19's offline
  count of 2026-11-23 heard «صباحاً» said twice);
- a 12-hour time with its part of the day written after it, "4:30 مساءً", "4:30 م", "7:45 PM"
  or "4:30 in the afternoon", is the hour that part says, 16:30 or 19:45, never «فجرًا» (G19's
  live text replay of 2026-11-23: 6 of 72 Arabic clinic replies said a 4:30 PM visit at dawn),
  and its part is said once: the writer's word in place of the library's, an abbreviation
  dropped for the library's part; each mark is in domain/text/day_marks.py. A time glued to
  the word after it, «مساءً» right after "4:30", is said with a space before the word;
- a time with no mark that runs to a later one with its mark ("4:00 to 6:00 PM", "4:30 or
  5:00 PM", «من 4:00 إلى 6:00 مساءً», «4:00 - 6:00 مساءً») takes the later one's half of the day
  when that keeps it at or before it: "four in the afternoon to six in the evening", never
  "four at night"; "9:00 to 5:00 PM" stays at nine in the morning. A dash glued to both times
  ("4:00-6:00") is read as one with spaces, so each is a time and not two runs of digits;
- a date written as ISO writes it, "2026-12-17", is said with its weekday and month, never its
  year: «الخميس سبعطعش ديسمبر»; a date that does not exist is read as digits;
- every other number is said in the register's words (`speak_digits` with the register:
  «ألفين وأربع مية وخمسين» for 2450 in Saudi), and IDs digit by digit as before (a team's
  text, `long_ids=False`, reads a long run as an ID only when named or joined); an amount
  whose thousands a space parts ("total 3 080", "1 140 riyals") is one number, as with a
  comma: the model writes one so now and then (run F's f09, f-dev-lean-4), and its total was
  said "three zero eight zero". Only an amount: one group of one to three digits, with no
  leading zero and no letter or digit glued before it, a space (a no-break, thin or narrow
  no-break one too), then exactly three digits with no digit or group after them, and riyals
  right after it («ريال», "SAR") or a total a few words before it («المجموع», «الإجمالي»).
  A flight's name ("T2 401"), a reference read in groups ("482 913"), a phone number and two
  numbers side by side are read as before.

With the setting's default, `as_written`, none of this runs: a text is said by `speak_digits`
alone, as it always was (num2words' MSA, a time read as two runs of digits).
"""

from __future__ import annotations

import re
from datetime import date, time

from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.text.arabic_numbers import Register
from t2_agentic_voice.domain.text.day_marks import ABBREVIATION, marked_hour, on_the_clock
from t2_agentic_voice.domain.text.digits import DIGIT_CHARACTERS
from t2_agentic_voice.domain.text.speaking import DIGIT, speak_digits
from t2_agentic_voice.domain.text.spoken_forms import speak_date, speak_time
from t2_agentic_voice.domain.text.spoken_words import part_of_day, said_in

# A time or a date standing free: no digit, and no colon or point before a digit, on either
# side, so never a part of "1:2:3", "10:30:15" or "192.168.1.1"; a time with the abbreviation
# of its part of the day after it, if any ("PM", «م»: domain/text/day_marks.py).
_FREE_BEFORE = rf"(?<!{DIGIT})(?<!{DIGIT}[:.\-])"
_FREE_AFTER = rf"(?![:.\-]?{DIGIT})"
_TIME = re.compile(
    rf"{_FREE_BEFORE}(?P<hour>{DIGIT}{{1,2}}):(?P<minute>{DIGIT}{{2}}){_FREE_AFTER}"
    rf"(?P<mark>{ABBREVIATION})?"
)
# What joins a time to a later one ("4:00 to 6:00 PM": the module's docstring), and the later
# one with its abbreviation, if any: to, and, or, until, till, a dash; ila, hatta, aw, wa.
_TO_TIME = re.compile(
    rf"\s*(?:(?i:to|and|or|until|till)|[-\u2013\u2014]|إلى|الى|حتى|أو|او|و)\s*"
    rf"(?P<hour>{DIGIT}{{1,2}}):(?P<minute>{DIGIT}{{2}}){_FREE_AFTER}(?P<mark>{ABBREVIATION})?"
)
# A dash (a hyphen, an en or em dash) glued to the time before it and the time after it.
_DASHED = re.compile(
    rf"(?<={DIGIT}:{DIGIT}{DIGIT})([-\u2013\u2014])(?={DIGIT}{{1,2}}:{DIGIT}{{2}})"
)
_DATE = re.compile(
    rf"{_FREE_BEFORE}(?P<year>{DIGIT}{{4}})-(?P<month>{DIGIT}{{2}})-(?P<day>{DIGIT}{{2}})"
    rf"{_FREE_AFTER}"
)


# A space between a number's thousands (a space, a no-break space, a thin space, a narrow
# no-break space), and a number so parted (the module's docstring): one group, its first digit
# no zero, glued to no letter or digit, before exactly three digits.
_GAP = "[ \u00a0\u2009\u202f]"
_SPACED = re.compile(
    rf"(?<![^\W_])(?<!{DIGIT}{_GAP})(?![0\u0660\u06f0]){DIGIT}{{1,3}}{_GAP}{DIGIT}{{3}}"
    rf"(?!{_GAP}?{DIGIT})"
)
# An amount's marks: riyals right after it («ريال», «ريالات» too), or a total up to
# three words of letters before it (al-majmuu', al-ijmaali).
_RIYALS_AFTER = re.compile(r"\s*(?:(?:riyals?|sar|sr)(?![^\W_])|ريال|ر\.س)", re.IGNORECASE)
_TOTAL_BEFORE = re.compile(
    r"(?:(?<![^\W_])total|مجموع|إجمالي)(?:\W+[^\W\d_]+){0,3}\W*$", re.IGNORECASE
)
# A tanween's two spellings at a word's end: the fathatan before the alef, as the library writes
# it («صباحًا»), or after it, as a model often does («صباحاً»).
_TANWEEN_FIRST = "ًا"
_ALEF_FIRST = "اً"


def _joined(match: re.Match[str]) -> str:
    """A number its thousands a space parts, the space a comma when it is an amount (the
    module's docstring); else as it was."""
    text = match.string
    if _RIYALS_AFTER.match(text, match.end()) or _TOTAL_BEFORE.search(text[: match.start()]):
        return re.sub(_GAP, ",", match.group())
    return match.group()


def _number(match: re.Match[str], group: str) -> int:
    return int(match.group(group).translate(DIGIT_CHARACTERS))


def _written_parts(at: time, language: LanguageTag) -> tuple[str, ...]:
    """How a text may write `at`'s part of the day right after it (the module's docstring): in
    English its one form; in Arabic either register's word, an MSA one with its tanween before
    the alef («صباحًا») or after it («صباحاً»)."""
    if language == "en":
        return (part_of_day(at, "en"),)
    parts = [part_of_day(at, "saudi"), part_of_day(at, "msa")]
    other = [
        p.removesuffix(_TANWEEN_FIRST) + _ALEF_FIRST for p in parts if p.endswith(_TANWEEN_FIRST)
    ]
    return (*parts, *other)


def _ranged(hour: int, minute: int, text: str, end: int) -> int:
    """`hour` of a time with no mark of its own that ends at `end` in `text`: the half of the
    day of a later time with its mark it runs to, when that keeps it at or before it; else as
    written (the module's docstring)."""
    to = _TO_TIME.match(text, end)
    if to is None:
        return hour
    later, later_minute = _number(to, "hour"), _number(to, "minute")
    if later > 23 or later_minute > 59:
        return hour
    later, worded = marked_hour(later, to.group("mark"), text, to.end())
    if not (worded or to.group("mark")):
        return hour
    moved = on_the_clock(hour, evening=later >= 12)
    return moved if (moved, minute) <= (later, later_minute) else hour


def speak_text(
    text: str, *, language: LanguageTag, register: Register | None = None, long_ids: bool = True
) -> str:
    """`text` with its times, dates and numbers said in `language` and `register` (the
    module's docstring); without `long_ids`, a long run of digits is an ID only when named or
    joined (`speak_digits`'s, as a team's text is read)."""
    arabic: Register | None = None
    if language != "en":
        arabic = register or ("saudi" if language == "ar-SA" else "msa")

    def said_date(match: re.Match[str]) -> str:
        try:
            day = date(_number(match, "year"), _number(match, "month"), _number(match, "day"))
        except ValueError:
            return match.group()
        return speak_date(day, language=language, register=arabic)

    def said_time(match: re.Match[str]) -> str:
        hour, minute = _number(match, "hour"), _number(match, "minute")
        if hour > 23 or minute > 59:
            return match.group()
        string, end = match.string, match.end()
        hour, worded = marked_hour(hour, match.group("mark"), string, end)
        if not (worded or match.group("mark")):
            hour = _ranged(hour, minute, string, end)
        at = time(hour, minute)
        words = speak_time(at, language=language, register=arabic)
        part = part_of_day(at, said_in(language, arabic))
        written = string[end:].lstrip().startswith(_written_parts(at, language))
        if worded or written:
            words = words.removesuffix(part).rstrip()
        return f"{words} " if string[end : end + 1].isalpha() else words

    dated = _DASHED.sub(r" \1 ", _DATE.sub(said_date, text))
    timed = _TIME.sub(said_time, dated)
    joined = _SPACED.sub(_joined, timed)
    return speak_digits(joined, language=language, register=arabic, long_ids=long_ids)
