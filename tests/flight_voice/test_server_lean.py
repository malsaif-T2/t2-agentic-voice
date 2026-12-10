"""The agent the flight app serves, chosen by its setting (`FLIGHT_VOICE_AGENT`, settings.py;
server.py's `make_app`): the scripted agent by default, the lean one (D-113) when it says so,
the lean agent's settings path (the guard's rules and four requests a turn on, no yes held over
a read-back it has none of, a bare yes over its closing question answered once the reply ends:
D-116, unless the environment sets it), and its booking check observing each call's events
beside the trip book's end of call, its tools' results worded in the register the app holds its
calls in (Saudi unless set), its flight source closed as the app ends, the recorded
source served offline with no `book_trip` when `FLIGHT_VOICE_FLIGHT_DATA` says so; its airline
and its calendar following Riyadh's day on a server left running past midnight (D-135), and a
call on a calendar pinned to another day logged. The runtime is a fake that keeps what it was
given."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from typing import Any, ClassVar

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from flight_voice import server, settings
from flight_voice.agent import NAME
from flight_voice.airline.system import Airline
from flight_voice.booking.lines import SEND_WORDS
from flight_voice.flight_data.compose import lean_deps
from flight_voice.flight_data.mock import MockFlightData
from flight_voice.flight_data.serpapi import SerpApiFlightData
from flight_voice.lean.agent import NAME as LEAN
from flight_voice.lean.agent import calendar_watch
from flight_voice.settings import AGENTS, for_the_app, load
from t2_agentic_voice import ConfigurationError, VoiceSettings
from t2_agentic_voice.events import (
    AgentSpeechEnded,
    CallEnded,
    CallStarted,
    Event,
    UserTurnEnded,
)

from tests.flight_voice.flight_data.serpapi_support import FIXTURES


class _Runtime:
    """A runtime that keeps what it was built with and the observers it was given."""

    built: ClassVar[list[_Runtime]] = []

    def __init__(
        self, agent: Any, *, settings: VoiceSettings, identity: Any, call_options: Any = None
    ) -> None:
        self.agent, self.settings = agent, settings
        self.call_options = call_options
        self.observers: list[tuple[type, Any]] = []
        _Runtime.built.append(self)

    def on(self, kind: type) -> Any:
        def register(observer: Any) -> Any:
            self.observers.append((kind, observer))
            return observer

        return register

    def call_choice(self, call_id: str) -> None:
        return None

    def router(self) -> APIRouter:
        return APIRouter()


def _served(environment: pytest.MonkeyPatch) -> _Runtime:
    environment.setattr(server, "VoiceRuntime", _Runtime)
    server.make_app(load())
    return _Runtime.built[-1]


def test_the_scripted_agent_is_served_unless_the_setting_says_lean(
    environment: pytest.MonkeyPatch,
) -> None:
    assert AGENTS == ("scripted", "lean")
    runtime = _served(environment)
    assert runtime.agent.name == NAME and load().app.agent == "scripted"
    assert [kind for kind, _ in runtime.observers] == [Event, CallEnded]  # the call log first


def test_the_lean_agent_is_served_with_its_check_observing_each_call(
    environment: pytest.MonkeyPatch,
) -> None:
    environment.setenv("FLIGHT_VOICE_AGENT", "lean")
    runtime = _served(environment)
    assert runtime.agent.name == LEAN
    names = [t.name for t in runtime.agent.tools]
    assert names == ["find_flights", "choose_flights", "book_trip", "traveler_profile"]
    kinds = [kind for kind, _ in runtime.observers]
    assert kinds == [Event, CallEnded, AgentSpeechEnded, UserTurnEnded, CallEnded, CallStarted]
    checks = {observer.__self__ for _, observer in runtime.observers[2:5]}
    assert len(checks) == 1  # one booking check for every call


def test_the_lean_airline_and_calendar_follow_riyadhs_day(
    environment: pytest.MonkeyPatch,
) -> None:
    environment.setenv("FLIGHT_VOICE_AGENT", "lean")
    riyadh = {"today": date(2026, 11, 17)}
    environment.setattr(settings, "live_today", lambda: riyadh["today"])
    airlines: list[Airline] = []
    build = server.build_app

    def kept(*args: Any, **kwargs: Any) -> Any:
        airlines.append(kwargs["airline"])
        return build(*args, **kwargs)

    environment.setattr(server, "build_app", kept)
    runtime = _served(environment)
    riyadh["today"] = date(2026, 11, 18)  # the server left running past midnight
    (airline,) = airlines
    assert airline.today() == date(2026, 11, 18)
    written = runtime.agent.instructions(date(2026, 11, 18), "en")
    assert "Today is Wednesday 18 November 2026 (2026-11-18)." in written


def test_a_call_on_a_calendar_pinned_to_another_day_logs_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    riyadh = {"today": date(2026, 11, 17)}
    watch = calendar_watch(lambda: date(2026, 11, 17), now=lambda: riyadh["today"])
    started = CallStarted(call_id="c-1", at=datetime(2026, 11, 17, 21, tzinfo=UTC))
    caplog.set_level("ERROR")

    async def call() -> None:
        await watch(started)

    asyncio.run(call())
    assert [r for r in caplog.records if r.getMessage() == "lean_calendar_stale"] == []
    riyadh["today"] = date(2026, 11, 18)
    asyncio.run(call())
    [record] = [r for r in caplog.records if r.getMessage() == "lean_calendar_stale"]
    assert vars(record)["fields"] == {"calendar": "2026-11-17", "riyadh": "2026-11-18"}


def test_the_lean_settings_path_answers_a_yes_over_the_question_not_over_a_read_back(
    environment: pytest.MonkeyPatch,
) -> None:
    assert settings.YES_OVER_QUESTION == "answer_yes_over_question"
    assert not VoiceSettings(env="test").interruptions.answer_yes_over_question
    environment.setenv("FLIGHT_VOICE_AGENT", "lean")
    voice = load().voice
    guard = voice.guard
    assert guard.plain_speech and guard.drop_stage_notes and guard.question_stop_drops_calls
    assert voice.llm.max_requests_per_turn == 4
    assert not voice.interruptions.yes_over_read_back
    assert voice.interruptions.answer_yes_over_question
    environment.setenv("T2V_INTERRUPTIONS__ANSWER_YES_OVER_QUESTION", "false")
    assert not load().voice.interruptions.answer_yes_over_question
    scripted = for_the_app(VoiceSettings(env="test"))
    assert scripted.interruptions.yes_over_read_back
    assert not scripted.interruptions.answer_yes_over_question  # the scripted agent's as it was
    lean = for_the_app(VoiceSettings(env="test"), agent="lean")
    assert not lean.interruptions.yes_over_read_back and lean.guard.plain_speech
    assert lean.interruptions.answer_yes_over_question


def test_the_lean_agent_reads_the_bookings_send_words_unless_the_environment_sets_them(
    environment: pytest.MonkeyPatch,
) -> None:
    assert VoiceSettings(env="test").words.send == {}
    assert for_the_app(VoiceSettings(env="test")).words.send == {}  # the scripted agent's own
    lean = for_the_app(VoiceSettings(env="test"), agent="lean").words.send
    assert {code: list(words) for code, words in lean.items()} == SEND_WORDS
    environment.setenv("FLIGHT_VOICE_AGENT", "lean")
    environment.setenv("T2V_WORDS__SEND", '{"en": ["go on then"]}')
    assert load().voice.words.send == {"en": ("go on then",)}


def test_the_lean_agents_model_requests_are_the_librarys_but_four_sent_again_and_named() -> None:
    # Every request ends with the line naming the reply's language (the owner's calls of
    # 2026-11-22). It never pushes a Saudi caller to MSA, as a line read from a Saudi greeting
    # with no dialect word («السلام عليكم», «هلا») once would: the call's register is held
    # Saudi (D-125), so an Arabic reply's line asks for the Saudi dialect.
    library = VoiceSettings(env="test").llm.model_dump()
    app = for_the_app(VoiceSettings(env="test"), agent="lean")
    changed = {"max_requests_per_turn": 4, "retry_rejected": True}  # D-132
    assert app.llm.model_dump() == library | changed | {"reply_line_always": True}
    assert app.words.fixed_register == "saudi"


@pytest.mark.parametrize(("set_to", "held"), [(None, "saudi"), ("msa", "msa")])
def test_the_lean_tools_word_their_results_in_the_register_the_call_is_held_in(
    environment: pytest.MonkeyPatch, set_to: str | None, held: str
) -> None:
    environment.setenv("FLIGHT_VOICE_AGENT", "lean")
    if set_to is not None:
        environment.setenv("T2V_WORDS__FIXED_REGISTER", set_to)
    seen: list[object] = []

    def spied(*args: Any, **kwargs: Any) -> Any:
        seen.append(kwargs.get("register"))
        return lean_deps(*args, **kwargs)

    environment.setattr("flight_voice.server.lean_deps", spied)
    _served(environment)
    assert seen == [held]


def test_another_agent_is_refused_naming_its_setting(environment: pytest.MonkeyPatch) -> None:
    environment.setenv("FLIGHT_VOICE_AGENT", "clever")
    with pytest.raises(ConfigurationError, match="FLIGHT_VOICE_AGENT"):
        load()


def test_the_lean_flight_source_is_closed_as_the_app_ends(
    environment: pytest.MonkeyPatch,
) -> None:
    environment.setenv("FLIGHT_VOICE_AGENT", "lean")
    environment.setattr(server, "VoiceRuntime", _Runtime)
    closed: list[str] = []

    async def aclose(self: MockFlightData) -> None:
        closed.append(self.name)

    environment.setattr(MockFlightData, "aclose", aclose)
    app = server.make_app(load())
    with TestClient(app):
        assert closed == []
    assert closed == ["mock"]


def test_the_recorded_source_is_served_offline_with_no_booking(
    environment: pytest.MonkeyPatch,
) -> None:
    environment.setenv("FLIGHT_VOICE_AGENT", "lean")
    environment.setenv("FLIGHT_VOICE_FLIGHT_DATA", "recorded")
    environment.setenv("FLIGHT_VOICE_FLIGHT_DATA_FIXTURES", str(FIXTURES))
    environment.setenv("FLIGHT_VOICE_TODAY", "2026-11-18")
    environment.setattr(server, "VoiceRuntime", _Runtime)
    closed: list[str] = []
    close = SerpApiFlightData.aclose

    async def aclose(self: SerpApiFlightData) -> None:
        closed.append(self.name)
        await close(self)

    environment.setattr(SerpApiFlightData, "aclose", aclose)
    app = server.make_app(load())
    runtime = _Runtime.built[-1]
    names = [t.name for t in runtime.agent.tools]
    assert names == ["find_flights", "choose_flights"]  # the links come on the cards (D-130)
    assert "Riyadh Air" in runtime.agent.vocabulary.terms
    with TestClient(app):
        assert closed == []
    assert closed == ["recorded"]
