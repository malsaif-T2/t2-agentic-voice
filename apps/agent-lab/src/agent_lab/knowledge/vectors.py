"""A group's vectors held in memory (D-149), by group and embedder (`HeldVectors`): loaded from
the index when the group is searched or warmed, dropped when one of its documents is added or
removed.

A load that a change overtakes is answered but never kept: each group's changes are counted, and
a load keeps what it read only when no change came since it began, so once a document is removed
no later search holds its vectors. A load reads the embedder's rows alone and keeps a row only
when its dimension is the embedder's (`from_rows`; the rows of another, counted in a log line
with the group and the embedder, never shown), so two embedders' vectors never meet.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from t2_agentic_voice import get_logger

from agent_lab.knowledge.embed import Matrix

__all__ = ["GroupVectors", "HeldVectors", "Load", "from_rows"]

log = get_logger(__name__)


@dataclass(frozen=True)
class GroupVectors:
    """One group's vectors of one embedder: its chunks' ids, and their vectors, one row each."""

    chunks: tuple[str, ...]
    matrix: Matrix


# What reads a group's vectors of an embedder at a dimension from the index.
Load = Callable[[str, str, int], GroupVectors]


class HeldVectors:
    """The groups' vectors held (the module's docstring), shared by the threads that search."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._held: dict[tuple[str, str], GroupVectors] = {}
        self._changes: dict[str, int] = {}

    def of(self, group: str, embedder: str, dimension: int, load: Load) -> GroupVectors:
        """`group`'s vectors of `embedder`, held, or read by `load` and held unless the group
        changed meanwhile."""
        key = (group, embedder)
        with self._lock:
            held, seen = self._held.get(key), self._changes.get(group, 0)
        if held is not None and held.matrix.shape[1] == dimension:
            return held
        loaded = load(group, embedder, dimension)
        with self._lock:
            if self._changes.get(group, 0) == seen:
                self._held[key] = loaded
        return loaded

    def changed(self, group: str) -> None:
        """`group` changed: its vectors held are dropped, and a load under way is not kept."""
        with self._lock:
            self._changes[group] = self._changes.get(group, 0) + 1
            for key in [key for key in self._held if key[0] == group]:
                del self._held[key]


def from_rows(
    rows: Sequence[tuple[str, int, bytes]], *, group: str, embedder: str, dimension: int
) -> GroupVectors:
    """A group's vectors from its `rows` of chunk id, dimension and float32 bytes (the module's
    docstring)."""
    kept = [
        (chunk, blob) for chunk, held, blob in rows if held == dimension and len(blob) == 4 * held
    ]
    if len(kept) < len(rows):
        log.warning(
            "documents_vectors_skipped",
            group_id=group,
            embedder=embedder,
            count=len(rows) - len(kept),
        )
    joined = b"".join(blob for _, blob in kept)
    matrix = np.frombuffer(joined, dtype="<f4").reshape(len(kept), dimension).astype(np.float32)
    return GroupVectors(tuple(chunk for chunk, _ in kept), matrix)
