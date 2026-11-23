"""What the minimal example's talkers are told must not move by accident (D-141: a call's agent
chosen among those an app registers changes nothing for an app that registers none): the
quickstart's helper's system prompt and its callback helper's (an action), in each language and
each register a caller's Arabic is read in, on a fixed day. The fixture holds them as they were
before; a change here is deliberate, and writes the fixture again from `prompts`."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Final

from minimal_example.app import helper
from minimal_example.callback import CallbackDesk, make_callback_helper
from t2_agentic_voice import VoiceAgent
from t2_agentic_voice.agent.language import Register
from t2_agentic_voice.agent.prompt import compose_prompt
from t2_agentic_voice.core.settings.tts import LanguageTag

FIXTURE: Final = Path(__file__).parent / "fixtures" / "baselines.json"
DAY: Final = date(2026, 11, 23)
# Each language a reply is in, with each register a caller's Arabic is read in.
READ: Final[tuple[tuple[LanguageTag, Register], ...]] = (
    ("ar-SA", "saudi"),
    ("ar-SA", "msa"),
    ("en", "saudi"),
)


def agents() -> dict[str, VoiceAgent]:
    """The quickstart's helper, and the helper with its callbacks."""
    return {"helper": helper, "callback": make_callback_helper(CallbackDesk())}


def prompts() -> dict[str, str]:
    """Each agent's system prompt in each language and register, by "<agent> <tag>
    <register>"."""
    return {
        f"{name} {tag} {register}": compose_prompt(
            agent, language=tag, today=DAY, register=register
        )
        for name, agent in agents().items()
        for tag, register in READ
    }


def test_each_prompt_reads_as_it_did() -> None:
    pinned: dict[str, str] = json.loads(FIXTURE.read_text(encoding="utf-8"))["prompts"]
    now = prompts()
    assert set(now) == set(pinned)
    for key, text in now.items():
        assert text == pinned[key], key
