"""What the built-in flight agent's tests share (D-146): the lab's settings with the flight
settings read as the lab reads them, from a test's own environment (tests/conftest.py drops the
shell's, so none is set unless the test sets it: the recorded flights, no key), Saad built on
them and his flight source closed after (`built`); one turn of a call of his held in text on the
lab's profile, his search for Jeddah on the 26th run on the recorded flights (`jeddah_turn`);
and his list entry and read-only view as the routes answer them, for the page tests
(`saad_answers`), made once, when first asked: never as a module is imported, since his flight
source sets the `httpx` logger's level as it is made, which the suite's isolation checks at
collection and each test's logging puts back after it."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from typing import Any, Final

from agent_lab.built_in import BuiltIn
from agent_lab.flight_agent import RECORDED_DAY, flight_agent
from agent_lab.settings import Settings
from agent_lab.voice_profile import for_the_lab
from flight_voice.flight_data.settings import FlightDataFields
from flight_voice.settings import load_flight_data
from t2_agentic_voice import VoiceSettings
from t2_agentic_voice.evals import ScriptedLLM, TextCall, TextTurn

from tests.agent_lab.lab_support import lab_settings

SAAD: Final = "flight-lean"


def flight_settings(var_dir: Path, **flight: object) -> Settings:
    """The lab's settings on `var_dir` with the flight settings as the lab reads them from the
    test's environment, `flight`'s fields over them."""
    read: FlightDataFields = load_flight_data(None)
    lab = lab_settings(var_dir)
    return Settings(app=lab.app, voice=lab.voice, flight=read.model_copy(update=flight))


def close(built: BuiltIn) -> None:
    """What `built` holds open, closed."""

    async def closing() -> None:
        for resource in built.closing:
            await resource.aclose()

    asyncio.run(closing())


@contextmanager
def built(var_dir: Path, **flight: object) -> Iterator[BuiltIn]:
    """Saad built on `flight_settings(var_dir, **flight)`, his flight source closed after."""
    made = flight_agent(flight_settings(var_dir, **flight))
    assert made is not None
    try:
        yield made
    finally:
        close(made)


def jeddah_turn(var_dir: Path) -> TextTurn:
    """A call of Saad's held in text on the lab's profile, in English, on the recorded flights'
    day: the caller asks for Jeddah on the 26th, the model searches, then says it found them."""
    llm = ScriptedLLM(
        [
            ScriptedLLM.call_tool("find_flights", destination="Jeddah", depart="2026-11-26"),
            ScriptedLLM.reply("I found the flights to Jeddah for that day."),
        ]
    )

    async def scene(saad: BuiltIn) -> TextTurn:
        lab = for_the_lab(VoiceSettings(env="test"))
        async with TextCall(
            saad.agent, llm=llm, settings=lab, language="en", today=RECORDED_DAY
        ) as call:
            turn = await call.user("I want to fly from Riyadh to Jeddah on the 26th.")
            await call.advance(5.0)
            return turn

    with built(var_dir) as saad:
        return asyncio.run(scene(saad))


@cache
def saad_answers() -> tuple[dict[str, Any], dict[str, Any]]:
    """Saad's list entry and his read-only view, as the routes answer them (the module's
    docstring)."""
    made = flight_agent(flight_settings(Path("unused")))
    assert made is not None
    try:
        return made.summary(), made.view()
    finally:
        close(made)
