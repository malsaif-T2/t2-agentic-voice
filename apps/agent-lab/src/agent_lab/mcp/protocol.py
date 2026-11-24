"""The pool's protocol (D-142): what the rest of Agent Lab uses of the links to MCP servers
(`Pool`; pool.py's `Links` is it, and a test may fake it), the shapes it is told and answers in,
its bounds, the lost-session rule, and the outcomes of a call, fixed before the pool is built.

- **A server** is told by `ServerRef` (a saved agent's id, the server's key, its address, and
  the remote names of the tools the agent attached from it); the pool finds its token through
  `Tokens` (the store's `tokens` table), so no route reads one, and shares one link per
  `LinkKey`, the address and the token (never shown).
- **A call's bounds** (`bounds`): a read tool's call is bound at 15 s and a write tool's at 20 s
  (the owner's "15 s read, 20 s write", 2026-11-24); the SDK's `read_timeout_seconds` is half a
  second under it, so a slow server is told as one that did not answer in time; the library
  runner's own `timeout_s` on each MCP tool is one second over it, so the pool's outcome always
  answers first, never the runner's generic failure.
- **The lost-session rule** (`lost_session`): a POST that carried `mcp-session-id` and got HTTP
  404, whatever its body, marks its link's session lost (the server restarted, or the session
  expired). Only that mark reconnects the link at once (no backoff: the server answered) and
  retries the call once within its remaining bound, since the server ran nothing, writes
  included; a second lost session is the tool failing, never a loop. A -32600 with no mark (a
  202 answered to a call, an unfollowed redirect, a server's own invalid request) is never
  retried, since a 202's call may have run.
- **The outcomes**, each an `McpCallError` with its `kind` and the MCPError `code` when there
  was one, its text in our words, never the server's or the SDK's: `LinkDownError`, nothing was
  sent (the link was down before the call, its connect failed, or it was refused with 401 or
  403); `EndUnknownError`, sent and whether it ran is not known (`CONNECTION_CLOSED`, after which
  the transport is dead, so the link is marked broken; `REQUEST_TIMEOUT`; the call's own timeout;
  a -32600 with no mark); `ToolFailedError`, sent and failed (a second lost session, any other
  code, the SDK's output validation refusing the result). A write's fixed lines and a read's
  words are told from these; a failure is logged and answered by its kind and code, never an
  exception's text.
- **Backoff** (`backoff_s`), for failed connects alone: 1, 2 and 4 s, then every 5 s, so a server
  back after an outage is used within about 5 s and one connect.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, Literal, Protocol

from pydantic import JsonValue

if TYPE_CHECKING:
    import httpx2

    from agent_lab.mcp.discover import Discovered

__all__ = [
    "BACKOFF_S",
    "CONNECTION_CLOSED",
    "HTTP_CONNECT_S",
    "HTTP_READ_S",
    "HTTP_TIMEOUT_S",
    "IDLE_S",
    "INVALID_REQUEST",
    "MOST_LINKS",
    "MOST_TOOLS",
    "READ_BOUND_S",
    "REQUEST_TIMEOUT",
    "RUNNER_OVER_S",
    "SDK_UNDER_S",
    "SESSION_HEADER",
    "START_BOUND_S",
    "TASK_NAME",
    "WRITE_BOUND_S",
    "Bounds",
    "ClientFactory",
    "Clock",
    "EndUnknownError",
    "FailureKind",
    "LinkDownError",
    "LinkKey",
    "LinkState",
    "McpCallError",
    "Pool",
    "ServerRef",
    "Sleep",
    "Tokens",
    "ToolFailedError",
    "backoff_s",
    "bounds",
    "lost_session",
]

READ_BOUND_S: Final = 15.0
WRITE_BOUND_S: Final = 20.0
SDK_UNDER_S: Final = 0.5
RUNNER_OVER_S: Final = 1.0
# A link's start (initialize and the paged tool list, at most `MOST_TOOLS`), and its client's
# timeouts: `Timeout(10.0, connect=5.0, read=300.0)`.
START_BOUND_S: Final = 10.0
MOST_TOOLS: Final = 50
HTTP_TIMEOUT_S: Final = 10.0
HTTP_CONNECT_S: Final = 5.0
HTTP_READ_S: Final = 300.0
# The waits between failed connects, the last repeating; a link unused this long closes; the
# links held at most.
BACKOFF_S: Final = (1.0, 2.0, 4.0, 5.0)
IDLE_S: Final = 600.0
MOST_LINKS: Final = 20
# The header that carries a session, and the name of each link's owner task.
SESSION_HEADER: Final = "mcp-session-id"
TASK_NAME: Final = "agent-lab mcp {agent_id}/{server_key}"
# The SDK's codes the outcomes are read from (`mcp.types`), tied to its own by
# tests/agent_lab/mcp/test_shapes.py (GP-20), so this module imports no `mcp`.
CONNECTION_CLOSED: Final = -32000
REQUEST_TIMEOUT: Final = -32001
INVALID_REQUEST: Final = -32600

# A link's state, as the page's prepare tells it for each server.
LinkState = Literal["connected", "not_reachable", "needs_token"]
FailureKind = Literal[
    "not_reachable",
    "needs_token",
    "connection_closed",
    "request_timeout",
    "timed_out",
    "not_answered",
    "session_lost_again",
    "error_code",
    "output_invalid",
]
_SAID: Final[Mapping[FailureKind, str]] = {
    "not_reachable": "The tool's server is not reachable just now; nothing was sent.",
    "needs_token": "The tool's server refused the token, or needs one; nothing was sent.",
    "connection_closed": "The connection to the tool's server closed before its answer.",
    "request_timeout": "The tool's server did not answer in time.",
    "timed_out": "The tool's server did not answer in time.",
    "not_answered": "The tool's server gave no answer to the call.",
    "session_lost_again": "The tool's server lost the session again.",
    "error_code": "The tool failed.",
    "output_invalid": "The tool's answer did not match what it said it gives.",
}
Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class Bounds:
    """A call's bounds (the module's docstring): the pool's `call_s`, the SDK's read timeout
    `sdk_read_s` half a second under it, and the library runner's `runner_s` one second over."""

    call_s: float
    sdk_read_s: float
    runner_s: float


def bounds(*, changes_things: bool) -> Bounds:
    """The bounds of a call of a tool that changes things, or of one that reads."""
    call = WRITE_BOUND_S if changes_things else READ_BOUND_S
    return Bounds(call_s=call, sdk_read_s=call - SDK_UNDER_S, runner_s=call + RUNNER_OVER_S)


def lost_session(method: str, sent: Mapping[str, str], status: int) -> bool:
    """Whether a response marks its link's session lost: a POST whose headers (`sent`, named in
    any case) carried `mcp-session-id`, answered HTTP 404, whatever its body."""
    carried = any(name.lower() == SESSION_HEADER for name in sent)
    return method.upper() == "POST" and carried and status == 404


def backoff_s(failed: int) -> float:
    """The wait after `failed` connects in a row failed (1 or more)."""
    return BACKOFF_S[min(max(failed, 1), len(BACKOFF_S)) - 1]


@dataclass(frozen=True)
class LinkKey:
    """What one link is shared by: the server's address and the token sent to it (never shown)."""

    address: str
    token: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class ServerRef:
    """A saved agent's MCP server as the pool is told of it (the module's docstring); `tools`,
    the remote names of its snapshot, read by the names check at each connect."""

    agent_id: str
    key: str
    address: str
    tools: tuple[str, ...] = ()


class McpCallError(Exception):
    """A call or a connect that did not give the tool's answer (the module's docstring): its
    `kind`, the MCPError `code` when there was one, and our words for it."""

    def __init__(self, kind: FailureKind, code: int | None = None) -> None:
        super().__init__(_SAID[kind])
        self.kind: FailureKind = kind
        self.code = code


class LinkDownError(McpCallError):
    """Nothing was sent: the link was down before the call, or its connect failed."""

    def __init__(
        self, kind: Literal["not_reachable", "needs_token"], code: int | None = None
    ) -> None:
        super().__init__(kind, code)


class EndUnknownError(McpCallError):
    """The call was sent, and whether it ran is not known."""

    def __init__(
        self,
        kind: Literal["connection_closed", "request_timeout", "timed_out", "not_answered"],
        code: int | None = None,
    ) -> None:
        super().__init__(kind, code)


class ToolFailedError(McpCallError):
    """The call was sent, and the tool failed."""

    def __init__(
        self,
        kind: Literal["session_lost_again", "error_code", "output_invalid"],
        code: int | None = None,
    ) -> None:
        super().__init__(kind, code)


class Tokens(Protocol):
    """Where the pool finds a saved token: the store's `tokens` table."""

    async def token_for(self, agent_id: str, server_key: str, address: str) -> str | None:
        """The token saved for that agent's server when it was saved for `address`; None when
        none is, or when it was saved for another address."""
        ...


class ClientFactory(Protocol):
    """What makes a link's httpx2 client, given its token and what marks its session lost."""

    def __call__(self, token: str | None, *, on_lost: Callable[[], None]) -> httpx2.AsyncClient:
        """A new client, which the link closes (pool.py's `lab_client`)."""
        ...


class Pool(Protocol):
    """What the rest of Agent Lab uses of the links (the module's docstring)."""

    async def keep(self, servers: Collection[ServerRef]) -> None:
        """The servers every saved agent names now (at start, on each save and each delete): a
        link that none of them resolves to closes."""
        ...

    async def connect(self, server: ServerRef) -> LinkState:
        """`server`'s link opened, or the open one reused, within `START_BOUND_S`, and its
        state: the page's prepare, never awaited by a join."""
        ...

    async def call(
        self, server: ServerRef, name: str, arguments: Mapping[str, JsonValue], *, bound_s: float
    ) -> JsonValue:
        """The remote tool `name` called on `server` with `arguments` within `bound_s`, in the
        caller's task: its answer as the model reads it (results.py), a `ToolError` for a result
        marked an error, or a `LinkDownError`, an `EndUnknownError` or a `ToolFailedError`."""
        ...

    async def discover(
        self,
        address: str,
        *,
        token: str | None = None,
        saved: tuple[str, str] | None = None,
        taken: Collection[str] = (),
    ) -> Discovered:
        """The tools of the server at `address` (discover.py), on a session of its own, with
        `token`, or with the token saved for `saved` (an agent's id and a server's key) only when
        it was saved for this same address; `taken`, the names the agent's other tools hold."""
        ...

    async def aclose(self) -> None:
        """Every link closed in its owner task, and no task left."""
        ...
