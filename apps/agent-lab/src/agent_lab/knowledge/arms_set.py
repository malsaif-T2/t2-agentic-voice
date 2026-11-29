"""The knowledge set as the arms search it (plan 013's K1, "Data"):

- **Chunked once** (`chunked`): each document parsed as it is uploaded, in its outlines' `type`
  under its `file` name (parse.py), then chunked (chunk.py), so every embedder's arms search the
  same chunks.
- **Indexed** (`indexed`): each document's chunks written once, with every embedder's vectors of
  their texts in the same write (index.py), each embedder's embedding of it timed (K3's rates);
  a count in code (`unvectored`) holds that each embedder has a vector for every chunk, so that
  its dense and hybrid arms search the same chunk ids as the other's.
- **Each answerable question's expected chunks** (`expected`): a chunk of its document holds its
  span when, both NFKC-folded, the parser's cell separator read as a space (the span is written
  with one space between cells) and all whitespace removed, the chunk's text holds the span's,
  or, for a PDF, when rapidfuzz's partial ratio of the two is `PDF_RATIO` or more; when no chunk
  holds it, two chunks in a row that hold it together are both expected (a span across two
  chunks). `unmapped` lists the questions mapped to no chunk, which must be none before any arm
  runs.
- **Chunks the local model reads in part** (`past_tokens`): a chunk whose passage, prefixed as
  the local model embeds it, has more pieces than it reads (`MAX_PIECES`).
- **The names a passage shows** (`held_of`): each group's name and description, and each
  document's `file` name, as the lab would hold them after the uploads.
"""

from __future__ import annotations

import asyncio
import sqlite3
import time
import unicodedata
from collections.abc import Awaitable, Callable, Mapping, Sequence
from functools import partial
from itertools import pairwise
from typing import Final

from pydantic import JsonValue
from rapidfuzz import fuzz
from t2_agentic_voice import ProviderError, get_logger

from agent_lab.knowledge import chunk as chunker
from agent_lab.knowledge.arms_pass import retried
from agent_lab.knowledge.base import HeldNames
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.embed import Embedder, Matrix
from agent_lab.knowledge.embed_local import MAX_PIECES, PREFIXES, Tokenizer
from agent_lab.knowledge.eval_set import EvalSet
from agent_lab.knowledge.index import IndexEntry, KnowledgeIndex
from agent_lab.knowledge.parse import parse
from agent_lab.knowledge.tool import Group

__all__ = [
    "CELLS",
    "PDF_RATIO",
    "bare",
    "chunked",
    "expected",
    "held_of",
    "indexed",
    "past_tokens",
    "unmapped",
    "unvectored",
]

log = get_logger(__name__)

# Between a table row's cells, as the parsers join them; and the least partial ratio at which a
# PDF's chunk holds a span (pypdf's spacing differs from the written text's).
CELLS: Final = " | "
PDF_RATIO: Final = 95.0


def chunked(eval_set: EvalSet) -> dict[str, tuple[Chunk, ...]]:
    """Each document's chunks, by its id, in the outlines' order."""
    return {
        document.id: chunker.chunk(
            document.id, parse(eval_set.path(document).read_bytes(), name=document.file)
        )
        for document in eval_set.documents
    }


def bare(text: str) -> str:
    """`text` as a span is looked for (the module's docstring): NFKC-folded, the cell separator
    read as a space, all whitespace removed."""
    return "".join(unicodedata.normalize("NFKC", text).replace(CELLS, " ").split())


def expected(
    eval_set: EvalSet, chunks: Mapping[str, Sequence[Chunk]]
) -> dict[str, tuple[str, ...]]:
    """Each answerable question's expected chunks, by its id (the module's docstring), an empty
    tuple for one mapped to none."""
    types = {document.id: document.type for document in eval_set.documents}
    found: dict[str, tuple[str, ...]] = {}
    for question in eval_set.questions:
        if not question.answerable or question.span is None:
            continue
        pdf = types[question.document] == "pdf"
        span = bare(question.span)
        texts = [(each.id, bare(each.text)) for each in chunks[question.document]]
        held = tuple(name for name, text in texts if _holds(text, span, pdf=pdf))
        if not held:
            across = (
                (a, b) for (a, at), (b, bt) in pairwise(texts) if _holds(at + bt, span, pdf=pdf)
            )
            held = next(across, ())
        found[question.id] = held
    return found


def unmapped(found: Mapping[str, Sequence[str]]) -> list[str]:
    """The questions of `found` mapped to no chunk, by id, in order."""
    return [question for question, chunks in found.items() if not chunks]


async def indexed(
    index: KnowledgeIndex,
    eval_set: EvalSet,
    chunks: Mapping[str, Sequence[Chunk]],
    embedders: Mapping[str, Embedder],
    *,
    clock: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> dict[str, dict[str, float]]:
    """Each document's `chunks` written to `index` in its group, with each of `embedders`'
    vectors of their texts, in one write a document; an embedding the provider fails is asked
    again (arms_pass.py's `retried`), and one still failing a `ProviderError` naming the step and
    the document. Each document's seconds by embedder (K3's), by its id, are returned."""
    names = "+".join(embedders) or "none"
    took: dict[str, dict[str, float]] = {}
    for document in eval_set.documents:
        held = chunks[document.id]
        texts = [each.text for each in held]
        vectors: dict[str, Matrix] = {}
        seconds: dict[str, float] = {}
        for name, embedder in embedders.items():
            start = clock()
            matrix = await retried(partial(embedder.documents, texts), f"index {name}", sleep)
            if matrix is None:
                raise ProviderError("server_error", False, details=_failed(name, document.id))
            vectors[name] = matrix
            seconds[name] = round(clock() - start, 3)
        entry = IndexEntry(document.id, document.group, chunker.VERSION, names)
        await index.add_document(entry, held, vectors, wanted=_always)
        log.info("arms_document_indexed", document=document.id, chunks=len(held), seconds=seconds)
        took[document.id] = seconds
    return took


async def unvectored(index: KnowledgeIndex, names: Sequence[str]) -> dict[str, int]:
    """By each embedder of `names`, how many of the index's chunks have no vector of it: 0 for
    each when every embedder's arms search the same chunk ids."""

    def counted(c: sqlite3.Connection) -> dict[str, int]:
        found = {}
        for name in names:
            (missing,) = c.execute(
                "SELECT COUNT(*) FROM chunks WHERE n NOT IN "
                "(SELECT chunk FROM vectors WHERE embedder = ?)",
                (name,),
            ).fetchone()
            found[name] = int(missing)
        return found

    return await index.read(counted)


def past_tokens(chunks: Mapping[str, Sequence[Chunk]], tokenizer: Tokenizer) -> int:
    """How many of `chunks` the local model reads only in part (the module's docstring)."""
    texts = [PREFIXES["passage"] + each.text.strip() for held in chunks.values() for each in held]
    return sum(len(pieces) > MAX_PIECES for pieces in tokenizer.encode(texts)) if texts else 0


def held_of(eval_set: EvalSet) -> HeldNames:
    """The set's groups and documents' names, as the lab holds them after its uploads."""
    return HeldNames(
        {group.id: Group(group.name, group.description) for group in eval_set.groups},
        {document.id: document.file for document in eval_set.documents},
    )


def _failed(embedder: str, document: str) -> dict[str, JsonValue]:
    return {"step": "index", "embedder": embedder, "document": document}


def _holds(text: str, span: str, *, pdf: bool) -> bool:
    return span in text or (pdf and fuzz.partial_ratio(span, text) >= PDF_RATIO)


def _always(c: sqlite3.Connection, document: str) -> bool:
    """Every document of the set is wanted."""
    return True
