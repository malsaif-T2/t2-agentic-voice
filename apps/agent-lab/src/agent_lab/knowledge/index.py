"""The documents' index (D-149): every document's chunks, their keyword rows and their vectors in
one SQLite file in the lab's folder (index_file.py: its schema, its tables and its rows), and
the search over chosen groups (ranking.py: its lists and its answer).

- **Reads never wait on a write**: the file is in WAL mode, a search reads on a connection of
  its own (`read`), and the one write connection (`write`) keeps its lock for short
  transactions alone; an embedding is made before a write, never inside one. Each operation
  runs off the loop.
- **A document is added** (`add_document`) in one transaction that first asks `wanted` whether
  it is still wanted (in the lab, its row in the store, which a delete removes) and drops the
  work otherwise, its earlier rows replaced; **removed** (`remove_document`) in one. Either drops
  its group's vectors held in memory (vectors.py), which a search or `warm` loads again.
- **The search** (`search`): keywords, dense or hybrid over the chosen groups. The query's
  embedding, of the query NFKC-folded as every chunk's text is, runs beside the keyword search
  and is waited for at most `EMBED_BOUND_S` from the search's start; past it, when it fails, or
  with no embedder, the search answers from keywords alone, its answer saying why. A `vector`
  may be given instead, so one embedding serves an embedder's dense and hybrid searches. A chunk
  with no vector of the embedder (while a change of embedder indexes again) is found by its
  keywords in `hybrid`, and in `dense` only when the search falls back to keywords. A hit may
  name a chunk removed since the search began: `chunks` reads those that remain.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
import unicodedata
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from t2_agentic_voice import ProviderError, get_logger

from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.embed import Embedder, Matrix, Vector
from agent_lab.knowledge.index_file import (
    INDEX_FILE,
    SCHEMA_STEPS,
    SCHEMA_VERSION,
    IndexedChunk,
    IndexEntry,
    Prepared,
    Wanted,
    added,
    chunk_of,
    in_transaction,
    opened,
    removed,
)
from agent_lab.knowledge.ranking import (
    EMBED_BOUND_S,
    Fallback,
    Found,
    Mode,
    Rows,
    Steps,
    checked,
    dense_rows,
    keyword_rows,
)
from agent_lab.knowledge.vectors import GroupVectors, HeldVectors, from_rows

__all__ = [
    "INDEX_FILE",
    "SCHEMA_STEPS",
    "SCHEMA_VERSION",
    "IndexEntry",
    "IndexedChunk",
    "KnowledgeIndex",
    "Normalizer",
    "Wanted",
]

log = get_logger(__name__)

# The keyword normalizer: one spelling of a text for the keyword index and its queries.
Normalizer = Callable[[str], str]


class KnowledgeIndex:
    """The documents' index (the module's docstring); made by `open`."""

    def __init__(
        self,
        writer: sqlite3.Connection,
        reader: sqlite3.Connection,
        *,
        normalizer: Normalizer,
        clock: Callable[[], float],
        sleep: Callable[[float], Awaitable[None]],
    ) -> None:
        self._writer, self._reader = writer, reader
        self._write_lock, self._read_lock = threading.Lock(), threading.Lock()
        self._normalizer, self._clock, self._sleep = normalizer, clock, sleep
        self._vectors = HeldVectors()

    @classmethod
    async def open(
        cls,
        folder: Path,
        *,
        normalizer: Normalizer,
        clock: Callable[[], float] = time.perf_counter,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> KnowledgeIndex:
        """The index in `folder`, made when new, its schema read first; a ConfigurationError for
        a newer one, or a file that is not one. `normalizer` gives every chunk's and query's
        keyword text; `clock` and `sleep` time the search's steps and bound its embedding."""
        writer, reader = await asyncio.to_thread(opened, folder / INDEX_FILE)
        return cls(writer, reader, normalizer=normalizer, clock=clock, sleep=sleep)

    async def read[T](self, work: Callable[[sqlite3.Connection], T]) -> T:
        """`work` on the read connection, off the loop, one at a time."""

        def locked() -> T:
            with self._read_lock:
                return work(self._reader)

        return await asyncio.to_thread(locked)

    async def write[T](self, work: Callable[[sqlite3.Connection], T]) -> T:
        """`work` on the write connection, off the loop, one at a time."""

        def locked() -> T:
            with self._write_lock:
                return work(self._writer)

        return await asyncio.to_thread(locked)

    async def add_document(
        self,
        entry: IndexEntry,
        chunks: Sequence[Chunk],
        vectors: Mapping[str, Matrix],
        *,
        wanted: Wanted,
    ) -> bool:
        """`entry`'s `chunks`, their keyword rows and their `vectors` (by embedder's name, one
        row a chunk, in order) in one transaction, in place of what the document held; False,
        with nothing written, when `wanted` says it is no longer wanted. A ValueError for a
        chunk of another document, or vectors that are not one finite row a chunk."""
        rows = await asyncio.to_thread(self._prepared, entry, chunks, vectors)
        written, before = await self.write(lambda c: added(c, entry, rows, wanted))
        if written:
            for group in {entry.group, before or entry.group}:
                self._vectors.changed(group)
        return written

    async def remove_document(self, document: str) -> bool:
        """Remove `document`'s rows in one transaction, and say whether it had any."""
        group = await self.write(lambda c: in_transaction(c, lambda: removed(c, document)))
        if group is not None:
            self._vectors.changed(group)
        return group is not None

    async def entries(self) -> tuple[IndexEntry, ...]:
        """Every document indexed, in the order each was indexed."""
        rows = await self.read(
            lambda c: c.execute(
                "SELECT document_id, group_id, chunker_version, embedder FROM indexed "
                "ORDER BY rowid"
            ).fetchall()
        )
        return tuple(IndexEntry(*row) for row in rows)

    async def chunks(self, ids: Sequence[str]) -> tuple[IndexedChunk, ...]:
        """The chunks of `ids` that the index holds, in the order given."""
        rows = await self.read(
            lambda c: c.execute(
                "SELECT id, document_id, group_id, position, heading_path, part, text, steps "
                "FROM chunks WHERE id IN (SELECT value FROM json_each(?))",
                (json.dumps(list(ids)),),
            ).fetchall()
        )
        found = {row[0]: chunk_of(*row) for row in rows}
        return tuple(found[each] for each in dict.fromkeys(ids) if each in found)

    async def warm(self, groups: Collection[str], embedder: Embedder) -> None:
        """Hold `groups`' vectors of `embedder` in memory, so a search need not load them."""
        for group in groups:
            await asyncio.to_thread(self._group_vectors, group, embedder)

    async def search(
        self,
        query: str,
        groups: Collection[str],
        *,
        embedder: Embedder | None = None,
        mode: Mode = "hybrid",
        vector: Vector | None = None,
    ) -> Found:
        """`query` searched over `groups` by `mode` (the module's docstring); `vector`, when
        given, `embedder`'s of it (a ValueError when not of its dimension)."""
        chosen = tuple(dict.fromkeys(groups))
        steps = Steps(self._clock)
        pending: asyncio.Future[Vector] | None = None
        fallback: Fallback | None = None
        if mode != "keywords":
            if embedder is None:
                fallback = "no_embedder"
            elif vector is not None:
                vector = checked(vector, embedder.dimension)
            else:
                folded = unicodedata.normalize("NFKC", query)
                pending = asyncio.ensure_future(
                    steps.from_start("embedding", embedder.query(folded))
                )
        keywords: Rows | None = None
        try:
            if mode != "dense":
                keywords = await steps.timed("keywords", self._keywords_of(query, chosen))
            if pending is not None:
                vector, fallback = await self._bounded(pending, steps)
        finally:
            if pending is not None and not pending.done():
                pending.cancel()
        dense: Rows | None = None
        if vector is not None and embedder is not None and mode != "keywords":
            dense = await steps.timed("dense", self._dense_of(vector, chosen, embedder))
        elif keywords is None:
            keywords = await steps.timed("keywords", self._keywords_of(query, chosen))
        return steps.found(mode, keywords, dense, fallback)

    async def close(self) -> None:
        """Close both connections."""
        await self.write(lambda c: c.close())
        await self.read(lambda c: c.close())

    async def _bounded(
        self, pending: asyncio.Future[Vector], steps: Steps
    ) -> tuple[Vector | None, Fallback | None]:
        """The query's vector once `pending` gives it within `EMBED_BOUND_S` of the search's
        start, or None and why."""
        left = steps.began + EMBED_BOUND_S - self._clock()
        if not pending.done() and left > 0:
            timer = asyncio.ensure_future(self._sleep(left))
            waiting: set[asyncio.Future[Any]] = {pending, timer}
            try:
                await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
            finally:
                timer.cancel()
        if not pending.done():
            steps.mark("embedding")
            return None, "embedding_late"
        failure = pending.exception()
        if isinstance(failure, ProviderError):
            log.warning("documents_search_embedding_failed", kind=failure.kind)
            return None, "embedding_failed"
        if failure is not None:
            raise failure
        return pending.result(), None

    async def _keywords_of(self, query: str, chosen: tuple[str, ...]) -> Rows:
        def found() -> Rows:
            normalized = self._normalizer(query)
            with self._read_lock:
                return keyword_rows(self._reader, normalized, chosen)

        return await asyncio.to_thread(found)

    async def _dense_of(self, vector: Vector, chosen: tuple[str, ...], embedder: Embedder) -> Rows:
        def found() -> Rows:
            return dense_rows(vector, [self._group_vectors(group, embedder) for group in chosen])

        return await asyncio.to_thread(found)

    def _group_vectors(self, group: str, embedder: Embedder) -> GroupVectors:
        """`group`'s vectors of `embedder`, held or loaded on the read connection."""

        def load(group: str, name: str, dimension: int) -> GroupVectors:
            with self._read_lock:
                rows = self._reader.execute(
                    "SELECT chunks.id, vectors.dimension, vectors.vector FROM vectors "
                    "JOIN chunks ON chunks.n = vectors.chunk "
                    "WHERE chunks.group_id = ? AND vectors.embedder = ? ORDER BY chunks.n",
                    (group, name),
                ).fetchall()
            return from_rows(rows, group=group, embedder=name, dimension=dimension)

        return self._vectors.of(group, embedder.name, embedder.dimension, load)

    def _prepared(
        self, entry: IndexEntry, chunks: Sequence[Chunk], vectors: Mapping[str, Matrix]
    ) -> list[Prepared]:
        """Each chunk with its keyword text and its vectors' bytes by embedder (the method
        `add_document`'s ValueError)."""
        for matrix in vectors.values():
            shaped = matrix.ndim == 2 and len(matrix) == len(chunks)
            if not shaped or not bool(np.isfinite(matrix).all()):
                raise ValueError("the vectors are not one finite row a chunk")
        if any(chunk.document != entry.document for chunk in chunks):
            raise ValueError("a chunk of another document")
        blobs = {name: matrix.astype("<f4") for name, matrix in vectors.items()}
        return [
            (chunk, self._normalizer(chunk.text), {n: m[at].tobytes() for n, m in blobs.items()})
            for at, chunk in enumerate(chunks)
        ]
