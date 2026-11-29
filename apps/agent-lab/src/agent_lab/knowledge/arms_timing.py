"""K2's timing modes (plan 013's "The measurement, registered before any result", K2): each
arm's search on the path the lab ships, from the query in to its passages read back, the query
embedded by the search itself (no vector given, so the embedding's bound and its fallback to
keywords alone are in the time), timed on the run's clock (`Searching.timed`); each search's
embedding's share and any fallback are kept apart (`Timed`). Progress is logged by counts
alone, never a query.

- **Warm runs** (`warm_runs`): `RUNS` runs of the dev queries, the arms interleaved by query,
  each run's first search on each arm (of the first query) left out. The keep rule reads them,
  one list a run (arms_rule.py's `timing_of`).
- **After an idle wait** (`after_idle`): for each of `IDLE` (70 s ten times, then 6 minutes five
  times) the run waits that long with nothing searched, then searches the next dev query on
  each embedder's hybrid arm, the local one first, each search timed apart.
- **While a document indexes** (`while_indexing`): for each embedder in turn, the load document
  (`LOAD_FILE`, in a group of its own, `LOAD_GROUP`, which no query searches) is indexed on it
  at its pacing in the background, a call live (`live`: `local` then waits after each batch as
  long as the batch took, as in a call), while one pass of the dev queries runs on that
  embedder's arms, its first search left out; then the indexing is stopped where it is. Each
  search says whether the indexing was under way when it began.
- **The local model's load** (`started`): `STARTS` fresh processes, one after another, each
  arms_load.py's, which writes its steps' times as one JSON line (`Started`); a start that
  fails or writes no such line is counted, never asked again.
"""

from __future__ import annotations

import asyncio
import contextlib
import sqlite3
import subprocess
import sys
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from t2_agentic_voice import ProviderError, get_logger

from agent_lab.knowledge import chunk as chunker
from agent_lab.knowledge.arms_pass import Arm
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.embed import Embedder
from agent_lab.knowledge.index import IndexEntry, KnowledgeIndex
from agent_lab.knowledge.parsed import ParsedDocument

__all__ = [
    "IDLE",
    "LOAD_FILE",
    "LOAD_GROUP",
    "RUNS",
    "STARTS",
    "AfterIdle",
    "Indexing",
    "Searching",
    "Spawn",
    "Started",
    "Timed",
    "WhileIndexing",
    "after_idle",
    "spawned",
    "started",
    "warm_runs",
    "while_indexing",
]

log = get_logger(__name__)

RUNS: Final = 3
# Each idle wait in seconds, and how many times it is waited.
IDLE: Final = ((70.0, 10), (360.0, 5))
# The load document, under the set's folder, and the group it is indexed in.
LOAD_FILE: Final = Path("load") / "load-100-pages.pdf"
LOAD_GROUP: Final = "grp-load0000"
STARTS: Final = 5
# The most a start of the local model may take, its imports among it.
START_TIMEOUT_S: Final = 600.0
_CHILD: Final = "agent_lab.knowledge.arms_load"
# Where the load document's indexing stood when its pass ended.
Indexing = Literal["under_way", "ended", "failed"]
# A process run with its arguments: its output, None when it failed.
Spawn = Callable[[Sequence[str]], Awaitable[bytes | None]]


@dataclass(frozen=True)
class Timed:
    """One timed search: its arm, its milliseconds in all, its embedding's (None without one),
    why it fell back to keywords alone (None when it did not), and whether the load document
    was indexing when it began."""

    arm: str
    ms: float
    embedding_ms: float | None
    fallback: str | None
    indexing: bool = False


@dataclass(frozen=True)
class AfterIdle:
    """A search after an idle wait: the wait's seconds, the embedder searched, the search."""

    idle_s: float
    embedder: str
    timed: Timed


@dataclass(frozen=True)
class WhileIndexing:
    """One embedder's pass while the load document indexed on it: its searches, and where the
    indexing stood at the pass's end."""

    embedder: str
    searched: tuple[Timed, ...]
    indexing: Indexing


class Started(BaseModel):
    """One start of the local model in a fresh process: each import's seconds (onnxruntime
    first, then the lab's embedder), then each step of its load (arms_load.py)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    onnxruntime_s: float
    imports_s: float
    hash_s: float
    tokenizer_s: float
    session_s: float
    first_query_ms: float

    @property
    def load_s(self) -> float:
        """The load's seconds: the hash, the tokenizer, the session and the first query."""
        return self.hash_s + self.tokenizer_s + self.session_s + self.first_query_ms / 1000.0


@dataclass(frozen=True)
class Searching:
    """What a timing part searches with: the index, the arms, their embedders by name, the set's
    groups and the run's clock (seconds)."""

    index: KnowledgeIndex
    arms: tuple[Arm, ...]
    embedders: dict[str, Embedder]
    groups: tuple[str, ...]
    clock: Callable[[], float]

    async def timed(self, arm: Arm, text: str) -> Timed:
        """`arm`'s search of `text`, its passages read back, timed (the module's docstring)."""
        embedder = None if arm.embedder is None else self.embedders[arm.embedder]
        start = self.clock()
        found = await self.index.search(text, self.groups, embedder=embedder, mode=arm.mode)
        await self.index.chunks([hit.chunk for hit in found.hits])
        ms = (self.clock() - start) * 1000.0
        return Timed(arm.name, ms, found.timings.embedding, found.fallback)

    def by_embedder(self) -> dict[str, tuple[Arm, ...]]:
        """The arms with an embedder, by it, in the arms' order."""
        found: dict[str, tuple[Arm, ...]] = {}
        for arm in self.arms:
            if arm.embedder is not None:
                found[arm.embedder] = (*found.get(arm.embedder, ()), arm)
        return found


async def warm_runs(searching: Searching, texts: Sequence[str]) -> list[list[Timed]]:
    """`RUNS` warm runs of `texts` on every arm (the module's docstring), one list a run."""
    runs: list[list[Timed]] = []
    for done in range(1, RUNS + 1):
        for arm in searching.arms:
            await searching.timed(arm, texts[0])  # its first search, left out
        runs.append([await searching.timed(arm, text) for text in texts for arm in searching.arms])
        log.info("arms_warm_run", run=done, of=RUNS, searches=len(runs[-1]))
    return runs


async def after_idle(
    searching: Searching, texts: Sequence[str], sleep: Callable[[float], Awaitable[None]]
) -> list[AfterIdle]:
    """Each embedder's first search after each of `IDLE`'s waits (the module's docstring)."""
    hybrid = [(name, arm) for name, arms in searching.by_embedder().items() for arm in arms]
    hybrid = [(name, arm) for name, arm in hybrid if arm.mode == "hybrid"]
    found: list[AfterIdle] = []
    asked = 0
    for idle_s, times in IDLE:
        for _ in range(times):
            await sleep(idle_s)
            text = texts[asked % len(texts)]
            asked += 1
            for name, arm in hybrid:
                found.append(AfterIdle(idle_s, name, await searching.timed(arm, text)))
        log.info("arms_idle_done", idle_s=idle_s, waits=times)
    return found


async def while_indexing(
    searching: Searching,
    texts: Sequence[str],
    load: ParsedDocument,
    live: Callable[[bool], None],
) -> list[WhileIndexing]:
    """Each embedder's pass of `texts` while `load` indexes on it (the module's docstring)."""
    found: list[WhileIndexing] = []
    live(True)
    try:
        for name, arms in searching.by_embedder().items():
            for arm in arms:
                await searching.timed(arm, texts[0])  # its first search, left out
            chunks = chunker.chunk(f"load-{name}", load)
            job = asyncio.create_task(_indexed(searching.index, chunks, searching.embedders[name]))
            await asyncio.sleep(0)  # its first batch begun
            timed: list[Timed] = []
            for text in texts:
                for arm in arms:
                    under_way = not job.done()
                    timed.append(replace(await searching.timed(arm, text), indexing=under_way))
            state: Indexing = "under_way"
            if job.done():
                state = "ended" if job.exception() is None else "failed"
            job.cancel()
            with contextlib.suppress(asyncio.CancelledError, ProviderError):
                await job
            found.append(WhileIndexing(name, tuple(timed), state))
            log.info("arms_indexing_pass_done", embedder=name, searches=len(timed), indexing=state)
    finally:
        live(False)
    return found


async def _indexed(index: KnowledgeIndex, chunks: Sequence[Chunk], embedder: Embedder) -> None:
    """`chunks` embedded on `embedder` at its pacing, then written in `LOAD_GROUP`."""
    matrix = await embedder.documents([each.text for each in chunks])
    if chunks:
        entry = IndexEntry(chunks[0].document, LOAD_GROUP, chunker.VERSION, embedder.name)
        await index.add_document(entry, chunks, {embedder.name: matrix}, wanted=_wanted)


def _wanted(c: sqlite3.Connection, document: str) -> bool:
    """The load document is wanted while its pass runs."""
    return True


async def spawned(argv: Sequence[str]) -> bytes | None:
    """`argv` run as a process, off the loop: its output, None when it failed or took past
    `START_TIMEOUT_S`."""

    def ran() -> bytes | None:
        try:
            done = subprocess.run(  # noqa: S603 - this interpreter, with arguments built here
                list(argv),
                capture_output=True,
                stdin=subprocess.DEVNULL,
                check=False,
                timeout=START_TIMEOUT_S,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout if done.returncode == 0 else None

    return await asyncio.to_thread(ran)


async def started(folder: Path, spawn: Spawn = spawned) -> tuple[list[Started], int]:
    """`STARTS` starts of the local model of `folder` (the module's docstring), and how many
    failed."""
    found: list[Started] = []
    failed = 0
    for done in range(1, STARTS + 1):
        out = await spawn([sys.executable, "-m", _CHILD, "--models", str(folder)])
        lines = (out or b"").decode("utf-8", "replace").strip().splitlines()
        try:
            found.append(Started.model_validate_json(lines[-1]))
        except (IndexError, ValidationError):
            failed += 1
        log.info("arms_load_started", start=done, of=STARTS, failed=failed)
    return found, failed
