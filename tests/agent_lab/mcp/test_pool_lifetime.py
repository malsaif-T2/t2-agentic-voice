"""The pool's lifetime leaves nothing behind (agent_lab/mcp/pool.py and link.py, D-142; plan 012's
G5), ported from the friend's repository's leak checks (`tests/tools/test_mcp_leaks.py`, its
recorded clients and its `mcp_tasks`): 20 cycles on the loopback server, each through one
failure (a stream cut before its answer, `DropAfter`; a session the server lost, `SessionGone`;
the server stopped and started again) and recovered from, then ended one way (the idle close on
a paced clock, `aclose`, or the last agent that named the link removed by `keep`). After each,
every client the pool made is closed and no task named `agent-lab mcp <agent id>/<server key>` is
left. Each loopback start is timed (plan 012's G4): 20 of a minimal app here, to listening and
to the first `initialize` answered, p50 and p95 printed."""

from __future__ import annotations

import asyncio
import contextlib
import statistics
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Final, Literal

import httpx2
import pytest
from agent_lab.mcp.pool import Links
from agent_lab.mcp.protocol import IDLE_S, TASK_NAME, LinkKey, McpCallError, ServerRef
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tests.agent_lab.mcp.loopback import START_S, STARTS, DropAfter, SessionGone, minimal, running
from tests.agent_lab.mcp.pooling import Paced, Recorded, Saved, eventually, owners
from tests.agent_lab.mcp.servers import Notebook, serving

BOUND_S: Final = 60.0
AGENT: Final = "lab-k3m9x2pq"
OWNER: Final = TASK_NAME.format(agent_id=AGENT, server_key="notes")
Fault = Literal["drop", "gone", "stopped"]
Ending = Literal["idle", "aclose", "removed"]
FAULTS: Final[tuple[Fault, ...]] = ("drop", "gone", "stopped")
ENDINGS: Final[tuple[Ending, ...]] = ("idle", "aclose", "removed")
# 20 cycles, every pair of a failure and an ending among them.
CYCLES: Final = [(FAULTS[at % 3], ENDINGS[(at // 3) % 3]) for at in range(20)]


def _run(scene: Callable[[], Awaitable[None]]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(BOUND_S):
            await scene()

    asyncio.run(bounded())


@pytest.mark.parametrize(
    ("fault", "ending"), CYCLES, ids=[f"{at}-{f}-{e}" for at, (f, e) in enumerate(CYCLES)]
)
def test_a_cycle_leaves_no_task_and_no_client(tmp_path: Path, fault: Fault, ending: Ending) -> None:
    notebook, paced, clients = Notebook(tmp_path / "notes.json"), Paced(), Recorded()
    with contextlib.ExitStack() as stack:
        url, served, loop = stack.enter_context(serving(notebook))
        ref = ServerRef(AGENT, "notes", url, ("list_notes",))
        links = Links(Saved(), clients=clients, clock=paced.clock, sleep=paced.sleep)

        async def failed() -> None:
            nonlocal served
            if fault == "drop":
                loop.arm(DropAfter(0))
            elif fault == "gone":
                loop.arm(SessionGone("invalid_request"))
                return  # the call below meets it, and is sent again on a new session
            else:
                clients.down = True
                await asyncio.to_thread(served.stop)
            with pytest.raises(McpCallError):
                await links.call(ref, "list_notes", {}, bound_s=15.0)
            if fault == "stopped":
                await eventually(lambda: paced.backoffs() == [1.0])
                again = serving(notebook, port=served.port)
                _, served, _ = await asyncio.to_thread(stack.enter_context, again)
                clients.down = False
                paced.advance(1.0)

        async def scene() -> None:
            await links.keep([ref])
            assert await links.connect(ref) == "connected"
            link = await links.acquire(LinkKey(url), name=OWNER)
            await failed()
            await eventually(lambda: link.state == "connected")
            answer = await links.call(ref, "list_notes", {}, bound_s=15.0)
            assert answer == {"text": "There are no notes yet."} and owners() == [OWNER]
            if ending == "idle":
                paced.advance(IDLE_S)
                await eventually(lambda: owners() == [])
            elif ending == "aclose":
                await links.aclose()
            else:
                await links.keep([])
            assert owners() == [] and link.closed
            made = 3 if fault == "stopped" else 2  # a stopped server: its refused connect too
            assert len(clients.made) == made and clients.still_open() == 0
            await links.aclose()

        _run(scene)


async def _initialized(url: str) -> None:
    """The first `initialize` answered on `url`'s MCP endpoint, on the SDK's own client."""
    http = httpx2.AsyncClient(trust_env=False)
    transport = streamable_http_client(f"{url}/mcp", http_client=http, terminate_on_close=False)
    async with asyncio.timeout(BOUND_S), http, Client(transport, mode="legacy", cache=None):
        pass


def test_the_loopbacks_starts_are_timed(capsys: pytest.CaptureFixture[str]) -> None:
    listening: list[float] = []
    answered: list[float] = []
    for _ in range(20):
        began = time.perf_counter()
        with running(minimal().app) as served:
            listening.append(served.started_s)
            asyncio.run(_initialized(served.url))
            answered.append(time.perf_counter() - began)
    with capsys.disabled():
        for name, timed in (("listening", listening), ("initialize answered", answered)):
            p95 = statistics.quantiles(timed, n=20)[-1]
            p50 = statistics.median(timed)
            print(f"\nloopback starts to {name}: p50 {p50:.3f} s, p95 {p95:.3f} s over 20")
    assert STARTS[-20:] == listening and max(answered) < START_S
