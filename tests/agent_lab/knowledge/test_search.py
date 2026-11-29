"""The documents' search (agent_lab/knowledge/index.py and ranking.py, D-149), on a scratch folder
alone: the fused order on fixed vectors, beside each list's own; the query's embedding waited for
at most a second on the library's virtual clock, past it keywords alone and the answer saying
so, as when it fails or no embedder is set; a vector given used as it is, its dimension checked;
the vectors of the active embedder read alone, a row of another dimension skipped; a search while
a change of embedder indexes again; and a document removed while it is searched."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import pytest
from agent_lab.knowledge.embed import FakeEmbedder, Vector
from agent_lab.knowledge.ranking import EMBED_BOUND_S, RRF_K, Hit, Mode, fused
from agent_lab.knowledge.vectors import GroupVectors, HeldVectors
from t2_agentic_voice import ProviderError
from t2_agentic_voice.testing.text_side import VirtualClock

from tests.agent_lab.knowledge.index_support import (
    GROUP,
    OTHER,
    Held,
    chunks_of,
    entry,
    opened,
    rows,
    wanted,
)
from tests.leaks import holding, shown

# Four chunks: "baggage fees" ranks c1 first by keywords (both words), c0 second (one word); the
# query's vector ranks c2, c0, c3, c1 by cosine.
CHUNKS = chunks_of(
    "doc-bags0001",
    "Baggage allowance in the cabin",
    "Baggage fees at the desk",
    "Refunds for a cancelled flight",
    "Seat selection",
)
QUERY = "baggage fees"
VECTORS = rows([0.8, 0.6, 0, 0], [0, 1, 0, 0], [1, 0, 0, 0], [0.6, 0.8, 0, 0])
EMBEDDER = FakeEmbedder({QUERY: [1, 0, 0, 0]}, dimension=4)
PLANTED = "Made-up question 3302 about a missed flight"


def _ids(hits: Sequence[Hit]) -> list[str]:
    return [hit.chunk for hit in hits]


def test_the_fused_order_on_fixed_vectors(tmp_path: Path) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(entry("doc-bags0001"), CHUNKS, {"fake": VECTORS}, wanted=wanted)
        keywords = await index.search(QUERY, [GROUP], embedder=EMBEDDER, mode="keywords")
        dense = await index.search(QUERY, [GROUP], embedder=EMBEDDER, mode="dense")
        hybrid = await index.search(QUERY, [GROUP], embedder=EMBEDDER)
        ids = [chunk.id for chunk in CHUNKS]
        assert _ids(keywords.hits) == [ids[1], ids[0]] and keywords.hits[0].score > 0
        assert _ids(dense.hits) == [ids[2], ids[0], ids[3], ids[1]]
        assert [round(hit.score, 4) for hit in dense.hits] == [1.0, 0.8, 0.6, 0.0]
        # c0: 1/62 + 1/62; c1: 1/61 + 1/64; c2: 1/61; c3: 1/63
        assert _ids(hybrid.hits) == [ids[0], ids[1], ids[2], ids[3]]
        assert [hit.rank for hit in hybrid.hits] == [1, 2, 3, 4]
        assert hybrid.hits[0].score == pytest.approx(2 / (RRF_K + 2))
        assert (hybrid.mode, hybrid.answered, hybrid.fallback) == ("hybrid", "hybrid", None)
        timings = hybrid.timings
        assert None not in (timings.embedding, timings.keywords, timings.dense, timings.fuse)
        assert keywords.timings.embedding is None and dense.timings.keywords is None
        await index.close()

    asyncio.run(run())


def test_rrf_counts_each_lists_rank_and_keeps_the_top_five() -> None:
    lists = [["a", "b", "c", "d", "e", "f"], ["f", "e", "a"]]
    order = [chunk for chunk, _ in fused(lists)]
    assert order == ["a", "f", "e", "b", "c"]


class Slow(FakeEmbedder):
    """A fake whose query takes `seconds` on `clock`, `asked` set once it is asked."""

    def __init__(self, clock: VirtualClock, seconds: float) -> None:
        super().__init__({QUERY: [1, 0, 0, 0]}, dimension=4)
        self.clock, self.seconds, self.started = clock, seconds, asyncio.Event()

    async def query(self, text: str) -> Vector:
        self.started.set()
        await self.clock.sleep(self.seconds)
        return await super().query(text)


async def _until(ready: Callable[[], bool]) -> None:
    """Back once `ready()`, within a few real seconds."""
    for _ in range(1000):
        if ready():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("not ready in time")


@pytest.mark.parametrize(
    ("mode", "seconds"), [("hybrid", 0.9), ("dense", 0.9), ("hybrid", 1.5), ("dense", 1.5)]
)
def test_the_embedding_is_waited_for_a_second_at_most(
    tmp_path: Path, mode: Mode, seconds: float
) -> None:
    late = seconds > EMBED_BOUND_S

    async def run() -> None:
        clock = VirtualClock()
        index = await opened(tmp_path, clock=clock.now, sleep=clock.sleep)
        await index.add_document(entry("doc-bags0001"), CHUNKS, {"fake": VECTORS}, wanted=wanted)
        slow = Slow(clock, seconds)
        searching = asyncio.create_task(index.search(QUERY, [GROUP], embedder=slow, mode=mode))
        await slow.started.wait()
        if late:  # the search waits on the bound, its keywords found first
            await _until(lambda: clock.next_due == EMBED_BOUND_S)
            await clock.advance(EMBED_BOUND_S - 0.01)
            assert not searching.done()
        await clock.advance(0.95 if not late else 1.0)
        found = await asyncio.wait_for(searching, 10)
        if late:
            assert (found.answered, found.fallback) == ("keywords", "embedding_late")
            assert found.timings.embedding == pytest.approx(1000.0)
            assert found.timings.dense is None and found.timings.keywords is not None
            assert _ids(found.hits) == [CHUNKS[1].id, CHUNKS[0].id]
        else:
            assert (found.answered, found.fallback) == (mode, None)
            assert found.timings.embedding == pytest.approx(900.0)
        await index.close()

    asyncio.run(run())


class Failing(FakeEmbedder):
    async def query(self, text: str) -> Vector:
        raise ProviderError("timeout", True, details={"step": "query", "error": "ReadTimeout"})


def test_a_failed_embedding_or_none_set_answers_from_keywords_alone(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(entry("doc-bags0001"), CHUNKS, {"fake": VECTORS}, wanted=wanted)
        failed = await index.search(PLANTED + " fees", [GROUP], embedder=Failing(dimension=4))
        unset = await index.search(QUERY, [GROUP], mode="dense")
        assert (failed.answered, failed.fallback) == ("keywords", "embedding_failed")
        assert (unset.answered, unset.fallback) == ("keywords", "no_embedder")
        assert CHUNKS[1].id in _ids(failed.hits) and len(unset.hits) == 2
        await index.close()

    asyncio.run(run())
    assert "documents_search_embedding_failed" in caplog.text
    assert holding(PLANTED, shown(caplog=caplog)) == []


def test_a_vector_given_is_used_as_it_is_its_dimension_checked(tmp_path: Path) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(entry("doc-bags0001"), CHUNKS, {"fake": VECTORS}, wanted=wanted)
        embedder = FakeEmbedder(dimension=4)
        given = np.asarray([0, 1, 0, 0], np.float32)
        found = await index.search(QUERY, [GROUP], embedder=embedder, mode="dense", vector=given)
        assert found.hits[0].chunk == CHUNKS[1].id and embedder.asked == []
        with pytest.raises(ValueError, match="dimension"):
            await index.search(QUERY, [GROUP], embedder=embedder, vector=given[:3])
        await index.close()

    asyncio.run(run())


def test_only_the_active_embedders_vectors_are_read_their_dimension_checked(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    six = FakeEmbedder({QUERY: [0, 0, 0, 0, 0, 1]}, name="six", dimension=6)
    other = rows(*([0.0] * at + [1.0] + [0.0] * (5 - at) for at in (5, 4, 3, 2)))

    async def run() -> None:
        index = await opened(tmp_path)
        vectors = {"fake": VECTORS, "six": other}
        await index.add_document(entry("doc-bags0001"), CHUNKS, vectors, wanted=wanted)
        found = await index.search(QUERY, [GROUP], embedder=six, mode="dense")
        assert _ids(found.hits)[0] == CHUNKS[0].id and len(found.hits) == 4
        await index.write(
            lambda c: c.execute(
                "UPDATE vectors SET dimension = 5 WHERE embedder = 'six' AND chunk = "
                "(SELECT n FROM chunks WHERE id = ?)",
                (CHUNKS[0].id,),
            )
        )
        fresh = await opened(tmp_path)  # a new index holds no vectors yet
        found = await fresh.search(QUERY, [GROUP], embedder=six, mode="dense")
        assert CHUNKS[0].id not in _ids(found.hits) and len(found.hits) == 3
        await fresh.close()
        await index.close()

    asyncio.run(run())
    assert "documents_vectors_skipped" in caplog.text


def test_a_search_while_a_change_of_embedder_indexes_again(tmp_path: Path) -> None:
    seats = chunks_of("doc-seat0001", "Seat fees for the front row")
    six = FakeEmbedder({QUERY: [1, 0, 0, 0, 0, 0]}, name="six", dimension=6)

    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(entry("doc-bags0001"), CHUNKS, {"fake": VECTORS}, wanted=wanted)
        await index.add_document(
            entry("doc-seat0001"), seats, {"fake": rows([1, 0, 0, 0])}, wanted=wanted
        )
        held = Held()
        again = {"six": rows(*([1.0, 0, 0, 0, 0, at] for at in range(4)))}
        writing = asyncio.create_task(
            index.add_document(entry("doc-bags0001", embedder="six"), CHUNKS, again, wanted=held)
        )
        await held.until_entered()
        during = await asyncio.wait_for(index.search(QUERY, [GROUP], embedder=six), 10)
        assert during.answered == "hybrid" and during.timings.dense is not None
        assert set(_ids(during.hits)) == {CHUNKS[0].id, CHUNKS[1].id, seats[0].id}  # keywords
        held.release.set()
        await writing
        dense = await index.search(QUERY, [GROUP], embedder=six, mode="dense")
        assert set(_ids(dense.hits)) == {chunk.id for chunk in CHUNKS}  # the seats' has no six
        hybrid = await index.search(QUERY, [GROUP], embedder=six)
        assert seats[0].id in _ids(hybrid.hits)  # found by keywords alone
        assert [e.embedder for e in await index.entries()] == ["fake", "six"]
        await index.close()

    asyncio.run(run())


class Waiting(FakeEmbedder):
    """A fake whose query waits for `release`, `started` set once it is asked."""

    def __init__(self) -> None:
        super().__init__({QUERY: [1, 0, 0, 0]}, dimension=4)
        self.started, self.release = asyncio.Event(), asyncio.Event()

    async def query(self, text: str) -> Vector:
        self.started.set()
        await self.release.wait()
        return await super().query(text)


@pytest.mark.parametrize("mode", ["dense", "hybrid"])
def test_a_document_removed_while_it_is_searched(tmp_path: Path, mode: Mode) -> None:
    seats = chunks_of("doc-seat0001", "Seat fees for the front row")

    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(entry("doc-bags0001"), CHUNKS, {"fake": VECTORS}, wanted=wanted)
        await index.add_document(
            entry("doc-seat0001"), seats, {"fake": rows([1, 0, 0, 0])}, wanted=wanted
        )
        embedder = Waiting()
        await index.warm([GROUP, OTHER], embedder)
        searching = asyncio.create_task(index.search(QUERY, [GROUP], embedder=embedder, mode=mode))
        await embedder.started.wait()
        assert await index.remove_document("doc-bags0001")
        embedder.release.set()
        found = await asyncio.wait_for(searching, 10)
        left = await index.chunks(_ids(found.hits))
        assert [held.chunk.id for held in left] == [seats[0].id]
        if mode == "dense":
            assert _ids(found.hits) == [seats[0].id]
        after = await index.search(
            QUERY, [GROUP], embedder=FakeEmbedder({QUERY: [1, 0, 0, 0]}, dimension=4)
        )
        assert _ids(after.hits) == [seats[0].id]
        await index.close()

    asyncio.run(run())


def test_vectors_loaded_while_their_group_changes_are_not_kept() -> None:
    held, loads = HeldVectors(), []

    def load(group: str, embedder: str, dimension: int) -> GroupVectors:
        loads.append(group)
        if len(loads) == 1:
            held.changed(group)  # a document added while the first load read its rows
        return GroupVectors(("c",), np.ones((1, dimension), np.float32))

    for _ in range(3):
        held.of(GROUP, "fake", 4, load)
    held.changed(OTHER)
    held.of(GROUP, "fake", 4, load)
    assert loads == [GROUP, GROUP]
