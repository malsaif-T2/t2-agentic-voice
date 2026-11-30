"""The documents' index's file (D-149): its schema, its connections and its rows; index.py's
`KnowledgeIndex` is what the lab uses.

- **The file**, `INDEX_FILE` in the lab's folder, made its owner's alone where the system allows,
  is in WAL mode, with foreign keys on, so a document's chunks and vectors go with it. `meta`
  holds `schema_version`, read before any write: a newer one stops the start with a
  ConfigurationError, the file untouched; an older one takes the additive steps of
  `SCHEMA_STEPS`; it is never stamped down, as the saved agents' store's (store.py).
- **Tables**: the lab's store's own, which knowledge/store.py reads and writes
  (store_rows.py): `groups` (its id, name, the name casefolded, unique, its description and
  when it was added) and `documents` (its id, its group's, going with it, its name and that
  name casefolded, unique in the group, its type, size, status and why, whether it is tried
  again at the next start, its attempts, its chunks counted, its pages read reversed and when it
  was added); and the index's, named apart from them: `indexed`, one row a document indexed
  (`IndexEntry`); `chunks` (its document and group, its position, heading path, part, text and
  steps); `chunks_fts`, FTS5 with `porter unicode61` over each chunk's text as the keyword
  normalizer gives it, the group's id unindexed beside it; and `vectors`, a chunk's float32
  bytes by embedder, with their dimension. The index's rows name a document by its id alone,
  so the index is written and searched without the store's (the measurement's runner does).
- **A document's rows** are written (`added`) in one transaction that first asks `wanted`
  whether it is still wanted and writes nothing otherwise, its earlier rows replaced, or
  deleted (`removed`) inside one.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from t2_agentic_voice import ConfigurationError

from agent_lab.knowledge.chunk import Chunk

__all__ = [
    "INDEX_FILE",
    "SCHEMA_STEPS",
    "SCHEMA_VERSION",
    "IndexEntry",
    "IndexedChunk",
    "Prepared",
    "Wanted",
    "added",
    "chunk_of",
    "in_transaction",
    "opened",
    "removed",
]

INDEX_FILE: Final = "knowledge.sqlite3"
SCHEMA_VERSION: Final = 1
# The additive statements that bring a file of each older schema version to the next.
SCHEMA_STEPS: dict[int, tuple[str, ...]] = {}
# The first version's schema, which a new file is made at before its steps.
_SCHEMA: Final = (
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS groups (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
    "name_key TEXT NOT NULL UNIQUE, description TEXT NOT NULL, added_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, group_id TEXT NOT NULL "
    "REFERENCES groups (id) ON DELETE CASCADE, name TEXT NOT NULL, name_key TEXT NOT NULL, "
    "type TEXT, size INTEGER NOT NULL, status TEXT NOT NULL, why TEXT, "
    "retry INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0, "
    "chunks INTEGER NOT NULL DEFAULT 0, reversed_pages TEXT NOT NULL DEFAULT '[]', "
    "added_at TEXT NOT NULL, UNIQUE (group_id, name_key))",
    "CREATE TABLE IF NOT EXISTS indexed (document_id TEXT PRIMARY KEY, group_id TEXT NOT NULL, "
    "chunker_version INTEGER NOT NULL, embedder TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS chunks (n INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, "
    "document_id TEXT NOT NULL REFERENCES indexed (document_id) ON DELETE CASCADE, "
    "group_id TEXT NOT NULL, position INTEGER NOT NULL, heading_path TEXT NOT NULL, "
    "part INTEGER, text TEXT NOT NULL, steps TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS chunks_by_document ON chunks (document_id)",
    "CREATE INDEX IF NOT EXISTS chunks_by_group ON chunks (group_id)",
    "CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5 (text, group_id UNINDEXED, "
    "tokenize = 'porter unicode61')",
    "CREATE TABLE IF NOT EXISTS vectors (chunk INTEGER NOT NULL REFERENCES chunks (n) "
    "ON DELETE CASCADE, embedder TEXT NOT NULL, dimension INTEGER NOT NULL, "
    "vector BLOB NOT NULL, PRIMARY KEY (chunk, embedder)) WITHOUT ROWID",
)
_FIX: Final = (
    "FIX: run the newer Agent Lab on this folder, or give this one another folder "
    "(T2V_STORAGE__VAR_DIR)."
)
# What says, inside a document's write, whether the document is still wanted.
Wanted = Callable[[sqlite3.Connection, str], bool]


@dataclass(frozen=True)
class IndexEntry:
    """A document as indexed: its id, its group's, the chunker's version that chunked it, and
    the embedder it was indexed for (`none` for keywords alone)."""

    document: str
    group: str
    chunker_version: int
    embedder: str


@dataclass(frozen=True)
class IndexedChunk:
    """A chunk as the index holds it, with its group's id."""

    group: str
    chunk: Chunk


# A chunk as written: it, its text for the keyword index, and its vectors' bytes by embedder.
Prepared = tuple[Chunk, str, dict[str, bytes]]


def opened(path: Path) -> tuple[sqlite3.Connection, sqlite3.Connection]:
    """The write and the read connections of `path`, its schema made or stepped up first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():  # its owner's alone, where the system allows
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    writer = _connected(path)
    try:
        _ready(writer)
        reader = _connected(path)
    except BaseException:
        writer.close()
        raise
    reader.execute("PRAGMA query_only = ON")
    return writer, reader


def in_transaction[T](connection: sqlite3.Connection, work: Callable[[], T]) -> T:
    """`work` inside `BEGIN IMMEDIATE`, committed, or rolled back when it raises."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        done = work()
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")
    return done


def added(
    c: sqlite3.Connection, entry: IndexEntry, rows: list[Prepared], wanted: Wanted
) -> tuple[bool, str | None]:
    """`entry`'s `rows` written in one transaction when `wanted` says the document is still
    wanted; whether they were, and the group the document was in before."""

    def written() -> tuple[bool, str | None]:
        if not wanted(c, entry.document):
            return False, None
        before = removed(c, entry.document)
        c.execute(
            "INSERT INTO indexed (document_id, group_id, chunker_version, embedder) "
            "VALUES (?, ?, ?, ?)",
            (entry.document, entry.group, entry.chunker_version, entry.embedder),
        )
        for chunk, keywords, blobs in rows:
            n = c.execute(
                "INSERT INTO chunks (id, document_id, group_id, position, heading_path, part, "
                "text, steps) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    chunk.id,
                    entry.document,
                    entry.group,
                    chunk.order,
                    json.dumps(chunk.heading_path, ensure_ascii=False),
                    chunk.part,
                    chunk.text,
                    json.dumps(chunk.steps, ensure_ascii=False),
                ),
            ).lastrowid
            c.execute(
                "INSERT INTO chunks_fts (rowid, text, group_id) VALUES (?, ?, ?)",
                (n, keywords, entry.group),
            )
            c.executemany(
                "INSERT INTO vectors (chunk, embedder, dimension, vector) VALUES (?, ?, ?, ?)",
                [(n, name, len(blob) // 4, blob) for name, blob in blobs.items()],
            )
        return True, before

    return in_transaction(c, written)


def removed(c: sqlite3.Connection, document: str) -> str | None:
    """`document`'s rows deleted, inside a transaction; the group it was in, None when it had
    none."""
    row = c.execute("SELECT group_id FROM indexed WHERE document_id = ?", (document,)).fetchone()
    if row is None:
        return None
    c.execute(
        "DELETE FROM chunks_fts WHERE rowid IN (SELECT n FROM chunks WHERE document_id = ?)",
        (document,),
    )
    c.execute("DELETE FROM indexed WHERE document_id = ?", (document,))
    return str(row[0])


def chunk_of(
    chunk_id: str,
    document: str,
    group: str,
    position: int,
    heading_path: str,
    part: int | None,
    text: str,
    steps: str,
) -> IndexedChunk:
    """A `chunks` row as the chunk it holds."""
    held = Chunk(
        id=chunk_id,
        document=document,
        order=position,
        heading_path=tuple(json.loads(heading_path)),
        text=text,
        part=part,
        steps=tuple(json.loads(steps)),
    )
    return IndexedChunk(group, held)


def _connected(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _ready(connection: sqlite3.Connection) -> None:
    """WAL on, then the schema read, made or stepped up, never stamped down."""
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        version = _version(connection)
    except sqlite3.DatabaseError:
        raise ConfigurationError(
            f"Agent Lab's documents' index is not a database it can read. {_FIX}",
            details={"setting": "storage.var_dir"},
        ) from None
    if version is not None and version > SCHEMA_VERSION:
        raise ConfigurationError(
            f"Agent Lab's documents' index was written by a newer Agent Lab. {_FIX}",
            details={"setting": "storage.var_dir"},
        )
    if version == SCHEMA_VERSION:
        return
    steps = list(_SCHEMA) if version is None else []
    for each in range(version or 1, SCHEMA_VERSION):
        steps += SCHEMA_STEPS[each]

    def stepped() -> None:
        for statement in steps:
            connection.execute(statement)
        connection.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )

    in_transaction(connection, stepped)


def _version(connection: sqlite3.Connection) -> int | None:
    """The file's schema version, None for a new one."""
    held = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'meta'"
    ).fetchone()
    if held is None:
        return None
    row = connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    return None if row is None else int(row[0])
