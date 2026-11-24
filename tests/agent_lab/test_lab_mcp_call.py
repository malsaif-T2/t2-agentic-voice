"""Plan 012's G1 end to end, over Agent Lab's app as `make_app` builds it with its own pool (the
real `Links`, agent_lab/mcp/pool.py) and nothing of its tools faked, the demo MCP server
(agent_lab/demo_mcp.py's `make_app`) on the loopback (tests/agent_lab/mcp/loopback.py) behind its
token; the runtime on the library's test fakes (call_support.py):

- **One handshake over 10 calls**: an agent saved with the demo server and its token,
  `/prepare` (the server connected), `/token`, the join and the choice, then 10 calls of
  `list_notes` and `add_note` in a call held in text (`TextCall`, on the app's own loop, over the
  agent the registry holds, its writes' rail fed the call's events): the server's recorder holds
  1 `initialize` over the 10 calls, made within the idle window (`IDLE_S`), each call sent once
  and answered, the notes added kept.
- **A server down at the join**, stopped, and separately hung at its connect (`StartsAfter`, past
  the bound): the join, the choice and the offer answer at once, nothing sent to the server; the
  chosen agent greets with its greeting; `/prepare` then answers the server `not_reachable` within
  `START_BOUND_S`, shortened here to 2 s (`SHORT_S`) so the test waits seconds, not ten."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab import demo_mcp, server
from agent_lab.demo_notes import Notes
from agent_lab.mcp.protocol import IDLE_S
from agent_lab.settings import load
from agent_lab.voice_profile import for_the_lab
from agent_lab.writes import Writes
from fastapi.testclient import TestClient
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, TextCall
from t2_agentic_voice.events import AgentSpeechEnded

from tests.agent_lab.call_support import KeptWrites, Runtimes, lab_environment
from tests.agent_lab.lab_support import CONSENT, LOCAL, LOOPBACK, sent
from tests.agent_lab.mcp.loopback import Loopback, Served, StartsAfter, running
from tests.agent_lab.mcp.pooling import eventually, sdk_levels
from tests.agent_lab.mcp_drafts import TOKEN, with_mcp
from tests.agent_lab.mcp_drafts import server as notes_server
from tests.agent_lab.write_support import talker
from tests.t2_agentic_voice.api.runtime_support import OFFER_SDP

GREETING: Final = "Hello, this is the notes desk."
BOUND_S: Final = 60.0
SHORT_S: Final = 2.0
HELD_S: Final = 8.0
LIST: Final = ScriptedLLM.call_tool("list_notes")
# The caller's words and the model's calls for each: 1 + 4 x 2 + 1 = 10 calls, 5 of each tool.
SCRIPT: Final = {
    "What notes are there?": [LIST],
    **{
        f"Add note {n}, please.": [ScriptedLLM.call_tool("add_note", text=f"note {n}"), LIST]
        for n in range(1, 5)
    },
    "Add note 5, please.": [ScriptedLLM.call_tool("add_note", text="note 5")],
}


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> pytest.MonkeyPatch:
    """Agent Lab's settings under `env` dev, on the test's own folder, with made-up keys."""
    return lab_environment(monkeypatch, tmp_path / "var")


@contextmanager
def _lab(
    environment: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[tuple[TestClient, Served, Loopback, Runtimes, KeptWrites]]:
    """The demo server on the loopback behind its token, and the app `make_app` builds, served
    with its lifespan run (the module's docstring)."""
    runtimes, writes = Runtimes(), KeptWrites()
    environment.setattr(server, "VoiceRuntime", runtimes)
    environment.setattr(server, "Writes", writes)
    notes = demo_mcp.make_app(notes_file=tmp_path / "notes.json", token=TOKEN.encode())
    loop = Loopback(notes)
    with running(loop) as served:
        app = server.make_app(load())
        with sdk_levels(), TestClient(app, client=LOOPBACK, base_url=LOCAL) as test:
            yield test, served, loop, runtimes, writes


def _saved(test: TestClient, served: Served) -> str:
    """An agent saved with the demo server at `served` and its token; its id."""
    address = f"{served.url}{demo_mcp.PATH}"
    draft = with_mcp(
        greetings={"ar-SA": "هلا، معك مكتب الملاحظات.", "en": GREETING},
        mcp_servers=[notes_server(address=address, token={"set": TOKEN})],
    )
    made = sent(test, "POST", "/api/agents", draft)
    assert made.status_code == 201, made.text
    agent_id: str = made.json()["id"]
    return agent_id


def _joined(test: TestClient, agent_id: str) -> str:
    """A token, the join, the choice of the agent and the offer, as the page makes them; the
    call's id."""
    minted = test.post("/token", json={"consent": CONSENT})
    assert minted.status_code == 200, minted.text
    asked = {"token": minted.json()["token"], "protocol": 1, "language": "en"}
    joined = test.post("/voice/join", json=asked)
    assert joined.status_code == 200, joined.text
    call = joined.json()
    secret = {"call_id": call["call_id"], "offer_secret": call["offer_secret"]}
    chosen = test.post("/voice/choices", json=secret | {"agent": agent_id})
    assert chosen.status_code == 204, chosen.text
    offer = {**secret, "sdp": OFFER_SDP, "type": "offer"}
    assert test.post("/voice/offer", json=offer).status_code == 200
    call_id: str = call["call_id"]
    return call_id


def _on_the_app[T](test: TestClient, scene: Callable[..., Awaitable[T]], *given: Any) -> T:
    """`scene(*given)` run on the app's own loop, where its pool's links live."""
    assert test.portal is not None, "the app runs inside its `with`"
    return test.portal.call(scene, *given)


def _chosen(runtimes: Runtimes, call_id: str) -> VoiceAgent:
    """The agent the call's choice runs (D-141: as the registry held it then)."""
    taken = runtimes.calls[-1]["chosen"](call_id)
    assert taken is not None and taken.agent is not None
    agent: VoiceAgent = taken.agent
    return agent


def _asked(llm: FunctionLLM, count: int) -> Callable[[], bool]:
    """Whether the model has been asked `count` times."""
    return lambda: len(llm.requests) >= count


async def _ten_calls(agent: VoiceAgent, writes: Writes) -> FunctionLLM:
    """The call held in text that makes `SCRIPT`'s 10 calls, each turn's last request awaited
    in real seconds, since each tool's answer comes over the loopback."""
    llm = talker(SCRIPT)
    settings = for_the_lab(VoiceSettings(env="test"))
    async with asyncio.timeout(BOUND_S):
        async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
            writes.rail.read_from(lambda: call.emitted)
            asked = 0
            for words, rounds in SCRIPT.items():
                asked += len(rounds) + 1
                await call.user(words)
                await eventually(_asked(llm, asked))
            await call.advance(10.0)
    return llm


async def _greeted(agent: VoiceAgent) -> list[str]:
    """What the agent said before the caller spoke, in a call held in text."""
    llm = talker({})
    settings = for_the_lab(VoiceSettings(env="test"))
    async with asyncio.timeout(BOUND_S):
        async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
            await call.advance(10.0)
            said = call.emitted
    return [
        each.text for each in said if isinstance(each, AgentSpeechEnded) and each.turn_id is None
    ]


def _tool_results(llm: FunctionLLM) -> list[str]:
    """Each tool result the model was sent, once."""
    found: list[str] = []
    for request in llm.requests:
        for message in request.messages:
            if message.role == "tool" and message.content not in found:
                found.append(message.content)
    return found


def test_one_handshake_over_ten_calls_once_the_agent_is_prepared(
    environment: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with _lab(environment, tmp_path) as (test, served, loop, runtimes, writes):
        agent_id = _saved(test, served)
        began = time.monotonic()
        prepared = sent(test, "POST", f"/api/agents/{agent_id}/prepare", {})
        assert prepared.status_code == 200, prepared.text
        assert prepared.json() == {"state": "ready", "servers": {"notes": "connected"}}
        call_id = _joined(test, agent_id)
        (kept,) = writes.made
        llm = _on_the_app(test, _ten_calls, _chosen(runtimes, call_id), kept)
        within_s = time.monotonic() - began
    handshakes = [each for each in loop.of("initialize") if each.status == 200]
    calls = loop.of("tools/call")
    assert len(handshakes) == 1 and len(loop.of("initialize")) == 1
    assert len(calls) == 10 and all(each.status == 200 for each in calls)
    assert within_s < IDLE_S
    assert Notes(tmp_path / "notes.json").texts == [f"note {n}" for n in range(1, 6)]
    results = _tool_results(llm)
    assert sum("Saved note" in each for each in results) == 5, results
    print(f"\n1 handshake over 10 calls in {within_s:.2f} s from the prepare")


@pytest.mark.parametrize("down", ["stopped", "hung"])
def test_a_server_down_at_the_join_never_holds_the_greeting(
    environment: pytest.MonkeyPatch, tmp_path: Path, down: str
) -> None:
    environment.setattr("agent_lab.mcp.link.START_BOUND_S", SHORT_S)
    environment.setattr("agent_lab.routes.START_BOUND_S", SHORT_S)
    with _lab(environment, tmp_path) as (test, served, loop, runtimes, _):
        agent_id = _saved(test, served)
        if down == "stopped":
            served.stop()
        else:
            loop.arm(StartsAfter(HELD_S), on="initialize", times=None)
        began = time.monotonic()
        call_id = _joined(test, agent_id)
        joined_s = time.monotonic() - began
        greeted = _on_the_app(test, _greeted, _chosen(runtimes, call_id))
        reached: list[Any] = list(loop.received)
        began = time.monotonic()
        prepared = sent(test, "POST", f"/api/agents/{agent_id}/prepare", {})
        prepared_s = time.monotonic() - began
    assert reached == []  # neither the join nor the greeting sent the server anything
    assert joined_s < SHORT_S and greeted == [GREETING]
    assert prepared.status_code == 200, prepared.text
    assert prepared.json()["servers"] == {"notes": "not_reachable"}
    assert prepared_s < SHORT_S + 1.0, prepared_s
    print(f"\n{down}: joined in {joined_s:.2f} s, prepared in {prepared_s:.2f} s")
