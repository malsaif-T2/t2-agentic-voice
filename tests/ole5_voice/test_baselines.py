"""What Ole5's talker is told must not move by accident (D-141: a call's agent chosen among those
an app registers changes nothing for an app that registers none): its system prompt as the
server serves it (a search and the tickets), with no tickets (runs K, S and T) and with no tool
at all (run T's pass Tn), in each language and each register a caller's Arabic is read in, on a
fixed day. The fixture holds them as they were before; a change here is deliberate, and writes
the fixture again from `prompts`."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Final

from ole5_voice.agent import talker_agent
from ole5_voice.tickets.mock import MockTicketSystem
from t2_agentic_voice import VoiceAgent
from t2_agentic_voice.agent.language import Register
from t2_agentic_voice.agent.prompt import compose_prompt
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.evals import FakeKnowledgeBase

FIXTURE: Final = Path(__file__).parent / "fixtures" / "baselines.json"
DAY: Final = date(2026, 11, 23)
# Each language a reply is in, with each register a caller's Arabic is read in.
READ: Final[tuple[tuple[LanguageTag, Register], ...]] = (
    ("ar-SA", "saudi"),
    ("ar-SA", "msa"),
    ("en", "saudi"),
)


def agents(folder: Path) -> dict[str, VoiceAgent]:
    """The talker as the server serves it (its tickets kept in `folder`, which nothing here
    opens), and as the runs build it."""
    return {
        "served": talker_agent(FakeKnowledgeBase(), tickets=MockTicketSystem(folder)),
        "no-tickets": talker_agent(FakeKnowledgeBase()),
        "no-tool": talker_agent(None),
    }


def prompts(folder: Path) -> dict[str, str]:
    """Each agent's system prompt in each language and register, by "<agent> <tag>
    <register>"."""
    return {
        f"{name} {tag} {register}": compose_prompt(
            agent, language=tag, today=DAY, register=register
        )
        for name, agent in agents(folder).items()
        for tag, register in READ
    }


def test_each_prompt_reads_as_it_did(tmp_path: Path) -> None:
    pinned: dict[str, str] = json.loads(FIXTURE.read_text(encoding="utf-8"))["prompts"]
    now = prompts(tmp_path)
    assert set(now) == set(pinned)
    for key, text in now.items():
        assert text == pinned[key], key
