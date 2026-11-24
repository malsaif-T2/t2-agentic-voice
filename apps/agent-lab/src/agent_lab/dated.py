"""The calendar an agent reads every date from, and its instructions written for the day with it
(the library's `Dated` kind, D-135), as the flight line's lean agent writes its own (its
lean/prompt.py's `calendar` and lean/agent.py's `dated`).

**The calendar** (`calendar`), in the reply's language: today with its weekday, then each day to
the end of next week with its own (tomorrow named), then the days "this week" and "next week"
cover, the Saudi week running Sunday to Saturday and the weekend Friday and Saturday: the days a
caller names, and no more, since it is paid on every request. Each day is written whole and as
`YYYY-MM-DD`, as the flight line writes one: "Friday 27 November 2026 (2026-11-27)", «الجمعة 27
نوفمبر 2026 (2026-11-27)» (its Arabic names, the same in either Arabic). The library's "Today is"
says the date alone, and the model counted weekdays wrong from it: G12's replay of 2026-11-23
sent "this Friday" as 2026-11-26, a Thursday, and offered "Thursday, December 1, 2026", a
Tuesday, for "next Thursday".

**Written for the day** (`dated`): the library asks for the instructions on each request, with
the prompt's date (Riyadh's, the agent's `time_zone`) and the reply's tag, and the calendar of
that day opens them, before the texts compose wrote. Each day's texts are written at its first
request and kept (an `lru_cache` of two days: today's and, past midnight, yesterday's), so a
request pays a lookup, not a build, and the prompt's text is the same all day; a call that runs
across midnight reads the new day's calendar from its first request after it, as the library's
"Today is" does. Nothing is written when the agent is composed, which stays with no IO.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta
from functools import lru_cache
from typing import Final, Literal

from agent_lab.definition import Tag

__all__ = ["calendar", "dated", "written"]

_Words = Literal["en", "ar"]
# By Python's weekday, Monday first; the months from January (the flight line's said/words.py).
_WEEKDAYS: Final[Mapping[_Words, tuple[str, ...]]] = {
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "ar": ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"),
}
_MONTHS: Final[Mapping[_Words, tuple[str, ...]]] = {
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
    "ar": (
        "يناير",
        "فبراير",
        "مارس",
        "أبريل",
        "مايو",
        "يونيو",
        "يوليو",
        "أغسطس",
        "سبتمبر",
        "أكتوبر",
        "نوفمبر",
        "ديسمبر",
    ),
}
_SATURDAY: Final = 6  # in the Saudi week, Sunday 0
_TEXTS: Final[Mapping[_Words, Mapping[str, str]]] = {
    "en": {
        "today": "Today is {day}.",
        "ahead": "The days to the end of next week:",
        "tomorrow": ", tomorrow",
        "week": "The Saudi week runs Sunday to Saturday, and the weekend is Friday and Saturday:",
        "this_week": "This week: {first} to {last}.",
        "next_week": "Next week: {first} to {last}.",
        "take": "Take every date from this calendar.",
    },
    "ar": {
        "today": "اليوم {day}.",
        "ahead": "الأيام حتى نهاية الأسبوع القادم:",
        "tomorrow": "، غدًا",
        "week": "الأسبوع في السعودية من الأحد إلى السبت، والعطلة الجمعة والسبت:",
        "this_week": "هذا الأسبوع: من {first} إلى {last}.",
        "next_week": "الأسبوع القادم: من {first} إلى {last}.",
        "take": "خذ كل تاريخ من هذا التقويم.",
    },
}


def _words(tag: Tag) -> _Words:
    return "en" if tag == "en" else "ar"


def written(day: date, tag: Tag) -> str:
    """A day written whole in `tag`'s language, then as `YYYY-MM-DD`: "Monday 23 November 2026
    (2026-11-23)", «الاثنين 23 نوفمبر 2026 (2026-11-23)»."""
    words = _words(tag)
    named = f"{_WEEKDAYS[words][day.weekday()]} {day.day} {_MONTHS[words][day.month - 1]}"
    return f"{named} {day.year} ({day.isoformat()})"


def calendar(today: date, tag: Tag) -> str:
    """The calendar of `today` in `tag`'s language (the module's docstring)."""
    texts = _TEXTS[_words(tag)]
    sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    saturday = sunday + timedelta(days=_SATURDAY)
    lines = [texts["today"].format(day=written(today, tag)), texts["ahead"]]
    for n in range(1, (saturday - today).days + 8):
        day = today + timedelta(days=n)
        lines.append(f"- {written(day, tag)}{texts['tomorrow'] if n == 1 else ''}")
    week = {"first": written(today, tag), "last": written(saturday, tag)}
    following = sunday + timedelta(days=7)
    later = {"first": written(following, tag), "last": written(saturday + timedelta(7), tag)}
    lines += [
        texts["week"],
        f"- {texts['this_week'].format(**week)}",
        f"- {texts['next_week'].format(**later)}",
        texts["take"],
    ]
    return "\n".join(lines)


def dated(texts: Mapping[Tag, str]) -> Callable[[date, Tag], str]:
    """The instructions of each tag of `texts`, opened by the calendar of the prompt's date, as
    the library asks for them on each request (the module's docstring)."""
    kept = dict(texts)

    @lru_cache(maxsize=2)  # today's and, past midnight, yesterday's
    def for_the_day(day: date) -> Mapping[Tag, str]:
        return {tag: f"{calendar(day, tag)}\n\n{text}" for tag, text in kept.items()}

    def instructions(today: date, tag: Tag) -> str:
        return for_the_day(today)[tag]

    return instructions
