"""The documents' indexing in the background (D-149): one worker, one document at a time, in the
order queued; no call and no route waits on it.

- **A document** goes `reading` (its start counted in `attempts`): its original read and parsed
  in a child process within its limit (parse_child.py); then `indexing`: chunked (chunk.py),
  checked against its group's cap on chunks, each chunk embedded under its heading path
  (chunk.py's `embedded_text`) by the embedder the lab runs (embedding.py; none, keywords
  alone), `SLICE` chunks at a time, the document's row
  asked for again before each slice so a delete stops its embedding; then `ready` in the one
  transaction that writes its chunks, keyword rows and vectors (index.py), once its row is still
  there, so its chunks are searchable once its vectors are in. Its work is dropped when it was
  deleted meanwhile, and its original then removed, the worker having let go of it.
- **A failure** is `failed` with why, in our words: the parser's refusal (parse.py's), "It could
  not be read" for a parse past its limit or a child that gave no answer, a document with no
  text, a group past its cap on chunks; or, when the embedder fails, a note that it is tried
  again at the next start (`retry`). An unforeseen failure is logged by its kind and the
  document failed, and the worker goes on with the next.
- **At the start** (`resumed`, by the store, before any route runs): a document left `reading`
  or `indexing` by a stop is queued again from its original, once: one started `STOPS` times is
  failed, "It could not be read"; one failed by its embedder is queued again. Once the embedder
  has settled, every `ready` document indexed by another chunker's version, or for another
  embedder while the one set runs (`Embedding.up`), is queued again after them (`stale`): an
  embedder that could not start sends none.
- **Logs** name a document by its id and counts alone, never its name or text.
"""

from __future__ import annotations

import asyncio
import collections
import sqlite3
from typing import Final

import numpy as np
from t2_agentic_voice import ProviderError, get_logger

from agent_lab.definition_fields import Limits
from agent_lab.knowledge.chunk import VERSION, chunk, embedded_text
from agent_lab.knowledge.embed import Embedder, Matrix
from agent_lab.knowledge.embedding import NONE, Embedding
from agent_lab.knowledge.index import IndexEntry, KnowledgeIndex
from agent_lab.knowledge.index_file import in_transaction
from agent_lab.knowledge.originals import Originals
from agent_lab.knowledge.parse import ParsedDocument, ParseError
from agent_lab.knowledge.parse_child import Parser, ParseStoppedError
from agent_lab.knowledge.store_rows import DocumentRow, document_rows, status_set

__all__ = [
    "COULD_NOT_READ",
    "EMBEDDER_FAILED",
    "NO_TEXT",
    "SLICE",
    "STOPS",
    "Jobs",
    "resumed",
    "stale",
]

COULD_NOT_READ: Final = "It could not be read."
NO_TEXT: Final = "It holds no text to search."
EMBEDDER_FAILED: Final = (
    "The embedding service did not answer: it is indexed again when Agent Lab next starts."
)
_GROUP_FULL: Final = (
    "It would take its group past {most:,} passages: delete a document, then upload it again."
)
# The starts after which a document left reading or indexing is failed; the chunks embedded
# before the indexing asks again whether the document is still kept.
STOPS: Final = 2
SLICE: Final = 8

log = get_logger(__name__)


def resumed(c: sqlite3.Connection) -> list[str]:
    """At the start, inside one transaction: the documents to index again, in the order added,
    and every one started `STOPS` times failed (the module's docstring)."""

    def chosen() -> list[str]:
        queued = []
        for row in document_rows(c, "status IN ('reading', 'indexing') OR retry = 1"):
            if row.status != "failed" and row.attempts >= STOPS:
                status_set(c, row.id, "failed", why=COULD_NOT_READ, retry=False)
                continue
            if row.status == "failed":
                status_set(c, row.id, "reading", why=None, retry=False, attempts=0)
            queued.append(row.id)
        return queued

    return in_transaction(c, chosen)


def stale(c: sqlite3.Connection, embedding: Embedding) -> list[str]:
    """Inside one transaction: each `ready` document indexed by another chunker's version, or
    for another embedder while the one set runs, set `reading` to be indexed again."""

    def chosen() -> list[str]:
        indexed = {
            document: (version, embedder)
            for document, version, embedder in c.execute(
                "SELECT document_id, chunker_version, embedder FROM indexed"
            ).fetchall()
        }
        queued = []
        for row in document_rows(c, "status = 'ready'"):
            version, embedder = indexed.get(row.id, (None, None))
            if version != VERSION or (embedding.up and embedder != embedding.name):
                status_set(c, row.id, "reading", attempts=0)
                queued.append(row.id)
        return queued

    return in_transaction(c, chosen)


class Jobs:
    """The worker (the module's docstring) over `index`, the `originals`, the `embedding` and
    the `parser`, each group's chunks counted against `limits`."""

    def __init__(
        self,
        index: KnowledgeIndex,
        originals: Originals,
        embedding: Embedding,
        parser: Parser,
        limits: Limits,
    ) -> None:
        self._index, self._originals, self._embedding = index, originals, embedding
        self._parser, self._limits = parser, limits
        self._waiting: collections.deque[str] = collections.deque()
        self._wake, self._done = asyncio.Event(), asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def start(self, queued: list[str]) -> None:
        """Index `queued` first, then each one queued after, until `aclose`."""
        self._waiting.extend(queued)
        self._task = asyncio.create_task(self._run(), name="agent-lab indexing")

    def queued(self, document: str) -> None:
        """Index `document` after those queued before it."""
        self._waiting.append(document)
        self._done.clear()
        self._wake.set()

    async def idle(self) -> None:
        """Back once every document queued has been indexed or failed."""
        await self._done.wait()

    async def aclose(self) -> None:
        """Stop the worker, a parse under way killed; the document it held left to the next
        start."""
        if self._task is not None:
            self._task.cancel()
            await asyncio.wait({self._task})

    async def _run(self) -> None:
        await self._embedding.settled()
        self._waiting.extend(await self._index.write(lambda c: stale(c, self._embedding)))
        while True:
            if not self._waiting:
                self._done.set()
                self._wake.clear()
                await self._wake.wait()
                continue
            document = self._waiting.popleft()
            try:
                group = await self._indexed(document)
            except Exception as error:  # an unforeseen failure: the document's, never the worker's
                log.error("document_not_indexed", document_id=document, kind=type(error).__name__)
                await self._failed(document, COULD_NOT_READ)
                continue
            if group is not None and not await self._held(document):
                await self._originals.removed(group, document)  # deleted meanwhile

    async def _indexed(self, document: str) -> str | None:
        """`document` indexed, or failed with why; its group's id, None when it is not held."""
        row = await self._index.write(lambda c: _started(c, document))
        if row is None:
            return None
        parsed = await self._parsed(row)
        if parsed is None:
            return row.group
        chunks = chunk(document, parsed)
        if not chunks:
            await self._failed(document, NO_TEXT)
            return row.group
        n, most = len(chunks), self._limits.group_chunks
        if not await self._index.write(lambda c: _indexing(c, row, parsed, n, most)):
            return row.group
        embedder = self._embedding.current()
        vectors: dict[str, Matrix] = {}
        if embedder is not None:
            try:
                embedded = await self._embedded(
                    embedder, document, [embedded_text(c) for c in chunks]
                )
            except ProviderError as error:
                log.warning("document_embedding_failed", document_id=document, kind=error.kind)
                await self._failed(document, EMBEDDER_FAILED, retry=True)
                return row.group
            if embedded is None:
                return row.group  # deleted meanwhile
            vectors[embedder.name] = embedded
        name = NONE if embedder is None else embedder.name
        entry = IndexEntry(document, row.group, VERSION, name)

        def ready(c: sqlite3.Connection, held: str) -> bool:
            return status_set(c, held, "ready", why=None, retry=False, chunks=n)

        written = await self._index.add_document(entry, chunks, vectors, wanted=ready)
        log.info("document_indexed", document_id=document, chunks=n, embedder=name, kept=written)
        return row.group

    async def _embedded(self, embedder: Embedder, document: str, texts: list[str]) -> Matrix | None:
        """`texts`' vectors, `SLICE` at a time, so a document deleted meanwhile stops its
        embedding at the next slice; None when it was."""
        parts: list[Matrix] = []
        for start in range(0, len(texts), SLICE):
            if start and not await self._held(document):
                return None
            parts.append(await embedder.documents(texts[start : start + SLICE]))
        return np.concatenate(parts)

    async def _parsed(self, row: DocumentRow) -> ParsedDocument | None:
        """`row`'s original parsed; None, the document failed with why, when it cannot be."""
        try:
            data = await self._originals.read(row.group, row.id)
        except OSError as error:
            log.warning("document_not_read", document_id=row.id, kind=type(error).__name__)
            await self._failed(row.id, COULD_NOT_READ)
            return None
        try:
            return await self._parser(data, row.extension)
        except ParseError as error:
            log.info("document_refused", document_id=row.id, fault=error.fault)
            await self._failed(row.id, error.message)
        except ParseStoppedError:
            log.warning("document_parse_stopped", document_id=row.id)
            await self._failed(row.id, COULD_NOT_READ)
        return None

    async def _held(self, document: str) -> bool:
        return await self._index.read(lambda c: _kept(c, document))

    async def _failed(self, document: str, why: str, *, retry: bool = False) -> None:
        await self._index.write(lambda c: status_set(c, document, "failed", why=why, retry=retry))


def _started(c: sqlite3.Connection, document: str) -> DocumentRow | None:
    """`document` set `reading`, its start counted; its row, None when it is not held."""

    def started() -> DocumentRow | None:
        rows = document_rows(c, "id = ?", document)
        if not rows:
            return None
        status_set(c, document, "reading", why=None, attempts=rows[0].attempts + 1)
        return rows[0]

    return in_transaction(c, started)


def _indexing(
    c: sqlite3.Connection, row: DocumentRow, parsed: ParsedDocument, n: int, most: int
) -> bool:
    """`row` set `indexing` with its type and pages, or failed past its group's cap on chunks;
    whether it goes on."""

    def counted() -> bool:
        (others,) = c.execute(
            "SELECT COALESCE(SUM(chunks), 0) FROM documents WHERE group_id = ? AND id != ?",
            (row.group, row.id),
        ).fetchone()
        read = {"type": parsed.format, "reversed_pages": parsed.reversed_pages}
        if others + n > most:
            why = _GROUP_FULL.format(most=most)
            status_set(c, row.id, "failed", why=why, retry=False, **read)
            return False
        return status_set(c, row.id, "indexing", **read)

    return in_transaction(c, counted)


def _kept(c: sqlite3.Connection, document: str) -> bool:
    return c.execute("SELECT 1 FROM documents WHERE id = ?", (document,)).fetchone() is not None
