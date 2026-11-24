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

from collections.abc import Collection, Mapping
from typing import TYPE_CHECKING, Final, Literal

from pydantic import BaseModel, ConfigDict, JsonValue

from agent_lab.mcp.protocol import ClientFactory

if TYPE_CHECKING:
    from mcp.types import Tool as RemoteTool

__all__ = ["Discovered", "DiscoveryError", "DiscoveryKind", "Found", "discover", "found"]

_UNBUILT: Final = "Not built yet, with Agent Lab's MCP tools (D-142): "
# Why a discovery failed.
DiscoveryKind = Literal["not_reachable", "needs_token", "timed_out", "not_mcp"]
_SAID: Final[Mapping[DiscoveryKind, str]] = {
    "not_reachable": "Agent Lab could not reach a server at this address.",
    "needs_token": "The server refused the token, or needs one.",
    "timed_out": "The server did not list its tools in time.",
    "not_mcp": "The server at this address did not answer as an MCP server.",
}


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
    raise NotImplementedError(_UNBUILT + "discover")


def found(tool: RemoteTool, *, taken: Collection[str], token: str | None) -> Found:
    """`tool` as a server listed it, for the page (the module's docstring)."""
    raise NotImplementedError(_UNBUILT + "found")
