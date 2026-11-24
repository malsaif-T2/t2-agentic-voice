"""The calendar an Agent Lab agent reads every date from (agent_lab/dated.py, D-135): today with
its weekday, each day to the end of next week with its own, then this week and next, in the
reply's language, each day written as the flight line writes one; compose makes the agent's
instructions the library's `Dated` kind, opened by the calendar of the prompt's day (Riyadh's),
written once a day and kept, so a request pays a lookup and compose writes none, with no IO; a
day past midnight reads the new day's. G12's replay of 2026-11-23, a Monday, told only "Today
is 2026-11-23", sent "this Friday" as 2026-11-26, a Thursday, and offered "Thursday, December 1,
2026", a Tuesday, for "next Thursday"."""

from __future__ import annotations

import asyncio
import builtins
import re
from datetime import date, timedelta

import pytest
from agent_lab import dated as dating
from agent_lab.compose import NAJDI, compose
from agent_lab.dated import calendar, written
from agent_lab.definition import Tag
from agent_lab.definition_format import upgraded
from agent_lab.voice_profile import for_the_lab
from flight_voice.lean.prompt import written as flights_written
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.agent.prompt import compose_prompt
from t2_agentic_voice.evals import ScriptedLLM, TextCall

from tests.agent_lab.drafts import example_draft

REPLAY_DAY = date(2026, 11, 23)  # a Monday, the replay's day
TAGS: tuple[Tag, ...] = ("ar-SA", "ar", "en")
# A day as the calendar writes it: its weekday, day, month and year, then its date.
_DAY = re.compile(r"(\S+) (\d{1,2}) (\S+) (\d{4}) \((\d{4}-\d{2}-\d{2})\)")
_LISTED = re.compile(r"^- (\S+ \d{1,2} \S+ \d{4} \((\d{4}-\d{2}-\d{2})\))(, tomorrow|، غدًا)?$")


def _clinic() -> tuple[str, VoiceAgent]:
    definition = upgraded(example_draft("clinic"))
    return definition.instructions, compose(definition, agent_id="lab-k3m9x2pq", revision=1)


def test_this_friday_and_next_thursday_have_their_dates() -> None:
    en = calendar(REPLAY_DAY, "en")
    assert en.startswith("Today is Monday 23 November 2026 (2026-11-23).\n")
    assert "\n- Friday 27 November 2026 (2026-11-27)\n" in en
    this_week = "Monday 23 November 2026 (2026-11-23) to Saturday 28 November 2026 (2026-11-28)"
    assert f"\n- This week: {this_week}.\n" in en
    assert "\n- Thursday 3 December 2026 (2026-12-03)\n" in en
    next_week = "Sunday 29 November 2026 (2026-11-29) to Saturday 5 December 2026 (2026-12-05)"
    assert f"\n- Next week: {next_week}.\n" in en
    # What the model said: 2026-11-26 is a Thursday, 1 December a Tuesday.
    assert "Thursday 26 November 2026 (2026-11-26)" in en
    assert "Tuesday 1 December 2026 (2026-12-01)" in en and "Thursday 1 December" not in en
    ar = calendar(REPLAY_DAY, "ar-SA")
    assert ar.startswith("اليوم الاثنين 23 نوفمبر 2026 (2026-11-23).\n")
    assert "\n- الجمعة 27 نوفمبر 2026 (2026-11-27)\n" in ar
    assert "\n- الخميس 3 ديسمبر 2026 (2026-12-03)\n" in ar
    assert calendar(REPLAY_DAY, "ar") == ar


@pytest.mark.parametrize("tag", TAGS)
@pytest.mark.parametrize("offset", range(14))
def test_each_day_to_the_end_of_next_week_with_its_weekday(offset: int, tag: Tag) -> None:
    today = REPLAY_DAY + timedelta(days=offset)
    lines = calendar(today, tag).split("\n")
    for found in _DAY.finditer("\n".join(lines)):  # every day it names, its weekday its own
        assert found.group(0) == flights_written(date.fromisoformat(found.group(5)), tag)
    listed = [match for line in lines if (match := _LISTED.match(line))]
    days = [date.fromisoformat(match.group(2)) for match in listed]
    assert days == [today + timedelta(days=n) for n in range(1, len(days) + 1)]
    assert [bool(match.group(3)) for match in listed] == [True] + [False] * (len(days) - 1)
    saturday = (today.weekday() + 1) % 7  # the Saudi week's place, Sunday 0
    assert days[-1] == today + timedelta(days=13 - saturday) and days[-1].weekday() == 5
    assert len(calendar(today, tag)) < 1200  # short: it is paid on every request


def test_a_day_is_written_as_the_flight_line_writes_it() -> None:
    for n in range(400):
        day = REPLAY_DAY + timedelta(days=n)
        assert written(day, "en") == flights_written(day, "en")
        assert written(day, "ar-SA") == flights_written(day, "ar-SA")
        assert written(day, "ar") == flights_written(day, "ar") == written(day, "ar-SA")


def test_the_instructions_open_with_the_calendar_of_the_prompts_day() -> None:
    instructions, agent = _clinic()
    assert callable(agent.instructions)
    en = compose_prompt(agent, language="en", today=REPLAY_DAY)
    told = f"Today is 2026-11-23.\n\n{calendar(REPLAY_DAY, 'en')}\n\n{instructions}\n\n"
    assert told in en
    ar = compose_prompt(agent, language="ar-SA", today=REPLAY_DAY, held=True)
    assert f"{calendar(REPLAY_DAY, 'ar-SA')}\n\n{instructions}\n\n{NAJDI}\n\n" in ar


def test_written_once_a_day_and_a_day_past_midnight_reads_the_new_days(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[tuple[date, str]] = []
    write = dating.calendar

    def counted(day: date, tag: Tag) -> str:
        built.append((day, tag))
        return write(day, tag)

    monkeypatch.setattr(dating, "calendar", counted)
    _, agent = _clinic()
    assert built == []  # compose writes none
    for _ in range(50):  # every request of the day: one build, at its first
        for tag in ("ar-SA", "en"):
            compose_prompt(agent, language=tag, today=REPLAY_DAY)
    assert built == [(REPLAY_DAY, "ar-SA"), (REPLAY_DAY, "en")]
    later = REPLAY_DAY + timedelta(days=1)  # the server left running past midnight
    en = compose_prompt(agent, language="en", today=later)
    assert built[2:] == [(later, "ar-SA"), (later, "en")]
    assert "Today is Tuesday 24 November 2026 (2026-11-24)." in en and "Monday 23" not in en


def test_compose_reads_no_file(monkeypatch: pytest.MonkeyPatch) -> None:
    definition = upgraded(example_draft("clinic"))

    def refused(*args: object, **kwargs: object) -> object:
        raise AssertionError("compose opened a file")

    monkeypatch.setattr(builtins, "open", refused)
    agent = compose(definition, agent_id="lab-k3m9x2pq", revision=1)
    assert "Friday 27 November 2026" in compose_prompt(agent, language="en", today=REPLAY_DAY)


def test_a_call_reads_the_calendar_of_its_day_in_riyadh_and_the_next_after_midnight() -> None:
    """A text call on the replay's day, at noon in Riyadh: its first request is told that day's
    calendar; 12.5 hours on, past Riyadh's midnight, the next day's (the call let run that
    long)."""
    _, agent = _clinic()
    llm = ScriptedLLM([ScriptedLLM.reply("Okay.")] * 6)
    lab = for_the_lab(VoiceSettings(env="test"))
    limits = lab.limits.model_copy(update={"idle_s": 86_400.0, "max_call_s": 86_400.0})
    settings = lab.model_copy(update={"limits": limits})

    async def call() -> None:
        async with TextCall(
            agent, llm=llm, settings=settings, language="en", today=REPLAY_DAY
        ) as text:
            await text.user("Hello there.")
            await text.advance(12.5 * 3600)
            await text.user("Hello again.")

    asyncio.run(call())
    first, *_, last = (each.messages[0].content for each in llm.requests)
    assert calendar(REPLAY_DAY, "en") in first and "Today is 2026-11-23." in first
    later = REPLAY_DAY + timedelta(days=1)
    assert calendar(later, "en") in last and "Today is 2026-11-24." in last
