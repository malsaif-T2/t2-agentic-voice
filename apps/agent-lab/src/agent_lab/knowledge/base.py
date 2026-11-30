"""The lab's documents as a knowledge base over the index (D-149): tool.py's seam (`Documents`)
implemented on index.py's `KnowledgeIndex`, so that the search tool reads the index's chunks as
the library's passages.

- **What it holds** (`Held`): the groups (tool.py's `Group`, by id) and each document's name
  shown (by id), in memory, as the lab's store keeps them or as a measurement's set gives them
  (`HeldNames`); the index holds neither.
- **`IndexDocuments`**: `groups()` gives the held groups; `searching(ids)` a base over the groups
  of `ids`, made with no IO, which searches in the mode it is given with the embedder its
  `embedder` gives at each search (None: keywords alone, the index's fallback). Unless given, the
  mode is the one the lab ships (`SHIPPED`): dense, the arm plan 013's measurement kept (D-T2, by
  the owner's ruling of 2026-11-30), on keywords alone when the query's embedding is late or
  fails and with no embedder.
- **A search** (`IndexBase.search`): over the groups of `ids` held by then (none held: an empty
  list, nothing searched), by the index, whose bound on the query's embedding is kept; then each
  hit's chunk read back in rank order, one removed since, or of a group or a document no longer
  held, left out. Each passage's id is its chunk's, its title and source chunk.py's
  `passage_title` and `passage_source` of its group's and its document's names, its text and
  steps its chunk's, and its score the hit's (the fused one for hybrid).
- **One log line a search**: the mode asked and answered, why it fell back, the counts and the
  steps' times; never a query, a text or a name.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final, Protocol

from t2_agentic_voice import Caller, get_logger
from t2_agentic_voice.ports import KnowledgeBase, Passage

from agent_lab.definition_fields import Tag
from agent_lab.knowledge.chunk import passage_source, passage_title
from agent_lab.knowledge.embed import Embedder
from agent_lab.knowledge.index import KnowledgeIndex
from agent_lab.knowledge.ranking import Mode
from agent_lab.knowledge.tool import Group

__all__ = ["SHIPPED", "Held", "HeldNames", "IndexBase", "IndexDocuments"]

# The mode the lab's search ships with (the module's docstring).
SHIPPED: Final[Mode] = "dense"

log = get_logger(__name__)


class Held(Protocol):
    """The groups and the documents' names the lab holds, in memory: no IO."""

    def groups(self) -> Mapping[str, Group]:
        """Every group held, by id."""

    def documents(self) -> Mapping[str, str]:
        """Each document's name shown, by id."""


@dataclass(frozen=True)
class HeldNames:
    """Fixed groups and documents' names (a measurement's set)."""

    held_groups: Mapping[str, Group] = field(default_factory=dict)
    held_documents: Mapping[str, str] = field(default_factory=dict)

    def groups(self) -> Mapping[str, Group]:
        return self.held_groups

    def documents(self) -> Mapping[str, str]:
        return self.held_documents


class IndexBase:
    """A base over the groups of `ids` on `index` (the module's docstring)."""

    def __init__(
        self,
        index: KnowledgeIndex,
        held: Held,
        ids: Sequence[str],
        *,
        embedder: Callable[[], Embedder | None],
        mode: Mode,
    ) -> None:
        self._index, self._held, self._ids = index, held, tuple(dict.fromkeys(ids))
        self._embedder, self._mode = embedder, mode

    async def search(
        self, query: str, *, language: Tag, caller: Caller, limit: int
    ) -> list[Passage]:
        """The passages of the held groups of `ids` for `query`, best first, at most `limit`."""
        groups = self._held.groups()
        chosen = [each for each in self._ids if each in groups]
        if not chosen or limit < 1:
            return []
        found = await self._index.search(query, chosen, embedder=self._embedder(), mode=self._mode)
        hits = found.hits[:limit]
        read = {each.chunk.id: each for each in await self._index.chunks([h.chunk for h in hits])}
        names = self._held.documents()
        passages = []
        for hit in hits:
            indexed = read.get(hit.chunk)
            group = groups.get(indexed.group) if indexed is not None else None
            name = names.get(indexed.chunk.document) if indexed is not None else None
            if indexed is None or group is None or name is None:
                continue
            passages.append(
                Passage(
                    id=hit.chunk,
                    title=passage_title(group.name, name, indexed.chunk),
                    text=indexed.chunk.text,
                    steps=indexed.chunk.steps,
                    score=hit.score,
                    source=passage_source(group.name, name),
                )
            )
        times = found.timings
        log.info(
            "documents_searched",
            groups=len(chosen),
            mode=found.mode,
            answered=found.answered,
            fallback=found.fallback,
            hits=len(hits),
            passages=len(passages),
            embedding_ms=times.embedding,
            keywords_ms=times.keywords,
            dense_ms=times.dense,
        )
        return passages


class IndexDocuments:
    """The lab's documents on `index` (tool.py's `Documents`), their groups and names `held`,
    each search in `mode` with the embedder `embedder` gives at its start."""

    def __init__(
        self,
        index: KnowledgeIndex,
        held: Held,
        *,
        embedder: Callable[[], Embedder | None],
        mode: Mode = SHIPPED,
    ) -> None:
        self._index, self._held, self._embedder, self._mode = index, held, embedder, mode

    def groups(self) -> Mapping[str, Group]:
        """Every group held, by id, from memory."""
        return self._held.groups()

    def searching(self, ids: Sequence[str]) -> KnowledgeBase:
        """A base over the groups of `ids`, made with no IO."""
        return IndexBase(self._index, self._held, ids, embedder=self._embedder, mode=self._mode)
