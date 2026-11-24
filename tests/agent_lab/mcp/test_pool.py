"""The pool of links to MCP servers (agent_lab/mcp/pool.py and link.py, D-142), on the loopback
server: its client (the token as a bearer header, no proxy, its timeouts, a lost session marked
by its status alone) and the SDK imported off the loop; two agents that name one address and
token sharing one link and one session; at most its cap of links, the one least used closed for
a new one; `keep` closing the links no saved agent names; a link's states, and a call on a link
that is down failing at once with nothing sent; discovery with the saved token for its own
address alone; and the idle close on a paced clock. A call's ends and the pool's logs are
test_pool_calls.py's."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Final

import httpx2
import pytest
from agent_lab.mcp import pool
from agent_lab.mcp.pool import Links, lab_client
from agent_lab.mcp.protocol import (
    IDLE_S,
    LinkDownError,
    ServerRef,
)

from tests.agent_lab.mcp.pooling import Paced, Recorded, Saved, eventually, owners, sdk_levels
from tests.agent_lab.mcp.servers import Notebook, serving
from tests.agent_lab.mcp_drafts import TOKEN

BOUND_S: Final = 30.0
AGENT: Final = "lab-k3m9x2pq"


def _run(scene: Callable[[], Awaitable[None]]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(BOUND_S):
            await scene()

    asyncio.run(bounded())


def _ref(url: str, agent: str = AGENT, tools: tuple[str, ...] = ()) -> ServerRef:
    return ServerRef(agent, "notes", url, tools)


def test_the_client_sends_the_token_as_a_bearer_and_reads_no_proxy() -> None:
    given = lab_client(TOKEN, on_lost=lambda: None)
    plain = lab_client(None, on_lost=lambda: None)
    assert given.headers["authorization"] == f"Bearer {TOKEN}"
    assert "authorization" not in plain.headers
    assert given.trust_env is False and plain.trust_env is False
    assert given.timeout == httpx2.Timeout(10.0, connect=5.0, read=300.0)


def test_the_clients_hook_marks_a_lost_session_by_its_status_alone() -> None:
    marks: list[str] = []

    def answered(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(int(request.url.params["status"]), json={"error": "any"})

    async def scene() -> None:
        mocked = httpx2.MockTransport(answered)
        client = lab_client(None, on_lost=lambda: marks.append("lost"), transport=mocked)
        async with client:
            for method, session, status in [
                ("POST", True, 404),
                ("POST", False, 404),
                ("GET", True, 404),
                ("POST", True, 400),
                ("POST", True, 200),
            ]:
                headers = {"mcp-session-id": "s1"} if session else {}
                url = f"http://127.0.0.1:9/mcp?status={status}"
                await client.request(method, url, headers=headers)

    _run(scene)
    assert marks == ["lost"]


def test_the_sdk_is_imported_off_the_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    imported: list[tuple[str, bool]] = []

    def recorded(name: str) -> None:
        imported.append((name, threading.current_thread() is threading.main_thread()))

    monkeypatch.setattr(pool, "importlib", SimpleNamespace(import_module=recorded))
    with sdk_levels():
        asyncio.run(pool.import_sdk())
    assert imported == [("mcp", False), ("mcp.client.streamable_http", False)]


def test_two_agents_share_one_link_and_one_session(tmp_path: Path) -> None:
    notebook, clients = Notebook(tmp_path / "notes.json"), Recorded()
    with serving(notebook, token=TOKEN.encode()) as (url, _, loop):
        saved = Saved({(AGENT, "notes"): (url, TOKEN), ("lab-second00", "notes"): (url, TOKEN)})

        async def scene() -> None:
            links = Links(saved, clients=clients)
            first, second = _ref(url), _ref(url, "lab-second00")
            assert await links.connect(first) == await links.connect(second) == "connected"
            await links.call(first, "add_note", {"text": "milk"}, bound_s=15.0)
            assert await links.call(second, "list_notes", {}, bound_s=15.0) == {"text": "1. milk"}
            assert owners() == [f"agent-lab mcp {AGENT}/notes"]
            await links.aclose()

        _run(scene)
    sessions = {each.headers.get("mcp-session-id") for each in loop.of("tools/call")}
    assert len(loop.of("initialize")) == 1 and len(clients.made) == 1 and len(sessions) == 1


def test_the_links_held_are_at_most_their_cap(tmp_path: Path) -> None:
    notebook, clients = Notebook(tmp_path / "notes.json"), Recorded()
    with serving(notebook) as (url, _, loop):
        agents = ("lab-first000", "lab-second00", "lab-third000")
        saved = Saved({(agent, "notes"): (url, f"token-{agent}") for agent in agents})
        first, second, third = (_ref(url, agent) for agent in agents)

        async def scene() -> None:
            links = Links(saved, clients=clients, most=2)
            assert await links.connect(first) == await links.connect(second) == "connected"
            assert await links.connect(third) == "connected"  # the least used, first, closed
            assert owners() == [f"agent-lab mcp {agent}/notes" for agent in agents[1:]]
            waits = [
                asyncio.create_task(links.call(ref, "wait", {"seconds": 8}, bound_s=15.0))
                for ref in (second, third)
            ]
            await eventually(lambda: len(notebook.waits) == 2)
            assert await links.connect(first) == "not_reachable"  # each held link is busy
            for each in waits:
                each.cancel()
            await asyncio.wait(waits)
            await links.aclose()

        _run(scene)
    assert len(loop.of("initialize")) == 3 and clients.still_open() == 0


def test_keep_closes_the_links_no_saved_agent_names(tmp_path: Path) -> None:
    notebook, clients = Notebook(tmp_path / "notes.json"), Recorded()
    with serving(notebook) as (url, _, loop):
        saved = Saved({(AGENT, "notes"): (url, TOKEN)})

        async def scene() -> None:
            links = Links(saved, clients=clients)
            await links.keep([_ref(url)])
            assert await links.connect(_ref(url)) == "connected"
            await links.keep([_ref(url), _ref(url, "lab-other000")])
            assert owners() == [f"agent-lab mcp {AGENT}/notes"]  # still named by the first
            moved = _ref(url + "?moved=1")  # its token saved for the old address alone
            await links.keep([moved])
            assert owners() == [] and clients.still_open() == 0
            assert await links.connect(moved) == "connected"
            await links.keep([])
            assert owners() == [] and clients.still_open() == 0
            await links.aclose()

        _run(scene)
    sent = [each.headers.get("authorization") for each in loop.of("initialize")]
    assert sent == [f"Bearer {TOKEN}", None]


def test_a_links_states_and_a_call_on_a_link_that_is_down(tmp_path: Path) -> None:
    clients = Recorded()
    with serving(Notebook(tmp_path / "notes.json"), token=TOKEN.encode()) as (url, _, loop):
        saved = Saved({(AGENT, "notes"): (url, TOKEN), ("lab-wrong000", "notes"): (url, "no")})

        async def scene() -> None:
            links = Links(saved, clients=clients, sleep=Paced().sleep)
            assert await links.connect(_ref(url)) == "connected"
            assert await links.connect(_ref(url, "lab-wrong000")) == "needs_token"
            clients.down = True
            assert await links.connect(_ref(url, "lab-nosuch00")) == "not_reachable"
            for agent, kind in [("lab-wrong000", "needs_token"), ("lab-nosuch00", "not_reachable")]:
                began = asyncio.get_running_loop().time()
                with pytest.raises(LinkDownError) as down:
                    await links.call(_ref(url, agent), "add_note", {"text": "x"}, bound_s=15.0)
                assert down.value.kind == kind and asyncio.get_running_loop().time() - began < 1.0
            await links.aclose()

        _run(scene)
    assert loop.of("tools/call") == [] and clients.still_open() == 0


def test_discovery_uses_the_saved_token_for_its_own_address_alone(tmp_path: Path) -> None:
    with serving(Notebook(tmp_path / "notes.json")) as (url, _, loop):
        saved = Saved({(AGENT, "notes"): (url, TOKEN)})

        async def scene() -> None:
            links = Links(saved)
            here = await links.discover(url, saved=(AGENT, "notes"), taken=["list_notes"])
            assert [each.name for each in here.tools][:2] == ["list_notes_2", "read_note"]
            await links.discover(url + "?other=1", saved=(AGENT, "notes"))
            await links.discover(url, token="typed-token")

        _run(scene)
    sent = [each.headers.get("authorization") for each in loop.of("initialize")]
    assert sent == [f"Bearer {TOKEN}", None, "Bearer typed-token"]


def test_a_link_unused_for_its_idle_time_closes(tmp_path: Path) -> None:
    paced, clients = Paced(), Recorded()
    with serving(Notebook(tmp_path / "notes.json")) as (url, _, loop):

        async def scene() -> None:
            links = Links(Saved(), clients=clients, clock=paced.clock, sleep=paced.sleep)
            assert await links.connect(_ref(url)) == "connected"
            paced.advance(IDLE_S - 1.0)
            await links.call(_ref(url), "list_notes", {}, bound_s=15.0)  # a use: the wait anew
            paced.advance(IDLE_S - 1.0)
            await asyncio.sleep(0.05)
            assert owners() == [f"agent-lab mcp {AGENT}/notes"]
            paced.advance(1.0)
            await eventually(lambda: owners() == [] and clients.still_open() == 0)
            await links.call(_ref(url), "list_notes", {}, bound_s=15.0)  # opened again
            await links.aclose()

        _run(scene)
    assert len(loop.of("initialize")) == 2 and paced.backoffs() == []
