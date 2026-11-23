"""An agent's opening and its numbers' evidence (domain/declaration.py's `VoiceAgent.framing` and
`instructions_as_evidence`, D-141): "support" and off by default; "general" and on taken, any
other value a ConfigurationError naming the field with its FIX and never the value; and, in this
version, neither moves a word of the talker's prompt."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from t2_agentic_voice import ConfigurationError, Language, VoiceAgent
from t2_agentic_voice.agent.prompt import compose_prompt
from t2_agentic_voice.core.settings.tts import LanguageTag

DAY = date(2026, 11, 23)
LANGUAGES = [
    Language.saudi_arabic(greeting="هلا، كيف أقدر أساعدك؟"),
    Language.english(greeting="Hi, how can I help?"),
]


def _agent(**fields: Any) -> VoiceAgent:
    return VoiceAgent(name="tutor", languages=LANGUAGES, instructions="Teach fractions.", **fields)


def test_an_agent_frames_its_calls_as_support_and_counts_no_instructions_by_default() -> None:
    agent = _agent()
    assert agent.framing == "support" and agent.instructions_as_evidence is False
    general = _agent(framing="general", instructions_as_evidence=True)
    assert general.framing == "general" and general.instructions_as_evidence is True


@pytest.mark.parametrize(
    ("field", "value"), [("framing", "made-up-tutor"), ("instructions_as_evidence", ["made-up"])]
)
def test_a_value_it_does_not_take_names_the_field_with_its_fix(field: str, value: object) -> None:
    with pytest.raises(ConfigurationError) as refused:
        _agent(**{field: value})
    assert refused.value.details == {"field": field}
    assert f"`{field}`" in refused.value.message and "FIX:" in refused.value.message
    assert "made-up" not in refused.value.message


@pytest.mark.parametrize("tag", ["ar-SA", "en"])
def test_neither_field_moves_the_prompt(tag: LanguageTag) -> None:
    support = compose_prompt(_agent(), language=tag, today=DAY)
    fields: dict[str, Any]
    for fields in ({"framing": "general"}, {"instructions_as_evidence": True}):
        assert compose_prompt(_agent(**fields), language=tag, today=DAY) == support
    assert support.startswith("You are the voice of a support call.")
