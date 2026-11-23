"""An agent's own instructions as the output guard's rule B evidence
(`VoiceAgent.instructions_as_evidence`, agent/speech_guard.py's `instruction_evidence`, D-141):
off by default, so a phone number or a price its team wrote in its instructions is blocked as
before; on, its one text or each language's joins the evidence of every reply of the call, from
the first, so both are said; a number from the model's own knowledge stays blocked either way;
an agent whose instructions a `Dated` function writes keeps its guard as it was; and a
`TextCall`'s own rule B check (testing/text_checks.py) reads the same evidence. Every number and
sentence is written for the test."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import pytest
from t2_agentic_voice.agent.events import ClauseBlocked, SpokenClause
from t2_agentic_voice.agent.speech_guard import instruction_evidence
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.declaration import Language, VoiceAgent
from t2_agentic_voice.evals import ScriptedLLM, TextCall, TextTurn

from tests.t2_agentic_voice.agent.chat_support import FakeChat, reply, said, talker

INSTRUCTIONS = "You run a bakery's line. Callers order on 920012345. A cake costs 250 riyals."
LANGUAGES = [Language.english(greeting="Hi, the bakery here.")]
TURN = TalkerTurn(turn_id=1, words="How do I order a cake, and what does it cost?", language="en")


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


def test_each_languages_instructions_join_the_evidence_and_a_dated_ones_never() -> None:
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
    assert instruction_evidence(both) == tuple(per_language.values())
    assert instruction_evidence(_bakery()) == ()  # off by default

    def dated(day: date, tag: LanguageTag) -> str:
        return INSTRUCTIONS

    written = _bakery(instructions=dated, instructions_as_evidence=True)
    assert instruction_evidence(written) == ()
    spoken, blocked = _said(written, "Call us on 920012345.")
    assert spoken == [] and blocked == ["Call us on 920012345."]  # its guard as it was


def test_a_text_call_checks_rule_b_with_the_instructions_as_the_guard_does() -> None:
    """`call.violations` reads the evidence the live guard reads: a number the team wrote,
    said with the field on, is no violation."""
    llm = ScriptedLLM([ScriptedLLM.reply("Call us on 920012345.")])
    on = _bakery(instructions_as_evidence=True)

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
