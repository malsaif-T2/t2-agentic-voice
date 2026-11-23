"""What the flight app renders must not move by accident (D-141: a call's agent chosen among those
an app registers changes nothing for an app that registers none): its agents' system prompts,
the scripted agent's and the lean one's on the mock and on the real network, in each language
and each register the app holds a call in (`words.fixed_register`, Saudi unless set to MSA), on
a fixed day; and its page's menu, `GET /voice/choices`, as the library's route writes it for the
app's settings and offers, with the Groq key alone and with every key. The fixture holds them as
they were before; a change here is deliberate, and writes the fixture again from `rendered`."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest
from flight_voice.agent import declare
from flight_voice.airline.system import Airline
from flight_voice.choices import CALL_OPTIONS
from flight_voice.lean.agent import declare as declare_lean
from flight_voice.settings import load
from flight_voice.trip import TripBook
from t2_agentic_voice import VoiceAgent
from t2_agentic_voice.agent.language import Register
from t2_agentic_voice.agent.prompt import compose_prompt
from t2_agentic_voice.core.settings.tts import LanguageTag

from tests.flight_voice.lean.lean_support import lean_deps
from tests.flight_voice.scenario_dates import TODAY
from tests.isolation import VAR_DIR_VARIABLE
from tests.t2_agentic_voice.api.runtime_support import PREFIX, Harness, patch_stores, serving

FIXTURE: Final = Path(__file__).parent / "fixtures" / "baselines.json"
# Each language a call is held in, with each register the app may hold its Arabic in.
HELD: Final[tuple[tuple[LanguageTag, Register], ...]] = (
    ("ar-SA", "saudi"),
    ("ar-SA", "msa"),
    ("en", "saudi"),
)
# The menu with the Groq key alone, and with every provider's key the offers name.
KEYS: Final = {"groq": ("GROQ",), "every key": ("GROQ", "ELEVENLABS", "OPENAI", "TELNYX")}


def agents() -> dict[str, VoiceAgent]:
    """The app's agents, as its server declares each one, on the pinned day."""
    return {
        "scripted": declare(Airline(today=lambda: TODAY), TripBook()),
        "lean-mock": declare_lean(lean_deps()),
        "lean-real": declare_lean(replace(lean_deps(), bookable=False, network="real")),
    }


def prompts() -> dict[str, str]:
    """Each agent's system prompt in each language and register it is held in, by
    "<agent> <tag> <register>"."""
    return {
        f"{name} {tag} {register}": compose_prompt(
            agent, language=tag, today=TODAY, register=register, held=True
        )
        for name, agent in agents().items()
        for tag, register in HELD
    }


def menu(environment: pytest.MonkeyPatch, keys: tuple[str, ...], var_dir: Path) -> str:
    """The text `GET /voice/choices` answers on the app's settings with `keys` made up, its
    runtime started on the library's fakes."""
    for name in keys:
        environment.setenv(f"T2V_{name}__API_KEY", f"made-up-{name.lower()}-key-0123456789abcdef")
    environment.setenv(VAR_DIR_VARIABLE, str(var_dir))
    patch_stores(environment)
    harness = Harness(load().voice, call_options=CALL_OPTIONS)

    async def scene() -> str:
        async with serving(harness.app()) as http:
            answer = await http.get(PREFIX + "/choices")
        assert answer.status_code == 200
        return answer.text

    return asyncio.run(scene())


def rendered(environment: pytest.MonkeyPatch, folder: Path) -> dict[str, dict[str, str]]:
    """Everything the fixture pins, as the code gives it now."""
    menus = {name: menu(environment, keys, folder / name) for name, keys in KEYS.items()}
    return {"prompts": prompts(), "choices": menus}


def _pinned() -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return found


def test_each_prompt_reads_as_it_did() -> None:
    pinned, now = _pinned()["prompts"], prompts()
    assert set(now) == set(pinned)
    for key, text in now.items():
        assert text == pinned[key], key


@pytest.mark.parametrize("name", sorted(KEYS))
def test_the_menu_reads_as_it_did(
    name: str, environment: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert menu(environment, KEYS[name], tmp_path) == _pinned()["choices"][name]
