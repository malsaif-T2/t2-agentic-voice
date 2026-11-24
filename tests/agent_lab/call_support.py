"""What Agent Lab's end-to-end call tests share (D-142): the app as `make_app` builds it, with the
settings loaded as the command loads them (settings.py) on the test's own folder and made-up keys
(`lab_environment`); its runtime the library's, on the library's own test fakes (its providers and
calls, its phrase cache and used-token store, tests/t2_agentic_voice/), each one built kept
(`Runtimes`); and the writes it makes kept (`KeptWrites`), so a call held in text can feed their
rail its own events.

`served_lab(environment, server_app)` serves an MCP server's app on the loopback
(tests/agent_lab/mcp/loopback.py, its recorder in front) and the app `make_app` builds, with its
own pool, its lifespan run: a `ServedLab`, which saves a draft, joins a call as the page does
(a token, the join, the choice of the agent, the offer), gives the agent a call's choice runs,
and runs a scene on the app's own loop, where its pool's links live."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from agent_lab import demo_mcp, server
from agent_lab.settings import load
from agent_lab.writes import Writes
from fastapi.testclient import TestClient
from t2_agentic_voice import Providers, VoiceAgent, VoiceRuntime

from tests.agent_lab.lab_support import CONSENT, KEY, LOCAL, LOOPBACK, sent
from tests.agent_lab.mcp.faults import App
from tests.agent_lab.mcp.loopback import Loopback, Served, running
from tests.agent_lab.mcp.pooling import sdk_levels
from tests.t2_agentic_voice.api.runtime_support import OFFER_SDP, patch_stores
from tests.t2_agentic_voice.fakes import FakeCalls, FakeSpeechToText, FakeTextToSpeech

__all__ = ["KeptWrites", "Runtimes", "ServedLab", "lab_environment", "served_lab"]


def lab_environment(monkeypatch: pytest.MonkeyPatch, var_dir: Path) -> pytest.MonkeyPatch:
    """Agent Lab's settings under `env` dev, on `var_dir`, with made-up keys, and the library's
    stores swapped for its fakes."""
    patch_stores(monkeypatch)
    for name, value in {
        "T2V_ENV": "dev",
        "T2V_JOIN__KEYS": f'{{"k1": "{KEY}"}}',
        "T2V_JOIN__CURRENT_KID": "k1",
        "T2V_GROQ__API_KEY": "gsk_made-up-groq-key-for-a-test-0123",
        "T2V_STORAGE__VAR_DIR": str(var_dir),
    }.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


class Runtimes:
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


class KeptWrites:
    """`Writes` as `make_app` makes them, each kept."""

    def __init__(self) -> None:
        self.made: list[Writes] = []

    def __call__(self, *args: Any, **kwargs: Any) -> Writes:
        self.made.append(Writes(*args, **kwargs))
        return self.made[-1]


@dataclass
class ServedLab:
    """An MCP server on the loopback and Agent Lab's app over it (the module's docstring)."""

    test: TestClient
    served: Served
    loop: Loopback
    runtimes: Runtimes
    writes: KeptWrites

    @property
    def address(self) -> str:
        """The MCP server's endpoint."""
        return f"{self.served.url}{demo_mcp.PATH}"

    def saved(self, draft: Mapping[str, Any]) -> str:
        """`draft` saved as a new agent; its id."""
        made = sent(self.test, "POST", "/api/agents", draft)
        assert made.status_code == 201, made.text
        agent_id: str = made.json()["id"]
        return agent_id

    def joined(self, agent_id: str) -> str:
        """A token, the join, the choice of the agent and the offer, as the page makes them;
        the call's id."""
        minted = self.test.post("/token", json={"consent": CONSENT})
        assert minted.status_code == 200, minted.text
        asked = {"token": minted.json()["token"], "protocol": 1, "language": "en"}
        joined = self.test.post("/voice/join", json=asked)
        assert joined.status_code == 200, joined.text
        call = joined.json()
        secret = {"call_id": call["call_id"], "offer_secret": call["offer_secret"]}
        chosen = self.test.post("/voice/choices", json=secret | {"agent": agent_id})
        assert chosen.status_code == 204, chosen.text
        offer = {**secret, "sdp": OFFER_SDP, "type": "offer"}
        assert self.test.post("/voice/offer", json=offer).status_code == 200
        call_id: str = call["call_id"]
        return call_id

    def chosen(self, call_id: str) -> VoiceAgent:
        """The agent the call's choice runs (D-141: as the registry held it then)."""
        taken = self.runtimes.calls[-1]["chosen"](call_id)
        assert taken is not None and taken.agent is not None
        agent: VoiceAgent = taken.agent
        return agent

    def on_the_app[T](self, scene: Callable[..., Awaitable[T]], *given: Any) -> T:
        """`scene(*given)` run on the app's own loop, where its pool's links live."""
        assert self.test.portal is not None, "the app runs inside its `with`"
        return self.test.portal.call(scene, *given)


@contextmanager
def served_lab(environment: pytest.MonkeyPatch, server_app: App) -> Iterator[ServedLab]:
    """`server_app` on the loopback behind its recorder, and the app `make_app` builds with its
    own pool, served with its lifespan run, the SDK's loggers given back after it."""
    runtimes, writes = Runtimes(), KeptWrites()
    environment.setattr(server, "VoiceRuntime", runtimes)
    environment.setattr(server, "Writes", writes)
    loop = Loopback(server_app)
    with running(loop) as served:
        app = server.make_app(load())
        with sdk_levels(), TestClient(app, client=LOOPBACK, base_url=LOCAL) as test:
            yield ServedLab(test, served, loop, runtimes, writes)
