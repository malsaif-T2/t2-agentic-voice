"""The rows of the groups and documents the lab keeps (D-149), on the index's write connection
(index_file.py owns their tables): each function runs on a connection, each that writes inside
`BEGIN IMMEDIATE` (index_file.py's `in_transaction`), so two at once are counted one after the
other.

- **A group**'s name is unique in the lab whatever its case (its casefolded `name_key`); a
  create counts the groups against `Limits.groups` first.
- **A document** is reserved before a byte of it is read (`document_reserved`): its group held,
  its name unique in the group whatever its case, then counted against the group's documents
  and chunks and the originals' bytes in all, every reserved one's size among them; its row
  kept `uploading` until its file is whole.
- **A refusal** is a `KeptError` of an error code of answers.py's, which the routes answer with.
- Ids: `grp-` or `doc-` and 8 lowercase letters and digits (definition_fields.py's `GROUP_ID`,
  documents_shapes.py's `DOCUMENT_ID`), none a row holds.
"""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import string
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from agent_lab.definition_fields import GROUP_ID, Limits
from agent_lab.documents_shapes import DOCUMENT_ID, DocumentStatus, DocumentView
from agent_lab.knowledge.index_file import in_transaction
from agent_lab.knowledge.parsed import Format

__all__ = [
    "IN_PROGRESS",
    "DocumentRow",
    "GroupRow",
    "KeptError",
    "Refusal",
    "document_deleted",
    "document_reserved",
    "document_rows",
    "group_deleted",
    "group_made",
    "group_rows",
    "group_saved",
    "new_id",
    "status_set",
]

# A refusal's code, among answers.py's.
Refusal = Literal[
    "group_name_taken", "groups_full", "document_name_taken", "group_full", "storage_full"
]
# The statuses of a document not yet ready nor failed.
IN_PROGRESS: Final[frozenset[DocumentStatus]] = frozenset({"uploading", "reading", "indexing"})
_ALPHABET: Final = string.ascii_lowercase + string.digits
_DOCUMENT_COLUMNS: Final = (
    "id, group_id, name, type, size, status, why, retry, attempts, chunks, reversed_pages, added_at"
)
_FIELDS: Final = (
    "id",
    "group",
    "name",
    "type",
    "size",
    "status",
    "why",
    "retry",
    "attempts",
    "chunks",
    "reversed_pages",
    "added_at",
)


class KeptError(Exception):
    """A write refused (the module's docstring): its `code`."""

    def __init__(self, code: Refusal) -> None:
        super().__init__(code)
        self.code: Refusal = code


@dataclass(frozen=True)
class GroupRow:
    """A group as kept: its id, name, description and when it was added."""

    id: str
    name: str
    description: str
    added_at: str


class DocumentRow(BaseModel):
    """A document as kept, read from its row: its id, its group's, its name shown, its type once
    read, its size, status and why, whether it is tried again at the next start (`retry`), the
    starts of its indexing (`attempts`), its chunks, the pages read reversed and when it was
    added."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    id: str
    group: str
    name: str
    type: Format | None
    size: int
    status: DocumentStatus
    why: str | None
    retry: bool
    attempts: int
    chunks: int
    reversed_pages: tuple[int, ...]
    added_at: str

    @property
    def extension(self) -> str:
        """Its name's extension, lowercase (checked against parse.py's at its upload)."""
        return self.name.rpartition(".")[2].lower()

    def view(self) -> DocumentView:
        """As the routes show it."""
        return DocumentView(
            id=self.id,
            name=self.name,
            type=self.type,
            size=self.size,
            status=self.status,
            why=self.why,
            reversed_pages=self.reversed_pages,
            added_at=self.added_at,
        )


def group_rows(c: sqlite3.Connection) -> list[GroupRow]:
    """Every group, in the order made."""
    rows = c.execute("SELECT id, name, description, added_at FROM groups ORDER BY rowid")
    return [GroupRow(*row) for row in rows.fetchall()]


def document_rows(c: sqlite3.Connection, where: str = "", *given: object) -> list[DocumentRow]:
    """The documents that `where` (a condition of ours, its values `given`) holds, every one
    when it is empty, in the order added."""
    clause = f" WHERE {where}" if where else ""
    # Our own columns and condition, its values bound.
    query = f"SELECT {_DOCUMENT_COLUMNS} FROM documents{clause} ORDER BY rowid"  # noqa: S608
    return [_document(*row) for row in c.execute(query, given).fetchall()]


def group_made(c: sqlite3.Connection, name: str, description: str, limits: Limits) -> GroupRow:
    """A new group; `KeptError` when the name is taken or the groups are at their cap."""

    def made() -> GroupRow:
        (count,) = c.execute("SELECT COUNT(*) FROM groups").fetchone()
        if count >= limits.groups:
            raise KeptError("groups_full")
        _name_free(c, name)
        row = GroupRow(new_id(c, "grp-", "groups"), name, description, _now())
        c.execute(
            "INSERT INTO groups (id, name, name_key, description, added_at) VALUES (?, ?, ?, ?, ?)",
            (row.id, name, name.casefold(), description, row.added_at),
        )
        return row

    return in_transaction(c, made)


def group_saved(c: sqlite3.Connection, group: str, name: str, description: str) -> bool:
    """The group's name and description saved, the last save kept; whether it is held;
    `KeptError` when another group holds the name."""

    def saved() -> bool:
        if c.execute("SELECT 1 FROM groups WHERE id = ?", (group,)).fetchone() is None:
            return False
        _name_free(c, name, but=group)
        changed = c.execute(
            "UPDATE groups SET name = ?, name_key = ?, description = ? WHERE id = ?",
            (name, name.casefold(), description, group),
        )
        return changed.rowcount == 1

    return in_transaction(c, saved)


def group_deleted(c: sqlite3.Connection, group: str) -> tuple[str, ...] | None:
    """The group deleted with its documents' rows; their ids, None when it is not held."""

    def deleted() -> tuple[str, ...] | None:
        held = c.execute("SELECT 1 FROM groups WHERE id = ?", (group,)).fetchone()
        if held is None:
            return None
        rows = c.execute("SELECT id FROM documents WHERE group_id = ?", (group,)).fetchall()
        c.execute("DELETE FROM groups WHERE id = ?", (group,))  # its documents go with it
        return tuple(row[0] for row in rows)

    return in_transaction(c, deleted)


def document_reserved(
    c: sqlite3.Connection, group: str, name: str, size: int, limits: Limits
) -> str | None:
    """A new document's row, `uploading` with its `size`, counted against every cap first; its
    id, None when the group is not held; `KeptError` for a cap or a name taken."""

    def reserved() -> str | None:
        if c.execute("SELECT 1 FROM groups WHERE id = ?", (group,)).fetchone() is None:
            return None
        taken = c.execute(
            "SELECT 1 FROM documents WHERE group_id = ? AND name_key = ?",
            (group, name.casefold()),
        ).fetchone()
        if taken is not None:
            raise KeptError("document_name_taken")
        documents, chunks = c.execute(
            "SELECT COUNT(*), COALESCE(SUM(chunks), 0) FROM documents WHERE group_id = ?",
            (group,),
        ).fetchone()
        if documents >= limits.group_documents or chunks >= limits.group_chunks:
            raise KeptError("group_full")
        (kept,) = c.execute("SELECT COALESCE(SUM(size), 0) FROM documents").fetchone()
        if kept + size > limits.originals_bytes:
            raise KeptError("storage_full")
        document = new_id(c, "doc-", "documents")
        c.execute(
            "INSERT INTO documents (id, group_id, name, name_key, size, status, added_at) "
            "VALUES (?, ?, ?, ?, ?, 'uploading', ?)",
            (document, group, name, name.casefold(), size, _now()),
        )
        return document

    return in_transaction(c, reserved)


def document_deleted(c: sqlite3.Connection, group: str, document: str) -> bool:
    """The document of `group` deleted; whether it was held."""
    deleted = c.execute(
        "DELETE FROM documents WHERE id = ? AND group_id = ?", (document, group)
    ).rowcount
    return deleted == 1


def status_set(
    c: sqlite3.Connection, document: str, status: DocumentStatus, **fields: object
) -> bool:
    """The document's `status` and `fields` (columns of ours) set; whether it is held."""
    columns = ["status = ?", *(f"{name} = ?" for name in fields)]
    values = [status, *(_column(value) for value in fields.values()), document]
    statement = f"UPDATE documents SET {', '.join(columns)} WHERE id = ?"  # noqa: S608 - ours
    return c.execute(statement, values).rowcount == 1


def new_id(c: sqlite3.Connection, prefix: Literal["grp-", "doc-"], table: str) -> str:
    """An id of `prefix` that no row of `table` holds, matched against its pattern."""
    pattern = GROUP_ID if prefix == "grp-" else DOCUMENT_ID
    while True:
        made = prefix + "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if not re.fullmatch(pattern, made):  # the patterns are this alphabet's: never
            raise AssertionError("an id outside its pattern")
        found = f"SELECT 1 FROM {table} WHERE id = ?"  # noqa: S608 - one of our two tables
        held = c.execute(found, (made,)).fetchone()
        if held is None:
            return made


def _name_free(c: sqlite3.Connection, name: str, *, but: str = "") -> None:
    """`KeptError` when a group other than `but` holds `name`, whatever its case."""
    held = c.execute(
        "SELECT 1 FROM groups WHERE name_key = ? AND id != ?", (name.casefold(), but)
    ).fetchone()
    if held is not None:
        raise KeptError("group_name_taken")


def _column(value: object) -> object:
    """A field's value as its column holds it: pages as JSON, a flag as 0 or 1."""
    if isinstance(value, tuple):
        return json.dumps(list(value))
    return int(value) if isinstance(value, bool) else value


def _document(*row: object) -> DocumentRow:
    """A `documents` row read as the document it holds."""
    held = dict(zip(_FIELDS, row, strict=True))
    held["reversed_pages"] = json.loads(str(held["reversed_pages"]))
    return DocumentRow.model_validate(held)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
