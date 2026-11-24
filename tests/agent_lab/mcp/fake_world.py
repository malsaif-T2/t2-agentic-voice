"""The fake pool's world for the pool's contract suite (pool_contracts.py; plan 012's G6): the
fake pool (tests/agent_lab/fake_pool.py) over one fake server at a made-up address, the demo's
five tools behind it, so each shared case runs on the fake as on the real pool.

- **The server** (`FakeServer`) runs the demo's own tools (agent_lab/demo_notes.py's
  `notes_tools`, its notes in a file of the test's, kept across a restart), each answer mapped as
  the real pool maps it (results.py's `answer_of`: an error result a `ToolError`), and lists them
  as discovery finds them (discover.py's `found`), asking `token` as a bearer when one is given.
- **Stopped and started**: down while stopped (a connect refused at once), and started again
  with none of its sessions (its `generation` moved on), so each link opens a new one.
- **Its connects** are the handshakes each pool made with it."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Final

from agent_lab.demo_notes import Notes, Offered, notes_tools
from agent_lab.mcp.discover import Discovered, found
from agent_lab.mcp.protocol import Pool, Tokens
from agent_lab.mcp.results import answer_of
from pydantic import JsonValue

from tests.agent_lab.fake_pool import Answer, FakePool, FakeServer

__all__ = ["ADDRESS", "FakeWorld"]

ADDRESS: Final = "http://127.0.0.1:7865/mcp"


def _answering(offered: Offered) -> Answer:
    """`offered`'s calls answered as the real pool answers them."""

    async def answered(given: Mapping[str, JsonValue]) -> JsonValue:
        return answer_of(await offered.run(given), token=None)

    return answered


class FakeWorld:
    """The fake world (the module's docstring), with `PoolWorld`'s members."""

    name = "fake"

    def __init__(self, folder: Path) -> None:
        self._notes = folder / "notes.json"
        self._server: FakeServer | None = None
        self._pools: list[FakePool] = []

    async def serve(self, *, token: str | None = None) -> str:
        offered = notes_tools(Notes(self._notes))
        tools = tuple(found(each.tool, taken=(), token=None) for each in offered)
        self._server = FakeServer(
            token=token,
            listed=Discovered(tools=tools),
            tools={each.tool.name: _answering(each) for each in offered},
        )
        return ADDRESS

    async def stop(self) -> None:
        assert self._server is not None, "serve first"
        self._server.up = False

    async def start(self) -> None:
        assert self._server is not None, "serve first"
        self._server.up, self._server.generation = True, self._server.generation + 1

    def connects(self) -> int:
        return sum(pool.handshakes.get(ADDRESS, 0) for pool in self._pools)

    def pool(self, tokens: Tokens) -> Pool:
        assert self._server is not None, "serve first"
        made = FakePool(tokens, {ADDRESS: self._server})
        self._pools.append(made)
        return made

    async def aclose(self) -> None:
        for made in self._pools:
            await made.aclose()
