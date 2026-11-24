"""A fake of the pool of MCP links (agent_lab/mcp/protocol.py's `Pool`, D-142), with its
signatures, for the tests of what calls it: the writes, the routes, the registry and the
lifespan. The pool's contract suite (tests/agent_lab/mcp/pool_contracts.py, its fake world
fake_world.py) holds it to the real pool (plan 012's G6), so it models the pool's protocol, never
a test's convenience:

- **Servers by address** (`FakeServer`): up or down, the token it asks for (None: none), what its
  discovery lists (`Discovered`), how each remote tool answers (`Answer`, given the arguments as
  sent): its answer, a `ToolError` (a result the server marked an error), or one of the pool's
  outcomes raised (`EndUnknownError`, `ToolFailedError`), or held until the test lets it go
  (`held`); and its `generation`, moved on by a restart, which ends every session it had. A
  server answers its address whatever its query (an HTTP server routes by the path); an address
  no server is at is not reachable.
- **The token**, as the real pool finds it: the one saved for a server's agent and key, through
  `tokens` (protocol.py's `Tokens`, the store's), only when it was saved for that same address;
  discovery takes the token given, else the saved one under that same rule. Each token the fake
  would send is kept with its address (`sent`), so a test sees which reached which address.
- **One link per address and token** (`LinkKey`), opened by `connect` or by the first call,
  whichever comes first, its handshake counted (`handshakes`), kept until `keep` is told servers
  none of which resolves to it, or `aclose`; a server restarted since its handshake costs one
  more, and no call. A link whose server is down is `not_reachable`, one whose token is missing
  or wrong `needs_token`; a call on it is a `LinkDownError` of that kind at once, nothing sent.
- **A call** runs in the caller's task, within `bound_s`: an answer later than the SDK's read
  timeout (`SDK_UNDER_S` under the bound) is `EndUnknownError` "request_timeout" with its code,
  the tool cancelled on the server, as the real pool's; each one sent is kept (`Ran`: the
  address, the remote name, the arguments, the token, and how it ended: running, ended, failed
  or cancelled), so a test counts the executions per call.
- **Discovery** names each tool clear of `taken` and of the ones before it (names.py), as the
  real pool's does."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlsplit

from agent_lab.mcp.discover import Discovered, DiscoveryError
from agent_lab.mcp.names import model_name
from agent_lab.mcp.protocol import (
    REQUEST_TIMEOUT,
    SDK_UNDER_S,
    EndUnknownError,
    LinkDownError,
    LinkKey,
    LinkState,
    McpCallError,
    Pool,
    ServerRef,
    Tokens,
)
from pydantic import JsonValue
from t2_agentic_voice import ToolError

# How a remote tool answers a call, given its arguments as sent.
Answer = Callable[[Mapping[str, JsonValue]], Awaitable[JsonValue]]
Ending = Literal["running", "ended", "failed", "cancelled"]


def answers(value: JsonValue) -> Answer:
    """A tool that answers `value`."""

    async def answered(given: Mapping[str, JsonValue]) -> JsonValue:
        return value

    return answered


def raising(error: Exception) -> Answer:
    """A tool whose call raises `error` (a `ToolError`, or one of the pool's outcomes)."""

    async def raised(given: Mapping[str, JsonValue]) -> JsonValue:
        raise error

    return raised


def held(gate: asyncio.Event, value: JsonValue = None) -> Answer:
    """A tool that answers `value` once `gate` is set."""

    async def waited(given: Mapping[str, JsonValue]) -> JsonValue:
        await gate.wait()
        return value

    return waited


@dataclass
class FakeServer:
    """A server at one address (the module's docstring)."""

    up: bool = True
    token: str | None = None
    listed: Discovered = field(default_factory=lambda: Discovered(tools=()))
    tools: dict[str, Answer] = field(default_factory=dict)
    generation: int = 0


@dataclass
class Ran:
    """A call sent to a server, and how it ended."""

    address: str
    name: str
    arguments: dict[str, JsonValue]
    token: str | None
    ending: Ending = "running"


class FakePool:
    """The fake pool over `servers` by address, finding tokens through `tokens` (the module's
    docstring)."""

    def __init__(self, tokens: Tokens, servers: Mapping[str, FakeServer] | None = None) -> None:
        self._tokens = tokens
        self.servers: dict[str, FakeServer] = dict(servers or {})
        self.links: dict[LinkKey, int] = {}
        self.handshakes: dict[str, int] = {}
        self.kept: list[tuple[ServerRef, ...]] = []
        self.connected: list[ServerRef] = []
        self.ran: list[Ran] = []
        self.sent: list[tuple[str, str | None]] = []
        self.closed = False

    async def keep(self, servers: Collection[ServerRef]) -> None:
        """Every link none of `servers` resolves to is closed."""
        self.kept.append(tuple(servers))
        named = {await self._key(server) for server in servers}
        self.links = {key: held for key, held in self.links.items() if key in named}

    async def connect(self, server: ServerRef) -> LinkState:
        """`server`'s link opened, or the open one reused, and its state."""
        self.connected.append(server)
        return self._state(await self._key(server))

    async def call(
        self, server: ServerRef, name: str, arguments: Mapping[str, JsonValue], *, bound_s: float
    ) -> JsonValue:
        """The remote tool `name` called on `server` (the module's docstring)."""
        key = await self._key(server)
        state = self._state(key)
        if state != "connected":
            raise LinkDownError(state)
        ran = Ran(key.address, name, dict(arguments), key.token)
        self.ran.append(ran)
        self.sent.append((key.address, key.token))
        at = self._at(key.address)
        assert at is not None, "a connected link's server"
        answer = at.tools.get(name, raising(ToolError("Unknown tool.")))
        try:
            async with asyncio.timeout(max(bound_s - SDK_UNDER_S, 0.0)):
                value = await answer(ran.arguments)
        except TimeoutError:
            ran.ending = "cancelled"
            raise EndUnknownError("request_timeout", REQUEST_TIMEOUT) from None
        except asyncio.CancelledError:
            ran.ending = "cancelled"
            raise
        except (ToolError, McpCallError):
            ran.ending = "failed"
            raise
        ran.ending = "ended"
        return value

    async def discover(
        self,
        address: str,
        *,
        token: str | None = None,
        saved: tuple[str, str] | None = None,
        taken: Collection[str] = (),
    ) -> Discovered:
        """The tools of the server at `address`, with `token`, or the one saved for `saved` when
        it was saved for this same address."""
        if token is None and saved is not None:
            token = await self._tokens.token_for(saved[0], saved[1], address)
        found = self._at(address)
        if found is None or not found.up:
            raise DiscoveryError("not_reachable")
        self.sent.append((address, token))
        if found.token is not None and token != found.token:
            raise DiscoveryError("needs_token")
        names, tools = [*taken], []
        for each in found.listed.tools:
            tools.append(each.model_copy(update={"name": model_name(each.remote_name, names)}))
            names.append(tools[-1].name)
        return Discovered(tools=tuple(tools), more=found.listed.more)

    async def aclose(self) -> None:
        """Every link closed."""
        self.links.clear()
        self.closed = True

    async def _key(self, server: ServerRef) -> LinkKey:
        token = await self._tokens.token_for(server.agent_id, server.key, server.address)
        return LinkKey(server.address, token)

    def _state(self, key: LinkKey) -> LinkState:
        """The state of `key`'s link, opened (its handshake counted) when its server takes it."""
        found = self._at(key.address)
        if found is None or not found.up:
            return "not_reachable"
        if found.token is not None and key.token != found.token:
            self.sent.append((key.address, key.token))
            return "needs_token"
        if self.links.get(key) != found.generation:
            self.links[key] = found.generation
            self.handshakes[key.address] = self.handshakes.get(key.address, 0) + 1
            self.sent.append((key.address, key.token))
        return "connected"

    def _at(self, address: str) -> FakeServer | None:
        """The server that answers `address`, whatever its query."""
        path = urlsplit(address)._replace(query="", fragment="").geturl()
        return self.servers.get(address) or self.servers.get(path)


class NoTokens:
    """Where a pool finds no saved token at all."""

    async def token_for(self, agent_id: str, server_key: str, address: str) -> str | None:
        """None: nothing is saved."""
        return None


class Pools:
    """What makes a fake pool in the app's lifespan (server.py's `PoolMaker`), over `servers`,
    each one it made kept."""

    def __init__(self, servers: Mapping[str, FakeServer] | None = None) -> None:
        self.servers = dict(servers or {})
        self.made: list[FakePool] = []

    async def __call__(self, tokens: Tokens) -> Pool:
        self.made.append(FakePool(tokens, self.servers))
        return self.made[-1]

    @property
    def pool(self) -> FakePool:
        """The pool made last."""
        return self.made[-1]
