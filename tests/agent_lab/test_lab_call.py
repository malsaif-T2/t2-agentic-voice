"""One call end to end over Agent Lab's app as `make_app` builds it (agent_lab/server.py): an agent
saved with `POST /api/agents`, a token from `POST /token`, the join, and the call's choice naming
the agent by its id, which greets with its saved greeting. The settings are loaded as the
command loads them (settings.py), on the test's own folder and made-up keys; the runtime is the
library's, on the library's own test fakes (its providers and calls, its phrase cache and
used-token store, tests/t2_agentic_voice/), and the registry the app keeps in step is the
library's `runtime.call_agents`.

The agent a call that chooses it runs is the one the registry holds (D-141: a choice keeps the
agent as registered at that moment), so its greeting in the call's language is read there. While
the library's registry is still the stub that checks nothing (contracts.py's `INERT`), its choice
route refuses a choice that names an agent, as an id not offered; once it is real, the choice is
kept and the call's chosen parts carry that agent."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab import server
from agent_lab.settings import load
from fastapi.testclient import TestClient
from t2_agentic_voice import Providers, VoiceAgent, VoiceRuntime
from t2_agentic_voice.server import CallChoice

from tests.agent_lab.contracts import INERT
from tests.agent_lab.drafts import base
from tests.agent_lab.lab_support import CONSENT, KEY, LOCAL, LOOPBACK
from tests.t2_agentic_voice.api.runtime_support import OFFER_SDP, patch_stores
from tests.t2_agentic_voice.fakes import FakeCalls, FakeSpeechToText, FakeTextToSpeech

GREETING: Final = "Hello, this is the test desk."


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> pytest.MonkeyPatch:
    """Agent Lab's settings under `env` dev, on the test's own folder, with made-up keys."""
    patch_stores(monkeypatch)
    for name, value in {
        "T2V_ENV": "dev",
        "T2V_JOIN__KEYS": f'{{"k1": "{KEY}"}}',
        "T2V_JOIN__CURRENT_KID": "k1",
        "T2V_GROQ__API_KEY": "gsk_made-up-groq-key-for-a-test-0123",
        "T2V_STORAGE__VAR_DIR": str(tmp_path / "var"),
    }.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


class _Runtimes:
    """`VoiceRuntime` as `make_app` builds it, on the library's test fakes, each one built and
    each calls factory's arguments kept."""

    def __init__(self) -> None:
        self.built: list[VoiceRuntime] = []
        self.calls: list[dict[str, Any]] = []
        self.fake = FakeCalls()

    def __call__(self, agent: VoiceAgent, **given: Any) -> VoiceRuntime:
        def calls(**kwargs: Any) -> FakeCalls:
            self.calls.append(kwargs)
            return self.fake

        providers = Providers(stt=FakeSpeechToText(), tts=FakeTextToSpeech())
        runtime = VoiceRuntime(agent, providers=providers, _calls=calls, **given)
        self.built.append(runtime)
        return runtime


def test_an_agent_saved_on_the_page_is_joined_chosen_and_greets_with_its_greeting(
    environment: pytest.MonkeyPatch,
) -> None:
    runtimes = _Runtimes()
    environment.setattr(server, "VoiceRuntime", runtimes)
    draft = base(greetings={"ar-SA": "هلا، معك المكتب.", "en": GREETING})
    with TestClient(server.make_app(load()), client=LOOPBACK, base_url=LOCAL) as test:
        made = test.post("/api/agents", json=draft)
        assert made.status_code == 201, made.text
        agent_id = made.json()["id"]
        minted = test.post("/token", json={"consent": CONSENT})
        assert minted.status_code == 200, minted.text
        token = minted.json()["token"]
        joined = test.post("/voice/join", json={"token": token, "protocol": 1, "language": "en"})
        assert joined.status_code == 200, joined.text
        call = joined.json()
        asked = {"agent": agent_id}  # the page's choice: the agent always, the rest when changed
        assert CallChoice.model_validate(asked).agent == agent_id
        secret = {"call_id": call["call_id"], "offer_secret": call["offer_secret"]}
        chosen = test.post("/voice/choices", json=secret | asked)
        (runtime,) = runtimes.built
        held = runtime.call_agents.get(agent_id)  # what a choice of it runs (D-141's snapshot)
        assert held is not None and held.name == agent_id and held.version == "r1"
        assert held.call_language("en", locale=None).greeting == GREETING
        if INERT:  # the stub's choice route offers no agent
            assert (chosen.status_code, chosen.json()["code"]) == (400, "invalid_request")
        else:
            assert chosen.status_code == 204, chosen.text
            taken = runtimes.calls[-1]["chosen"](call["call_id"])
            assert taken is not None and taken.agent is not None
            assert taken.agent.call_language("en", locale=None).greeting == GREETING
        offer = {**secret, "sdp": OFFER_SDP, "type": "offer"}
        assert test.post("/voice/offer", json=offer).status_code == 200
    ((_, caller, consent, _),) = runtimes.fake.offers.values()
    assert caller.subject.startswith(server.CALLER_PREFIX) and not consent.record_audio
