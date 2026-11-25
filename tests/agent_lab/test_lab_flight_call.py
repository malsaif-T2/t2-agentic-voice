"""The built-in flight agent in Agent Lab's app as `make_app` builds it (D-146), the settings
loaded as the command loads them (settings.py) on the test's own folder and made-up keys, the
runtime the library's on its own test fakes (call_support.py): Saad listed first, a call's
choice naming him at the medium offer held in Saudi Arabic at effort medium while a saved
agent's call keeps the lab's high (D-145); and the lab starting without him, saying why, when
his recorded flights are missing, when his setting is off, or when the flight settings cannot
load (naming the setting, never its value)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from agent_lab import server
from agent_lab.choices import GPT_OSS_MEDIUM
from agent_lab.settings import load
from fastapi.testclient import TestClient

from tests.agent_lab.built_in_support import SAAD
from tests.agent_lab.call_support import Runtimes, lab_environment
from tests.agent_lab.drafts import base
from tests.agent_lab.fake_pool import Pools
from tests.agent_lab.lab_support import CONSENT, LOCAL, LOOPBACK
from tests.agent_lab.mcp.pooling import sdk_levels
from tests.leaks import shown

MADE_UP = "made-up-deadline-of-seconds"


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> pytest.MonkeyPatch:
    """Agent Lab's settings under `env` dev, on the test's own folder, with made-up keys."""
    return lab_environment(monkeypatch, tmp_path / "var")


def _chosen(test: TestClient, runtimes: Runtimes, choice: dict[str, str]) -> Any:
    """A token, the join and `choice` sent as the page sends them; what the call then runs."""
    token = test.post("/token", json={"consent": CONSENT}).json()["token"]
    joined = test.post("/voice/join", json={"token": token, "protocol": 1, "language": "en"})
    call = joined.json()
    secret = {"call_id": call["call_id"], "offer_secret": call["offer_secret"]}
    answer = test.post("/voice/choices", json=secret | choice)
    assert answer.status_code == 204, answer.text
    return runtimes.calls[-1]["chosen"](call["call_id"])


def test_a_call_that_names_saad_runs_him_at_medium_held_in_saudi(
    environment: pytest.MonkeyPatch,
) -> None:
    runtimes = Runtimes()
    environment.setattr(server, "VoiceRuntime", runtimes)
    app = server.make_app(load(), pool=Pools())
    with sdk_levels(), TestClient(app, client=LOOPBACK, base_url=LOCAL) as test:
        saved = test.post("/api/agents", json=base()).json()["id"]
        listed = [agent["id"] for agent in test.get("/api/agents").json()["agents"]]
        saad = _chosen(test, runtimes, {"agent": SAAD, "model": GPT_OSS_MEDIUM})
        own = _chosen(test, runtimes, {"agent": saved})
    assert listed == [SAAD, saved]
    assert saad.agent.name == SAAD and [t.name for t in saad.agent.tools][:1] == ["find_flights"]
    assert saad.settings.llm.reasoning_effort == "medium"
    assert saad.settings.words.fixed_register == "saudi"
    assert own.agent.name == saved and own.settings.llm.reasoning_effort == "high"


def _started_without_saad(environment: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> str:
    """The app `make_app` builds started, its runtime on the library's fakes: no built-in agent
    listed; what was logged."""
    environment.setattr(server, "VoiceRuntime", Runtimes())
    caplog.set_level(logging.INFO)
    with sdk_levels(), TestClient(server.make_app(load(), pool=Pools())) as test:
        listed = test.get("/api/agents").json()["agents"]
        assert test.get(f"/api/agents/{SAAD}").status_code == 404
    assert listed == []
    return shown(caplog=caplog)["log records"]


def test_the_lab_starts_without_saad_when_his_recorded_flights_are_missing(
    environment: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    environment.setenv("FLIGHT_VOICE_FLIGHT_DATA_FIXTURES", str(tmp_path / "none"))
    logged = _started_without_saad(environment, caplog)
    assert "built_in_not_built" in logged and "recorded flights' folder" in logged


def test_the_lab_starts_without_saad_when_his_setting_is_off(
    environment: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    environment.setenv("AGENT_LAB_FLIGHT_AGENT", "false")
    assert load().flight is None and load().flight_refused is None
    assert "built_in_off" in _started_without_saad(environment, caplog)


def test_flight_settings_that_cannot_load_leave_saad_out_naming_the_setting(
    environment: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    environment.setenv("FLIGHT_VOICE_FLIGHT_DATA_DEADLINE_S", MADE_UP)
    loaded = load()  # the lab's own settings still load
    assert loaded.flight is None and loaded.flight_refused is not None
    assert "FLIGHT_VOICE_FLIGHT_DATA_DEADLINE_S" in loaded.flight_refused
    logged = _started_without_saad(environment, caplog)
    assert "built_in_not_built" in logged and "FLIGHT_VOICE_FLIGHT_DATA_DEADLINE_S" in logged
    assert MADE_UP not in logged and MADE_UP not in loaded.flight_refused
