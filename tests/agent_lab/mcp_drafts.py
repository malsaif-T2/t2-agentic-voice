"""The MCP parts of the drafts Agent Lab's tests check, save and build (D-142): an MCP server's
entry (`server`), an MCP tool's (`remote`), and a plain draft that holds both beside a mock tool
(`with_mcp`). Each is a decoded JSON object, as a page posts it."""

from __future__ import annotations

from typing import Any, Final

from tests.agent_lab.drafts import Draft, base, mock

# The demo notes server's address, as the page's dev button fills it in.
DEMO: Final = "http://127.0.0.1:7864/mcp"
# A token planted by a test, made up, so no message, dump or file may hold it.
TOKEN: Final = "tok-made-up-by-a-test-7f3a9c"


def server(key: str = "notes", **fields: Any) -> dict[str, Any]:
    """An MCP server's entry, its fields as given."""
    entry: dict[str, Any] = {"key": key, "label": "Demo notes", "address": DEMO}
    return entry | fields


def schema(**properties: Any) -> dict[str, Any]:
    """A tool's input schema as a server lists it: an object of `properties`."""
    return {"type": "object", "properties": properties, "required": sorted(properties)}


def remote(name: str = "add_note", **fields: Any) -> dict[str, Any]:
    """An MCP tool's entry on the `notes` server, one parameter, its fields as given."""
    tool: dict[str, Any] = {
        "kind": "mcp",
        "server": "notes",
        "remote_name": name,
        "name": name,
        "description": "Add a note with the text the caller gives, kept for later calls.",
        "changes_things": True,
        "input_schema": schema(text={"type": "string", "description": "The note's text."}),
    }
    return tool | fields


def with_mcp(**fields: Any) -> Draft:
    """`base()` with the demo notes server and two of its tools beside the mock tool."""
    reads = remote(
        "list_notes",
        description="List every note kept so far, newest first, with its number.",
        changes_things=False,
        input_schema={"type": "object", "properties": {}},
    )
    draft = base(tools=[mock(), remote(), reads], mcp_servers=[server()])
    return draft | fields
