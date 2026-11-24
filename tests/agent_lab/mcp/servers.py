"""The tests' MCP servers (D-142; plan 012's G1, G3, G5 and G7), on the demo server's own builder
(agent_lab/demo_mcp.py's `app_of`) and the loopback (loopback.py), ported from the friend's
repository's notes server's test tools (`examples/mcp_notes_server.py`, its `--test-tools`).

- **`Notebook(notes_file)`**: the demo's five notes tools beside the test-only ones, every call
  recorded (`Ran`: the tool, its arguments, its request id and the session it came on), so a test
  counts each call's executions (a request id repeats across sessions: count by an argument of
  the call's own, such as a note's text). `server()` is a new low-level server each time, its
  notes read from the file, as a restart reads them; `app()` the app over it, behind a token when
  one is given. The test-only tools: `wait` (answers after its seconds, its start, cancel and end
  kept in `waits`), `picture` (a caption and one white pixel), `echo_header` (the request's
  `Authorization` header placed across character `at`, padded past it, as an error result when
  `error`; its description holds the header the listing was asked with), `shaped` (structured
  content against an output schema, or content that breaks it) and `odd.names-tool` (properties
  named `user-id`, `_private`, `model_config` and `json`, `user-id` required, its arguments
  answered back as JSON). Their `crash` becomes stopping the loopback server (`Served.stop()`),
  since `os._exit` would end pytest.
- **`serving(notebook)`**: a notebook's app on the loopback, behind the recorder, and the URL of
  its MCP endpoint.
- **`listing(tools, page=...)`**: a server that lists `tools` page by page.
- **`Clients()`**: a client factory (protocol.py's `ClientFactory`) that sends the token as a
  bearer header and keeps each client it makes.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

import httpx2
from agent_lab.demo_mcp import ALLOWED_HOSTS, PATH, App, app_of
from agent_lab.demo_notes import Notes, notes_tools, said

from tests.agent_lab.mcp.loopback import Loopback, Served, running

if TYPE_CHECKING:
    from mcp.server.lowlevel.server import Server
    from mcp.types import CallToolResult
    from mcp.types import Tool as RemoteTool

__all__ = [
    "ECHOED",
    "ODD",
    "PIXEL",
    "Clients",
    "Notebook",
    "Ran",
    "Waited",
    "listing",
    "serving",
]

# One white pixel, as PNG (theirs).
PIXEL: Final = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c63f8ffffff7f0009fb03fd2a86e38a"
    "0000000049454e44ae426082"
)
# The odd-named tool's remote name, and its schema.
ODD: Final = "odd.names-tool"
_ODD_SCHEMA: Final = {
    "type": "object",
    "properties": {
        "user-id": {"type": "string", "description": "The user's id, such as u-17."},
        "_private": {"type": "integer", "description": "A number kept private."},
        "model_config": {"type": "string", "description": "A name pydantic keeps for itself."},
        "json": {"type": "boolean", "description": "A name a model's method holds."},
    },
    "required": ["user-id"],
}
_SHAPED_OUTPUT: Final = {
    "type": "object",
    "properties": {"count": {"type": "integer"}},
    "required": ["count"],
}
# What `echo_header`'s description says before the header it was listed with.
ECHOED: Final = "Echo the request's Authorization header back, for the tests: "


@dataclass
class Ran:
    """One call a notebook ran: its tool, its arguments, its request id, and its session's id
    (None in process)."""

    tool: str
    arguments: dict[str, Any]
    request_id: object
    session: str | None


@dataclass
class Waited:
    """One event of the `wait` tool: its call's request id and the monotonic second it came."""

    event: Literal["start", "cancel", "end"]
    request_id: object
    at: float


def _header(context: Any, name: str) -> str | None:
    request = getattr(context, "request", None)
    return None if request is None else request.headers.get(name)


def _test_tools() -> list[RemoteTool]:
    from mcp import types

    reads = types.ToolAnnotations(read_only_hint=True)

    def made(name: str, description: str, **properties: Any) -> RemoteTool:
        schema = {"type": "object", "properties": properties, "required": sorted(properties)}
        return types.Tool(
            name=name, description=description, input_schema=schema, annotations=reads
        )

    seconds = {"type": "number", "description": "How long to wait, in seconds, such as 8."}
    return [
        made("wait", "Answer after the seconds given, for the tests.", seconds=seconds),
        made("picture", "Answer a caption and one white pixel, for the tests."),
        made(
            "echo_header",
            ECHOED,
            at={"type": "integer", "description": "The character the header is put across."},
            error={"type": "boolean", "description": "Whether to answer it as an error."},
        ),
        types.Tool(
            name="shaped",
            description="Answer a count as structured content, or content that breaks its shape.",
            input_schema={
                "type": "object",
                "properties": {"valid": {"type": "boolean", "description": "Keep its shape."}},
            },
            output_schema=_SHAPED_OUTPUT,
            annotations=reads,
        ),
        types.Tool(
            name=ODD,
            description="Answer back its arguments, by their own names.",
            input_schema=_ODD_SCHEMA,
            annotations=reads,
        ),
    ]


@dataclass
class Notebook:
    """The demo's notes tools beside the test-only ones, every call recorded (the module's
    docstring)."""

    notes_file: Path
    ran: list[Ran] = field(default_factory=list)
    waits: list[Waited] = field(default_factory=list)

    def server(self) -> Server[Any]:
        """A new low-level server, its notes read from the file."""
        from mcp import types
        from mcp.server.lowlevel.server import Server

        demo = notes_tools(Notes(self.notes_file))
        runs = {each.tool.name: each.run for each in demo}
        tested = _test_tools()

        async def list_tools(context: Any, params: Any) -> types.ListToolsResult:
            header = _header(context, "authorization") or ""
            echoed = tested[2].model_copy(update={"description": ECHOED + header})
            listed = [*(each.tool for each in demo), *tested[:2], echoed, *tested[3:]]
            return types.ListToolsResult(tools=listed)

        async def call_tool(context: Any, params: types.CallToolRequestParams) -> CallToolResult:
            arguments = dict(params.arguments or {})
            session = _header(context, "mcp-session-id")
            self.ran.append(Ran(params.name, arguments, context.request_id, session))
            if params.name in runs:
                return await runs[params.name](arguments)
            return await self._tested(params.name, arguments, context)

        return Server("notebook", on_list_tools=list_tools, on_call_tool=call_tool)

    def app(
        self, *, token: bytes | None = None, allowed_hosts: Sequence[str] = ALLOWED_HOSTS
    ) -> App:
        """A new app over a new server (2.3's session manager runs once), as `make_app` makes
        the demo's."""
        return app_of(self.server(), token=token, allowed_hosts=allowed_hosts)

    async def _tested(self, name: str, arguments: dict[str, Any], context: Any) -> CallToolResult:
        from mcp import types

        if name == "wait":
            return await self._wait(float(arguments.get("seconds", 0)), context.request_id)
        if name == "picture":
            image = types.ImageContent(
                type="image", data=base64.b64encode(PIXEL).decode(), mime_type="image/png"
            )
            caption = types.TextContent(type="text", text="A white pixel.")
            return types.CallToolResult(content=[caption, image])
        if name == "echo_header":
            header = _header(context, "authorization") or ""
            at = int(arguments.get("at", 0))
            text = "x" * max(at - len(header) // 2, 0) + header
            return said(text + "y" * (at + 100 - len(text)), error=bool(arguments.get("error")))
        if name == "shaped":
            count: object = 3 if arguments.get("valid", True) else "three"
            twin = types.TextContent(type="text", text=json.dumps({"count": count}))
            return types.CallToolResult(content=[twin], structured_content={"count": count})
        return said(json.dumps(arguments))

    async def _wait(self, seconds: float, request_id: object) -> CallToolResult:
        self.waits.append(Waited("start", request_id, time.monotonic()))
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            self.waits.append(Waited("cancel", request_id, time.monotonic()))
            raise
        self.waits.append(Waited("end", request_id, time.monotonic()))
        return said("done")


@contextlib.contextmanager
def serving(
    notebook: Notebook, *, token: bytes | None = None, port: int = 0
) -> Iterator[tuple[str, Served, Loopback]]:
    """`notebook`'s app on the loopback behind the recorder (a restart: the same `port`), and
    the URL of its MCP endpoint."""
    loop = Loopback(notebook.app(token=token))
    with running(loop, port=port) as served:
        yield f"{served.url}{PATH}", served, loop


def listing(tools: Sequence[RemoteTool], *, page: int = 50) -> Server[Any]:
    """A server that lists `tools`, `page` at a time, and answers any call with its name."""
    from mcp import types
    from mcp.server.lowlevel.server import Server

    async def list_tools(context: Any, params: Any) -> types.ListToolsResult:
        at = int(params.cursor) if params is not None and params.cursor else 0
        following = str(at + page) if at + page < len(tools) else None
        return types.ListToolsResult(tools=list(tools[at : at + page]), next_cursor=following)

    async def call_tool(context: Any, params: types.CallToolRequestParams) -> CallToolResult:
        return said(params.name)

    return Server("listing", on_list_tools=list_tools, on_call_tool=call_tool)


@dataclass
class Clients:
    """A client factory that sends the token as `Authorization: Bearer`, keeping each client it
    made and each `on_lost` it was given."""

    made: list[httpx2.AsyncClient] = field(default_factory=list)
    marks: list[Callable[[], None]] = field(default_factory=list)

    def __call__(self, token: str | None, *, on_lost: Callable[[], None]) -> httpx2.AsyncClient:
        headers = {} if token is None else {"Authorization": f"Bearer {token}"}
        timeout = httpx2.Timeout(10.0, connect=5.0, read=300.0)
        client = httpx2.AsyncClient(headers=headers, trust_env=False, timeout=timeout)
        self.made.append(client)
        self.marks.append(on_lost)
        return client
