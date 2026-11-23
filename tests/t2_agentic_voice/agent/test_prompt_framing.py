"""How the talker's prompt opens (agent/prompt.py's `RULES`, `VoiceAgent.framing`, D-141):
"support", the default, renders as it always did; "general" replaces the rules' first sentence,
with "You speak with the caller on a voice call.", and their "I cannot" (G19's text replay of
2026-11-23), every other rule, the team's instructions, the language section and an agent's
action rules read as before; and `render_prompt` shows the prompt of a call held in a register
when given one, as before when not."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from t2_agentic_voice import Language, VoiceAgent, render_prompt
from t2_agentic_voice.actions.memory_outbox import MemoryOutbox
from t2_agentic_voice.agent.prompt import (
    ACTION_RULES,
    GENERAL_CANNOT,
    GENERAL_OPENING,
    HELD_SAUDI_SECTION,
    LANGUAGE_SECTIONS,
    MSA_SECTION,
    RULES,
    SUPPORT_CANNOT,
    SUPPORT_OPENING,
    compose_prompt,
)
from t2_agentic_voice.core.settings.tts import LanguageTag

from tests.t2_agentic_voice.actions.action_support import Backend, an_action
from tests.t2_agentic_voice.agent.action_talk_support import acting_agent
from tests.t2_agentic_voice.fakes import FakeClock

DAY = date(2026, 11, 23)
FIRST_LINE = (
    "You are the voice of a support call. The caller only hears you, through text-to-speech, "
    "and sees nothing you write.\n"
)
LANGUAGES = [
    Language.saudi_arabic(greeting="هلا، وش تبي نتعلم اليوم؟"),
    Language.arabic(greeting="مرحبا، ماذا نتعلم اليوم؟"),
    Language.english(greeting="Hi, what shall we learn today?"),
]


def _tutor(**fields: Any) -> VoiceAgent:
    return VoiceAgent(
        name="tutor", languages=LANGUAGES, instructions="Teach fractions with examples.", **fields
    )


def test_the_openings_wording_and_the_rules_first_line_are_as_registered() -> None:
    assert SUPPORT_OPENING == "You are the voice of a support call."
    assert GENERAL_OPENING == "You speak with the caller on a voice call."
    assert RULES.startswith(FIRST_LINE)  # byte for byte as before the opening had a name
    assert RULES.count(SUPPORT_OPENING) == 1
    assert SUPPORT_CANNOT == (
        "- When no tool can do what the caller asks, say plainly that you cannot."
    )
    assert GENERAL_CANNOT == (
        "- Answer what you can from your own words, a harmless question off your topic too. "
        "Say plainly that you cannot only when the caller asks for something that needs a tool "
        "you do not have."
    )
    assert RULES.count(f"\n{SUPPORT_CANNOT}\n") == 1  # support's, byte for byte as before


@pytest.mark.parametrize("tag", ["ar-SA", "ar", "en"])
def test_general_replaces_the_first_sentence_and_the_cannot_line_alone(tag: LanguageTag) -> None:
    support = compose_prompt(_tutor(), language=tag, today=DAY)
    general = compose_prompt(_tutor(framing="general"), language=tag, today=DAY)
    assert support.startswith(FIRST_LINE)
    assert SUPPORT_CANNOT in support and GENERAL_CANNOT not in support
    assert general == (GENERAL_OPENING + support.removeprefix(SUPPORT_OPENING)).replace(
        SUPPORT_CANNOT, GENERAL_CANNOT, 1
    )
    assert SUPPORT_CANNOT not in general
    assert "support" not in general.split("\n\n")[0]  # nothing else of the rules casts support
    assert general.endswith(f"\n\n{LANGUAGE_SECTIONS[tag]}")


def test_an_agent_with_actions_keeps_its_action_rules_under_either_framing() -> None:
    acting = acting_agent(an_action(Backend(outbox=MemoryOutbox(), clock=FakeClock())))
    general = acting.model_copy(update={"framing": "general"})
    for each in (acting, general):
        assert ACTION_RULES in compose_prompt(each, language="en", today=DAY)
    support = compose_prompt(acting, language="en", today=DAY)
    assert compose_prompt(general, language="en", today=DAY) == support.replace(
        SUPPORT_OPENING, GENERAL_OPENING, 1
    ).replace(SUPPORT_CANNOT, GENERAL_CANNOT, 1)


def test_render_prompt_with_no_register_reads_as_before_and_with_one_as_a_held_call() -> None:
    tutor = _tutor()
    assert render_prompt(tutor, "ar").endswith(f"\n\n{LANGUAGE_SECTIONS['ar']}")  # as before
    assert render_prompt(tutor, "ar", register="msa").endswith(f"\n\n{MSA_SECTION}")
    assert render_prompt(tutor, "ar-SA", register="saudi").endswith(f"\n\n{HELD_SAUDI_SECTION}")
    assert render_prompt(tutor, "ar-SA", register="msa").endswith(f"\n\n{MSA_SECTION}")
    assert render_prompt(tutor, "en", register="msa").endswith(f"\n\n{LANGUAGE_SECTIONS['en']}")
