"""A fake of the pool of MCP links (agent_lab/mcp/protocol.py's `Pool`, D-142), with its
signatures, for the tests of what calls it: the writes, the routes, the registry and the
lifespan. The contract suite (tests/agent_lab/contracts.py) holds it to the real pool (plan 012's
G6), so it models the pool's protocol, never a test's convenience:

- **Servers by address** (`FakeServer`): up or down, the token it asks for (None: none), what its
  discovery lists (`Discovered`), and how each remote tool answers (`Answer`, given the
  arguments as sent): its answer, a `ToolError` (a result the server marked an error), or one of
  the pool's outcomes raised (`EndUnknownError`, `ToolFailedError`), or held until the test lets
  it go (`held`). An address no server is at is not reachable.
- **The token**, as the real pool finds it: the one saved for a server's agent and key, through
  `tokens` (protocol.py's `Tokens`, the store's), only when it was saved for that same address;
  discovery takes the token given, else the saved one under that same rule. Each token the fake
  would send is kept with its address (`sent`), so a test sees which reached which address.
- **One link per address and token** (`LinkKey`), opened by `connect` or by the first call,
  whichever comes first, its handshake counted (`handshakes`), kept until `keep` is told servers
  none of which resolves to it, or `aclose`. A link whose server is down is `not_reachable`, one
  whose token is missing or wrong `needs_token`; a call on it is a `LinkDownError` of that kind
  at once, nothing sent.
- **A call** runs in the caller's task, within `bound_s` (its own timeout is `EndUnknownError`
  "timed_out", the tool cancelled on the server); each one sent is kept (`Ran`: the address, the
  remote name, the arguments, the token, and how it ended: running, ended, failed or cancelled),
  so a test counts the executions per call.

`read_tool` stands in for mcp/tools.py's until it is built: an MCP tool that reads, on the
pool's protocol and a read's bounds, its outcomes told by the pool's own words; `fake_reads`
has compose.py build every MCP tool that reads with it, a save's and the check route's too."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable, Collection, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Literal
from unittest import mock

from agent_lab.bridge import arguments, parameters
from agent_lab.definition import McpTool
from agent_lab.mcp.discover import Discovered, DiscoveryError
from agent_lab.mcp.protocol import (
    EndUnknownError,
    LinkDownError,
    LinkKey,
    LinkState,
    McpCallError,
    Pool,
    ServerRef,
    Tokens,
    bounds,
)
from agent_lab.mock_tools import WORKING, WORKING_AFTER_S
from pydantic import JsonValue
from t2_agentic_voice import Tool, ToolError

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
        self.links: set[LinkKey] = set()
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
        self.links &= named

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
        answer = self.servers[key.address].tools.get(name, raising(ToolError("Unknown tool.")))
        try:
            async with asyncio.timeout(bound_s):
                value = await answer(ran.arguments)
        except TimeoutError:
            ran.ending = "cancelled"
            raise EndUnknownError("timed_out") from None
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
        found = self.servers.get(address)
        if found is None or not found.up:
            raise DiscoveryError("not_reachable")
        self.sent.append((address, token))
        if found.token is not None and token != found.token:
            raise DiscoveryError("needs_token")
        return found.listed

    async def aclose(self) -> None:
        """Every link closed."""
        self.links.clear()
        self.closed = True

    async def _key(self, server: ServerRef) -> LinkKey:
        token = await self._tokens.token_for(server.agent_id, server.key, server.address)
        return LinkKey(server.address, token)

    def _state(self, key: LinkKey) -> LinkState:
        """The state of `key`'s link, opened (its handshake counted) when its server takes it."""
        found = self.servers.get(key.address)
        if found is None or not found.up:
            return "not_reachable"
        if found.token is not None and key.token != found.token:
            self.sent.append((key.address, key.token))
            return "needs_token"
        if key not in self.links:
            self.links.add(key)
            self.handshakes[key.address] = self.handshakes.get(key.address, 0) + 1
            self.sent.append((key.address, key.token))
        return "connected"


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


def read_tool(entry: McpTool, *, server: ServerRef, pool: Pool) -> Tool:
    """`entry`, a tool that reads, as a library `Tool` on `pool` (the module's docstring)."""
    bound = bounds(changes_things=False)
    model = parameters(entry.input_schema)

    async def run(**given: JsonValue) -> JsonValue:
        try:
            return await pool.call(
                server, entry.remote_name, arguments(model, given), bound_s=bound.call_s
            )
        except McpCallError as error:
            raise ToolError(str(error)) from None

    return Tool(
        name=entry.name,
        description=entry.description,
        parameters=model,
        function=run,
        timeout_s=bound.runner_s,
        progress=WORKING,
        progress_after_s=WORKING_AFTER_S,
    )


@contextlib.contextmanager
def fake_reads() -> Iterator[None]:
    """compose.py's MCP tools that read made by `read_tool` meanwhile (the module's docstring)."""
    with mock.patch("agent_lab.compose.read_tool", read_tool):
        yield
