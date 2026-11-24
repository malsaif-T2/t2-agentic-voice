"""A call through the pool and what the pool logs (agent_lab/mcp/link.py and pool.py, D-142), on
the loopback server: `CONNECTION_CLOSED` ending a session, the next call on a new one; an answer
mapped and cleared of the token, an error result a `ToolError` cut to 300, an answer that breaks
its tool's output schema the tool failing by its kind; a tool gone from the live list logged by
the agent's id, the server's key and its remote name; and each failure by the link's name, its
kind and its code, the first in a row a warning and the rest at DEBUG, never an address, a token
or a server's text; and the SDK's own loggers, silenced at its import unless content is logged,
writing neither an address nor the token, a refused redirect's location included."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Final

import pytest
from agent_lab.mcp.pool import Links, import_sdk
from agent_lab.mcp.protocol import EndUnknownError, LinkDownError, ServerRef, ToolFailedError
from t2_agentic_voice import ToolError

from tests.agent_lab.mcp.loopback import DropAfter, Redirect, elsewhere
from tests.agent_lab.mcp.pooling import SDK_LOGGERS, Paced, Recorded, Saved, sdk_levels
from tests.agent_lab.mcp.servers import Notebook, serving
from tests.agent_lab.mcp_drafts import TOKEN
from tests.leaks import holding, shown

BOUND_S: Final = 30.0
AGENT: Final = "lab-k3m9x2pq"
# The in-process test server's own loggers, which hold what `echo_header` answers.
TEST_SERVER: Final = ("sse_starlette", "uvicorn")


def _run(scene: Callable[[], Awaitable[None]]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(BOUND_S):
            await scene()

    asyncio.run(bounded())


def _ref(url: str, agent: str = AGENT, tools: tuple[str, ...] = ()) -> ServerRef:
    return ServerRef(agent, "notes", url, tools)


def _ours(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    """Agent Lab's own records."""
    return [each for each in caplog.records if each.name.startswith("agent_lab")]


def _texts(records: list[logging.LogRecord]) -> str:
    return repr([(each.getMessage(), getattr(each, "fields", None)) for each in records])


def test_a_tool_gone_from_the_live_list_is_logged_by_its_ids(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="agent_lab")
    with serving(Notebook(tmp_path / "notes.json")) as (url, _, _):
        ref = _ref(url, tools=("list_notes", "gone_tool"))

        async def scene() -> None:
            links = Links(Saved())
            await links.keep([ref])
            assert await links.connect(ref) == "connected"
            assert await links.call(ref, "gone_tool", {}, bound_s=15.0) is not None
            await links.aclose()

        _run(scene)
    gone = [each for each in _ours(caplog) if each.getMessage() == "mcp_tool_gone"]
    fields = [getattr(each, "fields", None) for each in gone]
    assert fields == [{"agent_id": AGENT, "server_key": "notes", "remote_name": "gone_tool"}]
    assert url not in _texts(_ours(caplog)) and "127.0.0.1" not in _texts(_ours(caplog))


def test_a_failure_is_logged_by_its_kind_alone(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="agent_lab")
    clients = Recorded()
    with serving(Notebook(tmp_path / "notes.json")) as (url, _, loop):
        saved = Saved({(AGENT, "notes"): (url, TOKEN)})

        async def scene() -> None:
            links = Links(saved, clients=clients, sleep=Paced().sleep)
            assert await links.connect(_ref(url)) == "connected"
            loop.arm(DropAfter(0))
            with pytest.raises(EndUnknownError):
                await links.call(_ref(url), "list_notes", {}, bound_s=15.0)
            clients.down = True  # before the owner, woken, opens the next session
            for _ in range(2):
                with pytest.raises(LinkDownError):
                    await links.call(_ref(url), "list_notes", {}, bound_s=15.0)
            await links.aclose()

        _run(scene)
    failed = [each for each in _ours(caplog) if each.getMessage() == "mcp_link_failed"]
    named = {"link": f"agent-lab mcp {AGENT}/notes"}
    assert [(each.levelname, getattr(each, "fields", None)) for each in failed] == [
        ("WARNING", named | {"kind": "connection_closed", "code": -32000}),
        ("DEBUG", named | {"kind": "not_reachable", "code": None}),
        ("DEBUG", named | {"kind": "not_reachable", "code": None}),
        ("DEBUG", named | {"kind": "not_reachable", "code": None}),
    ]
    logged = _texts(_ours(caplog))
    assert all(said not in logged for said in (url, "127.0.0.1", TOKEN, "SSE", "refused"))


def test_connection_closed_ends_the_session_and_the_next_call_has_a_new_one(
    tmp_path: Path,
) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    with serving(notebook) as (url, _, loop):

        async def scene() -> None:
            links = Links(Saved())
            loop.arm(DropAfter(0))
            with pytest.raises(EndUnknownError) as closed:
                await links.call(_ref(url), "add_note", {"text": "milk"}, bound_s=15.0)
            assert (closed.value.kind, closed.value.code) == ("connection_closed", -32000)
            assert await links.call(_ref(url), "list_notes", {}, bound_s=15.0) == {
                "text": "1. milk"
            }
            await links.aclose()

        _run(scene)
    sessions = [each.headers.get("mcp-session-id") for each in loop.of("tools/call")]
    assert len(loop.of("initialize")) == 2 and len(set(sessions)) == 2
    assert [ran.tool for ran in notebook.ran] == ["add_note", "list_notes"]


def test_an_answer_is_mapped_and_cleared_of_the_token(tmp_path: Path) -> None:
    with serving(Notebook(tmp_path / "notes.json"), token=TOKEN.encode()) as (url, _, _):
        saved = Saved({(AGENT, "notes"): (url, TOKEN)})

        async def scene() -> None:
            links = Links(saved)
            echoed = await links.call(_ref(url), "echo_header", {"at": 1000}, bound_s=15.0)
            assert TOKEN not in str(echoed) and "xBearer y" in str(echoed)
            with pytest.raises(ToolError) as refused:
                await links.call(_ref(url), "echo_header", {"at": 290, "error": True}, bound_s=15.0)
            assert holding(TOKEN, shown(refused.value)) == [] and len(refused.value.message) == 300
            picture = await links.call(_ref(url), "picture", {}, bound_s=15.0)
            assert picture == {"text": "A white pixel.\n[image omitted]"}
            assert await links.call(_ref(url), "shaped", {}, bound_s=15.0) == {"count": 3}
            with pytest.raises(ToolFailedError) as invalid:
                await links.call(_ref(url), "shaped", {"valid": False}, bound_s=15.0)
            assert (invalid.value.kind, invalid.value.code) == ("output_invalid", None)
            await links.aclose()

        _run(scene)


def test_the_sdks_loggers_write_no_address_and_no_token(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    notebook = Notebook(tmp_path / "notes.json")
    with (
        sdk_levels(),
        elsewhere() as (other, _),
        serving(notebook, token=TOKEN.encode()) as (url, served, loop),
    ):
        saved = Saved({(AGENT, "notes"): (url, TOKEN)})

        async def scene() -> None:
            await import_sdk()
            links = Links(saved)
            echoed = await links.call(_ref(url), "echo_header", {"at": 10}, bound_s=15.0)
            assert TOKEN not in str(echoed)
            loop.arm(Redirect(f"{other.url}/mcp?token={TOKEN}"))
            with pytest.raises(EndUnknownError):
                await links.call(_ref(url), "list_notes", {}, bound_s=15.0)
            await links.aclose()

        _run(scene)
    records = [each for each in caplog.records if not each.name.startswith(TEST_SERVER)]
    formatter = logging.Formatter()
    logged = repr([(formatter.format(each), getattr(each, "fields", None)) for each in records])
    assert [said for said in (TOKEN, served.url, other.url) if said in logged] == []


def test_the_sdks_loggers_are_left_alone_when_content_is_logged() -> None:
    with sdk_levels():
        asyncio.run(import_sdk(content=True))
        assert [logging.getLogger(name).level for name in SDK_LOGGERS] == [logging.NOTSET] * 5
