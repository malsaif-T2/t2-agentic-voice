"""The loopback server's faults (tests/agent_lab/mcp/loopback.py; plan 012's G4), each one's
`MCPError` code pinned over a minimal `mcp` 2.3 app on the SDK's own client, as Agent Lab's links
will meet them: a 401 at the connect; a 202 answered to a tool call and a redirect to another
origin, -32600 with nothing reaching that origin (a same-origin redirect is followed); an answer
sent late and a request held, `REQUEST_TIMEOUT` once the call's read timeout passes; a stream cut
before its answer, `CONNECTION_CLOSED`; a lost session's 404 in its three forms, -32600, -32600
and -32001, each answer marking the session lost by its status alone (protocol.py's rule); and
the server stopped, `CONNECTION_CLOSED`, then a start on the same port serving a new session.
Every wait is bounded, and each start is timed."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Final

import httpx2
import pytest
from agent_lab.mcp.protocol import lost_session
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CONNECTION_CLOSED, INTERNAL_ERROR, INVALID_REQUEST, REQUEST_TIMEOUT

from tests.agent_lab.mcp.loopback import (
    START_S,
    STARTS,
    Delay,
    DropAfter,
    Loopback,
    Redirect,
    Refuse,
    SessionForm,
    SessionGone,
    StartsAfter,
    elsewhere,
    minimal,
    running,
)

# Every test's own bound, and the read timeout of a call meant to time out.
BOUND_S: Final = 20.0
READ_S: Final = 0.4


@contextlib.asynccontextmanager
async def _session(url: str) -> AsyncIterator[Client]:
    """The SDK's client on `url`'s MCP endpoint, as a link opens it."""
    http = httpx2.AsyncClient(trust_env=False, timeout=httpx2.Timeout(10.0, connect=5.0))
    transport = streamable_http_client(f"{url}/mcp", http_client=http, terminate_on_close=False)
    async with http, Client(transport, mode="legacy", cache=None) as client:
        yield client


def _cause(error: BaseException) -> BaseException:
    """The one error within `error`'s groups."""
    while isinstance(error, BaseExceptionGroup) and len(error.exceptions) == 1:
        error = error.exceptions[0]
    return error


def _code(error: BaseException) -> int:
    """The code of the one `MCPError` within `error`'s groups."""
    cause = _cause(error)
    assert isinstance(cause, MCPError), repr(cause)
    return cause.code


def _run[T](work: Callable[[], Awaitable[T]]) -> T:
    async def bounded() -> T:
        async with asyncio.timeout(BOUND_S):
            return await work()

    return asyncio.run(bounded())


def _called(url: str, *, read_s: float | None = None) -> int | str:
    """The code a call of `echo` on `url` fails with, or its answer's text."""

    async def call() -> int | str:
        async with _session(url) as client:
            try:
                result = await client.call_tool("echo", {"text": "hi"}, read_timeout_seconds=read_s)
            except MCPError as error:
                return error.code
            block: Any = result.content[0]
            return str(block.text)

    return _run(call)


def test_a_server_starts_and_answers_within_its_bounds() -> None:
    held = minimal()
    with running(Loopback(held.app)) as served:
        assert _called(served.url) == "hi"
    assert len(held.ran) == 1 and served.started_s < START_S and STARTS[-1] == served.started_s


def test_a_401_at_the_connect_is_an_internal_error() -> None:
    loop = Loopback(minimal().app)
    with running(loop) as served:
        loop.arm(Refuse(401), on="initialize")

        async def connect() -> None:
            async with _session(served.url):
                pass

        with pytest.raises(BaseException) as refused:  # an MCPError, in the SDK's groups
            _run(connect)
    assert _code(refused.value) == INTERNAL_ERROR
    assert [each.status for each in loop.of("initialize")] == [401]


def test_a_202_to_a_tool_call_is_an_invalid_request() -> None:
    held = minimal()
    loop = Loopback(held.app)
    with running(loop) as served:
        loop.arm(Refuse(202))
        assert _called(served.url) == INVALID_REQUEST
    assert held.ran == [] and [each.status for each in loop.of("tools/call")] == [202]


def test_a_redirect_to_another_origin_is_an_invalid_request_and_never_followed() -> None:
    held = minimal()
    loop = Loopback(held.app)
    with elsewhere() as (other, recorder), running(loop) as served:
        loop.arm(Redirect(f"{other.url}/mcp"))
        assert _called(served.url) == INVALID_REQUEST
        loop.arm(Redirect(f"{served.url}/mcp"))
        assert _called(served.url) == "hi"  # on the same origin, followed
    assert recorder.received == [] and len(held.ran) == 1
    assert [each.status for each in loop.of("tools/call")] == [307, 307, 200]


def test_an_answer_sent_late_is_a_request_timeout_and_the_tool_ran() -> None:
    held = minimal()
    loop = Loopback(held.app)
    with running(loop) as served:
        loop.arm(Delay(1.5))
        assert _called(served.url, read_s=READ_S) == REQUEST_TIMEOUT
    assert len(held.ran) == 1


def test_a_request_held_is_a_request_timeout_before_the_tool_runs() -> None:
    held = minimal()
    loop = Loopback(held.app)
    with running(loop) as served:
        loop.arm(StartsAfter(1.5))
        assert _called(served.url, read_s=READ_S) == REQUEST_TIMEOUT
        assert held.ran == []


def test_a_stream_cut_before_its_answer_is_connection_closed() -> None:
    loop = Loopback(minimal().app)
    with running(loop) as served:
        loop.arm(DropAfter(events=0))
        assert _called(served.url) == CONNECTION_CLOSED
    assert [each.status for each in loop.of("tools/call")] == [200]


@pytest.mark.parametrize(
    ("form", "code"),
    [
        ("invalid_request", INVALID_REQUEST),
        ("empty", INVALID_REQUEST),
        ("request_timeout", REQUEST_TIMEOUT),
    ],
)
def test_a_lost_sessions_404_in_each_form(form: SessionForm, code: int) -> None:
    held = minimal()
    loop = Loopback(held.app)
    with running(loop) as served:
        loop.arm(SessionGone(form))
        assert _called(served.url) == code
    (gone,) = loop.of("tools/call")
    assert gone.status == 404 and gone.fault == SessionGone(form) and held.ran == []
    assert lost_session(gone.method, gone.headers, gone.status)


def test_a_server_stopped_is_connection_closed_and_a_start_on_its_port_serves_anew() -> None:
    """As a link holds its session: an owner task holds the client open, and the calls are made
    from another task. The refused connect also ends the SDK's transport, whose task group
    raises the connect's error in the owner task, which retrieves it."""
    loop = Loopback(minimal().app)
    with running(loop) as served:

        async def stopped() -> tuple[str, int | None, list[str]]:
            ready, done = asyncio.Event(), asyncio.Event()
            held: list[Client] = []
            ended: list[str] = []

            async def own() -> None:
                try:
                    async with _session(served.url) as client:
                        held.append(client)
                        ready.set()
                        await done.wait()
                except Exception as error:  # the transport's end, retrieved
                    ended.append(type(_cause(error)).__name__)

            owner = asyncio.create_task(own())
            await ready.wait()
            answered: Any = (await held[0].call_tool("echo", {"text": "before"})).content[0]
            await asyncio.to_thread(served.stop)
            code = None
            try:
                await held[0].call_tool("echo", {"text": "after"})
            except MCPError as error:
                code = error.code
            done.set()
            await owner
            return str(answered.text), code, ended

        assert _run(stopped) == ("before", CONNECTION_CLOSED, ["ConnectError"])
        again = minimal()
        with running(Loopback(again.app), port=served.port) as restarted:
            assert restarted.url == served.url and _called(restarted.url) == "hi"
        assert len(again.ran) == 1
