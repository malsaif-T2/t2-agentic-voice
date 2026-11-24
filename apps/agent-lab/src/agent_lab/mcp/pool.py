"""The links to MCP servers (D-142), the pool's protocol built (protocol.py's `Pool`), to be ported
from the friend's repository (`src/voice_agent/tools/mcp.py`: its `McpConnection`,
`MCPConnectionManager`, `_list_tools`, `_first`, `_level`, `_cause` and `BACKOFF_S`).

- **One `Link` per `LinkKey`**, shared by every agent that names that address and token, held
  open by an owner task of its own (named by `TASK_NAME`), never a call's task, since a session
  is closed in the task that opened it and a dead server is seen only through a failing call. The
  owner task opens, in an `AsyncExitStack`, `Client(streamable_http_client(address,
  http_client=...), mode="legacy", cache=None)`, runs `initialize` and the paged `list_tools` (at
  most `MOST_TOOLS`) within `START_BOUND_S`, then holds that one session for every call; its
  exceptions are always retrieved. A failed link is marked broken (the first cause kept).
- **`Links`** opens a link on `connect` (the page's prepare) or on the first call, whichever comes
  first, one shielded start shared by callers that race (`acquire`); closes one after `IDLE_S`
  unused or once no saved agent names it (`keep`); holds at most `MOST_LINKS`; and finds each
  token through `Tokens`. The join never awaits it.
- **Each call** runs in the caller's task on the owner's session, never shielded or queued to the
  owner task, under `asyncio.timeout` of its bound with the SDK's `read_timeout_seconds` under it,
  and ends as protocol.py's docstring says (the lost-session rule, the outcomes, the backoff).
- **Its client** (`lab_client`) carries the token as `Authorization: Bearer`, reads no proxy from
  the environment, and marks a lost session by its response hook (protocol.py's `lost_session`);
  `clients` is a parameter, so a test records every client made.
- **Logs**: a link by its agent's id and its server's key, never its address or a header; a
  failure by its kind and code, the first in a row a warning and the rest DEBUG; at each connect
  a tool gone from the live list, by agent id, server key and remote name.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Collection, Mapping
from typing import TYPE_CHECKING, Final

from pydantic import JsonValue

from agent_lab.mcp.protocol import (
    IDLE_S,
    MOST_LINKS,
    ClientFactory,
    Clock,
    LinkKey,
    LinkState,
    ServerRef,
    Sleep,
    Tokens,
)

if TYPE_CHECKING:
    import httpx2

    from agent_lab.mcp.discover import Discovered

__all__ = ["Link", "Links", "import_sdk", "lab_client"]

_UNBUILT: Final = "Not built yet, with Agent Lab's MCP tools (D-142): "


def lab_client(token: str | None, *, on_lost: Callable[[], None]) -> httpx2.AsyncClient:
    """Agent Lab's client for a link (the module's docstring), its timeouts protocol.py's."""
    raise NotImplementedError(_UNBUILT + "lab_client")


async def import_sdk() -> None:
    """`mcp`'s client imported once, off the loop, in the app's lifespan."""
    raise NotImplementedError(_UNBUILT + "import_sdk")


class Link:
    """One link (the module's docstring): its owner task holds its session open."""

    def __init__(
        self, key: LinkKey, *, name: str, clients: ClientFactory, clock: Clock, sleep: Sleep
    ) -> None:
        self.key, self.name = key, name
        self._clients, self._clock, self._sleep = clients, clock, sleep

    @property
    def state(self) -> LinkState:
        """The link's state now."""
        raise NotImplementedError(_UNBUILT + "Link.state")

    @property
    def tools(self) -> tuple[str, ...]:
        """The remote names the server listed at its last connect."""
        raise NotImplementedError(_UNBUILT + "Link.tools")

    async def start(self) -> None:
        """The owner task started and its first connect awaited; a `LinkDownError` when it fails."""
        raise NotImplementedError(_UNBUILT + "Link.start")

    async def call(
        self, name: str, arguments: Mapping[str, JsonValue], *, bound_s: float
    ) -> JsonValue:
        """As `Pool.call`, on this link."""
        raise NotImplementedError(_UNBUILT + "Link.call")

    async def aclose(self) -> None:
        """The owner task told to close its session, and awaited."""
        raise NotImplementedError(_UNBUILT + "Link.aclose")


class Links:
    """The pool (protocol.py's `Pool`): its links by `LinkKey`, each token read through
    `tokens`, each client made by `clients`, its waits on `clock` and `sleep`."""

    def __init__(
        self,
        tokens: Tokens,
        *,
        clients: ClientFactory = lab_client,
        clock: Clock = time.monotonic,
        sleep: Sleep = asyncio.sleep,
        idle_s: float = IDLE_S,
        most: int = MOST_LINKS,
    ) -> None:
        self._tokens, self._clients, self._clock, self._sleep = tokens, clients, clock, sleep
        self._idle_s, self._most = idle_s, most

    async def acquire(self, key: LinkKey, *, name: str) -> Link:
        """The link of `key`, started when there is none; `name` its owner task's."""
        raise NotImplementedError(_UNBUILT + "Links.acquire")

    async def keep(self, servers: Collection[ServerRef]) -> None:
        """As `Pool.keep`."""
        raise NotImplementedError(_UNBUILT + "Links.keep")

    async def connect(self, server: ServerRef) -> LinkState:
        """As `Pool.connect`."""
        raise NotImplementedError(_UNBUILT + "Links.connect")

    async def call(
        self, server: ServerRef, name: str, arguments: Mapping[str, JsonValue], *, bound_s: float
    ) -> JsonValue:
        """As `Pool.call`."""
        raise NotImplementedError(_UNBUILT + "Links.call")

    async def discover(
        self,
        address: str,
        *,
        token: str | None = None,
        saved: tuple[str, str] | None = None,
        taken: Collection[str] = (),
    ) -> Discovered:
        """As `Pool.discover`."""
        raise NotImplementedError(_UNBUILT + "Links.discover")

    async def aclose(self) -> None:
        """As `Pool.aclose`."""
        raise NotImplementedError(_UNBUILT + "Links.aclose")
