"""The flight app's lean agent, Saad, built into Agent Lab (D-146; built_in.py), from the flight
app's own composition, as its server builds it (flight_voice/server.py's `make_app`): its flights'
deps (flight_data/compose.py's `lean_deps`), its agent over them (lean/agent.py's `declare`: its
own tools, prompts written for the day, vocabulary, pronunciations and progress lines) and the
observers its calls need. With settings.py, which reads the flight settings, it is the only
module of the app that imports the flight app (harness.toml's `may_import`, ARCHITECTURE.md).

- **Real flights only.** The flight settings are read as the flight app reads them, under its
  names (`FLIGHT_VOICE_...`) and from the same `--env-file` (its `load_flight_data`, in
  settings.py). The real network, SerpApi live behind its cache, when they hold its key
  (`FLIGHT_VOICE_SERPAPI_KEY`) and do not name `recorded`; else the answers the flight app
  recorded (`recorded`, offline, its folder `FLIGHT_VOICE_FLIGHT_DATA_FIXTURES` or the app's own),
  its day pinned to the one they were recorded for (`RECORDED_DAY`, as the flight app's settings
  ask of `recorded`); never the mock airline's, whatever `FLIGHT_VOICE_FLIGHT_DATA` says: a lab
  caller carries no traveler, so nothing books, and off the mock the lean agent offers neither
  `book_trip` nor `traveler_profile` (the links to book are on its cards). Its names are the
  owner's picks (persona.py's `Names`).
- **Its calls** are held in Saudi Arabic (`REGISTER`, the flight line's `fixed_register`) and run
  on gpt-oss-120b at medium (choices.py's `GPT_OSS_MEDIUM`, the flight line's effort), on the
  lab's settings otherwise (D-146's known differences).
- **Its observers**, as the flight server registers them: the booking check for each kind of
  `OBSERVED`, the trip book's end of a call and the calendar's watch at each start (each given
  its own calls alone, built_in.py's `its_own`); its flight source closed as the lifespan ends.
- **Not built** (`flight_agent` None, why logged once, the lab starting without it): the setting
  `AGENT_LAB_FLIGHT_AGENT` off, the flight settings not loading (their error names each setting,
  never a value), the recorded answers' folder missing or empty, or a fault building it (a
  prompt's file missing), logged by its kind alone.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Final

from flight_voice.airline.system import Airline, live_today
from flight_voice.flight_data.compose import lean_deps
from flight_voice.flight_data.recorded import APP_FIXTURES
from flight_voice.flight_data.settings import FlightDataFields
from flight_voice.lean.agent import NAME, OBSERVED, calendar_watch, declare
from flight_voice.persona import Names
from t2_agentic_voice import ConfigurationError, get_logger
from t2_agentic_voice.events import CallEnded, CallStarted, Event

from agent_lab.built_in import BuiltIn, Observer
from agent_lab.choices import GPT_OSS_MEDIUM
from agent_lab.compose import Register
from agent_lab.settings import Settings

__all__ = ["RECORDED_DAY", "REGISTER", "flight_agent", "real_fields"]

# The day the flight app's recorded answers were recorded for: what its settings ask
# `FLIGHT_VOICE_TODAY` to be pinned to with `recorded` (flight_data/settings.py).
RECORDED_DAY: Final = date(2026, 11, 18)
# The Arabic the flight line holds its calls in (caller_register.py's `fixed_register`).
REGISTER: Final[Register] = "saudi"

log = get_logger(__name__)


def real_fields(fields: FlightDataFields) -> FlightDataFields:
    """`fields` with their source made a real one (the module's docstring): `serpapi` with a key
    and no `recorded` named, else `recorded`."""
    key = fields.serpapi_key
    keyed = key is not None and bool(key.get_secret_value().strip())
    live = keyed and fields.flight_data != "recorded"
    return fields.model_copy(update={"flight_data": "serpapi" if live else "recorded"})


def flight_agent(settings: Settings) -> BuiltIn | None:
    """Saad built from `settings` (the lab's, the flight settings among them), or None with why
    logged (the module's docstring)."""
    if not settings.app.flight_agent:
        log.info("built_in_off", reason="AGENT_LAB_FLIGHT_AGENT is off")
        return None
    if settings.flight is None:
        reason = settings.flight_refused or "the flight settings were not read"
        return _not_built(reason)
    fields = real_fields(settings.flight)
    if fields.flight_data == "recorded" and not _answers_in(
        fields.flight_data_fixtures or APP_FIXTURES
    ):
        return _not_built("the recorded flights' folder is missing or holds no answer")
    today: Callable[[], date] = live_today if fields.flight_data == "serpapi" else _recorded_day
    names = Names()
    try:  # a pydantic ValidationError is a ValueError
        deps = lean_deps(fields, Airline(today=today), names, today=today, register=REGISTER)
    except (ConfigurationError, ValueError, OSError) as error:
        return _not_built(f"its flights could not be read ({type(error).__name__})")
    try:
        agent = declare(deps, names)
    except (ConfigurationError, ValueError, OSError) as error:
        return _not_built(f"its agent could not be built ({type(error).__name__})")

    async def ended(event: Event) -> None:
        if isinstance(event, CallEnded):
            await deps.trips.call_ended(event)

    observers: list[tuple[type[Event], Observer]] = [(k, deps.check.observed) for k in OBSERVED]
    observers += [(CallEnded, ended), (CallStarted, calendar_watch(deps.today))]
    log.info("built_in_ready", agent=agent.name, flights=fields.flight_data)
    return BuiltIn(
        agent=agent,
        title=f"{names.persona_name_en}, the flight assistant",
        model=GPT_OSS_MEDIUM,
        register=REGISTER,
        observers=tuple(observers),
        closing=(deps.data,),
    )


def _recorded_day() -> date:
    return RECORDED_DAY


def _answers_in(folder: Path) -> bool:
    """Whether `folder` holds a recorded answer."""
    return folder.is_dir() and next(folder.glob("*.json"), None) is not None


def _not_built(reason: str) -> BuiltIn | None:
    """None, why the flight agent is not built logged: the lab starts without it."""
    log.warning("built_in_not_built", agent=NAME, reason=reason)
    return None
