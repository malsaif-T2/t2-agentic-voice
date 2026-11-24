"""The loopback test server and its faults (plan 012's G4), ported from the friend's repository's
fake server over real HTTP (`tests/fakeserver/server.py`, `script.py` and `app.py`): any ASGI app
served in the test's own process, and in front of a real `mcp` 2.3 app the faults a link to an
MCP server meets (faults.py, whose names this module gives too), each fault's `MCPError` code
pinned by test_loopback.py.

- **`running(app, *, port=0)`** serves `app` with uvicorn on a socket bound to 127.0.0.1 before
  the server starts (port 0: one the system picks; a port given: a restart on the same one), in a
  thread, its lifespan run (2.3's session manager's `run()` needs it), on a selector event loop
  (D-029), every wait bounded (`START_S`, `STOP_S`), each start timed (`Served.started_s`, kept in
  `STARTS` for the suite's p50 and p95; theirs starts a child Python per server and waits with no
  deadline). `Served.stop()` stops it at any point: the server dies, the seventh fault, and a
  start on the same port is the restart.
- **`elsewhere()`** is another origin that records alone, to show that nothing reached it.
- **`minimal()`** is a minimal 2.3 app: one tool, `echo`, answering its text, each run kept by
  its call's request id (`Minimal.ran`); DNS-rebinding protection on for `allowed_hosts` when
  they are given, as 2.3 checks a Host header (exactly, or `host:*` for any port).
"""

from __future__ import annotations

import contextlib
import socket
import sys
import threading
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Final

import uvicorn

from tests.agent_lab.mcp.faults import (
    App,
    Delay,
    DropAfter,
    Fault,
    Loopback,
    Receive,
    Received,
    Redirect,
    Refuse,
    Scope,
    Send,
    SessionForm,
    SessionGone,
    StartsAfter,
)

__all__ = [
    "HOST",
    "STARTS",
    "START_S",
    "STOP_S",
    "Delay",
    "DropAfter",
    "Fault",
    "Loopback",
    "Minimal",
    "Received",
    "Redirect",
    "Refuse",
    "Served",
    "SessionForm",
    "SessionGone",
    "StartsAfter",
    "elsewhere",
    "minimal",
    "running",
]

HOST: Final = "127.0.0.1"
START_S: Final = 5.0
STOP_S: Final = 5.0
# Each start's seconds, from `running()` to the server listening, over the suite.
STARTS: list[float] = []
_SELECTOR_LOOP: Final = "asyncio:SelectorEventLoop"


@dataclass
class Served:
    """A server `running()` started: its address (`url`, with no trailing slash), its port, and
    the seconds its start took."""

    url: str
    port: int
    started_s: float
    _server: uvicorn.Server
    _thread: threading.Thread

    def stop(self) -> None:
        """Stop the server, within `STOP_S`; a second stop does nothing."""
        self._server.should_exit = True
        self._thread.join(STOP_S)
        if self._thread.is_alive():
            raise RuntimeError(f"the loopback server did not stop within {STOP_S:g} s")


@contextlib.contextmanager
def running(app: App, *, port: int = 0) -> Iterator[Served]:
    """`app` served on 127.0.0.1 (the module's docstring), stopped at the block's end."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform != "win32":
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind((HOST, port))
    bound = listener.getsockname()[1]
    config = uvicorn.Config(
        app,
        log_level="critical",
        log_config=None,
        access_log=False,
        lifespan="on",
        loop=_SELECTOR_LOOP,
        timeout_graceful_shutdown=1,
    )
    server = uvicorn.Server(config)
    began = time.perf_counter()
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [listener]}, name=f"loopback {bound}", daemon=True
    )
    thread.start()
    while not server.started:
        if not thread.is_alive() or time.perf_counter() - began > START_S:
            server.should_exit = True
            thread.join(STOP_S)
            listener.close()
            raise RuntimeError(f"the loopback server did not start within {START_S:g} s")
        time.sleep(0.005)
    served = Served(f"http://{HOST}:{bound}", bound, time.perf_counter() - began, server, thread)
    STARTS.append(served.started_s)
    try:
        yield served
    finally:
        served.stop()
        listener.close()


async def _records_alone(scope: Scope, receive: Receive, send: Send) -> None:
    if scope["type"] == "lifespan":
        while (await receive())["type"] != "lifespan.shutdown":
            await send({"type": "lifespan.startup.complete"})
        await send({"type": "lifespan.shutdown.complete"})
        return
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"{}"})


@contextlib.contextmanager
def elsewhere() -> Iterator[tuple[Served, Loopback]]:
    """Another origin, which records every request and answers `{}`."""
    recorder = Loopback(_records_alone)
    with running(recorder) as served:
        yield served, recorder


@dataclass
class Minimal:
    """A minimal 2.3 app (the module's docstring): `app`, and each run of its tool, by the
    request id of the call."""

    app: App
    ran: list[object]


def minimal(*, allowed_hosts: Sequence[str] = ()) -> Minimal:
    """A new minimal app; 2.3's session manager runs once, so a restart takes a new one."""
    import mcp.types as types
    from mcp.server.lowlevel.server import Server
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
    from mcp.server.transport_security import TransportSecuritySettings

    ran: list[object] = []
    echo = types.Tool(
        name="echo",
        description="Answer the text given.",
        input_schema={"type": "object", "properties": {"text": {"type": "string"}}},
    )

    async def list_tools(context: Any, params: Any) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[echo])

    async def call_tool(context: Any, params: Any) -> types.CallToolResult:
        ran.append(context.request_id)
        text = str((params.arguments or {}).get("text", ""))
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)])

    guarded = TransportSecuritySettings(allowed_hosts=list(allowed_hosts))
    manager = StreamableHTTPSessionManager(
        app=Server("loopback", on_list_tools=list_tools, on_call_tool=call_tool),
        security_settings=guarded if allowed_hosts else None,
    )

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "lifespan":
            await manager.handle_request(scope, receive, send)
            return
        async with contextlib.AsyncExitStack() as stack:
            while True:
                message = await receive()
                if message["type"] == "lifespan.startup":
                    await stack.enter_async_context(manager.run())
                    await send({"type": "lifespan.startup.complete"})
                elif message["type"] == "lifespan.shutdown":
                    break
        await send({"type": "lifespan.shutdown.complete"})

    return Minimal(app=app, ran=ran)
