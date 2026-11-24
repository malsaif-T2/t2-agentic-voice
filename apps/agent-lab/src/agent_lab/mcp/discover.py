"""A server's tools, listed for the page to attach (D-142), on a short session of its own:
`initialize`, then `list_tools` page by page, up to `MOST_TOOLS`, within `START_BOUND_S`
(protocol.py), nothing saved.

Each tool comes back (`Found`) with its remote name; the name the model will see (names.py), clear
of the names the agent's other tools hold; a plain title for the page; its description cut to
400 characters; its parameters' names and descriptions ("" where the server gave none); its
`readOnlyHint` (None when the server gave none, which the page reads as changing things, since the
MCP spec calls the hint untrusted); its hints (agent_lab/hints.py, read with that mark); its
schema as listed; and, for a tool that cannot be attached, why (definition_mcp.py's
`schema_problem`: not an object, too large, too many parameters, or a reference outside itself).
`Discovered.more` says the server listed more than `MOST_TOOLS`. Every text a server sends is
cleared of the token before it is cut or kept (results.py's `cleared`). A discovery that fails is
a `DiscoveryError` of its kind, in our words, never the server's.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Collection, Mapping
from typing import TYPE_CHECKING, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, JsonValue

from agent_lab.definition_fields import LIMITS
from agent_lab.definition_mcp import REMOTE_NAME, schema_problem
from agent_lab.hints import ToolText, hints
from agent_lab.mcp.names import model_name
from agent_lab.mcp.protocol import CONNECTION_CLOSED, MOST_TOOLS, START_BOUND_S, ClientFactory
from agent_lab.mcp.results import cleared, cleared_json

if TYPE_CHECKING:
    import httpx2
    from mcp import Client
    from mcp.types import Tool as RemoteTool

__all__ = ["Discovered", "DiscoveryError", "DiscoveryKind", "Found", "discover", "found"]

# Why a discovery failed.
DiscoveryKind = Literal["not_reachable", "needs_token", "timed_out", "not_mcp"]
_SAID: Final[Mapping[DiscoveryKind, str]] = {
    "not_reachable": "Agent Lab could not reach a server at this address.",
    "needs_token": "The server refused the token, or needs one.",
    "timed_out": "The server did not list its tools in time.",
    "not_mcp": "The server at this address did not answer as an MCP server.",
}
# The statuses that say a token is missing or refused.
_REFUSED: Final = frozenset({401, 403})
# Why a tool a server listed cannot be attached, beside `schema_problem`'s reasons.
_ECHOED_NAME: Final = "Its name holds the token sent to its server, so it cannot be attached."
_ODD_NAME: Final = (
    "Its name is not one Agent Lab can call: letters, digits, '.', '_' and '-', up to 128."
)
_SPACES: Final = re.compile(r"\s+")
_JOINS: Final = re.compile(r"[._-]+")


class Found(BaseModel):
    """One tool a server listed, as the page shows it to attach (the module's docstring)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    remote_name: str
    name: str
    title: str
    description: str
    parameters: tuple[tuple[str, str], ...]
    read_only: bool | None
    hints: tuple[str, ...]
    input_schema: dict[str, JsonValue]
    unattachable: str | None = None


class Discovered(BaseModel):
    """A server's tools, in the order it listed them, and whether it listed more."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tools: tuple[Found, ...]
    more: bool = False


class DiscoveryError(Exception):
    """A discovery that failed: its `kind`, the MCPError `code` when there was one, and our
    words for it."""

    def __init__(self, kind: DiscoveryKind, code: int | None = None) -> None:
        super().__init__(_SAID[kind])
        self.kind: DiscoveryKind = kind
        self.code = code


async def discover(
    address: str,
    token: str | None,
    *,
    taken: Collection[str] = (),
    clients: ClientFactory | None = None,
) -> Discovered:
    """The tools of the server at `address`, asked with `token` (the module's docstring), each
    client made by `clients` (pool.py's `lab_client` when None)."""
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    if clients is None:
        from agent_lab.mcp.pool import lab_client

        clients = lab_client
    answered: list[int] = []

    async def heard(response: httpx2.Response) -> None:
        answered.append(response.status_code)

    http = clients(token, on_lost=_unused)
    http.event_hooks["response"].append(heard)
    bound = asyncio.timeout(START_BOUND_S)
    failure: tuple[DiscoveryKind, int | None] | None = None
    try:
        async with bound:
            transport = streamable_http_client(address, http_client=http)
            async with http, Client(transport, mode="legacy", cache=None) as client:
                listed, more = await _listed(client)
    except Exception as error:  # the SDK's groups too; read by kind and code, never by its text
        failure = ("timed_out", None) if bound.expired() else _failure(error, answered)
    if failure is not None:
        raise DiscoveryError(*failure)  # raised outside the handler, so no server text chained
    names = [*taken]
    tools: list[Found] = []
    for tool in listed:
        tools.append(found(tool, taken=names, token=token))
        names.append(tools[-1].name)
    return Discovered(tools=tuple(tools), more=more)


def _unused() -> None:
    """A discovery's session is its own and short, so a lost one is only its failure."""


async def _listed(client: Client) -> tuple[list[RemoteTool], bool]:
    """The server's tools, page by page, up to `MOST_TOOLS`, and whether it listed more."""
    tools: list[RemoteTool] = []
    cursor: str | None = None
    while True:
        page = await client.list_tools(cursor=cursor)
        tools += page.tools
        cursor = page.next_cursor
        if len(tools) > MOST_TOOLS or cursor is None:
            return tools[:MOST_TOOLS], len(tools) > MOST_TOOLS


def _failure(error: BaseException, answered: Collection[int]) -> tuple[DiscoveryKind, int | None]:
    """A failed discovery's kind and its MCPError's code: a token refused (401 or 403 heard);
    no server reached (nothing heard, or the connection closed); else not an MCP server."""
    from mcp import MCPError

    while isinstance(error, BaseExceptionGroup) and len(error.exceptions) == 1:
        error = error.exceptions[0]
    code = error.code if isinstance(error, MCPError) else None
    if _REFUSED.intersection(answered):
        return "needs_token", code
    if not answered or code == CONNECTION_CLOSED:
        return "not_reachable", code
    return "not_mcp", code


def found(tool: RemoteTool, *, taken: Collection[str], token: str | None) -> Found:
    """`tool` as a server listed it, for the page (the module's docstring)."""
    remote = cleared(tool.name, token)
    name = model_name(remote, taken)
    description = cleared(tool.description or "", token)[: LIMITS.tool_description_characters]
    held = cleared_json(tool.input_schema, token)
    schema: dict[str, JsonValue] = held if isinstance(held, dict) else {}
    parameters = _parameters(schema)
    read_only = None if tool.annotations is None else tool.annotations.read_only_hint
    said = ToolText(name, description, parameters, reads=read_only is True)
    return Found(
        remote_name=remote,
        name=name,
        title=_title(tool, remote, token),
        description=description,
        parameters=parameters,
        read_only=read_only,
        hints=hints(said),
        input_schema=schema,
        unattachable=_unattachable(tool.name, remote, schema),
    )


def _parameters(schema: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    """Each property's name and its description ("" where the server gave none)."""
    properties = schema.get("properties")
    if not isinstance(properties, Mapping):
        return ()
    return tuple((key, _described(held)) for key, held in properties.items())


def _described(held: object) -> str:
    said = held.get("description") if isinstance(held, Mapping) else None
    return said if isinstance(said, str) else ""


def _title(tool: RemoteTool, remote: str, token: str | None) -> str:
    """The server's title for the tool, else its annotations', else its name in words, on one
    line of at most the label's characters."""
    marked = None if tool.annotations is None else tool.annotations.title
    given = cleared(tool.title or marked or "", token).strip()
    words = given or _JOINS.sub(" ", remote).strip()
    line = _SPACES.sub(" ", words)
    return (line[:1].upper() + line[1:])[: LIMITS.label_characters]


def _unattachable(listed: str, remote: str, schema: Mapping[str, Any]) -> str | None:
    """Why a tool listed as `listed` cannot be attached, None when it can."""
    if remote != listed:
        return _ECHOED_NAME
    if not re.fullmatch(REMOTE_NAME, remote):
        return _ODD_NAME
    return schema_problem(schema)
