"""Agent Lab's demo MCP server (D-142): notes tools to try an MCP tool, a token and a write with no
outside service, `uv run --offline poe lab-mcp` on 127.0.0.1:7864, at `ADDRESS`. To be ported
from the friend's repository (`examples/mcp_notes_server.py`, its notes tools and its token
wrapper).

- **Its server** is `mcp` 2.3's low-level `Server(name, on_list_tools=..., on_call_tool=...)`
  under its `StreamableHTTPSessionManager`, whose `run()` is entered in the app's lifespan; never
  `MCPServer`, whose constructor calls `logging.basicConfig` on the root logger, and never
  `mcp.server.fastmcp`, which raises on import in 2.x. DNS-rebinding protection is on, for
  `ALLOWED_HOSTS`: 127.0.0.1 and localhost on any port (2.3's `host:*`), so `--port` and the tests'
  servers on a port the system picks are answered, and a host by any other name is refused 421.
  `make_app` takes them as `allowed_hosts`; `main` gives it `hosts_for(<its --host>)`, which adds
  a `--host` other than the loopback's on any port. `mcp` is imported when the app is made, never
  at the module's top, so `--help` stays fast.
- **Its tools** (`TOOLS`), with their annotations: `list_notes` and `read_note` read;
  `slow_lookup` reads and answers after `SLOW_S`, so a try hears the silence after the working
  line; `add_note` and `delete_note` change things.
- **Its notes** are kept in a small JSON file (`--notes-file`), read at start and written whole
  with `os.replace`, so a note added before a restart is still there after it.
- **Its token** is read from a file the owner names (`--token-file`) and never printed, checked
  by `BearerOnly`, which compares bytes taken from the raw scope headers with
  `secrets.compare_digest`, so no header (none, a wrong one, one holding a non-ASCII character,
  two of them) is answered 500, only 401.

One builder (`make_app`) makes the app, which the tests' servers reuse.
"""

from __future__ import annotations

import argparse
from collections.abc import Awaitable, Callable, MutableMapping, Sequence
from pathlib import Path
from typing import Any, Final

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
    "hosts_for",
    "main",
    "make_app",
]

HOST: Final = "127.0.0.1"
PORT: Final = 7864
PATH: Final = "/mcp"
ADDRESS: Final = f"http://{HOST}:{PORT}{PATH}"
ALLOWED_HOSTS: Final = (f"{HOST}:*", "localhost:*")
TOOLS: Final = ("list_notes", "read_note", "slow_lookup", "add_note", "delete_note")
SLOW_S: Final = 8.0
# Where the notes are kept unless `--notes-file` names a file, under the working folder.
NOTES_FILE: Final = Path("var") / "agent-lab-demo" / "notes.json"
_UNBUILT: Final = "Not built yet, with Agent Lab's MCP tools (D-142): "

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
# An ASGI application.
App = Callable[[Scope, Receive, Send], Awaitable[None]]


class BearerOnly:
    """`app` behind a bearer token (the module's docstring): 401 for any request whose one
    `Authorization` header is not `Bearer <token>`, byte for byte."""

    def __init__(self, app: App, token: bytes) -> None:
        self._app, self._token = app, token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        raise NotImplementedError(_UNBUILT + "BearerOnly")


def hosts_for(host: str) -> tuple[str, ...]:
    """The Host headers the demo server takes when bound to `host`: `ALLOWED_HOSTS`, with `host`
    on any port beside them when it is not the loopback's."""
    return ALLOWED_HOSTS if host in (HOST, "localhost") else (*ALLOWED_HOSTS, f"{host}:*")


def make_app(
    *, notes_file: Path, token: bytes | None, allowed_hosts: Sequence[str] = ALLOWED_HOSTS
) -> App:
    """The demo server's app (the module's docstring), its notes in `notes_file`, behind
    `token` when one is given, DNS-rebinding protection on for `allowed_hosts`."""
    raise NotImplementedError(_UNBUILT + "make_app")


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
    """`python -m agent_lab.demo_mcp`: serve the demo server until the process is stopped."""
    _parser().parse_args(argv)
    raise NotImplementedError(_UNBUILT + "main")


if __name__ == "__main__":
    raise SystemExit(main())
