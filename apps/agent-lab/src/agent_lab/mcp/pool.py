"""The links to MCP servers (D-142), the pool's protocol built (protocol.py's `Pool`), ported from
the friend's repository (`src/voice_agent/tools/mcp.py`: its `MCPConnectionManager`, and its
names check at a source's start, 291-305); one link is link.py's `Link`, given here too.

- **`Links`** keeps one `Link` per `LinkKey` (an address and the token saved for it, found
  through `Tokens`, so no route reads one), shared by every agent that names that pair. A link
  opens on `connect` (the page's prepare) or on the first call, whichever comes first, its first
  connect one start shared by callers that race (`acquire`); the join never awaits the pool. It
  closes after `IDLE_S` unused (link.py), once no saved agent names its key (`keep`), or at
  `aclose`. At most `MOST_LINKS` are held: a new one closes the one least recently used with no
  call running, and is refused when every one is busy.
- **A call** (`call`) is bound as a whole: a first connect still running within its bound, then
  the link's call (link.py) with what is left; a connect that did not settle in time sent
  nothing, so it is a `LinkDownError`.
- **The names check**, at each connect: the remote names each saved agent attached from that
  server, against the live list; a tool gone is logged by the agent's id, the server's key and
  its remote name, never the address. Its calls still go out, the server's error reaching the
  model; finding the tools again refreshes the snapshot.
- **Discovery** (`discover`, discover.py) runs on a session of its own, with the token given or
  the one saved for that same address alone.
- **Its client** (`lab_client`) carries the token as `Authorization: Bearer` (the SDK follows a
  redirect only within the endpoint's origin, so it reaches no other host), reads no proxy from
  the environment, takes protocol.py's timeouts, and marks a lost session by its response hook
  (protocol.py's `lost_session`); `transport` is a test's (a connect refused at once).
- **The SDK** is imported once in the app's lifespan, off the loop (`import_sdk`), so no join
  or call pays for it and `--help` stays fast (GP-17). Its loggers and its HTTP clients' write
  nothing unless `logging.content` is on (dev only): their lines name an address, a redirect's
  location and a server's text, and would reach stderr through Python's last-resort handler.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
import time
from collections.abc import Callable, Collection, Mapping
from typing import TYPE_CHECKING, Final

from pydantic import JsonValue
from t2_agentic_voice import get_logger

from agent_lab.mcp import discover as discovering
from agent_lab.mcp.link import Link
from agent_lab.mcp.protocol import (
    HTTP_CONNECT_S,
    HTTP_READ_S,
    HTTP_TIMEOUT_S,
    IDLE_S,
    MOST_LINKS,
    TASK_NAME,
    ClientFactory,
    Clock,
    LinkDownError,
    LinkKey,
    LinkState,
    ServerRef,
    Sleep,
    Tokens,
    lost_session,
)

if TYPE_CHECKING:
    import httpx2

    from agent_lab.mcp.discover import Discovered

__all__ = ["Link", "Links", "import_sdk", "lab_client"]

log = get_logger(__name__)

# What `import_sdk` imports: the client and its streamable HTTP transport.
_SDK: Final = ("mcp", "mcp.client.streamable_http")
# The loggers `import_sdk` silences off dev, since their lines name an address or a server's text.
_SDK_LOGGERS: Final = ("mcp", "httpx2", "httpcore2", "httpx", "httpcore")


def lab_client(
    token: str | None,
    *,
    on_lost: Callable[[], None],
    transport: httpx2.AsyncBaseTransport | None = None,
) -> httpx2.AsyncClient:
    """Agent Lab's client for a link (the module's docstring), its timeouts protocol.py's."""
    import httpx2

    async def marked(response: httpx2.Response) -> None:
        sent = response.request
        if lost_session(sent.method, sent.headers, response.status_code):
            on_lost()

    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    return httpx2.AsyncClient(
        headers=headers,
        trust_env=False,
        timeout=httpx2.Timeout(HTTP_TIMEOUT_S, connect=HTTP_CONNECT_S, read=HTTP_READ_S),
        event_hooks={"response": [marked]},
        transport=transport,
    )


async def import_sdk(*, content: bool = False) -> None:
    """`mcp`'s client imported once, off the loop, in the app's lifespan; the SDK's loggers
    silenced unless `content` (the settings' `logging.content`, dev only)."""
    await asyncio.to_thread(_imported)
    if not content:
        for name in _SDK_LOGGERS:
            logging.getLogger(name).setLevel(logging.CRITICAL + 1)


def _imported() -> None:
    for name in _SDK:
        importlib.import_module(name)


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
        self._links: dict[LinkKey, Link] = {}
        self._kept: dict[LinkKey, tuple[ServerRef, ...]] = {}

    async def acquire(self, key: LinkKey, *, name: str) -> Link:
        """The link of `key`, started when there is none (`name`, its owner task's), once its
        first connect has settled; a `LinkDownError` when `MOST_LINKS` are held, all busy."""
        link = self._links.get(key)
        if link is None or link.closed:
            link, evicted = self._made(key, name)
            if evicted is not None:
                await evicted.aclose()
        with contextlib.suppress(LinkDownError):  # a link that is down answers its calls itself
            await link.start()
        return link

    async def keep(self, servers: Collection[ServerRef]) -> None:
        """As `Pool.keep`: the servers every saved agent names, kept for the names check."""
        kept: dict[LinkKey, list[ServerRef]] = {}
        for server in servers:
            kept.setdefault(await self._key(server), []).append(server)
        self._kept = {key: tuple(named) for key, named in kept.items()}
        gone = [link for key, link in self._links.items() if key not in kept]
        for link in gone:
            del self._links[link.key]
        await asyncio.gather(*(link.aclose() for link in gone))

    async def connect(self, server: ServerRef) -> LinkState:
        """As `Pool.connect`."""
        try:
            link = await self.acquire(await self._key(server), name=_named(server))
        except LinkDownError:
            return "not_reachable"
        return link.state

    async def call(
        self, server: ServerRef, name: str, arguments: Mapping[str, JsonValue], *, bound_s: float
    ) -> JsonValue:
        """As `Pool.call` (the module's docstring)."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + bound_s
        scope = asyncio.timeout_at(deadline)
        link: Link | None = None
        try:
            async with scope:
                link = await self.acquire(await self._key(server), name=_named(server))
        except TimeoutError:
            if not scope.expired():
                raise
        if link is None:
            raise LinkDownError("not_reachable")  # its first connect did not settle in time
        return await link.call(name, arguments, bound_s=deadline - loop.time())

    async def discover(
        self,
        address: str,
        *,
        token: str | None = None,
        saved: tuple[str, str] | None = None,
        taken: Collection[str] = (),
    ) -> Discovered:
        """As `Pool.discover`."""
        if token is None and saved is not None:
            token = await self._tokens.token_for(*saved, address)
        return await discovering.discover(address, token, taken=taken, clients=self._clients)

    async def aclose(self) -> None:
        """As `Pool.aclose`."""
        links, self._links = list(self._links.values()), {}
        await asyncio.gather(*(link.aclose() for link in links))

    def _made(self, key: LinkKey, name: str) -> tuple[Link, Link | None]:
        """A new link for `key`, and the one it closes to stay within `most`."""
        self._links = {held: link for held, link in self._links.items() if not link.closed}
        evicted = None
        if len(self._links) >= self._most:
            idle = [link for link in self._links.values() if not link.busy]
            if not idle:
                raise LinkDownError("not_reachable")
            evicted = min(idle, key=lambda link: link.used_at)
            del self._links[evicted.key]
        link = Link(
            key,
            name=name,
            clients=self._clients,
            clock=self._clock,
            sleep=self._sleep,
            idle_s=self._idle_s,
            on_connect=self._checked,
        )
        self._links[key] = link
        return link, evicted

    def _checked(self, link: Link) -> None:
        """The names check (the module's docstring), at each connect of `link`."""
        live = set(link.tools)
        for server in self._kept.get(link.key, ()):
            for remote in server.tools:
                if remote not in live:
                    log.warning(
                        "mcp_tool_gone",
                        agent_id=server.agent_id,
                        server_key=server.key,
                        remote_name=remote,
                    )

    async def _key(self, server: ServerRef) -> LinkKey:
        token = await self._tokens.token_for(server.agent_id, server.key, server.address)
        return LinkKey(server.address, token)


def _named(server: ServerRef) -> str:
    """The owner task's name of a link opened for `server`."""
    return TASK_NAME.format(agent_id=server.agent_id, server_key=server.key)
