"""The pool's half of the contract suite (plan 012's G6; the registry's half is
tests/agent_lab/contracts.py), ported from the friend's repository's `tests/contract/`: the cases
that hold every implementation of protocol.py's `Pool` (pool.py's `Links`, and the fake a test
builds against) to one behaviour, so a seam Agent Lab is built against is proven to behave as its
fake before a call depends on it. test_pool_contracts.py runs each case in each world.

A case runs in a `PoolWorld`: a notes server it starts (the demo's five tools, its notes kept
across a restart, a bearer token asked when one is given), stops and starts again on its
address; the sessions that server opened; and the pool under test over a tokens table. The real
world is the loopback server and `Links` (`LoopbackWorld`); the fake world (fake_world.py) is a
small class with the same six members. Every method of the protocol is covered: `keep`,
`connect` (each of the three states), `call` (an answer, a tool's error, the link down, a token
refused, a bound passed, a restart between calls), `discover` (the saved token for its own
address alone, a refusal) and `aclose`.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

import pytest
from agent_lab.mcp.discover import DiscoveryError
from agent_lab.mcp.pool import Links
from agent_lab.mcp.protocol import (
    EndUnknownError,
    LinkDownError,
    Pool,
    ServerRef,
    Tokens,
)
from t2_agentic_voice import ToolError

from tests.agent_lab.mcp.faults import Loopback
from tests.agent_lab.mcp.loopback import Served
from tests.agent_lab.mcp.pooling import Recorded, Saved
from tests.agent_lab.mcp.servers import Notebook, serving

__all__ = ["CASES", "Case", "LoopbackWorld", "PoolWorld"]

AGENT: Final = "lab-contract0"
OTHER: Final = "lab-contract1"
TOKEN: Final = "tok-made-up-for-the-contract-41c8"
DEMO_TOOLS: Final = ("list_notes", "read_note", "slow_lookup", "add_note", "delete_note")


class PoolWorld(Protocol):
    """Where a pool's shared case runs (the module's docstring)."""

    name: str

    async def serve(self, *, token: str | None = None) -> str:
        """The notes server started, asking `token` as a bearer when one is given; its address."""
        ...

    async def stop(self) -> None:
        """The server stopped: a connect to it refused at once."""
        ...

    async def start(self) -> None:
        """The server started again on its address, its notes kept, none of its sessions."""
        ...

    def connects(self) -> int:
        """The sessions the server opened so far (each `initialize` it answered)."""
        ...

    def pool(self, tokens: Tokens) -> Pool:
        """The pool under test, its tokens read through `tokens`."""
        ...

    async def aclose(self) -> None:
        """Every pool made closed, and the server stopped."""
        ...


class LoopbackWorld:
    """The real world: the loopback server (servers.py's `Notebook`) and pool.py's `Links`,
    each connect refused at once while the server is stopped (pooling.py's `Recorded`)."""

    name = "real"

    def __init__(self, folder: Path) -> None:
        self._notebook = Notebook(folder / "notes.json")
        self._clients = Recorded()
        self._stack = contextlib.ExitStack()
        self._token: bytes | None = None
        self._served: Served | None = None
        self._loops: list[Loopback] = []
        self._pools: list[Links] = []

    async def serve(self, *, token: str | None = None) -> str:
        self._token = None if token is None else token.encode()
        url, self._served, loop = await asyncio.to_thread(
            self._stack.enter_context, serving(self._notebook, token=self._token)
        )
        self._loops.append(loop)
        return url

    async def stop(self) -> None:
        assert self._served is not None, "serve first"
        self._clients.down = True
        await asyncio.to_thread(self._served.stop)

    async def start(self) -> None:
        assert self._served is not None, "serve first"
        again = serving(self._notebook, token=self._token, port=self._served.port)
        _, self._served, loop = await asyncio.to_thread(self._stack.enter_context, again)
        self._loops.append(loop)
        self._clients.down = False

    def connects(self) -> int:
        answered = [each for loop in self._loops for each in loop.of("initialize")]
        return sum(each.status == 200 for each in answered)

    def pool(self, tokens: Tokens) -> Pool:
        links = Links(tokens, clients=self._clients)
        self._pools.append(links)
        return links

    async def aclose(self) -> None:
        for links in self._pools:
            await links.aclose()
        await asyncio.to_thread(self._stack.close)


@dataclass(frozen=True)
class Case:
    """A shared case: its name and what it runs in a world."""

    name: str
    run: Callable[[PoolWorld], Coroutine[None, None, None]]


def _ref(address: str, agent: str = AGENT) -> ServerRef:
    return ServerRef(agent, "notes", address, ("list_notes", "add_note"))


async def _calls_answer_as_the_model_reads_them(world: PoolWorld) -> None:
    address = await world.serve()
    pool = world.pool(Saved())
    await pool.keep([_ref(address)])
    assert await pool.connect(_ref(address)) == "connected"
    assert await pool.call(_ref(address), "list_notes", {}, bound_s=15.0) == {
        "text": "There are no notes yet."
    }
    added = await pool.call(_ref(address), "add_note", {"text": "buy milk"}, bound_s=15.0)
    assert added == {"text": "Saved note 1."}
    listed = await pool.call(_ref(address), "list_notes", {}, bound_s=15.0)
    assert listed == {"text": "1. buy milk"}
    with pytest.raises(ToolError) as refused:
        await pool.call(_ref(address), "read_note", {"number": 9}, bound_s=15.0)
    assert refused.value.message == "There is no note with that number."


async def _a_token_asked(world: PoolWorld) -> None:
    address = await world.serve(token=TOKEN)
    pool = world.pool(Saved({(AGENT, "notes"): (address, TOKEN)}))
    assert await pool.connect(_ref(address)) == "connected"
    assert await pool.connect(_ref(address, OTHER)) == "needs_token"
    with pytest.raises(LinkDownError) as down:
        await pool.call(_ref(address, OTHER), "add_note", {"text": "x"}, bound_s=15.0)
    assert down.value.kind == "needs_token"
    assert await pool.call(_ref(address), "list_notes", {}, bound_s=15.0) == {
        "text": "There are no notes yet."
    }


async def _a_server_down_at_the_connect(world: PoolWorld) -> None:
    address = await world.serve()
    await world.stop()
    pool = world.pool(Saved())
    assert await pool.connect(_ref(address)) == "not_reachable"
    began = asyncio.get_running_loop().time()
    with pytest.raises(LinkDownError) as down:
        await pool.call(_ref(address), "add_note", {"text": "x"}, bound_s=15.0)
    assert down.value.kind == "not_reachable"
    assert asyncio.get_running_loop().time() - began < 1.0  # at once, nothing sent


async def _a_restart_between_calls_costs_no_call(world: PoolWorld) -> None:
    address = await world.serve()
    pool = world.pool(Saved())
    await pool.call(_ref(address), "add_note", {"text": "buy milk"}, bound_s=15.0)
    await world.stop()
    await world.start()
    listed = await pool.call(_ref(address), "list_notes", {}, bound_s=15.0)
    assert listed == {"text": "1. buy milk"} and world.connects() == 2


async def _two_agents_share_one_link(world: PoolWorld) -> None:
    address = await world.serve(token=TOKEN)
    saved = {(agent, "notes"): (address, TOKEN) for agent in (AGENT, OTHER)}
    pool = world.pool(Saved(saved))
    await pool.keep([_ref(address), _ref(address, OTHER)])
    assert await pool.connect(_ref(address)) == await pool.connect(_ref(address, OTHER))
    await pool.call(_ref(address), "add_note", {"text": "buy milk"}, bound_s=15.0)
    listed = await pool.call(_ref(address, OTHER), "list_notes", {}, bound_s=15.0)
    assert listed == {"text": "1. buy milk"} and world.connects() == 1


async def _keep_and_aclose_close_the_links(world: PoolWorld) -> None:
    address = await world.serve()
    pool = world.pool(Saved())
    await pool.keep([_ref(address)])
    assert await pool.connect(_ref(address)) == "connected"
    await pool.keep([_ref(address)])
    assert await pool.connect(_ref(address)) == "connected" and world.connects() == 1
    await pool.keep([])
    assert await pool.connect(_ref(address)) == "connected" and world.connects() == 2
    await pool.aclose()
    await pool.aclose()  # a second does nothing
    assert world.connects() == 2


async def _a_call_past_its_bound(world: PoolWorld) -> None:
    address = await world.serve()
    pool = world.pool(Saved())
    began = asyncio.get_running_loop().time()
    with pytest.raises(EndUnknownError) as late:
        await pool.call(_ref(address), "slow_lookup", {"words": "milk"}, bound_s=1.0)
    assert late.value.kind == "request_timeout" and late.value.code == -32001
    assert asyncio.get_running_loop().time() - began < 1.0


async def _discovery(world: PoolWorld) -> None:
    address = await world.serve(token=TOKEN)
    pool = world.pool(Saved({(AGENT, "notes"): (address, TOKEN)}))
    found = await pool.discover(address, saved=(AGENT, "notes"), taken=["list_notes"])
    assert [each.remote_name for each in found.tools][:5] == list(DEMO_TOOLS)
    assert found.tools[0].name == "list_notes_2" and found.tools[0].read_only is True
    assert (await pool.discover(address, token=TOKEN)).tools[3].read_only is False
    for elsewhere in (address, f"{address}?moved=1"):  # no token; the saved one not sent there
        with pytest.raises(DiscoveryError) as refused:
            await pool.discover(elsewhere, saved=None if elsewhere == address else (AGENT, "notes"))
        assert refused.value.kind == "needs_token"


CASES: Final = (
    Case("calls answer as the model reads them", _calls_answer_as_the_model_reads_them),
    Case("a token asked", _a_token_asked),
    Case("a server down at the connect", _a_server_down_at_the_connect),
    Case("a restart between calls costs no call", _a_restart_between_calls_costs_no_call),
    Case("two agents share one link", _two_agents_share_one_link),
    Case("keep and aclose close the links", _keep_and_aclose_close_the_links),
    Case("a call past its bound", _a_call_past_its_bound),
    Case("discovery", _discovery),
)
