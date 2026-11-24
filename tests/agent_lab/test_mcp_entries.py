"""An agent whose definition holds MCP servers and tools, or tools that change things, is checked,
built, saved and read as before (D-142): its MCP tools are kept in its definition but not built
into the agent until the MCP pool attaches them, so the agent, its tools line and what the model
is told are those of its mock tools alone; a mock tool that changes things is built as before; the
hints read a tool's mark (a tool marked as changing things is not warned that its name says so)
and an MCP tool's own schema; the counts take its schema in; a save keeps its servers and tools
and no token sent with it, in the stored row or in any answer."""

from __future__ import annotations

import json
from pathlib import Path

from agent_lab.check import check, read_draft
from agent_lab.compose import compose, tools_line
from agent_lab.definition_format import upgraded
from agent_lab.store import STORE_FILE
from t2_agentic_voice import Tool

from tests.agent_lab.drafts import base, characters, mock
from tests.agent_lab.lab_support import sent, serving
from tests.agent_lab.mcp_drafts import TOKEN, remote, server, with_mcp


def test_an_agent_with_mcp_tools_builds_with_its_mock_tools_alone() -> None:
    agent = compose(upgraded(with_mcp()), agent_id="lab-k3m9x2pq", revision=1)
    assert [tool.name for tool in agent.tools] == ["find_slots"]
    checked, plain = check(with_mcp()), check(base())
    assert checked.ok and checked.told is not None
    assert checked.told == plain.told
    assert all(tools_line(["find_slots"]) in told for told in checked.told.values())


def test_a_mock_tool_that_changes_things_is_built_as_before() -> None:
    def built(changes: bool | None = None) -> dict[str, object]:
        draft = base(tools=[mock() if changes is None else mock(changes_things=changes)])
        (tool,) = compose(upgraded(draft), agent_id="lab-a", revision=1).tools
        assert isinstance(tool, Tool)
        return {
            "schema": tool.tool_schema().model_dump(),
            "bounds": (tool.timeout_s, tool.progress, tool.progress_after_s, tool.on_interrupt),
            "claims": tool.claims,
        }

    assert built(True) == built() == built(False)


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
    assert counted.tools == 3
    mocks = characters([raw["tools"][0]])
    schemas = sum(
        len(tool["description"])
        + len(json.dumps(tool["input_schema"], ensure_ascii=False, separators=(",", ":")))
        for tool in raw["tools"][1:]
    )
    assert counted.tool_characters == mocks + schemas
    assert not read_draft(raw).problems


def test_a_save_keeps_the_servers_and_tools_and_no_token(tmp_path: Path) -> None:
    raw = with_mcp(mcp_servers=[server(token={"set": TOKEN})])
    with serving(tmp_path) as lab:
        made = sent(lab.client, "POST", "/api/agents", raw)
        assert made.status_code == 201, made.text
        agent_id = made.json()["id"]
        assert made.json()["tools"] == 3
        read = lab.client.get(f"/api/agents/{agent_id}")
        definition = read.json()["definition"]
        assert [each["key"] for each in definition["mcp_servers"]] == ["notes"]
        assert "token" not in definition["mcp_servers"][0]
        assert [each["kind"] for each in definition["tools"]] == ["mock", "mcp", "mcp"]
        answers = [made.text, read.text, lab.client.get("/api/agents").text]
        again = sent(lab.client, "POST", "/api/agents", definition | {"title": "A copy"})
        assert again.status_code == 201, again.text
    assert all(TOKEN not in text for text in answers)
    assert TOKEN.encode() not in (tmp_path / STORE_FILE).read_bytes()
