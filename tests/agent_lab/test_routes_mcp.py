"""Agent Lab's routes and lifespan with MCP servers (D-142), on the fake pool (fake_pool.py):

- **The lifespan** imports the SDK, its loggers silenced unless `logging.content` is on, makes
  the pool with the store as where it finds the saved tokens, tells it the servers every
  registered agent names at start, on each save and on each delete, and closes it as it ends.
- **Prepare** opens each of the agent's servers' links and gives each one's state (connected,
  not reachable, needs a token), which never refuses it.
- **Discovery** (`POST /api/mcp/tools`) answers the server's tools, saving nothing; it refuses a
  body as a save would (an address that is not a server's, a token not of its rule, an agent
  named without its server, a field it does not know, 413 past 8 KB, 415 for another type),
  each at its field and naming no value, and a server it cannot ask at the field to fix.
- **Plan 012's G13**: its 14 MCP drafts, each refused at its field by the check route and by a
  save alike, no message holding a value sent, nothing stored.
- **G15**: an agent with MCP servers and tools exported and imported back is equal but for its
  id and revision, no token byte in its file; a file holding `has_token` in a server is refused
  naming it."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest
from agent_lab.check import read_draft
from agent_lab.discovery import MAX_DISCOVERY_BYTES
from agent_lab.mcp.discover import Discovered, Found
from agent_lab.mcp.protocol import ServerRef

from tests.agent_lab.drafts import PLANTED, Fault, base
from tests.agent_lab.fake_pool import FakeServer
from tests.agent_lab.lab_support import refusal, rows, seeded, sent, serving
from tests.agent_lab.mcp.pooling import SDK_LOGGERS
from tests.agent_lab.mcp_drafts import DEMO, MCP_FAULTS, TOKEN, server, with_mcp
from tests.leaks import holding

OTHER = "http://127.0.0.1:7999/mcp"
FOUND = Found(
    remote_name="add_note",
    name="add_note",
    title="Add note",
    description="Add a note.",
    parameters=(("text", "The note's text."),),
    read_only=False,
    hints=(),
    input_schema={"type": "object", "properties": {"text": {"type": "string"}}},
)


def _refs(kept: tuple[ServerRef, ...]) -> list[tuple[str, str]]:
    return sorted((ref.agent_id, ref.key) for ref in kept)


def test_the_pool_is_made_kept_in_step_and_closed_with_the_app(tmp_path: Path) -> None:
    seeded(tmp_path)  # an empty store, made as the store makes it
    with serving(tmp_path) as lab:
        pool = lab.pool
        assert pool.kept == [()]  # at start: no agent, no server
        first = sent(lab.client, "POST", "/api/agents", with_mcp()).json()["id"]
        second = sent(lab.client, "POST", "/api/agents", with_mcp()).json()["id"]
        plain = sent(lab.client, "POST", "/api/agents", base()).json()["id"]
        assert _refs(pool.kept[-1]) == sorted([(first, "notes"), (second, "notes")])
        (ref,) = [each for each in pool.kept[-1] if each.agent_id == first]
        assert (ref.address, ref.tools) == (DEMO, ("add_note", "list_notes"))
        assert lab.client.delete(f"/api/agents/{first}").status_code == 204
        assert _refs(pool.kept[-1]) == [(second, "notes")]
        bare = sent(lab.client, "PUT", f"/api/agents/{second}?revision=1", base())
        assert bare.status_code == 200 and pool.kept[-1] == ()
        assert plain and not pool.closed
    assert lab.pool.closed and len(lab.pools.made) == 1  # closed as the app ended
    with serving(tmp_path) as again:
        assert again.pool.kept[0] == ()  # the agents saved before: none names a server now


def test_the_servers_saved_before_are_kept_at_start(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        agent_id = sent(lab.client, "POST", "/api/agents", with_mcp()).json()["id"]
    with serving(tmp_path) as again:
        assert _refs(again.pool.kept[0]) == [(agent_id, "notes")]


@pytest.mark.parametrize("content", [False, True], ids=["content not logged", "content logged"])
def test_the_lifespan_imports_the_sdk_its_loggers_silent_unless_content_is_logged(
    tmp_path: Path, content: bool
) -> None:
    with serving(tmp_path, content=content):
        levels = [logging.getLogger(name).level for name in SDK_LOGGERS]
    assert levels == [logging.NOTSET if content else logging.CRITICAL + 1] * len(SDK_LOGGERS)
    assert [logging.getLogger(name).level for name in SDK_LOGGERS] == [logging.NOTSET] * 5


def test_prepare_gives_each_servers_state_and_never_refuses_for_it(tmp_path: Path) -> None:
    servers = {DEMO: FakeServer(token=TOKEN), OTHER: FakeServer(up=False)}
    with serving(tmp_path, servers=servers) as lab:
        raw = with_mcp(
            mcp_servers=[server(), server("down", address=OTHER), server("new", address=OTHER)]
        )
        agent_id = sent(lab.client, "POST", "/api/agents", raw).json()["id"]
        path = f"/api/agents/{agent_id}/prepare"
        answer = sent(lab.client, "POST", path, {})
        assert (answer.status_code, answer.json()) == (
            200,
            {
                "state": "ready",
                "servers": {
                    "notes": "needs_token",
                    "down": "not_reachable",
                    "new": "not_reachable",
                },
                "groups": {},
            },
        )
        lab.pool.servers[OTHER].up = True
        token = raw | {"mcp_servers": [server(token={"set": TOKEN}), *raw["mcp_servers"][1:]]}
        assert (
            sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision=1", token).status_code == 200
        )
        again = sent(lab.client, "POST", path, {}).json()["servers"]
        assert again == {"notes": "connected", "down": "connected", "new": "connected"}
        assert lab.pool.handshakes == {DEMO: 1, OTHER: 1}  # one link per address and token
        sent(lab.client, "POST", path, {})
        assert lab.pool.handshakes == {DEMO: 1, OTHER: 1}  # reused


def test_discovery_answers_the_tools_and_saves_nothing(tmp_path: Path) -> None:
    listed = Discovered(tools=(FOUND,), more=True)
    with serving(tmp_path, servers={DEMO: FakeServer(listed=listed)}) as lab:
        asked = {"address": DEMO, "taken": ["find_slots"]}
        answer = sent(lab.client, "POST", "/api/mcp/tools", asked)
        assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
        assert answer.json() == listed.model_dump(mode="json")
        assert answer.json()["tools"][0]["parameters"] == [["text", "The note's text."]]
        assert lab.client.get("/api/agents").json() == {"agents": []}
    assert rows(tmp_path) == []


@pytest.mark.parametrize(
    ("body", "path"),
    [
        ({"address": f"file:///{PLANTED}"}, "address"),
        ({"address": DEMO, "token": {"set": f"{PLANTED}\nX: y"}}, "token.set"),
        ({"address": DEMO, "token": {"set": PLANTED, "clear": True}}, "token"),
        ({"address": DEMO, "agent": "lab-k3m9x2pq"}, "server"),
        ({"address": DEMO, "server": "notes"}, "agent"),
        ({"address": DEMO, "agent": PLANTED, "server": "notes"}, "agent"),
        ({"address": DEMO, "planted_extra_key": PLANTED}, ""),
        ({"token": {"set": PLANTED}}, "address"),
        ({"address": DEMO, "taken": [PLANTED] * 9}, "taken"),
    ],
)
def test_a_discovery_body_is_refused_at_its_field_naming_no_value(
    tmp_path: Path, body: dict[str, Any], path: str
) -> None:
    with serving(tmp_path, servers={DEMO: FakeServer()}) as lab:
        answer = sent(lab.client, "POST", "/api/mcp/tools", body)
        problems = refusal(answer, 400, "invalid_request", PLANTED)
        assert [problem["path"] for problem in problems] == [path]
        assert lab.pool.sent == []  # nothing asked


def test_a_discovery_body_is_bounded_and_json_alone(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        large = {"address": DEMO, "taken": ["x" * (MAX_DISCOVERY_BYTES)]}
        refusal(sent(lab.client, "POST", "/api/mcp/tools", large), 413, "too_large")
        plain = lab.client.post("/api/mcp/tools", content=b"address=x")
        refusal(plain, 415, "unsupported_media_type")


@pytest.mark.parametrize(
    ("servers", "path"),
    [
        ({}, "address"),
        ({DEMO: FakeServer(up=False)}, "address"),
        ({DEMO: FakeServer(token=TOKEN)}, "token"),
    ],
    ids=["no server", "down", "needs a token"],
)
def test_a_server_discovery_cannot_ask_is_refused_at_the_field_to_fix(
    tmp_path: Path, servers: dict[str, FakeServer], path: str
) -> None:
    with serving(tmp_path, servers=servers) as lab:
        answer = sent(lab.client, "POST", "/api/mcp/tools", {"address": DEMO})
        (problem,) = refusal(answer, 400, "invalid_request", DEMO)
        assert problem["path"] == path and problem["message"]


def test_there_are_14_mcp_drafts() -> None:
    assert len(MCP_FAULTS) == 14 and len({fault.name for fault in MCP_FAULTS}) == 14


@pytest.mark.parametrize("fault", MCP_FAULTS, ids=lambda fault: fault.name)
def test_each_mcp_draft_is_refused_at_its_field_by_check_and_save_alike(
    tmp_path: Path, fault: Fault
) -> None:
    with serving(tmp_path) as lab:
        checked = sent(lab.client, "POST", "/api/agents/check", fault.draft).json()
        assert not checked["ok"] and checked["told"] is None
        assert {problem["path"] for problem in checked["problems"]} == {fault.path}
        saved = sent(lab.client, "POST", "/api/agents", fault.draft)
        problems = refusal(saved, 400, "invalid_request", fault.planted)
        assert problems == checked["problems"]
        assert [p.model_dump() for p in read_draft(fault.draft).problems] == problems
        assert holding(fault.planted, {"check": json.dumps(checked)}) == []
    assert rows(tmp_path) == []


def test_an_agent_with_mcp_servers_exported_and_imported_back_is_equal(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        raw = with_mcp(mcp_servers=[server(token={"set": TOKEN})])
        agent_id = sent(lab.client, "POST", "/api/agents", raw).json()["id"]
        read = lab.client.get(f"/api/agents/{agent_id}").json()
        assert read["has_token"] == {"notes": True}
        file = json.dumps(read["definition"], ensure_ascii=False)  # what Export saves
        assert TOKEN not in file and "has_token" not in file and "token" not in file
        imported = lab.client.post(
            "/api/agents", content=file.encode(), headers={"content-type": "application/json"}
        )
        assert imported.status_code == 201, imported.text
        back = lab.client.get(f"/api/agents/{imported.json()['id']}").json()
        assert back["definition"] == read["definition"] and back["id"] != agent_id
        assert back["has_token"] == {"notes": False}  # an imported server comes with no token
        held = read["definition"] | {
            "mcp_servers": [read["definition"]["mcp_servers"][0] | {"has_token": True}]
        }
        (problem,) = refusal(sent(lab.client, "POST", "/api/agents", held), 400, "invalid_request")
        assert problem["path"] == "mcp_servers[0]" and "`has_token`" in problem["message"]
