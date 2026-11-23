"""An agent's own instructions as the output guard's rule B evidence
(`VoiceAgent.instructions_as_evidence`, agent/speech_guard.py's `instruction_evidence`, D-141):
off by default, so a phone number or a price its team wrote in its instructions is blocked as
before; on, its one text or each language's joins the evidence of every reply of the call, from
the first, so both are said; instructions a `Dated` function writes join it as their texts for
the call's day, each language's, and only with the field on, so an agent with it off keeps its
guard as it was; a number from the model's own knowledge stays blocked either way; and a
`TextCall`'s own rule B check (testing/text_checks.py) reads the same evidence. Every number and
sentence is written for the test."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any

import pytest
from t2_agentic_voice.agent.events import ClauseBlocked, SpokenClause
from t2_agentic_voice.agent.speech_guard import instruction_evidence
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.declaration import Language, VoiceAgent
from t2_agentic_voice.domain.talker_declaration import Dated
from t2_agentic_voice.evals import ScriptedLLM, TextCall, TextTurn

from tests.t2_agentic_voice.agent.chat_support import FakeChat, reply, said, talker
from tests.t2_agentic_voice.fakes import WALL_START

INSTRUCTIONS = "You run a bakery's line. Callers order on 920012345. A cake costs 250 riyals."
LANGUAGES = [Language.english(greeting="Hi, the bakery here.")]
TURN = TalkerTurn(turn_id=1, words="How do I order a cake, and what does it cost?", language="en")
DAY = WALL_START.date()  # the fake clock's day, 2026-11-02


def _bakery(instructions: Any = INSTRUCTIONS, **fields: Any) -> VoiceAgent:
    return VoiceAgent(name="bakery", languages=LANGUAGES, instructions=instructions, **fields)


def _said(agent: VoiceAgent, *pieces: str) -> tuple[list[str], list[str]]:
    """The clauses the reply of `pieces` speaks, and those the guard blocks, in order."""
    events = reply(talker(FakeChat(said(*pieces)), declared=agent), TURN)
    spoken = [e.text for e in events if isinstance(e, SpokenClause)]
    blocked = [e.text for e in events if isinstance(e, ClauseBlocked)]
    return spoken, blocked


def test_with_the_field_on_the_numbers_the_team_wrote_are_said() -> None:
    on = _bakery(instructions_as_evidence=True)
    spoken, blocked = _said(on, "Call us on 920012345. ", "It costs 250 riyals.")
    assert spoken == ["Call us on 920012345.", "It costs 250 riyals."] and blocked == []


def test_with_the_field_off_they_are_blocked_as_before() -> None:
    spoken, blocked = _said(_bakery(), "Call us on 920012345. ", "It costs 250 riyals.")
    assert spoken == [] and blocked == ["Call us on 920012345."]  # drop_rest: the rest goes too


def test_a_number_of_the_models_own_knowledge_stays_blocked_with_the_field_on() -> None:
    on = _bakery(instructions_as_evidence=True)
    spoken, blocked = _said(on, "Bake it at 180 degrees.")
    assert spoken == [] and blocked == ["Bake it at 180 degrees."]


def test_each_languages_instructions_join_the_evidence() -> None:
    per_language: dict[LanguageTag, str] = {
        "en": INSTRUCTIONS,
        "ar-SA": "رقم الطلبات 920012345 والكيكة بـ 250 ريال.",
    }
    languages = [*LANGUAGES, Language.saudi_arabic(greeting="هلا بك في المخبز.")]
    both = VoiceAgent(
        name="bakery",
        languages=languages,
        instructions=per_language,
        instructions_as_evidence=True,
    )
    assert instruction_evidence(both, DAY) == tuple(per_language.values())
    assert instruction_evidence(_bakery(), DAY) == ()  # off by default


def _dated(asked: list[tuple[date, LanguageTag]]) -> Dated:
    """Instructions written for the day, each day asked for kept in `asked`."""

    def written(day: date, tag: LanguageTag) -> str:
        asked.append((day, tag))
        return f"Today is {day.isoformat()}. {INSTRUCTIONS}"

    return written


def test_instructions_written_for_the_day_join_the_evidence_as_that_days_texts() -> None:
    """A `Dated` function's text for the call's day, in each of the agent's languages: on the
    talker's clock in the agent's time zone (9:00 UTC is 12:00 in Riyadh, the same day)."""
    asked: list[tuple[date, LanguageTag]] = []
    languages = [*LANGUAGES, Language.saudi_arabic(greeting="هلا بك في المخبز.")]
    written = VoiceAgent(
        name="bakery",
        languages=languages,
        instructions=_dated(asked),
        instructions_as_evidence=True,
        time_zone=timedelta(hours=3),
    )
    text = f"Today is {DAY.isoformat()}. {INSTRUCTIONS}"
    assert instruction_evidence(written, DAY) == (text, text)
    assert asked == [(DAY, "en"), (DAY, "ar-SA")]
    asked.clear()
    spoken, blocked = _said(written, "Call us on 920012345.")
    assert spoken == ["Call us on 920012345."] and blocked == []
    assert asked[:2] == [(DAY, "en"), (DAY, "ar-SA")]  # the call's evidence, then its prompt
    assert {day for day, _ in asked} == {DAY}  # the call's day, as its prompt's


def test_instructions_written_for_the_day_are_no_evidence_with_the_field_off() -> None:
    asked: list[tuple[date, LanguageTag]] = []
    written = _bakery(instructions=_dated(asked))
    assert instruction_evidence(written, DAY) == () and asked == []
    spoken, blocked = _said(written, "Call us on 920012345.")
    assert spoken == [] and blocked == ["Call us on 920012345."]  # its guard as it was


@pytest.mark.parametrize("dated", [False, True])
def test_a_text_call_checks_rule_b_with_the_instructions_as_the_guard_does(dated: bool) -> None:
    """`call.violations` reads the evidence the live guard reads: a number the team wrote,
    said with the field on, is no violation, from a text or a `Dated` function's day's text."""
    llm = ScriptedLLM([ScriptedLLM.reply("Call us on 920012345.")])
    on = _bakery(_dated([]) if dated else INSTRUCTIONS, instructions_as_evidence=True)

    async def scene() -> tuple[TextTurn, tuple[str, ...]]:
        async with TextCall(on, llm=llm, language="en") as call:
            turn = await call.user(TURN.words)
            await call.advance(5.0)
            return turn, call.violations

    turn, violations = asyncio.run(scene())
    turn.expect.said(contains="920012345")
    assert violations == ()


@pytest.mark.parametrize("on", [False, True])
def test_the_field_moves_no_word_of_what_the_model_is_sent(on: bool) -> None:
    model = FakeChat(said("Fine."))
    reply(talker(model, declared=_bakery(instructions_as_evidence=on)), TURN)
    plain = FakeChat(said("Fine."))
    reply(talker(plain, declared=_bakery()), TURN)
    first, second = model.requests[0].messages[1:], plain.requests[0].messages[1:]
    assert first == second  # the prompt's first line is new on each request: the rest is one
