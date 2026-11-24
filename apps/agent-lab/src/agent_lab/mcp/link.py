"""One link to an MCP server (D-142; pool.py's `Links` holds them, and gives this module's `Link`
as its own), ported from the friend's repository (`src/voice_agent/tools/mcp.py`: its
`McpConnection`, `_level` and `_cause`), with the lost-session recovery of ours (protocol.py's
rule); each connect's session is session.py's.

- **Its owner task** (named `name`, protocol.py's `TASK_NAME`) alone opens, holds and closes its
  session, since a session is closed in the task that opened it: in an `AsyncExitStack`, the
  client `clients` makes (its token as a bearer header, its hook marking the session lost), then
  `Client(streamable_http_client(address, http_client=...), mode="legacy", cache=None)`, its
  `initialize` and the paged `list_tools` (at most `MOST_TOOLS`) within `START_BOUND_S`. A
  session that ends is never sent a DELETE (`terminate_on_close` off): a lost one is unknown to
  its server, a dead server would hold the close for a connect's timeout, and the server ends an
  unused session itself. Every exception of the owner's, the transport's own group among them,
  is retrieved and read by its kind alone.
- **Its connects**: one that fails is tried again after `backoff_s` (1, 2, 4, then every 5 s, on
  `sleep`); a session that ended (lost, or its connection closed) is opened again at once, since
  only a failed connect waits. Unused for `idle_s` (on `clock`, its waits on `sleep`), the link
  closes; `on_connect` is told of each connect (the pool's names check).
- **Each call** (`call`) runs in the caller's task on the owner's session, never shielded or
  queued to the owner, so a cancelled read is cancelled on the server too, within
  `asyncio.timeout` of its bound and the SDK's `read_timeout_seconds` `SDK_UNDER_S` under what is
  left; with no session, a `LinkDownError` at once. A session the server lost is ended, reopened
  at once and the call sent once more within its bound; a second lost session is the tool
  failing. `CONNECTION_CLOSED` ends the session too (the transport is dead after it); any other
  failure is read by its code (results.py), a -32600 with no lost mark never sent again.
- **Logs**: a failure by the link's name (its agent's id and its server's key, never the address
  or a header), its kind and its code, the first in a row a warning and the rest at DEBUG.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any, Literal

from pydantic import JsonValue
from t2_agentic_voice import get_logger

from agent_lab.mcp.protocol import (
    IDLE_S,
    SDK_UNDER_S,
    START_BOUND_S,
    ClientFactory,
    Clock,
    EndUnknownError,
    LinkDownError,
    LinkKey,
    LinkState,
    McpCallError,
    Sleep,
    ToolFailedError,
    backoff_s,
)
from agent_lab.mcp.results import answer_of, code_of, outcome_of
from agent_lab.mcp.session import Session, first, listed

if TYPE_CHECKING:
    from mcp import Client
    from mcp.types import CallToolResult

__all__ = ["Link"]

log = get_logger(__name__)


class Link:
    """One link (the module's docstring): its owner task holds its session open."""

    def __init__(
        self,
        key: LinkKey,
        *,
        name: str,
        clients: ClientFactory,
        clock: Clock,
        sleep: Sleep,
        idle_s: float = IDLE_S,
        on_connect: Callable[[Link], None] | None = None,
    ) -> None:
        self.key, self.name = key, name
        self._clients, self._clock, self._sleep = clients, clock, sleep
        self._idle_s, self._on_connect = idle_s, on_connect
        self._owner: asyncio.Task[None] | None = None
        self._session: Session | None = None
        self._down: Literal["not_reachable", "needs_token"] = "not_reachable"
        self._tools: tuple[str, ...] = ()
        self._settled, self._settle = 0, asyncio.Event()
        self._calls, self._failures = 0, 0
        self.used_at = clock()
        self._closing = False

    @property
    def state(self) -> LinkState:
        """The link's state now."""
        return "connected" if self._session is not None else self._down

    @property
    def tools(self) -> tuple[str, ...]:
        """The remote names the server listed at its last connect."""
        return self._tools

    @property
    def closed(self) -> bool:
        """Whether the link was told to close, or closed itself after `idle_s` unused."""
        return self._closing or (self._owner is not None and self._owner.done())

    @property
    def busy(self) -> bool:
        """Whether a call is running on it."""
        return self._calls > 0

    async def start(self) -> None:
        """The owner task started (once) and its first connect awaited; a `LinkDownError` when
        the link is down. Each start counts as a use."""
        self.used_at = self._clock()
        if self._owner is None:
            self._owner = asyncio.create_task(self._run(), name=self.name)
        while self._settled == 0:
            await self._settle.wait()
        if self._session is None:
            raise LinkDownError(self._down)

    async def call(
        self, name: str, arguments: Mapping[str, JsonValue], *, bound_s: float
    ) -> JsonValue:
        """As `Pool.call` (protocol.py), on this link (the module's docstring)."""
        deadline = asyncio.get_running_loop().time() + bound_s
        session = self._session
        if session is None:
            ended: CallToolResult | McpCallError = LinkDownError(self._down)
        else:
            ended = await self._counted(session, name, dict(arguments), deadline)
        if isinstance(ended, McpCallError):
            self._failed(ended.kind, ended.code)
            raise ended
        self._failures = 0
        return answer_of(ended, token=self.key.token)

    async def aclose(self) -> None:
        """The owner task told to close its session, and awaited."""
        self._closing = True
        owner = self._owner
        if owner is None or owner.done():
            return
        owner.cancel()
        await asyncio.wait({owner})
        if not owner.cancelled():
            owner.result()  # a fault of the owner's own is raised, never lost

    async def _counted(
        self, session: Session, name: str, arguments: dict[str, Any], deadline: float
    ) -> CallToolResult | McpCallError:
        """The call within its bound, counted as running (the idle close waits for it)."""
        self._calls += 1
        self.used_at = self._clock()
        try:
            scope = asyncio.timeout_at(deadline)
            try:
                async with scope:
                    return await self._tried(session, name, arguments, deadline)
            except TimeoutError:
                if not scope.expired():
                    raise
            return EndUnknownError("timed_out")
        finally:
            self._calls -= 1
            self.used_at = self._clock()

    async def _tried(
        self, session: Session, name: str, arguments: dict[str, Any], deadline: float
    ) -> CallToolResult | McpCallError:
        """The call on `session` (on the next one when another call ended it), sent once more on
        the next session when the server lost this one, never twice (protocol.py's rule)."""
        lost = 0
        while True:
            if session.ended.is_set():
                renewed = await self._renewed(session)
                if renewed is None:
                    return LinkDownError(self._down)
                session = renewed
            answered = await self._sent(session, name, arguments, deadline)
            if not isinstance(answered, Exception):
                return answered
            if not session.lost:
                return self._outcome(session, answered)
            session.ended.set()
            lost += 1
            if lost == 2:
                return ToolFailedError("session_lost_again", code_of(answered))

    async def _sent(
        self, session: Session, name: str, arguments: dict[str, Any], deadline: float
    ) -> CallToolResult | Exception:
        """The tool's result, or what the SDK raised (its groups too), read by kind and code,
        never by its text."""
        read_s = deadline - asyncio.get_running_loop().time() - SDK_UNDER_S
        try:
            return await session.client.call_tool(
                name, arguments, read_timeout_seconds=max(read_s, 0.0)
            )
        except Exception as error:  # the call's end is read by kind and code alone
            return error

    def _outcome(self, session: Session, error: Exception) -> McpCallError:
        """A failed call's outcome: by its code, or any other failure an answer not given;
        `CONNECTION_CLOSED` ends the session, whose transport is dead after it."""
        outcome = outcome_of(error) or EndUnknownError("not_answered")
        if outcome.kind == "connection_closed":
            session.ended.set()
        return outcome

    async def _renewed(self, old: Session) -> Session | None:
        """The session the owner opens at once after `old` ended; None when that connect failed
        or the link closed."""
        while self._settled < old.number + 2:
            await self._settle.wait()
        current = self._session
        return None if current is None or current is old else current

    async def _run(self) -> None:
        """The owner task: a session opened and held, again and again, until the link closes."""
        failed = 0
        try:
            while not self._closing:
                if await self._held(Session(self._settled)):
                    failed = 0
                    continue
                failed += 1
                await self._sleep(backoff_s(failed))
                if self.used_at + self._idle_s <= self._clock() and not self.busy:
                    self._closing = True
        finally:
            self._session = None
            self._closing = True
            self._settled_now()

    async def _held(self, session: Session) -> bool:
        """`session` opened and held until it ends or the link idles; whether it opened. A
        failure is read by its kind alone, the transport's own group too."""
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client

        failure: BaseException | None = None
        try:
            async with contextlib.AsyncExitStack() as stack:
                http = self._clients(self.key.token, on_lost=session.mark_lost)
                http.event_hooks["response"].append(session.hear)
                await stack.enter_async_context(http)
                transport = streamable_http_client(
                    self.key.address, http_client=http, terminate_on_close=False
                )
                async with asyncio.timeout(START_BOUND_S):
                    made = Client(transport, mode="legacy", cache=None)
                    client = await stack.enter_async_context(made)
                    tools = await listed(client)
                self._opened(session, client, tools)
                try:
                    await self._quiet(session)
                finally:
                    self._session = None
        except Exception as error:  # the SDK's groups too: read by kind, never by text
            failure = error
        if not session.opened:
            self._down = "needs_token" if session.refused else "not_reachable"
            self._failed(self._down, code_of(failure))
            self._settled_now()
            return False
        if failure is not None:
            self._failed("connection_closed", code_of(failure))
        return True

    def _opened(self, session: Session, client: Client, tools: tuple[str, ...]) -> None:
        session.client, session.opened = client, True
        self._session, self._tools, self._down, self._failures = session, tools, "not_reachable", 0
        self._settled_now()
        if self._on_connect is not None:
            self._on_connect(self)

    async def _quiet(self, session: Session) -> None:
        """Until `session` must end, or the link has been unused `idle_s`, when it closes."""
        while not session.ended.is_set():
            left = self.used_at + self._idle_s - self._clock()
            if left <= 0 and not self.busy:
                self._closing = True
                return
            await first(session.ended.wait(), self._sleep(left if left > 0 else self._idle_s))

    def _settled_now(self) -> None:
        """One more connect settled (or the owner ended): its waiters woken."""
        self._settled += 1
        settle, self._settle = self._settle, asyncio.Event()
        settle.set()

    def _failed(self, kind: str, code: int | None) -> None:
        """A failure logged by its kind and code alone, the first in a row a warning."""
        said = log.warning if self._failures == 0 else log.debug
        said("mcp_link_failed", link=self.name, kind=kind, code=code)
        self._failures += 1
