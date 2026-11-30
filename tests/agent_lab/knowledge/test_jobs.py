"""The documents' indexing in the background (agent_lab/knowledge/jobs.py, store.py; D-149), on
a scratch folder alone, with made-up embedders: a document going reading, indexing and ready,
each chunk embedded with its heading path before its text and searchable once in, named by its
group and document; each refusal failed with why; a group past its cap on chunks; an
embedder's failure tried again at the next start; a document stopped while indexing indexed
again once from its original, then failed; a change of chunker or embedder indexed again, and
none for an embedder that could not start; and the query NFKC-folded before its embedding.
Every group, document and text is made up."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import unicodedata
from pathlib import Path
from typing import Final

import pytest
from agent_lab.knowledge.chunk import VERSION, chunk, passage_source, passage_title
from agent_lab.knowledge.embed import FakeEmbedder
from agent_lab.knowledge.embedding import Embedding
from agent_lab.knowledge.index import INDEX_FILE
from agent_lab.knowledge.jobs import COULD_NOT_READ, EMBEDDER_FAILED, NO_TEXT
from agent_lab.knowledge.store import KnowledgeStore
from t2_agentic_voice import Caller

from tests.agent_lab.knowledge.store_support import (
    BAGS,
    TEXT,
    Counted,
    FailingIndexing,
    Gated,
    in_process,
    opened,
    rows,
    uploaded,
)
from tests.leaks import holding, shown

CALLER: Final = Caller(subject="made-up-subject")
TWO: Final = b"# Fees\n\nA made-up bag costs 40 riyals.\n\n# Hours\n\nThe desk opens at seven.\n"


async def _search(store: KnowledgeStore, group: str, query: str) -> list[str]:
    """The titles of what a search of `group` for `query` finds."""
    base = store.searches.searching([group])
    found = await base.search(query, language="en", caller=CALLER, limit=5)
    return [each.title for each in found]


def test_a_document_goes_reading_indexing_ready_its_chunks_embedded_under_their_headings(
    tmp_path: Path,
) -> None:
    gated = Gated()

    async def run() -> None:
        # A passage's heading path first: the owner's measurement of 2026-11-30 (plan 013).
        fees = "Fees\nA made-up bag costs 40 riyals."
        hours = "Hours\nThe desk opens at seven."
        given = {fees: [1, 0, 0, 0], hours: [0, 1, 0, 0], "made-up bag": [1, 0, 0, 0]}
        embedder = FakeEmbedder(given, dimension=4)
        store = await opened(tmp_path, embedder=embedder, parser=gated)
        try:
            group = await store.made(BAGS)
            document = await uploaded(store, group, "made-up-fees.md", TWO)
            await gated.entered.wait()
            assert rows(tmp_path) == [(document, "reading", None)]
            gated.release.set()
            await store.jobs.idle()
            view = await store.group(group, {})
            assert view is not None and view.chunks == 2
            (shown,) = view.documents
            assert (shown.status, shown.type, shown.why) == ("ready", "markdown", None)
            chunks = chunk(document, await in_process(TWO, "md"))
            assert embedder.asked == [("passage", fees), ("passage", hours)]
            titles = await _search(store, group, "made-up bag")
            assert titles[0] == passage_title(BAGS.name, "made-up-fees.md", chunks[0])
            found = await store.searches.searching([group]).search(
                "made-up bag", language="en", caller=CALLER, limit=1
            )
            assert found[0].source == passage_source(BAGS.name, "made-up-fees.md")
        finally:
            await store.close()

    asyncio.run(run())


def test_the_query_is_folded_by_nfkc_before_its_embedding(tmp_path: Path) -> None:
    embedder = FakeEmbedder(dimension=4)
    query = "ﻻام"  # an Arabic presentation form, then two letters

    async def run() -> None:
        store = await opened(tmp_path, embedder=embedder)
        try:
            group = await store.made(BAGS)
            await uploaded(store, group, "made-up.md")
            await store.jobs.idle()
            await _search(store, group, query)
        finally:
            await store.close()

    asyncio.run(run())
    assert ("query", unicodedata.normalize("NFKC", query)) in embedder.asked
    assert ("query", query) not in embedder.asked


@pytest.mark.parametrize(
    ("name", "data", "why"),
    [
        ("made-up.pdf", TEXT, "It could not be read as its type."),
        ("made-up.txt", b"", NO_TEXT),
        ("made-up.txt", b"\xff\xfe\xfa made up", None),
    ],
)
def test_each_refusal_fails_the_document_with_why(
    tmp_path: Path, name: str, data: bytes, why: str | None
) -> None:
    async def run() -> None:
        store = await opened(tmp_path)
        try:
            group = await store.made(BAGS)
            await uploaded(store, group, name, data)
            await store.jobs.idle()
        finally:
            await store.close()

    asyncio.run(run())
    ((_, status, said),) = rows(tmp_path)
    assert status == "failed" and said and (why is None or said == why)


def test_a_document_past_its_groups_cap_on_chunks_is_failed(tmp_path: Path) -> None:
    from agent_lab.definition_fields import LIMITS

    async def run() -> None:
        store = await opened(tmp_path, limits=LIMITS.model_copy(update={"group_chunks": 1}))
        try:
            group = await store.made(BAGS)
            await uploaded(store, group, "made-up.md", TWO)
            await store.jobs.idle()
            assert await _search(store, group, "made-up bag") == []
        finally:
            await store.close()

    asyncio.run(run())
    ((_, status, why),) = rows(tmp_path)
    assert status == "failed" and "past 1 passages" in why


def test_an_embedders_failure_is_tried_again_at_the_next_start(tmp_path: Path) -> None:
    async def run() -> None:
        store = await opened(tmp_path, embedder=FailingIndexing(dimension=4))
        group = await store.made(BAGS)
        await uploaded(store, group, "made-up.md")
        await store.jobs.idle()
        await store.close()
        assert [row[1:] for row in rows(tmp_path)] == [("failed", EMBEDDER_FAILED)]
        store = await opened(tmp_path, embedder=FakeEmbedder(dimension=4))
        try:
            await store.jobs.idle()
            assert await _search(store, group, "made-up bag")
        finally:
            await store.close()

    asyncio.run(run())
    assert [row[1:] for row in rows(tmp_path)] == [("ready", None)]


async def _stopped_in_its_parse(folder: Path) -> None:
    """The store opened on `folder`, then stopped while its first document is parsed."""
    gated = Gated()
    store = await opened(folder, parser=gated)
    await gated.entered.wait()
    await store.close()


async def _uploaded_and_stopped(folder: Path) -> str:
    """A document uploaded, then the store stopped while it is parsed; its group's id."""
    gated = Gated()
    store = await opened(folder, parser=gated)
    group = await store.made(BAGS)
    await uploaded(store, group, "made-up.md")
    await gated.entered.wait()
    await store.close()
    return group


async def _indexed_again(folder: Path) -> list[str]:
    """The store opened on `folder` until it is idle: each parse it made."""
    counted = Counted()
    store = await opened(folder, parser=counted)
    try:
        await store.jobs.idle()
    finally:
        await store.close()
    return counted.asked


def test_a_document_stopped_while_indexing_is_indexed_again_from_its_original(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        await _uploaded_and_stopped(tmp_path)
        assert rows(tmp_path, "SELECT status, attempts FROM documents") == [("reading", 1)]
        assert await _indexed_again(tmp_path) == ["md"]  # nothing uploaded again

    asyncio.run(run())
    assert [row[1:] for row in rows(tmp_path)] == [("ready", None)]
    assert rows(tmp_path, "SELECT COUNT(*) FROM chunks") == [(1,)]


def test_a_document_stopped_twice_is_failed_and_never_parsed_again(tmp_path: Path) -> None:
    async def run() -> None:
        await _uploaded_and_stopped(tmp_path)
        await _stopped_in_its_parse(tmp_path)
        assert rows(tmp_path, "SELECT status, attempts FROM documents") == [("reading", 2)]
        assert await _indexed_again(tmp_path) == []
        assert await _indexed_again(tmp_path) == []

    asyncio.run(run())
    assert [row[1:] for row in rows(tmp_path)] == [("failed", COULD_NOT_READ)]


def test_a_change_of_embedder_or_chunker_indexes_again_one_not_started_none(
    tmp_path: Path,
) -> None:
    async def started(held: Embedding) -> list[str]:
        counted = Counted()
        store = await opened(tmp_path, parser=counted, held=held)
        try:
            await store.jobs.idle()
        finally:
            await store.close()
        return counted.asked

    async def run() -> None:
        store = await opened(tmp_path, embedder=FakeEmbedder(dimension=4))
        group = await store.made(BAGS)
        await uploaded(store, group, "made-up.md")
        await store.jobs.idle()
        await store.close()
        assert await started(Embedding("t2", embedder=FakeEmbedder(dimension=4))) == []
        assert await started(Embedding("t2", why="made up: not started")) == []
        other = FakeEmbedder(name="other", dimension=4)
        assert await started(Embedding("t2", embedder=other)) == ["md"]
        assert await started(Embedding("none")) == ["md"]
        with sqlite3.connect(tmp_path / INDEX_FILE) as db:
            db.execute("UPDATE indexed SET chunker_version = 0")
        assert await started(Embedding("none")) == ["md"]

    asyncio.run(run())
    embedders = rows(tmp_path, "SELECT embedder, chunker_version FROM indexed")
    assert embedders == [("none", VERSION)] and VERSION == 2


def test_no_log_line_names_a_document_its_text_or_a_query(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    name, words, query = "zq-planted-name.md", b"zq planted words", "zq planted query"

    async def run() -> None:
        store = await opened(tmp_path)
        try:
            group = await store.made(BAGS)
            kept = await uploaded(store, group, name, b"# zq planted heading\n\n" + words)
            await uploaded(store, group, "zq-planted-refused.pdf", words)
            await store.jobs.idle()
            await _search(store, group, query)
            await store.removed(group, kept)
            await store.deleted(group)
        finally:
            await store.close()

    asyncio.run(run())
    surfaces = shown(caplog=caplog)
    for planted in (name, "zq-planted-refused", words.decode(), query, "zq planted heading"):
        assert holding(planted, surfaces) == [], planted
    messages = {record.getMessage() for record in caplog.records}
    assert {"document_uploaded", "document_indexed", "document_refused"} <= messages
