"""What the page tests of Agent Lab's MCP servers share (test_page_mcp.py, test_page_tokens.py,
D-142): the defaults under `env` dev, naming the demo server's address (views.py's `defaults`);
what a server's discovery lists, made by discover.py's own `Found` and `Discovered`, so its shape
cannot drift from the route's: the demo's list_notes and read_note (read only), add_note (no
hint) and a tool that cannot be attached; the steps that add the demo server with the token
typed, find its tools and attach three of them; the routes' answers a save of them meets; the
draft that save sends; and the requests the page made, read back."""

from __future__ import annotations

import json
from typing import Any, Final

from agent_lab.demo_mcp import ADDRESS as DEMO
from agent_lab.mcp.discover import Discovered, Found
from agent_lab.store import StoredAgent
from agent_lab.views import defaults

from tests.agent_lab.drafts import Draft
from tests.agent_lab.mcp_drafts import TOKEN, schema, server
from tests.agent_lab.page_support import (
    FIRST,
    answers,
    click,
    copied,
    example_pick,
    picked,
    press,
    requests,
    stored,
    summary_of,
    ticked,
    typed,
    whole,
)
from tests.browser import Shown, Step

OPEN: Final = press("button.agent-open", 0)
DEV: Final = {"GET defaults": [200, defaults(DEMO)]}
_NOTE: Final = {"type": "string", "description": "The note's text."}


def found(name: str, *, read_only: bool | None, **fields: Any) -> Found:
    """A tool as discovery lists it, its fields as given."""
    given: dict[str, Any] = {
        "remote_name": name,
        "name": name,
        "title": name.replace("_", " ").capitalize(),
        "description": f"The demo's {name}.",
        "parameters": (),
        "read_only": read_only,
        "hints": (),
        "input_schema": schema(),
    }
    return Found.model_validate(given | fields)


LISTED: Final = Discovered(
    tools=(
        found("list_notes", read_only=True),
        found(
            "add_note",
            read_only=None,
            parameters=(("text", "The note's text."),),
            input_schema=schema(text=_NOTE),
        ),
        found("read_note", read_only=True, parameters=(("number", ""),)),
        found(
            "odd_tool",
            read_only=True,
            input_schema={"type": "string"},
            unattachable="Its parameters are not an object, so it cannot be attached.",
        ),
    )
).model_dump(mode="json")


def attached(listed: dict[str, Any], *, changes: bool) -> dict[str, Any]:
    """`listed` as the page attaches it to the server `notes`."""
    keys = ("remote_name", "name", "description", "input_schema")
    entry = {"kind": "mcp", "server": "notes"} | {key: listed[key] for key in keys}
    return entry | {"changes_things": changes}


# The draft a save of the attached tools sends, and the agent it saves.
SENT: Final = copied("helper") | {
    "tools": [
        attached(LISTED["tools"][0], changes=False),
        attached(LISTED["tools"][1], changes=True),
        attached(LISTED["tools"][2], changes=True),
    ],
    "mcp_servers": [server(token={"set": TOKEN})],
}
SAVED_ROW: Final = stored(FIRST, SENT | {"mcp_servers": [server()]})


def attaching() -> list[Step]:
    """The helper's draft, the demo server added with the token typed, its tools found, and
    three attached: list_notes and add_note as their hints marked them, read_note marked Changes
    things first; a snapshot after the find and after the last."""
    steps = [*example_pick("helper"), click("demo-server"), *typed("server-0-token", TOKEN)]
    steps += [click("server-0-find"), whole()]
    steps += [*ticked("server-0-tool-0-attach", True), *ticked("server-0-tool-1-attach", True)]
    steps += [*picked("server-0-tool-2-mark", "changes"), *ticked("server-0-tool-2-attach", True)]
    return [*steps, whole()]


def saving(row: StoredAgent) -> dict[str, Any]:
    """The routes' answers under `env` dev, the demo server listing `LISTED`, a create saving
    `row`."""
    listed = [[200, {"agents": []}], [200, {"agents": [summary_of(row)]}]]
    return (
        answers()
        | DEV
        | {
            "POST tools": [200, LISTED],
            "POST agents": [201, summary_of(row)],
            "GET agents": {"sequence": listed},
        }
    )


def checks(shown: Shown) -> list[Draft]:
    """Each draft the page sent the check route, in order."""
    return [r["body"] for r in requests(shown, "POST", "/api/agents/check")]


def with_token(shown: Shown) -> list[tuple[str, str]]:
    """Every request whose body holds the token, by method and path."""
    return [(r["method"], r["path"]) for r in shown["requests"] if TOKEN in json.dumps(r["body"])]
