"""The pool's half of the contract suite (tests/agent_lab/mcp/pool_contracts.py; plan 012's G6):
each shared case in each world: the fake one (fake_world.py, the fake pool of
tests/agent_lab/fake_pool.py) and the real one (the loopback server and pool.py's `Links`). A
case that passes in one world and fails in another is a divergence, fixed in the fake or in the
pool, its case kept."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from tests.agent_lab.mcp.fake_world import FakeWorld
from tests.agent_lab.mcp.pool_contracts import CASES, Case, LoopbackWorld, PoolWorld

BOUND_S: Final = 60.0
WORLDS: Final[dict[str, Callable[[Path], PoolWorld]]] = {"fake": FakeWorld, "real": LoopbackWorld}


@pytest.mark.parametrize("world", sorted(WORLDS))
@pytest.mark.parametrize("case", CASES, ids=[case.name for case in CASES])
def test_the_pool_behaves_as_its_fake(tmp_path: Path, world: str, case: Case) -> None:
    async def scene() -> None:
        made = WORLDS[world](tmp_path)
        try:
            async with asyncio.timeout(BOUND_S):
                await case.run(made)
        finally:
            await made.aclose()

    asyncio.run(scene())
