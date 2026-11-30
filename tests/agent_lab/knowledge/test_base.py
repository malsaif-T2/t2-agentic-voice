"""The lab's documents as a knowledge base over the index (agent_lab/knowledge/base.py, D-149), on
a scratch folder alone: each passage's id its chunk's, its title and source chunk.py's of its
group's and its document's names, its steps the chunk's and its score the search's fused one;
a group not held searched by no one, a hit whose chunk or document is gone left out; the mode
and the embedder given used at each search, keywords alone with none, and dense unless a mode is
given (the arm plan 013 kept, D-T2); and the index's one-second bound on the query's embedding
kept, on the library's virtual clock. Its log line names no query, text or name."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.knowledge.base import SHIPPED, HeldNames, IndexDocuments
from agent_lab.knowledge.chunk import Chunk, passage_source, passage_title
from agent_lab.knowledge.embed import Embedder, FakeEmbedder, Vector
from agent_lab.knowledge.index import IndexedChunk, KnowledgeIndex
from agent_lab.knowledge.ranking import EMBED_BOUND_S, Mode
from agent_lab.knowledge.tool import Group
from t2_agentic_voice import Caller
from t2_agentic_voice.testing.text_side import VirtualClock

from tests.agent_lab.knowledge.index_support import GROUP, OTHER, entry, opened, rows, wanted
from tests.leaks import holding, shown

CALLER: Final = Caller(subject="made-up-subject")
QUERY: Final = "baggage fees"
BAGS: Final = (
    Chunk("doc-bags0001.v1.0", "doc-bags0001", 0, ("Bags", "Fees"), "Baggage fees at the desk"),
    Chunk(
        "doc-bags0001.v1.1",
        "doc-bags0001",
        1,
        ("Bags", "Steps"),
        "Pay the baggage fee\nTag the bag",
        steps=("Pay the baggage fee", "Tag the bag"),
    ),
)
CAFE: Final = (Chunk("doc-cafe0001.v1.0", "doc-cafe0001", 0, ("Hours",), "Opens at seven"),)
HELD: Final = HeldNames(
    {GROUP: Group("Made-up bags", "Bag rules."), OTHER: Group("Made-up cafe", "Its hours.")},
    {"doc-bags0001": "made-up-bags.pdf", "doc-cafe0001": "made-up-cafe.md"},
)


def _searched(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    """The fields of each search's log line."""
    found = [r for r in caplog.records if r.getMessage() == "documents_searched"]
    return [dict(getattr(r, "fields", {})) for r in found]


def _embedder() -> FakeEmbedder:
    return FakeEmbedder({QUERY: [1, 0, 0, 0]}, dimension=4)


async def _index(folder: Path, *, clock: VirtualClock | None = None) -> KnowledgeIndex:
    index = await (opened(folder, clock=clock.now, sleep=clock.sleep) if clock else opened(folder))
    bags = {"fake": rows([0, 1, 0, 0], [1, 0, 0, 0])}
    await index.add_document(entry("doc-bags0001"), BAGS, bags, wanted=wanted)
    cafe = {"fake": rows([0, 0, 1, 0])}
    await index.add_document(entry("doc-cafe0001", OTHER), CAFE, cafe, wanted=wanted)
    return index


def _documents(
    index: KnowledgeIndex,
    embedder: Embedder | None,
    *,
    held: HeldNames = HELD,
    mode: Mode = "hybrid",
) -> IndexDocuments:
    return IndexDocuments(index, held, embedder=lambda: embedder, mode=mode)


def test_each_passage_names_its_group_and_document_and_carries_its_chunk(tmp_path: Path) -> None:
    async def run() -> None:
        index = await _index(tmp_path)
        embedder = _embedder()
        documents = _documents(index, embedder)
        assert documents.groups() == HELD.groups()
        found = await documents.searching([GROUP, OTHER]).search(
            QUERY, language="en", caller=CALLER, limit=5
        )
        direct = await index.search(QUERY, [GROUP, OTHER], embedder=embedder)
        assert [p.id for p in found] == [hit.chunk for hit in direct.hits]
        assert [p.score for p in found] == [hit.score for hit in direct.hits]
        steps = next(p for p in found if p.id == BAGS[1].id)
        assert steps.title == passage_title("Made-up bags", "made-up-bags.pdf", BAGS[1])
        assert steps.source == passage_source("Made-up bags", "made-up-bags.pdf")
        assert (steps.text, steps.steps) == (BAGS[1].text, BAGS[1].steps)
        one = await documents.searching([GROUP]).search(
            QUERY, language="en", caller=CALLER, limit=1
        )
        assert len(one) == 1 and one[0].id == found[0].id
        await index.close()

    asyncio.run(run())


def test_a_group_not_held_is_never_searched_and_a_gone_hit_is_left_out(tmp_path: Path) -> None:
    async def run() -> None:
        index = await _index(tmp_path)
        embedder = _embedder()
        none = _documents(index, embedder).searching(["grp-missing0"])
        assert await none.search(QUERY, language="en", caller=CALLER, limit=5) == []
        assert embedder.asked == []
        nameless = HeldNames(HELD.groups(), {"doc-cafe0001": "made-up-cafe.md"})
        base = _documents(index, embedder, held=nameless).searching([GROUP, OTHER])
        found = await base.search(QUERY, language="en", caller=CALLER, limit=5)
        assert [p.id for p in found] == [CAFE[0].id]  # the bags' document is no longer held
        real = index.chunks

        async def without_first(ids: Sequence[str]) -> tuple[IndexedChunk, ...]:
            return tuple(c for c in await real(ids) if c.chunk.id != BAGS[0].id)

        index.chunks = without_first  # type: ignore[method-assign]
        found = (
            await _documents(index, embedder)
            .searching([GROUP])
            .search(QUERY, language="en", caller=CALLER, limit=5)
        )
        assert [p.id for p in found] == [BAGS[1].id]  # removed since the search began
        index.chunks = real  # type: ignore[method-assign]
        await index.close()

    asyncio.run(run())


def test_the_mode_and_embedder_given_are_used_and_none_is_keywords_alone(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    async def run() -> None:
        index = await _index(tmp_path)
        embedder = _embedder()
        keywords = _documents(index, embedder, mode="keywords").searching([GROUP])
        found = await keywords.search(QUERY, language="en", caller=CALLER, limit=5)
        assert found[0].id == BAGS[0].id and embedder.asked == []
        dense = _documents(index, embedder, mode="dense").searching([GROUP])
        found = await dense.search(QUERY, language="en", caller=CALLER, limit=5)
        assert [p.id for p in found] == [BAGS[1].id, BAGS[0].id]  # the vector's order
        assert embedder.asked == [("query", QUERY)]
        unset = _documents(index, None, mode="dense").searching([GROUP])
        assert [p.id for p in await unset.search(QUERY, language="en", caller=CALLER, limit=5)]
        await index.close()

    asyncio.run(run())
    assert [each["fallback"] for each in _searched(caplog)] == [None, None, "no_embedder"]
    for planted in (QUERY, "Made-up bags", "made-up-bags.pdf", BAGS[0].text):
        assert holding(planted, shown(caplog=caplog)) == []


def test_the_lab_searches_dense_unless_a_mode_is_given(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    async def run() -> None:
        index = await _index(tmp_path)
        embedder = _embedder()
        shipped = IndexDocuments(index, HELD, embedder=lambda: embedder).searching([GROUP])
        found = await shipped.search(QUERY, language="en", caller=CALLER, limit=5)
        assert [p.id for p in found] == [BAGS[1].id, BAGS[0].id]  # the vector's order
        await index.close()

    asyncio.run(run())
    assert SHIPPED == "dense"
    assert [(each["mode"], each["answered"]) for each in _searched(caplog)] == [("dense", "dense")]


class Late(FakeEmbedder):
    """A query that takes 1.5 s on `clock`."""

    def __init__(self, clock: VirtualClock) -> None:
        super().__init__({QUERY: [1, 0, 0, 0]}, dimension=4)
        self.clock, self.started = clock, asyncio.Event()

    async def query(self, text: str) -> Vector:
        self.started.set()
        await self.clock.sleep(1.5)
        return await super().query(text)


def test_the_bound_on_the_embedding_is_kept(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    async def run() -> None:
        clock = VirtualClock()
        index = await _index(tmp_path, clock=clock)
        late = Late(clock)
        base = _documents(index, late).searching([GROUP])
        searching = asyncio.create_task(base.search(QUERY, language="en", caller=CALLER, limit=5))
        await late.started.wait()
        for _ in range(1000):
            if clock.next_due == EMBED_BOUND_S:
                break
            await asyncio.sleep(0.01)
        await clock.advance(EMBED_BOUND_S)
        found = await asyncio.wait_for(searching, 10)
        assert [p.id for p in found] == [BAGS[0].id, BAGS[1].id]  # by keywords alone
        await index.close()

    asyncio.run(run())
    assert [each["fallback"] for each in _searched(caplog)] == ["embedding_late"]
