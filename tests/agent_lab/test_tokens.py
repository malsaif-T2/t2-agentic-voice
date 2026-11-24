"""Saved MCP tokens (agent_lab/store_tokens.py, store.py, the routes; D-142, the owner's ruling 6,
"Saved, write-only"), adversarial, on a scratch folder (GP-15) and the fake pool (fake_pool.py):

- **In the store**: a create's and a save's token changes are made in their own transaction: set
  saves or replaces it for the server's address, clear clears it, none keeps it; changing an
  address clears it unless the same save sets one; a server removed, or the agent deleted,
  loses its token at once; a stale save changes none; `token_for` gives the token only for the
  address it was saved for, and `tokens_held` the addresses alone; no row of `agents` holds it.
- **At the routes**: `GET /api/agents/{id}` says which servers hold one (`has_token`, beside the
  definition, so an exported file holds none), and no answer holds the token; a token holding a
  line break or a space is refused at its field, naming no value.
- **The pool's use of it**: a server re-pointed with no token gets none; discovery with a saved
  agent's server uses its saved token only for that same address, and a typed one as typed.
- **Never shown** (plan 012's G5, on the fake pool): one planted token, driven through each of
  the five failure paths as the pool's outcomes (a refused connect, a server that refuses the
  token, a redirect off the origin, the server dying mid-call, a session lost twice), reaches no
  route's answer (each read, the list, prepare, discovery and their refusals), no log record
  from DEBUG up, nothing written to stdout or stderr, no event of the call, no stored definition
  or exported file, and nothing the model is sent, whole or as either half."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from agent_lab.definition_format import upgraded
from agent_lab.mcp.protocol import EndUnknownError, ToolFailedError
from agent_lab.store import STORE_FILE, AgentStore, EditedMeanwhileError
from agent_lab.voice_profile import for_the_lab
from t2_agentic_voice import VoiceSettings
from t2_agentic_voice.evals import ScriptedLLM, TextCall

from tests.agent_lab.fake_pool import FakeServer, answers, raising
from tests.agent_lab.lab_support import refusal, rows, sent, serving
from tests.agent_lab.mcp_drafts import DEMO, TOKEN, server, with_mcp
from tests.agent_lab.write_support import ADD, ASK, ASKED, talker
from tests.leaks import holding, shown

OTHER = "http://127.0.0.1:7999/mcp"
NEW_TOKEN = "tok-another-made-up-one-4b1e"


def _with(**token: Any) -> Any:
    """`with_mcp()` with the notes server's token change as given (none: keep)."""
    return upgraded(with_mcp(mcp_servers=[server(**token)]))


def _tokens(folder: Path) -> list[tuple[str, str, str, str]]:
    with contextlib.closing(sqlite3.connect(folder / STORE_FILE)) as db:
        found: list[tuple[str, str, str, str]] = db.execute(
            "SELECT agent_id, server_key, address, token FROM tokens ORDER BY rowid"
        ).fetchall()
    return found


def test_a_save_sets_replaces_keeps_and_clears_a_token(tmp_path: Path) -> None:
    async def run() -> list[Any]:
        store = await AgentStore.open(tmp_path, most=100)
        made = await store.create(_with(token={"set": TOKEN}))
        seen: list[Any] = [await store.token_for(made.id, "notes", DEMO)]
        seen.append(await store.token_for(made.id, "notes", OTHER))  # saved for another
        seen.append(await store.token_for(made.id, "other", DEMO))
        await store.save(made.id, _with(), revision=1)  # no token: kept
        seen.append(await store.token_for(made.id, "notes", DEMO))
        await store.save(made.id, _with(token={"set": f"  {NEW_TOKEN}  "}), revision=2)
        seen.append(await store.token_for(made.id, "notes", DEMO))  # replaced, trimmed
        seen.append(await store.tokens_held(made.id))
        await store.save(made.id, _with(token={"clear": True}), revision=3)
        seen.append(await store.token_for(made.id, "notes", DEMO))
        await store.close()
        return seen

    assert asyncio.run(run()) == [TOKEN, None, None, TOKEN, NEW_TOKEN, {"notes": DEMO}, None]
    assert all(TOKEN not in json.dumps(row) for row in rows(tmp_path))


def test_changing_the_address_clears_the_token_unless_the_save_sets_one(tmp_path: Path) -> None:
    async def run() -> list[Any]:
        store = await AgentStore.open(tmp_path, most=100)
        made = await store.create(_with(token={"set": TOKEN}))
        moved = upgraded(with_mcp(mcp_servers=[server(address=OTHER)]))
        await store.save(made.id, moved, revision=1)
        seen: list[Any] = [await store.tokens_held(made.id)]
        back = upgraded(with_mcp(mcp_servers=[server(token={"set": TOKEN})]))
        await store.save(made.id, back, revision=2)
        again = upgraded(with_mcp(mcp_servers=[server(address=OTHER, token={"set": NEW_TOKEN})]))
        await store.save(made.id, again, revision=3)
        seen += [await store.token_for(made.id, "notes", OTHER), await store.tokens_held(made.id)]
        await store.close()
        return seen

    assert asyncio.run(run()) == [{}, NEW_TOKEN, {"notes": OTHER}]


def test_a_server_removed_or_an_agent_deleted_loses_its_token_at_once(tmp_path: Path) -> None:
    async def run() -> None:
        store = await AgentStore.open(tmp_path, most=100)
        kept = await store.create(_with(token={"set": NEW_TOKEN}))
        made = await store.create(_with(token={"set": TOKEN}))
        bare = upgraded(with_mcp(mcp_servers=[], tools=[with_mcp()["tools"][0]]))
        await store.save(made.id, bare, revision=1)
        assert await store.tokens_held(made.id) == {}
        await store.save(made.id, _with(token={"set": TOKEN}), revision=2)
        assert await store.delete(made.id)
        assert await store.token_for(made.id, "notes", DEMO) is None
        assert await store.token_for(kept.id, "notes", DEMO) == NEW_TOKEN  # another agent's
        await store.close()

    asyncio.run(run())
    assert [row[1:] for row in _tokens(tmp_path)] == [("notes", DEMO, NEW_TOKEN)]


def test_a_stale_save_changes_no_token(tmp_path: Path) -> None:
    async def run() -> None:
        store = await AgentStore.open(tmp_path, most=100)
        made = await store.create(_with(token={"set": TOKEN}))
        await store.save(made.id, _with(), revision=1)
        with pytest.raises(EditedMeanwhileError):
            await store.save(made.id, _with(token={"clear": True}), revision=1)
        assert await store.token_for(made.id, "notes", DEMO) == TOKEN
        await store.close()

    asyncio.run(run())


@pytest.mark.parametrize("token", [f"{TOKEN}\nX-Other: 1", "two words", "tok\x00en", ""])
def test_a_token_with_a_line_break_or_a_space_is_refused_at_its_field(
    tmp_path: Path, token: str
) -> None:
    with serving(tmp_path) as lab:
        raw = with_mcp(mcp_servers=[server(token={"set": token})])
        answer = sent(lab.client, "POST", "/api/agents", raw)
        (problem,) = refusal(answer, 400, "invalid_request", *([token] if token else []))
        assert problem["path"] == "mcp_servers[0].token.set"
        assert sent(lab.client, "POST", "/api/agents/check", raw).json()["problems"] == [problem]
    assert _tokens(tmp_path) == []


def test_has_token_is_beside_the_definition_and_no_answer_holds_the_token(tmp_path: Path) -> None:
    with serving(tmp_path, servers={DEMO: FakeServer(token=TOKEN)}) as lab:
        made = sent(lab.client, "POST", "/api/agents", with_mcp(mcp_servers=[server()]))
        agent_id = made.json()["id"]
        read = lab.client.get(f"/api/agents/{agent_id}").json()
        assert read["has_token"] == {"notes": False}
        definition = read["definition"]
        with_token = definition | {"mcp_servers": [server(token={"set": TOKEN})]}
        saved = sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision=1", with_token)
        assert saved.status_code == 200, saved.text
        read = lab.client.get(f"/api/agents/{agent_id}").json()
        assert read["has_token"] == {"notes": True} and "has_token" not in json.dumps(
            read["definition"]
        )
        prepared = sent(lab.client, "POST", f"/api/agents/{agent_id}/prepare", {})
        assert prepared.json()["servers"] == {"notes": "connected"}
        answers = [made.text, saved.text, prepared.text, json.dumps(read)]
        answers.append(lab.client.get("/api/agents").text)
    assert all(TOKEN not in text for text in answers)


def test_a_server_re_pointed_with_no_token_gets_none(tmp_path: Path) -> None:
    servers = {DEMO: FakeServer(token=TOKEN), OTHER: FakeServer()}
    with serving(tmp_path, servers=servers) as lab:
        raw = with_mcp(mcp_servers=[server(token={"set": TOKEN})])
        agent_id = sent(lab.client, "POST", "/api/agents", raw).json()["id"]
        path = f"/api/agents/{agent_id}"
        assert sent(lab.client, "POST", f"{path}/prepare", {}).json()["servers"] == {
            "notes": "connected"
        }
        moved = with_mcp(mcp_servers=[server(address=OTHER)])
        assert sent(lab.client, "PUT", f"{path}?revision=1", moved).status_code == 200
        assert lab.client.get(path).json()["has_token"] == {"notes": False}
        sent(lab.client, "POST", f"{path}/prepare", {})
        pool = lab.pool
    assert (DEMO, TOKEN) in pool.sent and (OTHER, None) in pool.sent
    assert not any(address == OTHER and token is not None for address, token in pool.sent)


def test_discovery_uses_a_saved_token_only_for_that_same_address(tmp_path: Path) -> None:
    listed = {"tools": [], "more": False}
    servers = {DEMO: FakeServer(token=TOKEN), OTHER: FakeServer(token=TOKEN)}
    with serving(tmp_path, servers=servers) as lab:
        raw = with_mcp(mcp_servers=[server(token={"set": TOKEN})])
        agent_id = sent(lab.client, "POST", "/api/agents", raw).json()["id"]
        saved = {"agent": agent_id, "server": "notes"}
        same = sent(lab.client, "POST", "/api/mcp/tools", {"address": DEMO, **saved})
        assert (same.status_code, same.json()) == (200, listed)
        other = sent(lab.client, "POST", "/api/mcp/tools", {"address": OTHER, **saved})
        (problem,) = refusal(other, 400, "invalid_request")
        assert problem["path"] == "token"
        typed = {"address": OTHER, "token": {"set": TOKEN}}
        assert sent(lab.client, "POST", "/api/mcp/tools", typed).status_code == 200
        answers = [same.text, other.text]
        pool = lab.pool
    assert pool.sent == [(DEMO, TOKEN), (OTHER, None), (OTHER, TOKEN)]
    assert all(TOKEN not in text for text in answers)


def _halves(token: str) -> tuple[str, str, str]:
    return token, token[: len(token) // 2], token[len(token) // 2 :]


# The five failure paths, as the pool tells them: whether the server is up, the token it asks
# for, and what its add_note raises.
PATHS: dict[str, tuple[bool, str | None, Exception | None]] = {
    "a refused connect": (False, None, None),
    "a server that refuses the token": (True, "tok-not-the-saved-one", None),
    "a redirect off the origin": (True, None, EndUnknownError("not_answered")),
    "the server dying mid-call": (True, None, EndUnknownError("connection_closed")),
    "a session lost twice": (True, None, ToolFailedError("session_lost_again")),
}


@pytest.mark.parametrize("path", list(PATHS))
def test_a_planted_token_reaches_no_surface_on_any_failure_path(
    tmp_path: Path,
    path: str,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    up, asked, error = PATHS[path]
    add = answers({"id": 1}) if error is None else raising(error)
    found = FakeServer(up=up, token=asked, tools={"add_note": add, "list_notes": answers({})})
    surfaces: dict[str, str] = {}
    with serving(tmp_path, servers={DEMO: found}) as lab:
        raw = with_mcp(mcp_servers=[server(token={"set": TOKEN})])
        made = sent(lab.client, "POST", "/api/agents", raw)
        agent_id = made.json()["id"]
        base, saved = f"/api/agents/{agent_id}", {"agent": agent_id, "server": "notes"}
        read = lab.client.get(base)
        replies = [
            made,
            read,
            lab.client.get("/api/agents"),
            sent(lab.client, "POST", f"{base}/prepare", {}),
            sent(lab.client, "POST", "/api/mcp/tools", {"address": DEMO} | saved),
            sent(lab.client, "POST", "/api/agents/check", raw),
            sent(lab.client, "POST", "/api/agents", raw | {"has_token": True}),
        ]
        surfaces["answers"] = "\n".join(reply.text for reply in replies)
        surfaces["definition"] = json.dumps(read.json()["definition"])  # what Export saves
        agent = lab.agents.get(agent_id)
        assert agent is not None
        llm = talker({ASKED: [ScriptedLLM.reply(ASK)], "Yes": [ADD]})

        async def scene() -> str:
            settings = for_the_lab(VoiceSettings(env="test"))
            async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
                lab.writes.rail.read_from(lambda: call.emitted)
                await call.user(ASKED)
                await call.advance(10.0)
                await call.user("Yes, please.")
                await call.advance(25.0)
                return "\n".join(event.model_dump_json() for event in call.emitted)

        surfaces["events"] = asyncio.run(scene())
        surfaces["model"] = "\n".join(r.model_dump_json() for r in llm.requests)
        assert 'tool=\\"add_note\\"' in surfaces["model"]  # the write was called and told
    surfaces["stored definitions"] = json.dumps(rows(tmp_path))
    surfaces |= shown(caplog=caplog, capsys=capsys)
    for piece in _halves(TOKEN):
        assert holding(piece, surfaces) == [], (path, piece)
