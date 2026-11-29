"""The documents' index's file (agent_lab/knowledge/index.py and index_file.py, D-149), on a
scratch folder alone: a document's chunks, keyword rows and vectors written in one transaction
and read back, replaced when it is indexed again, dropped whole when it is no longer wanted, and
removed with every row; the file in WAL mode, a newer schema or a file that is not a database
refused with the file untouched; vectors that are not one finite row a chunk refused; the
keyword search's quoting with hostile queries, none reaching FTS5's query language; and a search
answered while a document is written, never waiting on it."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

import numpy as np
import pytest
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.index import INDEX_FILE, SCHEMA_VERSION, KnowledgeIndex
from agent_lab.knowledge.ranking import match_of
from t2_agentic_voice import ConfigurationError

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

BAGS = chunks_of("doc-bags0001", "Baggage allowance for the cabin", "Baggage fees at the airport")
SEATS = chunks_of("doc-seat0001", "Seat selection before the flight")
_COUNTS = (
    "SELECT COUNT(*) FROM indexed",
    "SELECT COUNT(*) FROM chunks",
    "SELECT COUNT(*) FROM chunks_fts",
    "SELECT COUNT(*) FROM vectors",
)


async def _counts(index: KnowledgeIndex) -> list[int]:
    """The rows of `indexed`, `chunks`, `chunks_fts` and `vectors`."""
    return await index.read(lambda c: [c.execute(sql).fetchone()[0] for sql in _COUNTS])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_a_documents_rows_are_written_together_and_read_back(tmp_path: Path) -> None:
    steps = Chunk(
        id="doc-bags0001-2",
        document="doc-bags0001",
        order=2,
        heading_path=("Bags", "Lost bags"),
        text="Report it:\n1. At the desk.\n2. Online.",
        part=2,
        steps=("At the desk.", "Online."),
    )

    async def run() -> None:
        index = await opened(tmp_path)
        vectors = {
            "fake": rows([1, 0], [0, 1], [1, 1]),
            "other": rows([1, 0, 0], [0, 1, 0], [0, 0, 1]),
        }
        assert await index.add_document(
            entry("doc-bags0001"), (*BAGS, steps), vectors, wanted=wanted
        )
        assert await index.add_document(
            entry("doc-seat0001", OTHER, "none"), SEATS, {}, wanted=wanted
        )
        assert await _counts(index) == [2, 4, 4, 6]
        assert [e.document for e in await index.entries()] == ["doc-bags0001", "doc-seat0001"]
        assert (await index.entries())[1] == entry("doc-seat0001", OTHER, "none")
        read = await index.chunks(["doc-seat0001-0", "gone", "doc-bags0001-2"])
        assert [(held.group, held.chunk) for held in read] == [(OTHER, SEATS[0]), (GROUP, steps)]
        await index.close()

    asyncio.run(run())


def test_a_document_indexed_again_replaces_what_it_held(tmp_path: Path) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(
            entry("doc-bags0001"), BAGS, {"fake": rows([1, 0], [0, 1])}, wanted=wanted
        )
        again = chunks_of("doc-bags0001", "Only one chunk now")
        added = await index.add_document(
            entry("doc-bags0001", embedder="other"),
            again,
            {"other": rows([1, 0, 0])},
            wanted=wanted,
        )
        assert added and await _counts(index) == [1, 1, 1, 1]
        assert (await index.entries()) == (entry("doc-bags0001", embedder="other"),)
        found = await index.search("baggage", [GROUP], mode="keywords")
        assert found.hits == ()
        await index.close()

    asyncio.run(run())


def test_a_document_no_longer_wanted_writes_nothing(tmp_path: Path) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        unwanted = Held(answer=False)
        unwanted.release.set()
        written = await index.add_document(entry("doc-bags0001"), BAGS, {}, wanted=unwanted)
        assert not written and await _counts(index) == [0, 0, 0, 0]
        await index.close()

    asyncio.run(run())


def test_a_document_removed_takes_every_row(tmp_path: Path) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(
            entry("doc-bags0001"), BAGS, {"fake": rows([1, 0], [0, 1])}, wanted=wanted
        )
        await index.add_document(
            entry("doc-seat0001"), SEATS, {"fake": rows([1, 1])}, wanted=wanted
        )
        assert await index.remove_document("doc-bags0001")
        assert not await index.remove_document("doc-bags0001")
        assert await _counts(index) == [1, 1, 1, 1]
        assert await index.chunks([chunk.id for chunk in BAGS]) == ()
        await index.close()

    asyncio.run(run())


def test_vectors_that_are_not_one_finite_row_a_chunk_are_refused(tmp_path: Path) -> None:
    nan = rows([1, 0], [0, 1])
    nan[1, 0] = np.nan

    async def run() -> None:
        index = await opened(tmp_path)
        for vectors in ({"fake": rows([1, 0])}, {"fake": nan}):
            with pytest.raises(ValueError, match="one finite row a chunk"):
                await index.add_document(entry("doc-bags0001"), BAGS, vectors, wanted=wanted)
        with pytest.raises(ValueError, match="another document"):
            await index.add_document(entry("doc-seat0001"), BAGS, {}, wanted=wanted)
        assert await _counts(index) == [0, 0, 0, 0]
        await index.close()

    asyncio.run(run())


def test_the_file_is_in_wal_mode_at_its_schema_version(tmp_path: Path) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        mode = await index.read(lambda c: c.execute("PRAGMA journal_mode").fetchone()[0])
        version = await index.read(
            lambda c: c.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        )
        assert (mode, version) == ("wal", (str(SCHEMA_VERSION),))
        await index.close()
        again = await opened(tmp_path)  # an existing file at its version opens as it is
        await again.close()

    asyncio.run(run())


def test_a_newer_schema_or_a_file_that_is_no_database_is_refused_untouched(
    tmp_path: Path,
) -> None:
    newer, broken = tmp_path / "newer", tmp_path / "broken"

    async def run() -> None:
        index = await opened(newer)
        await index.write(
            lambda c: c.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", ("99",))
        )
        await index.close()

    asyncio.run(run())
    before = _sha(newer / INDEX_FILE)
    broken.mkdir()
    (broken / INDEX_FILE).write_bytes(b"not a database at all, made up" * 40)
    for folder, said in ((newer, "newer Agent Lab"), (broken, "not a database")):
        with pytest.raises(ConfigurationError, match=said) as refused:
            asyncio.run(opened(folder))
        assert "FIX" in refused.value.message
    assert _sha(newer / INDEX_FILE) == before


def test_each_query_word_is_quoted_so_no_text_reaches_fts5s_query_language() -> None:
    assert match_of('fees "cabin" fees\x00bag') == '"fees" OR """cabin""" OR "bag"'
    assert match_of("  \x00 ") is None


@pytest.mark.parametrize(
    ("query", "found"),
    [
        ('"', ()),
        ('baggage"', (0, 1)),
        ("NEAR(baggage fees)", (1,)),  # as the phrase "near baggage" and the word "fees"
        ("baggage*", (0, 1)),
        ("text:baggage", ()),  # as the phrase "text baggage", never a column's filter
        ("{text group_id}: baggage", (0, 1)),
        ("baggage AND NOT fees", (0, 1)),
        ("'; DROP TABLE chunks; --", ()),
        ("\x00baggage", (0, 1)),
        ("^baggage", (0, 1)),
        ("(baggage", (0, 1)),
        ("-baggage +", (0, 1)),
        ("OR", ()),
        ("\N{RIGHT-TO-LEFT OVERRIDE}baggage", (0, 1)),
    ],
)
def test_a_hostile_query_is_searched_as_words(
    tmp_path: Path, query: str, found: tuple[int, ...]
) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(entry("doc-bags0001"), BAGS, {}, wanted=wanted)
        hits = (await index.search(query, [GROUP], mode="keywords")).hits
        assert {hit.chunk for hit in hits} == {BAGS[at].id for at in found}
        assert await _counts(index) == [1, 2, 2, 0]
        await index.close()

    asyncio.run(run())


def test_a_search_is_answered_while_a_document_is_written(tmp_path: Path) -> None:
    async def run() -> None:
        index = await opened(tmp_path)
        await index.add_document(entry("doc-seat0001"), SEATS, {}, wanted=wanted)
        held = Held()
        writing = asyncio.create_task(
            index.add_document(entry("doc-bags0001"), BAGS, {}, wanted=held)
        )
        await held.until_entered()
        during = await asyncio.wait_for(index.search("seat baggage", [GROUP], mode="keywords"), 10)
        assert [hit.chunk for hit in during.hits] == ["doc-seat0001-0"] and not writing.done()
        held.release.set()
        assert await writing
        after = await index.search("seat baggage", [GROUP], mode="keywords")
        assert len(after.hits) == 3
        await index.close()

    asyncio.run(run())
