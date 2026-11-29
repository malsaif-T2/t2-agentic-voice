"""What the index's tests build on (agent_lab/knowledge/index.py, D-149), on a scratch folder
alone: made-up chunks of made-up documents, an entry for each, the index opened with a simple
keyword normalizer (case folded; the lab's is normalize.py's), each document wanted unless a
test says otherwise, and a `Held` write that waits inside its transaction until released."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

import numpy as np
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.embed import Matrix
from agent_lab.knowledge.index import IndexEntry, KnowledgeIndex

__all__ = [
    "GROUP",
    "OTHER",
    "Held",
    "chunks_of",
    "entry",
    "opened",
    "rows",
    "wanted",
]

GROUP, OTHER = "grp-k3m9x2pq", "grp-a1b2c3d4"


def chunks_of(document: str, *texts: str) -> tuple[Chunk, ...]:
    """A chunk of `document` for each of `texts`, in order."""
    return tuple(
        Chunk(id=f"{document}-{at}", document=document, order=at, heading_path=("Bags",), text=t)
        for at, t in enumerate(texts)
    )


def entry(document: str, group: str = GROUP, embedder: str = "fake") -> IndexEntry:
    return IndexEntry(document=document, group=group, chunker_version=1, embedder=embedder)


def rows(*vectors: Sequence[float]) -> Matrix:
    """Each of `vectors` made of unit length, one row each."""
    matrix = np.asarray(vectors, dtype=np.float32)
    return (matrix / np.linalg.norm(matrix, axis=1, keepdims=True)).astype(np.float32)


def wanted(c: sqlite3.Connection, document: str) -> bool:
    return True


async def opened(
    folder: Path,
    *,
    clock: Callable[[], float] | None = None,
    sleep: Callable[[float], Awaitable[None]] | None = None,
) -> KnowledgeIndex:
    """The index in `folder`, its keyword text the chunk's case folded."""
    if clock is None or sleep is None:
        return await KnowledgeIndex.open(folder, normalizer=str.casefold)
    return await KnowledgeIndex.open(folder, normalizer=str.casefold, clock=clock, sleep=sleep)


class Held:
    """A `wanted` that, inside the write's transaction, says it entered and waits for
    `release` (a few real seconds at most), then answers `answer`."""

    def __init__(self, answer: bool = True) -> None:
        self.answer = answer
        self.entered, self.release = threading.Event(), threading.Event()

    def __call__(self, c: sqlite3.Connection, document: str) -> bool:
        self.entered.set()
        assert self.release.wait(10)
        return self.answer

    async def until_entered(self) -> None:
        assert await asyncio.to_thread(self.entered.wait, 10)
