"""The pool's recovery (agent_lab/mcp/link.py, D-142; plan 012's G1), on the loopback server and a
paced clock: a server that lost the session (`SessionGone` in each of its three forms) or was
really stopped and started again on its port costs no call and runs each call once, its link
opened again with no wait first, 5 cycles of a `list_notes` and an `add_note` each; a second
lost session is the tool failing; a 202 and a redirect to another origin are never sent again;
a server stopped mid-call fails that call within its bound, its link tried again after 1, 2, 4
and 5 s and used within 5 s of the server's return, with one connect; and no request outlives
its bound, a connect that hangs included."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Final, Literal

import pytest
from agent_lab.mcp import link as linking
from agent_lab.mcp.pool import Links
from agent_lab.mcp.protocol import (
    TASK_NAME,
    EndUnknownError,
    LinkDownError,
    LinkKey,
    McpCallError,
    ServerRef,
    ToolFailedError,
)

from tests.agent_lab.mcp.loopback import (
    Delay,
    Redirect,
    Refuse,
    SessionGone,
    StartsAfter,
    elsewhere,
)
from tests.agent_lab.mcp.pooling import Paced, Recorded, Saved, eventually
from tests.agent_lab.mcp.servers import Notebook, serving
from tests.agent_lab.mcp_drafts import TOKEN

BOUND_S: Final = 60.0
CYCLES: Final = 5
AGENT: Final = "lab-k3m9x2pq"
Lost = Literal["invalid_request", "empty", "request_timeout", "stopped and started"]


def _run(scene: Callable[[], Awaitable[None]]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(BOUND_S):
            await scene()

    asyncio.run(bounded())


def _texts(notebook: Notebook, tool: str) -> list[object]:
    return [ran.arguments.get("text") for ran in notebook.ran if ran.tool == tool]


@pytest.mark.parametrize(
    "lost", ["invalid_request", "empty", "request_timeout", "stopped and started"]
)
def test_a_lost_session_costs_no_call_and_runs_each_once(tmp_path: Path, lost: Lost) -> None:
    notebook, paced = Notebook(tmp_path / "notes.json"), Paced()
    answers: list[object] = []
    with contextlib.ExitStack() as stack:
        url, served, loop = stack.enter_context(serving(notebook, token=TOKEN.encode()))
        ref = ServerRef(AGENT, "notes", url, ("list_notes", "add_note"))
        links = Links(Saved({(AGENT, "notes"): (url, TOKEN)}), clock=paced.clock, sleep=paced.sleep)

        async def scene() -> None:
            nonlocal served, loop
            assert await links.connect(ref) == "connected"
            for cycle in range(CYCLES):
                if lost == "stopped and started":
                    await asyncio.to_thread(served.stop)
                    again = serving(notebook, token=TOKEN.encode(), port=served.port)
                    _, served, loop = await asyncio.to_thread(stack.enter_context, again)
                else:
                    loop.arm(SessionGone(lost))
                answers.append(await links.call(ref, "list_notes", {}, bound_s=15.0))
                said = {"text": f"note {cycle}"}
                answers.append(await links.call(ref, "add_note", said, bound_s=15.0))
            await links.aclose()

        _run(scene)
    assert answers[-1] == {"text": f"Saved note {CYCLES}."}  # 0 lost calls: each its own answer
    assert answers[-2] == {"text": "\n".join(f"{at + 1}. note {at}" for at in range(CYCLES - 1))}
    assert _texts(notebook, "add_note") == [f"note {cycle}" for cycle in range(CYCLES)]
    assert len(_texts(notebook, "list_notes")) == CYCLES  # 1 execution each
    assert paced.backoffs() == []  # 0 waits before a reconnect


def test_a_second_lost_session_is_the_tool_failing(tmp_path: Path) -> None:
    notebook, paced = Notebook(tmp_path / "notes.json"), Paced()
    with serving(notebook) as (url, _, loop):
        ref = ServerRef(AGENT, "notes", url)

        async def scene() -> None:
            links = Links(Saved(), clock=paced.clock, sleep=paced.sleep)
            loop.arm(SessionGone("invalid_request"), times=2)
            with pytest.raises(ToolFailedError) as failed:
                await links.call(ref, "add_note", {"text": "milk"}, bound_s=15.0)
            assert (failed.value.kind, failed.value.code) == ("session_lost_again", -32600)
            assert await links.call(ref, "list_notes", {}, bound_s=15.0) == {
                "text": "There are no notes yet."
            }
            await links.aclose()

        _run(scene)
    assert notebook.ran[-1].tool == "list_notes" and _texts(notebook, "add_note") == []
    assert len(loop.of("initialize")) == 3 and paced.backoffs() == []


def test_a_202_and_a_redirect_elsewhere_are_never_sent_again(tmp_path: Path) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    with elsewhere() as (other, recorder), serving(notebook) as (url, _, loop):
        ref = ServerRef(AGENT, "notes", url)
        outcomes: list[McpCallError] = []

        async def scene() -> None:
            links = Links(Saved({(AGENT, "notes"): (url, TOKEN)}))
            for fault in (Refuse(202), Redirect(f"{other.url}/mcp")):
                loop.arm(fault)
                with pytest.raises(EndUnknownError) as unknown:
                    await links.call(ref, "add_note", {"text": "milk"}, bound_s=15.0)
                outcomes.append(unknown.value)
            await links.aclose()

        _run(scene)
    assert [(each.kind, each.code) for each in outcomes] == [("not_answered", -32600)] * 2
    assert [each.status for each in loop.of("tools/call")] == [202, 307]
    assert notebook.ran == [] and recorder.received == [] and len(loop.of("initialize")) == 1


def test_a_server_stopped_mid_call_is_used_again_within_5_s_of_its_return(tmp_path: Path) -> None:
    notebook, paced, clients = Notebook(tmp_path / "notes.json"), Paced(), Recorded()
    with contextlib.ExitStack() as stack:
        url, served, _ = stack.enter_context(serving(notebook))
        ref = ServerRef(AGENT, "notes", url)
        links = Links(Saved(), clients=clients, clock=paced.clock, sleep=paced.sleep)

        def waited(seconds: list[float]) -> Callable[[], bool]:
            return lambda: paced.backoffs() == seconds

        async def scene() -> None:
            assert await links.connect(ref) == "connected"
            link = await links.acquire(
                LinkKey(url), name=TASK_NAME.format(agent_id=AGENT, server_key="notes")
            )
            running = asyncio.create_task(links.call(ref, "wait", {"seconds": 8}, bound_s=15.0))
            await eventually(lambda: [each.event for each in notebook.waits] == ["start"])
            clients.down = True  # each connect refused from now on, as by a stopped server
            began = asyncio.get_running_loop().time()
            await asyncio.to_thread(served.stop)
            with pytest.raises(EndUnknownError) as cut:
                await running
            assert cut.value.kind == "connection_closed"
            assert asyncio.get_running_loop().time() - began < 15.0  # within its bound
            for seconds in ([1.0], [1.0, 2.0], [1.0, 2.0, 4.0]):
                await eventually(waited(seconds))
                assert await links.connect(ref) == "not_reachable"
                paced.advance(seconds[-1])
            await eventually(waited([1.0, 2.0, 4.0, 5.0]))
            returned_at = paced.now
            back = serving(notebook, port=served.port)
            _, _, loop = await asyncio.to_thread(stack.enter_context, back)
            clients.down = False
            paced.advance(5.0)
            await eventually(lambda: link.state == "connected")
            assert await links.call(ref, "list_notes", {}, bound_s=15.0) == {
                "text": "There are no notes yet."
            }
            assert paced.now - returned_at <= 5.0 and len(loop.of("initialize")) == 1
            await links.aclose()

        _run(scene)
    assert paced.backoffs() == [1.0, 2.0, 4.0, 5.0] and clients.still_open() == 0


def test_no_request_outlives_its_bound(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(linking, "START_BOUND_S", 1.0)
    notebook = Notebook(tmp_path / "notes.json")
    with serving(notebook) as (url, _, loop):
        ref = ServerRef(AGENT, "notes", url)

        async def timed(attempt: Awaitable[object]) -> tuple[McpCallError, float]:
            began = asyncio.get_running_loop().time()
            with pytest.raises(McpCallError) as failed:
                await attempt
            return failed.value, asyncio.get_running_loop().time() - began

        async def scene() -> None:
            links = Links(Saved(), sleep=Paced().sleep)
            loop.arm(StartsAfter(3.0), on="initialize")  # a first connect that hangs
            hung, hung_s = await timed(links.call(ref, "list_notes", {}, bound_s=0.6))
            assert isinstance(hung, LinkDownError) and hung_s < 0.9
            await eventually(lambda: len(loop.of("initialize")) == 1)
            await links.aclose()
            links = Links(Saved(), sleep=Paced().sleep)
            loop.arm(Delay(3.0))  # an answer sent late: the SDK's read timeout, under the bound
            late, late_s = await timed(links.call(ref, "list_notes", {}, bound_s=1.0))
            assert (late.kind, late.code) == ("request_timeout", -32001) and late_s < 1.0
            loop.arm(SessionGone("empty"))
            loop.arm(StartsAfter(3.0), on="initialize")  # its reconnect hangs past the bound
            held, held_s = await timed(links.call(ref, "list_notes", {}, bound_s=1.0))
            assert held.kind == "timed_out" and held_s < 1.3
            await links.aclose()

        _run(scene)
    assert [ran.tool for ran in notebook.ran] == ["list_notes"]  # the late answer's run alone
