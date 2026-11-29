"""The knowledge set as the arms search it (agent_lab/knowledge/arms_set.py, plan 013's K1): the
counts in code the plan registers on the committed set (apps/agent-lab/evals/knowledge/, read,
never edited), each document parsed as uploaded and chunked once: every answerable question's
span mapped to a chunk, none unmapped; and every chunk with a vector of each embedder, so the
dense arms of both search the same chunk ids. On made-up documents: a span in a table row read
with a space between its cells, a span across two chunks making both expected, a PDF's chunk
held at a partial ratio of 95, the same text unmapped in Markdown; a chunk without a vector of
one embedder counted; the chunks the local model reads in part; and the names a passage shows."""

from __future__ import annotations

import asyncio
import functools
from pathlib import Path

from agent_lab.knowledge.arms_set import (
    chunked,
    expected,
    held_of,
    indexed,
    past_tokens,
    unmapped,
    unvectored,
)
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.embed import FakeEmbedder
from agent_lab.knowledge.embed_local import MAX_PIECES
from agent_lab.knowledge.eval_set import Document, EvalSet, Group, Question, Split, load_set
from agent_lab.knowledge.index import KnowledgeIndex
from agent_lab.knowledge.normalize import for_keywords

from tests.agent_lab.knowledge.arms_support import Pieces
from tests.agent_lab.knowledge.index_support import entry, rows, wanted


@functools.cache
def _committed() -> tuple[EvalSet, dict[str, tuple[Chunk, ...]]]:
    loaded = load_set()
    return loaded, chunked(loaded)


def test_every_answerable_question_of_the_set_maps_to_a_chunk() -> None:
    loaded, chunks = _committed()
    found = expected(loaded, chunks)
    assert len(found) == sum(q.answerable for q in loaded.questions) == 140
    assert unmapped(found) == []
    ids = {chunk.id for held in chunks.values() for chunk in held}
    assert all(set(held) <= ids for held in found.values())


def test_each_embedder_has_a_vector_for_every_chunk_of_the_set(tmp_path: Path) -> None:
    loaded, chunks = _committed()
    embedders = {"local": FakeEmbedder(name="local", dimension=384)}
    embedders["t2"] = FakeEmbedder(name="t2", dimension=1024)

    async def run() -> tuple[dict[str, int], dict[str, set[str]], set[str]]:
        index = await KnowledgeIndex.open(tmp_path, normalizer=for_keywords)
        await indexed(index, loaded, chunks, embedders)
        missing = await unvectored(index, ["local", "t2"])
        rows = await index.read(
            lambda c: c.execute(
                "SELECT vectors.embedder, chunks.id FROM vectors JOIN chunks ON chunks.n = "
                "vectors.chunk"
            ).fetchall()
        )
        ids = await index.read(lambda c: {row[0] for row in c.execute("SELECT id FROM chunks")})
        await index.close()
        by: dict[str, set[str]] = {}
        for name, chunk in rows:
            by.setdefault(name, set()).add(chunk)
        return missing, by, ids

    missing, by, ids = asyncio.run(run())
    assert missing == {"local": 0, "t2": 0}
    assert ids == {chunk.id for held in chunks.values() for chunk in held}
    assert by["local"] == by["t2"] == ids and len(ids) == sum(map(len, chunks.values()))


def test_a_chunk_without_a_vector_of_an_embedder_is_counted(tmp_path: Path) -> None:
    both = (Chunk("doc-a.v1.0", "doc-a", 0, (), "One"),)
    one = (Chunk("doc-b.v1.0", "doc-b", 0, (), "Two"), Chunk("doc-b.v1.1", "doc-b", 1, (), "Three"))

    async def run() -> dict[str, int]:
        index = await KnowledgeIndex.open(tmp_path, normalizer=for_keywords)
        vectors = {"local": rows([1, 0]), "t2": rows([0, 1])}
        await index.add_document(entry("doc-a"), both, vectors, wanted=wanted)
        await index.add_document(
            entry("doc-b"), one, {"local": rows([1, 0], [0, 1])}, wanted=wanted
        )
        missing = await unvectored(index, ["local", "t2"])
        await index.close()
        return missing

    assert asyncio.run(run()) == {"local": 0, "t2": 2}


GROUP = Group(id="grp-made0001", name="Made-up", description="Made-up documents.")


def _document(name: str, kind: str) -> Document:
    return Document.model_validate(
        {
            "id": name,
            "group": GROUP.id,
            "title": name,
            "language": "en",
            "type": kind,
            "file": f"{name}.{kind}",
            "pages": 1,
        }
    )


def _question(name: str, document: str, span: str) -> Question:
    return Question(
        id=name,
        language="english",
        text="A made-up question?",
        document=document,
        facts=(f"{name}.f",),
        kinds=("direct",),
        span=span,
    )


def test_spans_map_to_their_chunks_by_the_rules() -> None:
    texts = (
        "First checked bag | 50 riyals",
        "Each passenger may bring one cabin",
        "bag of up to 7 kg. Liquids go in a clear bag.",
    )
    questions = (
        _question("row", "md", "First checked bag 50 riyals"),
        _question("across", "md", "one cabin bag of up to 7 kg"),
        _question("pdf", "pdf", "Liquids go in a cleer bag."),
        _question("not-pdf", "md", "Liquids go in a cleer bag."),
        _question("none", "md", "Pets fly in the hold"),
    )
    documents = (_document("md", "markdown"), _document("pdf", "pdf"))
    chunks = {
        name: tuple(Chunk(f"{name}.v1.{n}", name, n, (), text) for n, text in enumerate(texts))
        for name in ("md", "pdf")
    }
    split = Split(salt="made-up", items={q.id: "dev" for q in questions})
    made = EvalSet(Path(), (GROUP,), documents, questions, split)
    found = expected(made, chunks)
    assert found == {
        "row": ("md.v1.0",),
        "across": ("md.v1.1", "md.v1.2"),
        "pdf": ("pdf.v1.2",),
        "not-pdf": (),
        "none": (),
    }
    assert unmapped(found) == ["not-pdf", "none"]


def test_the_chunks_the_local_model_reads_in_part_are_counted() -> None:
    def words(n: int) -> str:
        return " ".join(["word"] * n)

    # The passage's prefix is one piece more: MAX_PIECES - 1 words fit, MAX_PIECES do not.
    chunks = {
        "doc": (
            Chunk("doc.v1.0", "doc", 0, (), words(MAX_PIECES - 1)),
            Chunk("doc.v1.1", "doc", 1, (), words(MAX_PIECES)),
        )
    }
    assert past_tokens(chunks, Pieces()) == 1
    assert past_tokens({}, Pieces()) == 0


def test_a_passage_shows_the_groups_name_and_the_documents_uploaded_name() -> None:
    loaded, _ = _committed()
    held = held_of(loaded)
    assert {g: (each.name, each.description) for g, each in held.groups().items()} == {
        group.id: (group.name, group.description) for group in loaded.groups
    }
    assert held.documents() == {document.id: document.file for document in loaded.documents}
