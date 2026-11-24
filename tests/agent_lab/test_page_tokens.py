"""An MCP server's token on Agent Lab's page (apps/agent-lab/web/servers.js, app.js, D-142), run in
the fake browser (tests/browser.py) on the page's markup: typed in a password field, it is sent
once, with the save (and with a Find tools of its own), never with a check; after the save the
page shows only that one is saved, with Replace and Clear and who can use it, and the next save
sends no token, so the saved one is kept; a saved one is cleared, or replaced, by the next save.
No snapshot holds the token (the plan's tokens, saved and write-only)."""

from __future__ import annotations

import json
from pathlib import Path

from agent_lab.demo_mcp import ADDRESS as DEMO

from tests.agent_lab.mcp_drafts import TOKEN, server, with_mcp
from tests.agent_lab.page_mcp_support import (
    DEV,
    OPEN,
    SAVED_ROW,
    attaching,
    checks,
    saving,
    with_token,
)
from tests.agent_lab.page_support import (
    FIRST,
    answers,
    at,
    click,
    detail_of,
    example_pick,
    page,
    requests,
    stored,
    summary_of,
    typed,
    whole,
)
from tests.browser import descendants, text

WHO = "Anyone who opens Agent Lab can use this token through this agent's tools."


def test_the_token_is_sent_once_and_after_the_save_only_that_one_is_saved_is_shown(
    tmp_path: Path,
) -> None:
    renamed = SAVED_ROW.definition
    assert renamed is not None
    again = stored(FIRST, renamed.model_dump(mode="json") | {"title": "Notes desk"}, revision=2)
    given = saving(SAVED_ROW) | {f"PUT {FIRST}": [200, summary_of(again)]}
    steps = [*attaching(), click("save"), whole(), *typed("title", "Notes desk")]
    shown = page(tmp_path, [*steps, click("save"), whole()], given)
    after, resaved = shown["snapshots"][2:]
    assert with_token(shown) == [("POST", "/api/mcp/tools"), ("POST", "/api/agents")]
    for seen in (after, resaved):
        assert text(at(seen, "server-0-token-saved")) == "A token is saved."
        assert text(at(seen, "server-0-replace")) == "Replace"
        assert text(at(seen, "server-0-clear")) == "Clear"
        assert WHO in text(at(seen, "server-0-editor"))
        assert not any(e["attrs"].get("id") == "server-0-token" for e in descendants(seen))
        assert TOKEN not in json.dumps(seen)
    (put,) = requests(shown, "PUT", f"/api/agents/{FIRST}")
    assert put["body"]["mcp_servers"] == [server()]  # no token: the saved one kept


def test_a_saved_token_is_cleared_or_replaced_by_the_next_save(tmp_path: Path) -> None:
    row = stored(FIRST, with_mcp())
    given = answers(row) | {f"GET {FIRST}": [200, detail_of(row, {"notes": DEMO})]}
    given |= {f"PUT {FIRST}": [200, summary_of(stored(FIRST, with_mcp(), revision=2))]}
    shown = page(tmp_path / "clear", [OPEN, click("server-0-clear"), whole(), click("save")], given)
    assert text(at(shown["snapshots"][0], "server-0-token-saved")) == (
        "The saved token is cleared when you save."
    )
    (cleared,) = requests(shown, "PUT", f"/api/agents/{FIRST}")
    assert cleared["body"]["mcp_servers"] == [server(token={"clear": True})]
    steps = [OPEN, whole(), click("server-0-replace"), *typed("server-0-token", "tok-new-one")]
    shown = page(tmp_path / "replace", [*steps, click("save")], given)
    assert text(at(shown["snapshots"][0], "server-0-token-saved")) == "A token is saved."
    (replaced,) = requests(shown, "PUT", f"/api/agents/{FIRST}")
    assert replaced["body"]["mcp_servers"] == [server(token={"set": "tok-new-one"})]


def test_a_saved_token_at_another_address_is_not_shown_as_saved(tmp_path: Path) -> None:
    row = stored(FIRST, with_mcp())
    given = answers(row) | {f"GET {FIRST}": [200, detail_of(row, {"notes": DEMO})]}
    steps = [OPEN, *typed("server-0-address", "https://example.com/mcp"), whole()]
    (seen,) = page(tmp_path, steps, given)["snapshots"]
    assert at(seen, "server-0-token")["attrs"]["type"] == "password"


def test_the_check_is_never_sent_a_token(tmp_path: Path) -> None:
    steps = [*example_pick("helper"), click("demo-server"), *typed("server-0-token", TOKEN)]
    shown = page(tmp_path, [*steps, *typed("title", "Notes desk")], answers() | DEV)
    assert with_token(shown) == []
    assert checks(shown)[-1]["mcp_servers"] == [server()]
