"""The documents' search's lists and what it answers (D-149); index.py's `search` runs them.

- **Keywords** (`keyword_rows`): the query's words as the keyword normalizer gives them, each
  quoted for FTS5 (a `"` doubled) and joined by OR (`match_of`), so no text reaches FTS5's query
  language; a NUL, which ends FTS5's reading of an expression, is read as a space. FTS5 ranks
  the chosen groups' chunks by BM25, the top `EACH`.
- **Dense** (`dense_rows`): the query's vector against each chosen group's vectors of the
  embedder, brute force, the top `EACH` by cosine (every vector is of unit length).
- **Fused** (`fused`) by reciprocal rank fusion: each list's rank r (from 1) counts
  1 / (`RRF_K` + r), the top `TOP` kept, a tie to the better rank, then to the chunk's id.
- **The bound**: the query's embedding is waited for at most `EMBED_BOUND_S`; past it, or when
  it fails, or with no embedder, the search answers from keywords alone (`Fallback`).
- **`Found`**: each hit's chunk id, its rank and its score on its own list's scale (BM25's,
  negated so that higher is better, for keywords; the cosine for dense; RRF's for hybrid); the
  mode asked and the one answered; why it fell back to keywords, if it did; and each step's
  time in milliseconds (`Timings`, which `Steps` takes), None for a step not run. The embedding
  runs beside the keyword search, so their times overlap.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import numpy.typing as npt

from agent_lab.knowledge.embed import Vector
from agent_lab.knowledge.vectors import GroupVectors

__all__ = [
    "EACH",
    "EMBED_BOUND_S",
    "RRF_K",
    "TOP",
    "Fallback",
    "Found",
    "Hit",
    "Mode",
    "Rows",
    "Steps",
    "Timings",
    "best",
    "checked",
    "dense_rows",
    "fused",
    "keyword_rows",
    "match_of",
]

# The hits each list gives, the hits a search answers, RRF's constant and the embedding's bound.
EACH: Final = 20
TOP: Final = 5
RRF_K: Final = 60
EMBED_BOUND_S: Final = 1.0
# How a search ranks: by keywords, by the embedding, or both fused.
Mode = Literal["keywords", "dense", "hybrid"]
# Why a search that wanted the embedding answered from keywords alone.
Fallback = Literal["no_embedder", "embedding_late", "embedding_failed"]
# A list's chunk ids, best first, with their scores.
Rows = list[tuple[str, float]]


@dataclass(frozen=True)
class Hit:
    """One chunk found: its id, its rank (from 1) and its score on its list's scale."""

    chunk: str
    rank: int
    score: float


@dataclass(frozen=True)
class Timings:
    """Each step's milliseconds, None for a step not run."""

    embedding: float | None = None
    keywords: float | None = None
    dense: float | None = None
    fuse: float | None = None


@dataclass(frozen=True)
class Found:
    """A search's answer (the module's docstring)."""

    hits: tuple[Hit, ...]
    mode: Mode
    answered: Mode
    fallback: Fallback | None
    timings: Timings


class Steps:
    """One search's steps, timed on `clock` (seconds) from its start, `began`."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self.began = clock()
        self._ms: dict[str, float] = {}

    async def timed[T](self, step: str, work: Awaitable[T]) -> T:
        """`work`'s answer, its time kept as `step`'s."""
        start = self._clock()
        done = await work
        self._ms[step] = (self._clock() - start) * 1000.0
        return done

    async def from_start[T](self, step: str, work: Awaitable[T]) -> T:
        """`work`'s answer, `step`'s time the search's until it ended, unless marked before."""
        try:
            return await work
        finally:
            if step not in self._ms:
                self.mark(step)

    def mark(self, step: str) -> None:
        """`step` ended now: its time is the search's so far."""
        self._ms[step] = (self._clock() - self.began) * 1000.0

    def found(
        self, mode: Mode, keywords: Rows | None, dense: Rows | None, fallback: Fallback | None
    ) -> Found:
        """The answer from the lists run, fused when both were."""
        if keywords is not None and dense is not None:
            start = self._clock()
            rows = fused([[chunk for chunk, _ in keywords], [chunk for chunk, _ in dense]])
            self._ms["fuse"] = (self._clock() - start) * 1000.0
            answered: Mode = "hybrid"
        elif dense is not None:
            rows, answered = dense[:TOP], "dense"
        else:
            rows, answered = (keywords or [])[:TOP], "keywords"
        hits = tuple(Hit(chunk, rank, score) for rank, (chunk, score) in enumerate(rows, start=1))
        return Found(hits, mode, answered, fallback, Timings(**self._ms))


def match_of(normalized: str) -> str | None:
    """FTS5's expression for a query's `normalized` words (the module's docstring); None when it
    has none."""
    words = dict.fromkeys(normalized.replace("\x00", " ").split())
    if not words:
        return None
    return " OR ".join('"' + word.replace('"', '""') + '"' for word in words)


def keyword_rows(c: sqlite3.Connection, normalized: str, groups: Sequence[str]) -> Rows:
    """The top `EACH` chunks of `groups` by BM25 for the `normalized` query, on `c`."""
    expression = match_of(normalized)
    if expression is None or not groups:
        return []
    rows = c.execute(
        "SELECT chunks.id, bm25(chunks_fts) FROM chunks_fts "
        "JOIN chunks ON chunks.n = chunks_fts.rowid "
        "WHERE chunks_fts MATCH ? AND chunks_fts.group_id IN (SELECT value FROM json_each(?)) "
        "ORDER BY bm25(chunks_fts) LIMIT ?",
        (expression, json.dumps(list(groups)), EACH),
    ).fetchall()
    return [(str(chunk), -float(score)) for chunk, score in rows]


def dense_rows(vector: Vector, held: Sequence[GroupVectors]) -> Rows:
    """The top `EACH` of `held`'s chunks by cosine to `vector`."""
    chunks = [chunk for group in held for chunk in group.chunks]
    if not chunks:
        return []
    scores = np.concatenate([group.matrix @ vector for group in held])
    return [(chunks[at], float(scores[at])) for at in best(scores)]


def checked(vector: Vector, dimension: int) -> Vector:
    """`vector` as float32; a ValueError when it is not one of `dimension` floats."""
    held = np.asarray(vector, dtype=np.float32)
    if held.shape != (dimension,):
        raise ValueError("the query's vector is not of the embedder's dimension")
    return held


def best(scores: npt.NDArray[np.float32], most: int = EACH) -> list[int]:
    """The indices of the `most` highest `scores`, highest first, ties among them in index
    order."""
    if len(scores) > most:
        kept = np.argpartition(-scores, most - 1)[:most]
    else:
        kept = np.arange(len(scores))
    return sorted((int(at) for at in kept), key=lambda at: (-float(scores[at]), at))


def fused(lists: Sequence[Sequence[str]], most: int = TOP) -> Rows:
    """The chunk ids of `lists`, each best first, fused by RRF (the module's docstring), with
    their fused scores, best first."""
    scores: dict[str, float] = {}
    first: dict[str, int] = {}
    for ranked in lists:
        for rank, chunk in enumerate(ranked, start=1):
            scores[chunk] = scores.get(chunk, 0.0) + 1.0 / (RRF_K + rank)
            first[chunk] = min(first.get(chunk, rank), rank)
    order = sorted(scores, key=lambda chunk: (-scores[chunk], first[chunk], chunk))
    return [(chunk, scores[chunk]) for chunk in order[:most]]
