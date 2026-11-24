"""The MCP tools' shapes, fixed before they are built (agent_lab/mcp/, agent_lab/demo_mcp.py,
D-142): no module imports `mcp` at its top, so `--help` stays fast (GP-17) and the SDK is
imported once in the lifespan; a call's bounds (15 s a read, 20 s a write, the SDK's read
timeout half a second under, the runner's one second over); the lost-session rule (a POST that
carried `mcp-session-id`, answered 404, whatever its body); the backoff of failed connects; the
SDK's codes Agent Lab restates, tied to its own (GP-20); the outcomes' kinds and words, which
hold nothing a server sent; a link's key never showing its token; the servers a saved agent
names; the demo server's command parsing `--help`, and its hosts, the loopback's on any port, as
2.3 checks them, a keyword of its app, with a `--host` of its own beside them; and each part not
built yet saying so."""

from __future__ import annotations

import ast
import asyncio
import inspect
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, get_args

import httpx2
import mcp.types
import pytest
from agent_lab import demo_mcp
from agent_lab.definition import McpTool
from agent_lab.definition_format import upgraded
from agent_lab.mcp import discover, names, pool, protocol, results, tools
from agent_lab.mcp.protocol import (
    EndUnknownError,
    LinkDownError,
    LinkKey,
    McpCallError,
    ServerRef,
    ToolFailedError,
    backoff_s,
    bounds,
    lost_session,
)
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tests.agent_lab.drafts import base, mock
from tests.agent_lab.mcp.loopback import minimal, running
from tests.agent_lab.mcp_drafts import TOKEN, remote, server

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "apps" / "agent-lab" / "src" / "agent_lab"
LAZY = [*sorted((SOURCE / "mcp").glob("*.py")), SOURCE / "demo_mcp.py"]


def _top_imports(path: Path) -> list[str]:
    """The modules `path` imports when it is imported: outside `if TYPE_CHECKING:` and every
    function."""
    found: list[str] = []
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.append(node.module)
    return found


@pytest.mark.parametrize("path", LAZY, ids=lambda path: path.name)
def test_no_module_imports_mcp_at_its_top(path: Path) -> None:
    held = [name for name in _top_imports(path) if name == "mcp" or name.startswith("mcp.")]
    assert held == []


def test_the_shapes_import_without_the_sdk() -> None:
    probe = (
        "import sys\n"
        "import agent_lab.demo_mcp, agent_lab.server\n"
        "from agent_lab.mcp import discover, names, pool, protocol, results, tools\n"
        "print(sorted(m for m in sys.modules if m == 'mcp' or m.startswith('mcp.')))\n"
    )
    ran = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, timeout=120, check=False
    )
    assert ran.returncode == 0, ran.stderr
    assert ran.stdout.strip() == "[]"


def test_a_calls_bounds() -> None:
    read, write = bounds(changes_things=False), bounds(changes_things=True)
    assert (read.call_s, read.sdk_read_s, read.runner_s) == (15.0, 14.5, 16.0)
    assert (write.call_s, write.sdk_read_s, write.runner_s) == (20.0, 19.5, 21.0)


@pytest.mark.parametrize(
    ("method", "sent", "status", "lost"),
    [
        ("POST", {"mcp-session-id": "s1"}, 404, True),
        ("post", {"Mcp-Session-Id": "s1"}, 404, True),
        ("POST", {"content-type": "application/json"}, 404, False),
        ("GET", {"mcp-session-id": "s1"}, 404, False),
        ("DELETE", {"mcp-session-id": "s1"}, 404, False),
        ("POST", {"mcp-session-id": "s1"}, 400, False),
        ("POST", {"mcp-session-id": "s1"}, 401, False),
        ("POST", {"mcp-session-id": "s1"}, 202, False),
        ("POST", {"mcp-session-id": "s1"}, 307, False),
    ],
)
def test_the_lost_session_rule(method: str, sent: dict[str, str], status: int, lost: bool) -> None:
    assert lost_session(method, sent, status) is lost


def test_the_backoff_of_failed_connects() -> None:
    assert [backoff_s(failed) for failed in range(1, 8)] == [1.0, 2.0, 4.0, 5.0, 5.0, 5.0, 5.0]


def test_the_sdks_codes_are_its_own() -> None:
    assert protocol.CONNECTION_CLOSED == mcp.types.CONNECTION_CLOSED
    assert protocol.REQUEST_TIMEOUT == mcp.types.REQUEST_TIMEOUT
    assert protocol.INVALID_REQUEST == mcp.types.INVALID_REQUEST


def test_the_outcomes_are_told_by_kind_in_our_words() -> None:
    made: list[McpCallError] = [
        LinkDownError("not_reachable"),
        LinkDownError("needs_token", 401),
        EndUnknownError("connection_closed", protocol.CONNECTION_CLOSED),
        EndUnknownError("request_timeout", protocol.REQUEST_TIMEOUT),
        EndUnknownError("timed_out"),
        EndUnknownError("not_answered", protocol.INVALID_REQUEST),
        ToolFailedError("session_lost_again", protocol.INVALID_REQUEST),
        ToolFailedError("error_code", -32603),
        ToolFailedError("output_invalid"),
    ]
    assert [each.kind for each in made] == list(get_args(protocol.FailureKind))
    for each in made:
        assert str(each) and str(each)[0].isupper() and str(each).endswith(".")
        assert "Session" not in str(each) and "SSE" not in str(each)
    assert made[1].code == 401 and made[4].code is None


def test_a_discovery_that_fails_is_told_by_kind_in_our_words() -> None:
    kinds = get_args(discover.DiscoveryKind)
    assert kinds == ("not_reachable", "needs_token", "timed_out", "not_mcp")
    made = [discover.DiscoveryError(kind) for kind in kinds]
    assert [each.kind for each in made] == list(kinds)
    assert all(str(each).endswith(".") and each.code is None for each in made)
    assert discover.DiscoveryError("not_mcp", -32601).code == -32601


def test_a_links_key_never_shows_its_token() -> None:
    key = LinkKey("http://127.0.0.1:7864/mcp", TOKEN)
    assert TOKEN not in repr(key) and TOKEN not in str(key)
    assert key == LinkKey("http://127.0.0.1:7864/mcp", TOKEN) != LinkKey(key.address, "other")


def test_the_servers_a_saved_agent_names() -> None:
    raw = base(
        tools=[mock(), remote("add_note"), remote("search", server="docs"), remote("list_notes")],
        mcp_servers=[server(), server("docs", address="https://example.com/mcp")],
    )
    found = tools.server_refs(upgraded(raw), "lab-k3m9x2pq")
    assert found == {
        "notes": ServerRef(
            "lab-k3m9x2pq", "notes", server()["address"], ("add_note", "list_notes")
        ),
        "docs": ServerRef("lab-k3m9x2pq", "docs", "https://example.com/mcp", ("search",)),
    }
    assert tools.server_refs(upgraded(base()), "lab-k3m9x2pq") == {}


def test_the_demo_servers_command_prints_its_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        demo_mcp.main(["--help"])
    assert stopped.value.code == 0
    printed = capsys.readouterr().out
    assert "--notes-file" in printed and "--token-file" in printed and "--port" in printed
    assert demo_mcp.ADDRESS == "http://127.0.0.1:7864/mcp"


def test_the_demo_app_takes_the_hosts_it_allows() -> None:
    allowed = inspect.signature(demo_mcp.make_app).parameters["allowed_hosts"]
    assert allowed.kind is inspect.Parameter.KEYWORD_ONLY
    assert allowed.default == demo_mcp.ALLOWED_HOSTS
    assert demo_mcp.hosts_for("127.0.0.1") == demo_mcp.ALLOWED_HOSTS
    assert demo_mcp.hosts_for("localhost") == demo_mcp.ALLOWED_HOSTS
    assert demo_mcp.hosts_for("192.168.1.5") == (*demo_mcp.ALLOWED_HOSTS, "192.168.1.5:*")


async def _echoed(url: str) -> str:
    """`echo`'s answer on `url`'s MCP endpoint, on the SDK's own client, as a link opens it."""
    http = httpx2.AsyncClient(trust_env=False, timeout=httpx2.Timeout(10.0, connect=5.0))
    transport = streamable_http_client(f"{url}/mcp", http_client=http, terminate_on_close=False)
    async with asyncio.timeout(20.0), http, Client(transport, mode="legacy", cache=None) as client:
        block: Any = (await client.call_tool("echo", {"text": "hi"})).content[0]
        return str(block.text)


def _refused(url: str, host: str) -> bool:
    """Whether a POST to `url`'s MCP endpoint sent with `host` as its Host is answered 421."""
    sent = {
        "host": host,
        "content-type": "application/json",
        "accept": "application/json, text/event-stream",
    }
    with httpx2.Client(trust_env=False, timeout=5.0) as http:
        ping = http.post(
            f"{url}/mcp", headers=sent, content=b'{"jsonrpc":"2.0","id":1,"method":"ping"}'
        )
    return ping.status_code == 421


def test_the_demo_servers_hosts_are_the_loopbacks_on_any_port() -> None:
    """As the tests serve the demo app, on a port the system picks: its own client answered, and
    a host by another name refused (DNS rebinding), whatever its port."""
    with running(minimal(allowed_hosts=demo_mcp.ALLOWED_HOSTS).app) as served:
        assert asyncio.run(_echoed(served.url)) == "hi"
        hosts = ("127.0.0.1", "localhost", "evil.example", "127.0.0.1.evil.example", "localhost.x")
        refused = {name: _refused(served.url, f"{name}:{served.port}") for name in hosts}
    assert refused == {
        "127.0.0.1": False,
        "localhost": False,
        "evil.example": True,
        "127.0.0.1.evil.example": True,
        "localhost.x": True,
    }


class _NoTokens:
    async def token_for(self, agent_id: str, server_key: str, address: str) -> str | None:
        return None


_REF = ServerRef("lab-k3m9x2pq", "notes", "http://127.0.0.1:7864/mcp")
_KEY = LinkKey(_REF.address)
_ENTRY = McpTool.model_validate_json(json.dumps(remote()))


def _link() -> pool.Link:
    return pool.Link(
        _KEY, name="n", clients=pool.lab_client, clock=lambda: 0.0, sleep=asyncio.sleep
    )


# Each part not built yet: when one is built, its case here goes and its own tests take over.
UNBUILT: list[Callable[[], Any]] = [
    lambda: pool.lab_client(None, on_lost=lambda: None),
    lambda: asyncio.run(pool.import_sdk()),
    lambda: _link().state,
    lambda: _link().tools,
    lambda: asyncio.run(_link().start()),
    lambda: asyncio.run(_link().call("t", {}, bound_s=1.0)),
    lambda: asyncio.run(_link().aclose()),
    lambda: asyncio.run(pool.Links(_NoTokens()).acquire(_KEY, name="n")),
    lambda: asyncio.run(pool.Links(_NoTokens()).keep([_REF])),
    lambda: asyncio.run(pool.Links(_NoTokens()).connect(_REF)),
    lambda: asyncio.run(pool.Links(_NoTokens()).call(_REF, "t", {}, bound_s=1.0)),
    lambda: asyncio.run(pool.Links(_NoTokens()).discover(_REF.address)),
    lambda: asyncio.run(pool.Links(_NoTokens()).aclose()),
    lambda: asyncio.run(discover.discover(_REF.address, None)),
    lambda: discover.found(mcp.types.Tool(name="t", input_schema={}), taken=(), token=None),
    lambda: names.model_name("t", ()),
    lambda: results.cleared("t", None),
    lambda: results.answer_of(mcp.types.CallToolResult(content=[]), token=None),
    lambda: results.outcome_of(RuntimeError()),
    lambda: tools.read_tool(_ENTRY, server=_REF, pool=pool.Links(_NoTokens())),
    lambda: demo_mcp.make_app(notes_file=Path("notes.json"), token=None),
    lambda: asyncio.run(demo_mcp.BearerOnly(_asgi, b"t")({}, _nothing, _drop)),
    lambda: demo_mcp.main(["--notes-file", "notes.json"]),
]


async def _nothing() -> dict[str, Any]:
    return {}


async def _asgi(scope: Any, receive: Any, send: Any) -> None:
    return None


async def _drop(message: Any) -> None:
    return None


@pytest.mark.parametrize("unbuilt", UNBUILT)
def test_each_part_not_built_yet_says_so(unbuilt: Callable[[], Any]) -> None:
    with pytest.raises(NotImplementedError, match="Not built yet"):
        unbuilt()
