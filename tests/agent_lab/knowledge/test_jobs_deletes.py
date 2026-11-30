"""Deletes beside the indexing and the searches (agent_lab/knowledge/store.py, jobs.py, base.py;
D-149), on real threads, on a scratch folder alone: a document and a group deleted while a
document of theirs is indexed leave no chunk, vector, index row or original once the worker lets
go of it, and the next document is indexed; one deleted while it is embedded stops its embedding
at the next slice; a group and a document deleted while a call's search
runs are left out of what it finds. Every group, document and text is made up for the test."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Final, Literal

import pytest
from agent_lab.knowledge.embed import FakeEmbedder, Matrix, Vector
from agent_lab.knowledge.jobs import SLICE
from t2_agentic_voice import Caller

from tests.agent_lab.knowledge.store_support import (
    BAGS,
    CAFE,
    OTHER_TEXT,
    Gated,
    files,
    opened,
    rows,
    uploaded,
)

CALLER: Final = Caller(subject="made-up-subject")
COUNTS: Final = (
    "SELECT (SELECT COUNT(*) FROM chunks), (SELECT COUNT(*) FROM vectors), "
    "(SELECT COUNT(*) FROM indexed), (SELECT COUNT(*) FROM chunks_fts)"
)


class HeldQueries(FakeEmbedder):
    """A made-up embedder whose queries wait, once `holding` is set, until `release` is."""

    def __init__(self) -> None:
        super().__init__(dimension=4)
        self.holding, self.entered, self.release = False, asyncio.Event(), asyncio.Event()

    async def query(self, text: str) -> Vector:
        if self.holding:
            self.entered.set()
            await self.release.wait()
        return await super().query(text)


@pytest.mark.parametrize("deleted", ["document", "group"])
def test_a_delete_while_indexing_drops_its_work_and_the_next_is_indexed(
    tmp_path: Path, deleted: Literal["document", "group"]
) -> None:
    gated = Gated()

    async def run() -> None:
        store = await opened(tmp_path, parser=gated)
        try:
            group, other = await store.made(BAGS), await store.made(CAFE)
            first = await uploaded(store, group, "made-up.md")
            after = await uploaded(store, other, "made-up-cafe.md", OTHER_TEXT)
            await gated.entered.wait()
            if deleted == "document":
                assert await store.removed(group, first)
            else:
                assert await store.deleted(group)
            gated.release.set()
            await store.jobs.idle()
            assert store.documents() == {after: "made-up-cafe.md"}
        finally:
            await store.close()
        assert rows(tmp_path) == [(after, "ready", None)]
        assert rows(tmp_path, COUNTS) == [(1, 1, 1, 1)]  # the next document's alone
        assert files(tmp_path) == [f"documents/{other}", f"documents/{other}/{after}"]

    asyncio.run(run())


class HeldIndexing(FakeEmbedder):
    """A made-up embedder whose first passages' request waits until `release` is set."""

    def __init__(self) -> None:
        super().__init__(dimension=4)
        self.entered, self.release = asyncio.Event(), asyncio.Event()

    async def documents(self, texts: Sequence[str]) -> Matrix:
        self.entered.set()
        await self.release.wait()
        return await super().documents(texts)


def test_a_delete_while_embedding_stops_it_at_the_next_slice(tmp_path: Path) -> None:
    embedder = HeldIndexing()
    headed = b"".join(f"# Part {n}\n\nMade-up text {n}.\n\n".encode() for n in range(SLICE + 2))

    async def run() -> None:
        store = await opened(tmp_path, embedder=embedder)
        try:
            group = await store.made(BAGS)
            document = await uploaded(store, group, "made-up.md", headed)
            await embedder.entered.wait()
            assert await store.removed(group, document)
            embedder.release.set()
            await store.jobs.idle()
        finally:
            await store.close()

    asyncio.run(run())
    assert len(embedder.asked) == SLICE  # the first slice alone
    assert rows(tmp_path, COUNTS) == [(0, 0, 0, 0)] and files(tmp_path) == []


@pytest.mark.parametrize("deleted", ["document", "group"])
def test_a_delete_while_a_call_searches_is_left_out_of_what_it_finds(
    tmp_path: Path, deleted: Literal["document", "group"]
) -> None:
    embedder = HeldQueries()

    async def run() -> list[str]:
        store = await opened(tmp_path, embedder=embedder)
        try:
            group = await store.made(BAGS)
            document = await uploaded(store, group, "made-up.md")
            await store.jobs.idle()
            base = store.searches.searching([group])
            assert await base.search("made-up bag", language="en", caller=CALLER, limit=5)
            embedder.holding = True
            searching = asyncio.ensure_future(
                base.search("made-up bag", language="en", caller=CALLER, limit=5)
            )
            await embedder.entered.wait()
            if deleted == "document":
                assert await store.removed(group, document)
            else:
                assert await store.deleted(group)
            embedder.release.set()
            return [each.title for each in await searching]
        finally:
            await store.close()

    assert asyncio.run(run()) == []
    assert rows(tmp_path, COUNTS) == [(0, 0, 0, 0)] and files(tmp_path) == []
