"""A parsed document's chunks (D-149): by its headings, then its paragraphs, then its sentences,
to about 1,200 to 2,000 characters (300 to 500 tokens); a procedure kept in one chunk up to
`MAX_CHARS`, past which it splits between its items, each part titled with its heading path and
"part n"; a table row kept whole; no overlap, which showed no measured gain.

Each chunk keeps its document and its heading path. When it is searched, its passage's title
gains its group's name: the group's, the document's and the heading path, joined by `SEPARATOR`,
at most `MAX_TITLE` characters (`passage_title`); its source is the group's and the document's
(`passage_source`); and its steps are its procedure's items, as the Ole5 app's passages give
theirs. The search tool reads each passage whole (`MAX_CHARS`), so no chunk is ever cut.
`VERSION` is recorded with each document indexed: a change of it indexes every document again
from its kept original.

To build, with its tests, plan 013's K4 counts over the set's six documents: every procedure of
at most 2,000 characters and every table row kept whole in one chunk, and a longer procedure
split only between its items.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from agent_lab.knowledge.parse import ParsedDocument

__all__ = [
    "MAX_CHARS",
    "MAX_TITLE",
    "SEPARATOR",
    "VERSION",
    "Chunk",
    "chunk",
    "passage_source",
    "passage_title",
]

# The chunker's version, recorded with each document indexed.
VERSION: Final = 1
# The most characters a chunk holds, and the most a passage's title holds.
MAX_CHARS: Final = 2_000
MAX_TITLE: Final = 200
# Between the parts of a passage's title and source: a single right-pointing angle quotation
# mark between spaces.
SEPARATOR: Final = " \u203a "


@dataclass(frozen=True)
class Chunk:
    """One chunk of a document: its `id`, unique in the lab and the same at each chunking of the
    same document by the same `VERSION` (the passage's id, so every embedder's search names the
    same chunks); its `document`'s id; its `order` in that document, from 0; the
    `heading_path` above it, outermost first; its `part`, from 1, when a procedure past
    `MAX_CHARS` was split (None otherwise); its `text`, at most `MAX_CHARS`, as written,
    NFKC-folded; and its `steps`, its procedure's items in order (empty otherwise)."""

    id: str
    document: str
    order: int
    heading_path: tuple[str, ...]
    text: str
    part: int | None = None
    steps: tuple[str, ...] = ()


def chunk(document: str, parsed: ParsedDocument) -> tuple[Chunk, ...]:
    """`parsed`'s chunks in order, each naming `document`, the document's id (the module's
    docstring)."""
    raise NotImplementedError


def passage_title(group: str, document: str, chunked: Chunk) -> str:
    """The title a passage of `chunked` carries: the names shown of its `group` and its
    `document`, then its heading path, each joined by `SEPARATOR`, and "part n" for a part, cut
    to at most `MAX_TITLE` characters."""
    raise NotImplementedError


def passage_source(group: str, document: str) -> str:
    """The source a passage carries: the names shown of its `group` and its `document`, joined by
    `SEPARATOR`."""
    raise NotImplementedError
