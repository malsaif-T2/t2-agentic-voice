"""The flight app's lean agent built into Agent Lab (D-146; agent_lab/flight_agent.py): from the
flight app's own composition, on real flights only (SerpApi with its key, else the recorded
answers on the day they were recorded for; never the mock, so no `book_trip` and no
`traveler_profile`), held in Saudi Arabic at the medium offer, with the observers the flight
server registers, each given its own calls alone; a call that names it runs its tools on the
recorded flights offline, its cards carrying the links to book; and not built, with why logged,
when its setting is off, its flight settings do not load or its recorded flights are missing.
The values it restates are tied to the flight app's own."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import pytest
from agent_lab.built_in import its_own
from agent_lab.choices import GPT_OSS_MEDIUM
from agent_lab.flight_agent import RECORDED_DAY, REGISTER, flight_agent, real_fields
from agent_lab.settings import Settings
from agent_lab.voice_profile import for_the_lab
from flight_voice.caller_register import REGISTER_WORDS
from flight_voice.flight_data.settings import Source, refused_source
from flight_voice.lean.agent import NAME, OBSERVED
from flight_voice.settings import load_flight_data
from pydantic import SecretStr
from t2_agentic_voice import VoiceSettings
from t2_agentic_voice.evals import ScriptedLLM, TextCall
from t2_agentic_voice.events import CallEnded, CallStarted, Event, UserTurnEnded
from t2_agentic_voice.server import CallChoice

from tests.agent_lab.built_in_support import SAAD, built, flight_settings
from tests.agent_lab.lab_support import lab_settings
from tests.leaks import shown

MADE_UP_KEY = "made-up-serpapi-key-0123"


def _source(saad: Any) -> str:
    """The name of the flight source `saad` holds open: recorded or serpapi."""
    (source,) = saad.closing
    name: str = source.name
    return name


def test_on_the_recorded_flights_it_is_the_lean_agent_off_the_mock(tmp_path: Path) -> None:
    with built(tmp_path) as saad:
        assert (saad.id, saad.agent.name) == (SAAD, NAME)
        assert [tool.name for tool in saad.agent.tools] == ["find_flights", "choose_flights"]
        assert [language.tag for language in saad.agent.languages] == ["ar-SA", "en"]
        assert (saad.title, saad.model, saad.register) == (
            "Saad, the flight assistant",
            GPT_OSS_MEDIUM,
            "saudi",
        )
        assert _source(saad) == "recorded"
        kinds = [kind for kind, _ in saad.observers]
        assert kinds == [*OBSERVED, CallEnded, CallStarted]


@pytest.mark.parametrize(
    ("source", "key", "real"),
    [
        ("mock", None, "recorded"),
        ("mock", MADE_UP_KEY, "serpapi"),
        ("serpapi", None, "recorded"),
        ("serpapi", "  ", "recorded"),
        ("recorded", MADE_UP_KEY, "recorded"),
        ("serpapi", MADE_UP_KEY, "serpapi"),
    ],
)
def test_its_flights_are_real_ones_whatever_the_flight_data_setting_says(
    source: Source, key: str | None, real: Literal["recorded", "serpapi"]
) -> None:
    given = load_flight_data(None).model_copy(
        update={"flight_data": source, "serpapi_key": None if key is None else SecretStr(key)}
    )
    assert real_fields(given).flight_data == real


def test_with_the_key_it_searches_the_real_network(tmp_path: Path) -> None:
    with built(tmp_path, serpapi_key=SecretStr(MADE_UP_KEY)) as saad:
        assert _source(saad) == "serpapi"
        assert [tool.name for tool in saad.agent.tools] == ["find_flights", "choose_flights"]


def test_the_values_it_restates_are_the_flight_apps() -> None:
    class Recorded:
        flight_data: Source = "recorded"
        serpapi_key = None
        agent = "lean"
        today = "live"

    refused = refused_source(Recorded())  # type: ignore[arg-type]
    assert refused is not None and RECORDED_DAY.isoformat() in refused.message
    assert REGISTER_WORDS["fixed_register"] == REGISTER


def test_a_call_that_names_it_runs_its_tools_on_the_recorded_flights(tmp_path: Path) -> None:
    llm = ScriptedLLM(
        [
            ScriptedLLM.call_tool("find_flights", destination="Jeddah", depart="2026-11-26"),
            ScriptedLLM.reply("I found the flights to Jeddah for that day."),
        ]
    )

    async def scene(saad: Any) -> Any:
        lab = for_the_lab(VoiceSettings(env="test"))
        async with TextCall(
            saad.agent, llm=llm, settings=lab, language="en", today=RECORDED_DAY
        ) as call:
            turn = await call.user("I want to fly from Riyadh to Jeddah on the 26th.")
            await call.advance(5.0)
            return turn

    with built(tmp_path) as saad:
        turn = asyncio.run(scene(saad))
    ((found),) = turn.tool_calls
    assert (found.tool, found.outcome) == ("find_flights", "ok")
    (card,) = turn.cards
    assert card.slot == "outbound" and card.rows
    assert all(row.link is not None and row.link.url.startswith("https://") for row in card.rows)
    turn.expect.said(contains="Jeddah")


def test_its_observers_are_given_its_own_calls_alone() -> None:
    seen: list[str] = []
    choices = {"mine": CallChoice(agent=SAAD), "other": CallChoice(agent="lab-k3m9x2pq")}

    async def observer(event: Event) -> None:
        seen.append(event.call_id)

    observed = its_own(observer, SAAD, choices.get)

    async def scene() -> None:
        at = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
        for call_id in ("mine", "other", "none"):
            await observed(UserTurnEnded(call_id=call_id, turn_id=1, at=at, heard="hello"))

    asyncio.run(scene())
    assert seen == ["mine"]


def _not_built(settings: Settings, caplog: pytest.LogCaptureFixture) -> str:
    """What was logged when the flight agent was not built from `settings`."""
    caplog.set_level(logging.INFO)
    assert flight_agent(settings) is None
    return shown(caplog=caplog)["log records"]


def test_it_is_not_built_when_its_recorded_flights_are_missing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    empty = tmp_path / "flights"
    empty.mkdir()
    for folder in (tmp_path / "none", empty):
        settings = flight_settings(tmp_path, flight_data_fixtures=folder)
        logged = _not_built(settings, caplog)
        assert "built_in_not_built" in logged and "recorded flights' folder" in logged


def test_it_is_not_built_when_its_setting_is_off_or_its_settings_did_not_load(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    off = lab_settings(tmp_path, flight_agent=False)
    assert "built_in_off" in _not_built(off, caplog)
    lab = lab_settings(tmp_path)
    why = "FLIGHT_VOICE_FLIGHT_DATA_DEADLINE_S is not a number"
    refused = Settings(app=lab.app, voice=lab.voice, flight=None, flight_refused=why)
    logged = _not_built(refused, caplog)
    assert "built_in_not_built" in logged and why in logged
