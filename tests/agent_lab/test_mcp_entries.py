"""An agent whose definition holds MCP servers and tools, or tools that change things, is checked,
built, saved and read (D-142): every tool is built in the definition's order, an MCP tool that reads
on the pool (mcp/tools.py's `read_tool`; here on the real pool over the loopback server, a list of
notes answered), and a tool of either kind that changes things as a write tool (writes.py: its
description ending with the write rail's sentence, a barge-in never cutting it, a write's bounds for
an MCP one, a mock one's own); the tools line names them all and the write line the writes, in what
the model is told; the hints read a tool's mark (a tool marked as changing things is not warned that
its name says so) and an MCP tool's own schema; the counts take its schema in; a save keeps its
servers and tools, and the token sent with it is kept in the tokens table alone, never in the
agent's row or in any answer."""

from __future__ import annotations

import asyncio
import contextlib
import json
import sqlite3
from pathlib import Path
from typing import Final

from agent_lab.check import check, read_draft
from agent_lab.compose import Wiring, compose, tools_line
from agent_lab.definition_format import upgraded
from agent_lab.mcp.pool import Links
from agent_lab.mcp.protocol import bounds
from agent_lab.mock_tools import TIMEOUT_AFTER_S, WORKING, WORKING_AFTER_S
from agent_lab.store import STORE_FILE
from agent_lab.writes import DESCRIPTION_END, write_line
from t2_agentic_voice import Tool

from tests.agent_lab.drafts import base, characters, mock
from tests.agent_lab.lab_support import rows, sent, serving
from tests.agent_lab.mcp.pooling import Saved
from tests.agent_lab.mcp.servers import Notebook
from tests.agent_lab.mcp.servers import serving as serving_notes
from tests.agent_lab.mcp_drafts import DEMO, TOKEN, remote, server, with_mcp

BOUND_S: Final = 30.0


def test_an_agent_with_mcp_tools_builds_each_of_them_and_names_its_writes() -> None:
    agent = compose(upgraded(with_mcp()), agent_id="lab-k3m9x2pq", revision=1)
    checked = check(with_mcp())
    found, write, reads = agent.tools
    assert isinstance(found, Tool) and isinstance(write, Tool) and isinstance(reads, Tool)
    assert [tool.name for tool in agent.tools] == ["find_slots", "add_note", "list_notes"]
    assert write.description.endswith(DESCRIPTION_END) and write.on_interrupt == "finish"
    assert write.timeout_s == bounds(changes_things=True).runner_s == 21.0
    assert reads.on_interrupt == "cancel" and not reads.description.endswith(DESCRIPTION_END)
    assert checked.ok and checked.told is not None
    line = tools_line(["find_slots", "add_note", "list_notes"])
    wrote = write_line(["add_note"])
    assert wrote is not None and wrote.startswith("Some tools change things (add_note): ")
    assert all(f"{line}\n\n{wrote}" in told for told in checked.told.values())
    plain = check(base()).told
    assert plain is not None and all(wrote not in told for told in plain.values())


def test_a_saved_agents_mcp_read_tool_answers_over_the_real_pool(tmp_path: Path) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    with serving_notes(notebook) as (url, _, loop):
        draft = with_mcp(mcp_servers=[server(address=url)])
        links = Links(Saved())
        wiring = Wiring(pool=links)
        agent = compose(upgraded(draft), agent_id="lab-k3m9x2pq", revision=1, wiring=wiring)
        listing = {tool.name: tool for tool in agent.tools if isinstance(tool, Tool)}["list_notes"]

        async def listed() -> object:
            try:
                return await asyncio.wait_for(listing.function(), BOUND_S)
            finally:
                await links.aclose()

        answer = asyncio.run(listed())
    assert answer == {"text": "There are no notes yet."}
    assert listing.timeout_s == bounds(changes_things=False).runner_s == 16.0
    assert (listing.progress, listing.progress_after_s) == (WORKING, WORKING_AFTER_S)
    assert listing.on_interrupt == "cancel" and listing.claims is None
    assert [ran.tool for ran in notebook.ran] == ["list_notes"]  # by its remote name
    assert (len(loop.of("initialize")), len(loop.of("tools/call"))) == (1, 1)


def test_a_mock_tool_that_changes_things_is_a_write_tool() -> None:
    def built(changes: bool | None = None) -> Tool:
        draft = base(tools=[mock() if changes is None else mock(changes_things=changes)])
        (tool,) = compose(upgraded(draft), agent_id="lab-a", revision=1).tools
        assert isinstance(tool, Tool)
        return tool

    reads, unmarked, write = built(False), built(), built(True)
    assert reads.tool_schema() == unmarked.tool_schema()
    assert (reads.on_interrupt, write.on_interrupt) == ("cancel", "finish")
    assert write.timeout_s == reads.timeout_s == 1 + TIMEOUT_AFTER_S
    assert write.description == f"{reads.description} {DESCRIPTION_END}"
    assert write.tool_schema().parameters == reads.tool_schema().parameters
    assert write.claims is None and reads.claims is None  # no claim phrases (open question 8)


def test_the_hints_read_the_mark_and_an_mcp_tools_schema() -> None:
    reads = mock("add_note")
    marked = check(base(tools=[reads]))
    assert [h.message for h in marked.hints if "changes things" in h.message] == [
        "Marked reads, but its name says it changes things."
    ]
    unmarked = check(base(tools=[mock("add_note", changes_things=True)]))
    assert not [h for h in unmarked.hints if "changes things" in h.message]
    bare = remote(
        "add_note",
        changes_things=False,
        input_schema={"type": "object", "properties": {"text": {"type": "string"}}},
    )
    hinted = check(base(tools=[mock(), bare], mcp_servers=[server()]))
    found = [h.message for h in hinted.hints if h.path == "tools[1]"]
    assert "Marked reads, but its name says it changes things." in found
    assert any("no description" in message for message in found)


def test_the_counts_take_an_mcp_tools_schema_in() -> None:
    raw = with_mcp()
    counted = check(raw).counts
    assert not read_draft(raw).problems
    assert counted.tools == 3
    mocks = characters([raw["tools"][0]])
    schemas = sum(
        len(tool["description"])
        + len(json.dumps(tool["input_schema"], ensure_ascii=False, separators=(",", ":")))
        for tool in raw["tools"][1:]
    )
    assert counted.tool_characters == mocks + schemas


def test_a_save_keeps_the_servers_and_tools_and_its_token_apart(tmp_path: Path) -> None:
    raw = with_mcp(mcp_servers=[server(token={"set": TOKEN})])
    with serving(tmp_path) as lab:
        made = sent(lab.client, "POST", "/api/agents", raw)
        assert made.status_code == 201, made.text
        agent_id = made.json()["id"]
        assert made.json()["tools"] == 3
        read = lab.client.get(f"/api/agents/{agent_id}")
        definition = read.json()["definition"]
        assert read.json()["has_token"] == {"notes": True}
        assert [each["key"] for each in definition["mcp_servers"]] == ["notes"]
        assert "token" not in definition["mcp_servers"][0]
        assert [each["kind"] for each in definition["tools"]] == ["mock", "mcp", "mcp"]
        answers = [made.text, read.text, lab.client.get("/api/agents").text]
        again = sent(lab.client, "POST", "/api/agents", definition | {"title": "A copy"})
        assert again.status_code == 201, again.text
        copied = lab.client.get(f"/api/agents/{again.json()['id']}").json()
        assert copied["has_token"] == {"notes": False}  # a copy carries no token
    assert all(TOKEN not in text for text in answers)
    assert all(TOKEN not in json.dumps(row) for row in rows(tmp_path))
    with contextlib.closing(sqlite3.connect(tmp_path / STORE_FILE)) as db:
        held = db.execute("SELECT agent_id, server_key, address, token FROM tokens").fetchall()
    assert held == [(agent_id, "notes", DEMO, TOKEN)]  # plain at rest (TD-162)
