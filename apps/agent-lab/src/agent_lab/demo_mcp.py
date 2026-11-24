"""Agent Lab's demo MCP server (D-142): notes tools to try an MCP tool, a token and a write with no
outside service, `uv run --offline poe lab-mcp` on 127.0.0.1:7864, at `ADDRESS`. Ported from the
friend's repository (`examples/mcp_notes_server.py`: its server over streamable HTTP and its
token wrapper `_RequireToken`); its notes and tools are demo_notes.py's.

- **Its server** is `mcp` 2.3's low-level `Server(name, on_list_tools=..., on_call_tool=...)`
  (`server_of`) under its `StreamableHTTPSessionManager`, whose `run()` is entered in the app's
  lifespan (`app_of`); never `MCPServer`, whose constructor calls `logging.basicConfig` on the root
  logger, and never `mcp.server.fastmcp`, which raises on import in 2.x. DNS-rebinding protection
  is on, for `ALLOWED_HOSTS`: 127.0.0.1 and localhost on any port (2.3's `host:*`), so `--port`
  and the tests' servers on a port the system picks are answered, and a host by any other name is
  refused 421. `make_app` takes them as `allowed_hosts`; `main` gives it `hosts_for(<its
  --host>)`, which adds a `--host` other than the loopback's on any port. `mcp` is imported when
  the app is made, never at the module's top, so `--help` stays fast.
- **Its tools** (`TOOLS`): `list_notes`, `read_note` and `slow_lookup` (after `SLOW_S`) read,
  `add_note` and `delete_note` change things; its notes are kept in a JSON file
  (`--notes-file`), so a note added before a restart is still there after it.
- **Its token** is read from a file the owner names (`--token-file`) and never printed, checked
  by `BearerOnly`, which compares bytes taken from the raw scope headers with
  `secrets.compare_digest` (theirs compared `str`, which raises on a header holding a non-ASCII
  character and so answered 500), so no header (none, a wrong one, one holding a non-ASCII
  character, two of them) is answered 500, only 401.

One builder (`app_of`) makes the app, which `make_app` and the tests' servers reuse, each with the
tools it offers (demo_notes.py's `Offered`).
"""

from __future__ import annotations

import argparse
import secrets
from collections.abc import Awaitable, Callable, MutableMapping, Sequence
from contextlib import AsyncExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic import ValidationError
from t2_agentic_voice import configure_logging, get_logger

from agent_lab.demo_notes import SLOW_S, TOOLS, Notes, Offered, notes_tools, said

if TYPE_CHECKING:
    from mcp.server.lowlevel.server import Server
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
    from mcp.types import CallToolResult

__all__ = [
    "ADDRESS",
    "ALLOWED_HOSTS",
    "HOST",
    "NOTES_FILE",
    "PATH",
    "PORT",
    "SLOW_S",
    "TOOLS",
    "BearerOnly",
    "app_of",
    "hosts_for",
    "main",
    "make_app",
    "server_of",
]

HOST: Final = "127.0.0.1"
PORT: Final = 7864
PATH: Final = "/mcp"
ADDRESS: Final = f"http://{HOST}:{PORT}{PATH}"
ALLOWED_HOSTS: Final = (f"{HOST}:*", "localhost:*")
# Where the notes are kept unless `--notes-file` names a file, under the working folder.
NOTES_FILE: Final = Path("var") / "agent-lab-demo" / "notes.json"
# A selector loop on every system (uvicorn's `module:attribute` form of a loop factory, D-029).
_SELECTOR_LOOP: Final = "asyncio:SelectorEventLoop"
_UNAUTHORIZED: Final = b'{"error":"unauthorized"}'
_NOT_FOUND: Final = b'{"error":"not found"}'

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
# An ASGI application.
App = Callable[[Scope, Receive, Send], Awaitable[None]]

log = get_logger(__name__)


def server_of(offered: Sequence[Offered], *, name: str = "agent-lab-demo") -> Server[Any]:
    """The low-level server that lists `offered` and answers their calls."""
    from mcp import types
    from mcp.server.lowlevel.server import Server

    listed = [each.tool for each in offered]
    runs = {each.tool.name: each.run for each in offered}

    async def list_tools(context: Any, params: Any) -> types.ListToolsResult:
        return types.ListToolsResult(tools=listed)

    async def call_tool(context: Any, params: types.CallToolRequestParams) -> CallToolResult:
        run = runs.get(params.name)
        if run is None:
            return said("There is no tool by that name.", error=True)
        return await run(params.arguments or {})

    return Server(name, on_list_tools=list_tools, on_call_tool=call_tool)


def app_of(
    server: Server[Any], *, token: bytes | None, allowed_hosts: Sequence[str] = ALLOWED_HOSTS
) -> App:
    """`server` as an ASGI app on `PATH` (the module's docstring), behind `token` when one is
    given; a new session manager each time, since 2.3's runs once."""
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
    from mcp.server.transport_security import TransportSecuritySettings

    guarded = TransportSecuritySettings(allowed_hosts=list(allowed_hosts))
    manager = StreamableHTTPSessionManager(app=server, security_settings=guarded)

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await _lifespan(manager, receive, send)
        elif scope["type"] == "http" and scope["path"].rstrip("/") != PATH:
            await _whole(send, 404, _NOT_FOUND)
        elif scope["type"] == "http":
            await manager.handle_request(scope, receive, send)

    return app if token is None else BearerOnly(app, token)


async def _lifespan(manager: StreamableHTTPSessionManager, receive: Receive, send: Send) -> None:
    """The session manager run from the app's start to its shutdown."""
    async with AsyncExitStack() as stack:
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                await stack.enter_async_context(manager.run())
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                break
    await send({"type": "lifespan.shutdown.complete"})


async def _whole(send: Send, status: int, body: bytes, *more: tuple[bytes, bytes]) -> None:
    headers = [(b"content-type", b"application/json"), *more]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class BearerOnly:
    """`app` behind a bearer token (the module's docstring): 401 for any request whose one
    `Authorization` header is not `Bearer <token>`, byte for byte (the scheme in any case)."""

    def __init__(self, app: App, token: bytes) -> None:
        self._app, self._token = app, token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not self._carries(scope["headers"]):
            await _whole(send, 401, _UNAUTHORIZED, (b"www-authenticate", b"Bearer"))
            return
        await self._app(scope, receive, send)

    def _carries(self, headers: Sequence[tuple[bytes, bytes]]) -> bool:
        given = [value for name, value in headers if name.lower() == b"authorization"]
        if len(given) != 1:
            return False
        scheme, token = given[0][:7], given[0][7:]
        return scheme.lower() == b"bearer " and secrets.compare_digest(token, self._token)


def hosts_for(host: str) -> tuple[str, ...]:
    """The Host headers the demo server takes when bound to `host`: `ALLOWED_HOSTS`, with `host`
    on any port beside them when it is not the loopback's."""
    return ALLOWED_HOSTS if host in (HOST, "localhost") else (*ALLOWED_HOSTS, f"{host}:*")


def make_app(
    *, notes_file: Path, token: bytes | None, allowed_hosts: Sequence[str] = ALLOWED_HOSTS
) -> App:
    """The demo server's app (the module's docstring), its notes in `notes_file`, behind
    `token` when one is given, DNS-rebinding protection on for `allowed_hosts`."""
    tools = notes_tools(Notes(notes_file))
    return app_of(server_of(tools), token=token, allowed_hosts=allowed_hosts)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m agent_lab.demo_mcp",
        description="Serve Agent Lab's demo MCP server: notes tools to try MCP tools, a token "
        "and a write with no outside service.",
    )
    parser.add_argument("--host", default=HOST, help=f"the address to bind (default {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"the port (default {PORT})")
    parser.add_argument(
        "--notes-file",
        type=Path,
        default=NOTES_FILE,
        help=f"the JSON file the notes are kept in (default {NOTES_FILE.as_posix()})",
    )
    parser.add_argument(
        "--token-file",
        type=Path,
        help="a file holding the bearer token the server asks for (none: no token asked)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """`python -m agent_lab.demo_mcp`: serve the demo server until the process is stopped; 2,
    with the reason logged, when its token file or its notes file cannot be read."""
    args = _parser().parse_args(argv)
    configure_logging(loggers=("agent_lab", "uvicorn"))
    token: bytes | None = None
    if args.token_file is not None:
        try:
            token = args.token_file.read_bytes().strip()
        except OSError:
            token = b""
        if not token:
            log.error("demo_mcp_not_started", reason="The token file is missing or empty.")
            return 2
    try:
        app = make_app(notes_file=args.notes_file, token=token, allowed_hosts=hosts_for(args.host))
    except (OSError, ValidationError):
        log.error("demo_mcp_not_started", reason="The notes file is not one this server wrote.")
        return 2
    import uvicorn

    config = uvicorn.Config(
        app,
        host=args.host,
        port=args.port,
        log_config=None,
        access_log=False,
        server_header=False,
        env_file=None,
        loop=_SELECTOR_LOOP,
        lifespan="on",
    )
    address = f"http://{args.host}:{args.port}{PATH}"
    log.info("demo_mcp_ready", address=address, token_asked=token is not None)
    uvicorn.Server(config).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
