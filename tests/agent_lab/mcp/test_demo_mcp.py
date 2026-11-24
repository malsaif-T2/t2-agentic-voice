"""Agent Lab's demo MCP server (agent_lab/demo_mcp.py and demo_notes.py, D-142; plan 012's G7):
its five tools and their annotations in process; 3 of 3 notes read back after a restart on the
loopback, the file written whole; `BearerOnly`'s five headers (none, a wrong token, the right
token, one holding a non-ASCII character, two of them) answered 401, 401, 200, 401 and 401,
never 500; DNS-rebinding protection (a foreign Host refused 421, 127.0.0.1 and localhost on the
port answered); a path other than its own 404; and its command, which serves on uvicorn with the
token from its file, never printed, and stops with 2 when the token file or the notes file
cannot be read."""

from __future__ import annotations

import ast
import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Final

import httpx2
import pytest
import uvicorn
from agent_lab import demo_mcp, demo_notes
from agent_lab.demo_mcp import PATH, BearerOnly, make_app, server_of
from agent_lab.demo_notes import TOOLS, Notes, notes_tools
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tests.agent_lab.mcp.loopback import running
from tests.agent_lab.mcp_drafts import TOKEN
from tests.leaks import holding, shown

BOUND_S: Final = 20.0
_INITIALIZE: Final = (
    b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18",'
    b'"capabilities":{},"clientInfo":{"name":"test","version":"1"}}}'
)
_SENT: Final = [
    (b"content-type", b"application/json"),
    (b"accept", b"application/json, text/event-stream"),
]


def _text(result: Any) -> str:
    block: Any = result.content[0]
    return str(block.text)


def _in_process[T](notes_file: Path, work: Callable[[Client], Awaitable[T]]) -> T:
    async def run() -> T:
        async with asyncio.timeout(BOUND_S):
            async with Client(server_of(notes_tools(Notes(notes_file))), cache=None) as client:
                return await work(client)

    return asyncio.run(run())


def _over_http[T](url: str, work: Callable[[Client], Awaitable[T]], token: str | None = None) -> T:
    async def run() -> T:
        headers = {} if token is None else {"Authorization": f"Bearer {token}"}
        http = httpx2.AsyncClient(headers=headers, trust_env=False, timeout=10.0)
        transport = streamable_http_client(f"{url}{PATH}", http_client=http)
        async with (
            asyncio.timeout(BOUND_S),
            http,
            Client(transport, mode="legacy", cache=None) as c,
        ):
            return await work(c)

    return asyncio.run(run())


def test_the_five_tools_and_their_annotations(tmp_path: Path) -> None:
    async def listed(client: Client) -> dict[str, tuple[bool | None, bool | None]]:
        tools = (await client.list_tools()).tools
        return {
            tool.name: (tool.annotations.read_only_hint, tool.annotations.destructive_hint)
            for tool in tools
            if tool.annotations is not None
        }

    assert _in_process(tmp_path / "notes.json", listed) == {
        "list_notes": (True, None),
        "read_note": (True, None),
        "slow_lookup": (True, None),
        "add_note": (False, False),
        "delete_note": (False, True),
    }
    assert tuple(each.tool.name for each in notes_tools(Notes(tmp_path / "x.json"))) == TOOLS


def test_the_notes_tools_answer_in_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(demo_notes, "SLOW_S", 0.01)
    notes_file = tmp_path / "kept" / "notes.json"

    async def used(client: Client) -> list[tuple[str, bool]]:
        calls: list[tuple[str, dict[str, Any]]] = [
            ("list_notes", {}),
            ("add_note", {"text": " buy milk "}),
            ("add_note", {"text": "call Sara"}),
            ("read_note", {"number": 2}),
            ("slow_lookup", {"words": "MILK"}),
            ("delete_note", {"number": 1}),
            ("list_notes", {}),
            ("read_note", {"number": 5}),
            ("delete_note", {"number": 0}),
            ("add_note", {"text": "   "}),
            ("add_note", {}),
            ("slow_lookup", {"words": "bread"}),
            ("no_such_tool", {}),
        ]
        answered = [await client.call_tool(name, arguments) for name, arguments in calls]
        return [(_text(result), result.is_error) for result in answered]

    assert _in_process(notes_file, used) == [
        ("There are no notes yet.", False),
        ("Saved note 1.", False),
        ("Saved note 2.", False),
        ("Note 2: call Sara", False),
        ("1. buy milk", False),
        ("Deleted note 1.", False),
        ("1. call Sara", False),
        ("There is no note with that number.", True),
        ("There is no note with that number.", True),
        ("add_note takes the note's text, up to 2,000 characters.", True),
        ("add_note takes the note's text, up to 2,000 characters.", True),
        ("No note mentions that.", False),
        ("There is no tool by that name.", True),
    ]
    assert json.loads(notes_file.read_text(encoding="utf-8")) == {"notes": ["call Sara"]}
    assert [path.name for path in notes_file.parent.iterdir()] == ["notes.json"]


def test_three_notes_are_read_back_after_a_restart(tmp_path: Path) -> None:
    notes_file = tmp_path / "notes.json"
    written = ["buy milk", "call Sara", "book the dentist"]

    async def add(client: Client) -> list[str]:
        return [_text(await client.call_tool("add_note", {"text": text})) for text in written]

    async def read(client: Client) -> str:
        return _text(await client.call_tool("list_notes", {}))

    with running(make_app(notes_file=notes_file, token=None)) as served:
        assert _over_http(served.url, add) == ["Saved note 1.", "Saved note 2.", "Saved note 3."]
    with running(make_app(notes_file=notes_file, token=None), port=served.port) as restarted:
        listed = _over_http(restarted.url, read)
    assert listed == "1. buy milk\n2. call Sara\n3. book the dentist"
    assert sum(text in listed for text in written) == 3


def _status(url: str, headers: list[tuple[bytes, bytes]], *, host: str | None = None) -> int:
    sent = [*_SENT, *headers] + ([] if host is None else [(b"host", host.encode())])
    with httpx2.Client(trust_env=False, timeout=10.0) as http:
        return http.post(f"{url}{PATH}", headers=sent, content=_INITIALIZE).status_code


def test_the_token_is_checked_byte_for_byte_and_never_answers_500(tmp_path: Path) -> None:
    right = b"Bearer " + TOKEN.encode()
    cases = {
        "none": [],
        "wrong": [(b"authorization", b"Bearer not-the-token")],
        "right": [(b"authorization", right)],
        "non_ascii": [(b"authorization", "Bearer tök-ën".encode())],
        "two": [(b"authorization", right), (b"authorization", right)],
    }
    app = make_app(notes_file=tmp_path / "notes.json", token=TOKEN.encode())
    with running(app) as served:
        answered = {name: _status(served.url, headers) for name, headers in cases.items()}
        scheme = _status(served.url, [(b"authorization", b"bearer " + TOKEN.encode())])
    assert answered == {"none": 401, "wrong": 401, "right": 200, "non_ascii": 401, "two": 401}
    assert scheme == 200  # HTTP auth schemes are case-insensitive (RFC 7235)


def test_bearer_only_answers_401_with_no_header_at_all() -> None:
    sent: list[dict[str, Any]] = []
    reached: list[str] = []

    async def inner(scope: Any, receive: Any, send: Any) -> None:
        reached.append(scope["type"])

    async def send(message: Any) -> None:
        sent.append(message)

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b""}

    guarded = BearerOnly(inner, b"t")
    asyncio.run(
        guarded({"type": "http", "headers": [(b"Authorization", b"Bearer t\xff")]}, receive, send)
    )
    asyncio.run(guarded({"type": "lifespan"}, receive, send))
    assert sent[0]["status"] == 401 and reached == ["lifespan"]


def test_a_foreign_host_is_refused_and_the_loopbacks_answered(tmp_path: Path) -> None:
    with running(make_app(notes_file=tmp_path / "notes.json", token=None)) as served:
        hosts = {
            name: _status(served.url, [], host=f"{name}:{served.port}")
            for name in ("127.0.0.1", "localhost", "evil.example", "127.0.0.1.evil.example")
        }
        other_path = httpx2.post(f"{served.url}/other", content=b"{}", trust_env=False)
    assert hosts == {
        "127.0.0.1": 200,
        "localhost": 200,
        "evil.example": 421,
        "127.0.0.1.evil.example": 421,
    }
    assert other_path.status_code == 404


def test_the_notes_modules_import_no_mcp_at_their_top() -> None:
    for module in (demo_mcp, demo_notes):
        tree = ast.parse(Path(str(module.__file__)).read_text(encoding="utf-8"))
        held = [
            alias.name if isinstance(node, ast.Import) else node.module
            for node in tree.body
            if isinstance(node, ast.Import | ast.ImportFrom)
            for alias in node.names
        ]
        assert not [name for name in held if name and name.split(".")[0] == "mcp"]


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> list[uvicorn.Config]:
    """Each config `uvicorn.Server.run` was asked to serve, none served."""
    configs: list[uvicorn.Config] = []
    monkeypatch.setattr(
        uvicorn.Server, "run", lambda self, sockets=None: configs.append(self.config)
    )
    return configs


def test_the_command_serves_with_the_token_from_its_file_never_printed(
    tmp_path: Path,
    served: list[uvicorn.Config],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    token_file = tmp_path / "token.txt"
    token_file.write_text(f"  {TOKEN}\n", encoding="utf-8")
    notes = tmp_path / "notes.json"
    argv = ["--port", "7999", "--notes-file", str(notes), "--token-file", str(token_file)]
    assert demo_mcp.main(argv) == 0
    assert demo_mcp.main(["--notes-file", str(notes), "--host", "192.168.1.5"]) == 0
    config, other = served
    assert (config.host, config.port, config.lifespan) == ("127.0.0.1", 7999, "on")
    assert config.log_config is None and config.access_log is False
    assert isinstance(config.app, BearerOnly) and config.loop == "asyncio:SelectorEventLoop"
    assert not isinstance(other.app, BearerOnly) and other.host == "192.168.1.5"
    monkeypatch.undo()  # uvicorn serves again, for the loopback
    with running(config.app) as live:
        assert _status(live.url, [(b"authorization", f"Bearer {TOKEN}".encode())]) == 200
        assert _status(live.url, []) == 401
    assert holding(TOKEN, shown(caplog=caplog, capsys=capsys)) == []


def test_the_command_stops_when_its_files_cannot_be_read(
    tmp_path: Path, served: list[uvicorn.Config], capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty.txt"
    empty.write_text(" \n", encoding="utf-8")
    broken = tmp_path / "broken.json"
    broken.write_text('{"notes": "not a list"}', encoding="utf-8")
    assert demo_mcp.main(["--token-file", str(empty), "--notes-file", str(broken)]) == 2
    assert demo_mcp.main(["--token-file", str(tmp_path / "missing.txt")]) == 2
    assert demo_mcp.main(["--notes-file", str(broken)]) == 2
    assert served == []
    printed = capsys.readouterr().out
    assert printed.count("demo_mcp_not_started") == 3
    assert "missing or empty" in printed and "not one this server wrote" in printed
