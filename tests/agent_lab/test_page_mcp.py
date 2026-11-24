"""Agent Lab's MCP servers on its page (apps/agent-lab/web/servers.js, found.js, lights.js, D-142),
run in the fake browser (tests/browser.py) on the page's markup, the routes answering as Agent
Lab's own code answers (views.py's `defaults` and `detail`, discover.py's `Found`): the demo
server's button under `env` dev alone, filling a new server; Find tools asked with the token
typed, each tool found attached or left Off, its mark prefilled from its readOnlyHint and
changed, one that cannot be attached saying why, then saved with its server (plan 012's G13 and
G15 on the page); a saved agent's servers and tools kept through a re-save; a server not
reachable or needing a token leaving Call on, its light saying so (G17); discovery's and the
save's refusals at their fields; the tools that are off folded past 8; and a server removed with
its tools. The token's own cases are test_page_tokens.py's. What the builder holds is read from
the drafts it posts (the fake browser keeps an input's value and a box's tick out of its
snapshot)."""

from __future__ import annotations

from pathlib import Path

from agent_lab.demo_mcp import ADDRESS as DEMO
from agent_lab.mcp.discover import Discovered

from tests.agent_lab.fake_pool import fake_reads
from tests.agent_lab.mcp_drafts import TOKEN, server, with_mcp
from tests.agent_lab.page_mcp_support import (
    DEV,
    OPEN,
    SAVED_ROW,
    SENT,
    attaching,
    checks,
    found,
    saving,
)
from tests.agent_lab.page_support import (
    FIRST,
    answers,
    at,
    checked,
    click,
    example_pick,
    page,
    refused,
    requests,
    stored,
    summary_of,
    typed,
    whole,
)
from tests.browser import descendants, text

WRITE = "It changes things: the agent uses it once it judges the caller agreed."


def test_the_demo_servers_button_is_there_under_dev_alone_and_fills_a_server(
    tmp_path: Path,
) -> None:
    (off,) = page(tmp_path / "off", [*example_pick("helper"), whole()])["snapshots"]
    assert "hidden" in at(off, "demo-server")["attrs"]
    steps = [*example_pick("helper"), click("demo-server"), whole()]
    shown = page(tmp_path / "dev", steps, answers() | DEV)
    (seen,) = shown["snapshots"]
    assert "hidden" not in at(seen, "demo-server")["attrs"]
    assert checks(shown)[-1]["mcp_servers"] == [server()]
    assert text(at(seen, "server-0-heading")) == "MCP server 1"
    assert (
        "The address is shown to everyone who opens Agent Lab: put a key in the token field, never "
        "in the address." in text(at(seen, "server-0-editor"))
    )


def test_tools_found_are_attached_and_marked_then_saved_with_the_server(tmp_path: Path) -> None:
    shown = page(tmp_path, [*attaching(), click("save")], saving(SAVED_ROW))
    listed, attached = shown["snapshots"]
    (asked,) = requests(shown, "POST", "/api/mcp/tools")
    assert asked["body"] == {"address": DEMO, "taken": [], "token": {"set": TOKEN}}
    assert text(at(listed, "server-0-tally")) == "4 tools: 0 read, 0 change things, 4 off"
    marks = [at(listed, f"server-0-tool-{n}-mark")["value"] for n in range(3)]
    assert marks == ["reads", "changes", "reads"]  # from the hint; none: changes things
    assert text(at(listed, "server-0-tool-3-reason")) == (
        "Cannot be attached: Its parameters are not an object, so it cannot be attached."
    )
    assert not any(e["attrs"].get("id") == "server-0-tool-3-attach" for e in descendants(listed))
    assert "number: Not described." in text(at(listed, "server-0-tool-2-parameters"))
    assert text(at(attached, "server-0-tally")) == "4 tools: 1 read, 2 change things, 1 off"
    assert WRITE in text(at(attached, "server-0-tool-1-row"))
    assert WRITE not in text(at(attached, "server-0-tool-0-row"))
    assert checks(shown)[-1] == SENT | {"mcp_servers": [server()]}
    (posted,) = requests(shown, "POST", "/api/agents")
    assert posted["body"] == SENT


def test_a_saved_agents_servers_and_tools_are_kept_through_a_resave(tmp_path: Path) -> None:
    row = stored(FIRST, with_mcp())
    given = answers(row) | {f"PUT {FIRST}": [200, summary_of(row)]}
    steps = [OPEN, whole(), *typed("title", "Notes desk"), click("save")]
    shown = page(tmp_path, steps, given)
    (seen,) = shown["snapshots"]
    assert text(at(seen, "server-0-tally")) == "2 tools: 1 read, 1 changes things, 0 off"
    assert at(seen, "server-0-tool-0-mark")["value"] == "changes"
    assert at(seen, "server-0-tool-1-mark")["value"] == "reads"
    assert text(at(seen, "tool-0-editor")).startswith("Mock tool 1")
    (put,) = requests(shown, "PUT", f"/api/agents/{FIRST}")
    assert put["body"] == with_mcp() | {"title": "Notes desk", "voice": None}


def test_a_server_not_reachable_or_needing_a_token_leaves_call_on_with_its_light(
    tmp_path: Path,
) -> None:
    other = server("other", label="Tickets", address="https://example.com/mcp")
    row = stored(FIRST, with_mcp(mcp_servers=[server(), other]))
    states = {"notes": "not_reachable", "other": "needs_token"}
    given = answers(row) | {"POST prepare": [200, {"state": "ready", "servers": states}]}
    shown = page(tmp_path, [OPEN, whole(), click("call-button"), {"do": "open"}], given)
    (seen,) = shown["snapshots"]
    button = at(seen, "call-button")
    assert "disabled" not in button["attrs"] and text(at(seen, "call-why")) == "Ready."
    notes, tickets = at(seen, "light-server-notes"), at(seen, "light-server-other")
    assert notes["attrs"]["data-light"] == "fault" and tickets["attrs"]["data-light"] == "fault"
    assert text(notes) == (
        "Demo notes: not reachable just now; the call still starts, and its tools say so"
    )
    assert text(tickets) == "Tickets: needs a token; the call still starts, and its tools say so"
    assert len(requests(shown, "POST", "/voice/join")) == 1  # the call started all the same
    up = {"state": "ready", "servers": {"notes": "connected", "other": "connected"}}
    (seen,) = page(tmp_path / "up", [OPEN, whole()], given | {"POST prepare": [200, up]})[
        "snapshots"
    ]
    assert at(seen, "light-server-notes")["attrs"]["data-light"] == "ready"
    assert text(at(seen, "light-server-notes")) == "Demo notes: connected"


def test_discoverys_refusals_are_said_at_the_address_and_the_token(tmp_path: Path) -> None:
    sequence = [
        refused("invalid_request", ("address", "Agent Lab could not reach a server here.")),
        refused("invalid_request", ("token", "The server refused the token, or needs one.")),
        refused("not_started"),
    ]
    given = answers() | DEV | {"POST tools": {"sequence": sequence}}
    steps = [*example_pick("helper"), click("demo-server")]
    steps += [click("server-0-find"), whole(), click("server-0-find"), whole()]
    shown = page(tmp_path, [*steps, click("server-0-find"), whole()], given)
    address, token, other = shown["snapshots"]
    said = at(address, "server-0-address-found")
    assert (
        text(said) == "Agent Lab could not reach a server here." and "hidden" not in said["attrs"]
    )
    assert "hidden" in at(address, "server-0-token-found")["attrs"]
    assert text(at(token, "server-0-token-found")) == "The server refused the token, or needs one."
    assert "hidden" in at(token, "server-0-address-found")["attrs"]
    assert text(at(other, "server-0-found-note")) == (
        "Agent Lab is still starting: try again in a moment. Reference: made-up-reference-0001."
    )


def test_a_saves_mcp_refusals_are_said_at_their_fields(tmp_path: Path) -> None:
    problems = [
        ("mcp_servers[0].token.set", "A token is 1 to 4,096 visible ASCII characters."),
        ("tools[1].name", "Taken: pick another."),
    ]
    with fake_reads():  # the check composes the draft's MCP tool that reads
        ok, label = checked(with_mcp()), checked(with_mcp(mcp_servers=[server(label="")]))
    given = answers(stored(FIRST, with_mcp())) | {
        f"PUT {FIRST}": refused("invalid_request", *problems),
        "POST check": {"sequence": [ok, ok, label]},
    }
    steps = [OPEN, *typed("server-0-token", "tok with a space"), click("save"), whole()]
    steps += [*typed("server-0-label", ""), whole()]
    refusal, empty = page(tmp_path, steps, given)["snapshots"]
    assert text(at(refusal, "server-0-token-problem")) == problems[0][1]
    assert text(at(refusal, "server-0-tool-0-name-problem")) == problems[1][1]
    assert at(refusal, "server-0-tool-0-name")["attrs"]["aria-invalid"] == "true"
    assert text(at(empty, "server-0-label-problem")) == "Empty."
    assert "disabled" in at(empty, "save")["attrs"]


def test_the_tools_that_are_off_fold_past_eight(tmp_path: Path) -> None:
    many = Discovered(tools=tuple(found(f"tool_{n}", read_only=True) for n in range(10)))
    given = answers() | DEV | {"POST tools": [200, many.model_dump(mode="json")]}
    steps = [*example_pick("helper"), click("demo-server"), click("server-0-find"), whole()]
    shown = page(tmp_path, [*steps, click("server-0-show-off"), whole()], given)
    folded, unfolded = shown["snapshots"]
    assert at(folded, "server-0-tools")["children"] == []
    assert text(at(folded, "server-0-show-off")) == "Show the 10 tools that are off"
    assert len(at(unfolded, "server-0-tools")["children"]) == 10
    assert not any(e["attrs"].get("id") == "server-0-show-off" for e in descendants(unfolded))


def test_a_server_removed_takes_its_tools_with_it(tmp_path: Path) -> None:
    row = stored(FIRST, with_mcp())
    shown = page(tmp_path, [OPEN, click("server-0-remove"), whole()], answers(row))
    (seen,) = shown["snapshots"]
    assert at(seen, "servers")["children"] == []
    draft = checks(shown)[-1]
    assert "mcp_servers" not in draft and [t["kind"] for t in draft["tools"]] == ["mock"]
