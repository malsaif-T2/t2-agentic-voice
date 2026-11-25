"""What the built-in flight agent's tests share (D-146): the lab's settings with the flight
settings read as the lab reads them, from a test's own environment (tests/conftest.py drops the
shell's, so none is set unless the test sets it: the recorded flights, no key), Saad built on
them and his flight source closed after (`built`), and his list entry and read-only view as the
routes answer them, for the page tests (`SAAD_SUMMARY`, `SAAD_VIEW`)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

from agent_lab.built_in import BuiltIn
from agent_lab.flight_agent import flight_agent
from agent_lab.settings import Settings
from flight_voice.flight_data.settings import FlightDataFields
from flight_voice.settings import load_flight_data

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


def _answers() -> tuple[dict[str, Any], dict[str, Any]]:
    made = flight_agent(flight_settings(Path("unused")))
    assert made is not None
    try:
        return made.summary(), made.view()
    finally:
        close(made)


SAAD_SUMMARY, SAAD_VIEW = _answers()
