"""The MCP parts of the drafts Agent Lab's tests check, save and build (D-142): an MCP server's
entry (`server`), an MCP tool's (`remote`), a plain draft that holds both beside a mock tool
(`with_mcp`), and plan 012's G13 MCP drafts, each broken in one field (`MCP_FAULTS`). Each is a
decoded JSON object, as a page posts it."""

from __future__ import annotations

from typing import Any, Final

from tests.agent_lab.drafts import PLANTED, Draft, Fault, base, mock

# The demo notes server's address, as the page's dev button fills it in.
DEMO: Final = "http://127.0.0.1:7864/mcp"
# A token planted by a test, made up, so no message, dump or file may hold it.
TOKEN: Final = "tok-made-up-by-a-test-7f3a9c"
# The paths a server's address, its token and an MCP tool's schema are refused at.
_ADDRESS: Final = "mcp_servers[0].address"
_TOKEN: Final = "mcp_servers[0].token.set"
_SCHEMA: Final = "tools[1].input_schema"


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


def _servers(*servers: dict[str, Any]) -> Draft:
    """`with_mcp()` with these servers in place of its own, and its mock tool alone."""
    return with_mcp(mcp_servers=list(servers), tools=[mock()])


def _schema(input_schema: dict[str, Any]) -> Draft:
    """`with_mcp()` with its write's schema as given, and its read left out."""
    return with_mcp(tools=[mock(), remote(input_schema=input_schema)])


_LONG: Final = "https://example.com/" + "a" * (2001 - len("https://example.com/") - len(PLANTED))
_PROPERTIES: Final = {f"p{n}": {"type": "string"} for n in range(21)}
# Plan 012's G13, its 14 MCP drafts: each broken in one field, the path its problem is at, and a
# value sent that no message may hold.
MCP_FAULTS: Final = (
    Fault("an address of file:", _servers(server(address=f"file:///{PLANTED}")), _ADDRESS),
    Fault("an address of stdio:", _servers(server(address=f"stdio://{PLANTED}")), _ADDRESS),
    Fault("a bare command", _servers(server(address=f"npx-{PLANTED}")), _ADDRESS),
    Fault(
        "a user name and password",
        _servers(server(address=f"https://user:{PLANTED}@example.com/mcp")),
        _ADDRESS,
    ),
    Fault("spaces", _servers(server(address=f"https://example.com/{PLANTED} x")), _ADDRESS),
    Fault("2,001 characters", _servers(server(address=_LONG + PLANTED)), _ADDRESS),
    Fault("a fourth server", _servers(*(server(f"s{n}") for n in range(4))), "mcp_servers"),
    Fault(
        "two servers of one key",
        _servers(server(), server(address=f"https://example.com/{PLANTED}")),
        "mcp_servers[1].key",
    ),
    Fault("a schema not an object", _schema({"type": "array", "title": PLANTED}), _SCHEMA),
    Fault(
        "a schema over 8 KB",
        _schema(schema(text={"type": "string", "description": PLANTED + "x" * 8200})),
        _SCHEMA,
    ),
    Fault("a schema of 21 properties", _schema(schema(**_PROPERTIES)), _SCHEMA, "p20"),
    Fault(
        "a reference outside",
        _schema(schema(text={"$ref": f"https://{PLANTED}.example/schema"})),
        _SCHEMA,
    ),
    Fault("a token with a newline", _servers(server(token={"set": f"{PLANTED}\nX-Y: 1"})), _TOKEN),
    Fault("a token with a space", _servers(server(token={"set": f"{PLANTED} x"})), _TOKEN),
)
