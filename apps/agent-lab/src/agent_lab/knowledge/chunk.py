"""A parsed document's chunks (D-149): by its headings, then its paragraphs, then its sentences,
to about 1,200 to 2,000 characters (300 to 500 tokens); a procedure kept in one chunk up to
`MAX_CHARS`, past which it splits between its items, each part titled with its heading path and
"part n"; a table row kept whole; no overlap, which showed no measured gain.

How: a chunk never crosses a heading (a heading's own text is in its chunks' heading path, not
in their text); within one heading, the blocks are packed in order, one a line, while the chunk
stays within `MAX_CHARS`. A procedure joins a chunk that holds no other procedure and has room
for it whole, else starts one; one past `MAX_CHARS` is parted between its items, each part a
chunk of its own. A paragraph past `MAX_CHARS` is parted between its sentences, a sentence past
it between its words; so is a table row past it, the only way one is ever parted.

Each chunk keeps its document and its heading path. When it is searched, its passage's title
gains its group's name: the group's, the document's and the heading path, joined by `SEPARATOR`,
at most `MAX_TITLE` characters (`passage_title`, the outer headings dropped first); its source
is the group's and the document's (`passage_source`); and its steps are its procedure's items,
as the Ole5 app's passages give theirs. The search tool reads each passage whole (`MAX_CHARS`),
so no chunk is ever cut. A chunk is embedded with its heading path before its text
(`embedded_text`): a passage under "Opening hours" in a café's document rarely names the café,
and its headings do (the owner's measurement of 2026-11-30: D-T2's hit@5 on K1's dev, the
model's queries, 80 of 83 against 76 with its text alone). `VERSION` is recorded with each
document indexed: a change of it indexes every document again from its kept original. A
chunk's id is its document's, the version and its order: the same at each chunking of the same
document by the same `VERSION`, and unique in the lab, as a document's id is.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import Final

from agent_lab.knowledge.parse import Block, ParsedDocument

__all__ = [
    "MAX_CHARS",
    "MAX_TITLE",
    "SEPARATOR",
    "VERSION",
    "Chunk",
    "chunk",
    "embedded_text",
    "passage_source",
    "passage_title",
]

# The chunker's version, recorded with each document indexed: 2 since a chunk is embedded under
# its heading path (`embedded_text`), so a document indexed before is indexed again.
VERSION: Final = 2
# The most characters a chunk holds, and the most a passage's title holds.
MAX_CHARS: Final = 2_000
MAX_TITLE: Final = 200
# Between the parts of a passage's title and source: a single right-pointing angle quotation
# mark between spaces.
SEPARATOR: Final = " \u203a "
# In a title, where outer headings were dropped or its end cut: a horizontal ellipsis.
_ELIDED: Final = "\u2026"
# Where a sentence ends: after a full stop, a question or an exclamation mark (the Arabic
# question mark and full stop among them), or at a line's end.
_SENTENCE: Final = re.compile(r"(?<=[.!?\u061f\u06d4])\s+|\n")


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


@dataclass(frozen=True)
class _Unit:
    """What a chunk is packed from: a text of at most `MAX_CHARS`, a procedure's items when it
    is one, and its part when it is a part of one past `MAX_CHARS`."""

    text: str
    steps: tuple[str, ...] = ()
    part: int | None = None


def chunk(document: str, parsed: ParsedDocument) -> tuple[Chunk, ...]:
    """`parsed`'s chunks in order, each naming `document`, the document's id (the module's
    docstring)."""
    found: list[tuple[tuple[str, ...], _Unit]] = []
    content = (b for b in parsed.blocks if b.kind != "heading")
    for path, blocks in groupby(content, key=lambda b: b.heading_path):
        found.extend((path, unit) for unit in _packed(_units(blocks)))
    return tuple(
        Chunk(f"{document}.v{VERSION}.{order}", document, order, path, u.text, u.part, u.steps)
        for order, (path, u) in enumerate(found)
    )


def passage_title(group: str, document: str, chunked: Chunk) -> str:
    """The title a passage of `chunked` carries: the names shown of its `group` and its
    `document`, then its heading path, each joined by `SEPARATOR`, and "part n" for a part, cut
    to at most `MAX_TITLE` characters."""
    tail = [f"part {chunked.part}"] if chunked.part is not None else []
    path = list(chunked.heading_path)
    title = SEPARATOR.join([group, document, *path, *tail])
    while len(title) > MAX_TITLE and len(path) > 1:
        path.pop(0)
        title = SEPARATOR.join([group, document, _ELIDED, *path, *tail])
    return title if len(title) <= MAX_TITLE else title[: MAX_TITLE - 1].rstrip() + _ELIDED


def embedded_text(chunk: Chunk) -> str:
    """What an embedder reads of `chunk`: its heading path joined by `SEPARATOR`, then a line
    break, then its text; its text alone when it has no heading."""
    if not chunk.heading_path:
        return chunk.text
    return SEPARATOR.join(chunk.heading_path) + "\n" + chunk.text


def passage_source(group: str, document: str) -> str:
    """The source a passage carries: the names shown of its `group` and its `document`, joined by
    `SEPARATOR`."""
    return SEPARATOR.join([group, document])


def _units(blocks: Iterator[Block]) -> Iterator[_Unit]:
    """The units of one heading's blocks, in order: each block whole when it fits in a chunk;
    a longer procedure's parts, between its items; a longer paragraph's or row's pieces."""
    for block in blocks:
        if len(block.text) <= MAX_CHARS:
            yield _Unit(block.text, block.items)
        elif block.kind == "procedure":
            items = [piece for item in block.items for piece in _pieces(item)]
            for part, kept in enumerate(_fitted(items), 1):
                yield _Unit("\n".join(kept), tuple(kept), part)
        else:
            yield from (_Unit(piece) for piece in _pieces(block.text))


def _packed(units: Iterator[_Unit]) -> Iterator[_Unit]:
    """The chunks of one heading's units: packed in order within `MAX_CHARS`, a part alone, a
    procedure only into a chunk that holds no other."""
    texts: list[str] = []
    steps: tuple[str, ...] = ()
    for unit in units:
        size = sum(len(t) + 1 for t in texts) + len(unit.text)
        alone = unit.part is not None
        if texts and (alone or size > MAX_CHARS or (unit.steps and steps)):
            yield _Unit("\n".join(texts), steps)
            texts, steps = [], ()
        if alone:
            yield unit
            continue
        texts.append(unit.text)
        steps = steps or unit.steps
    if texts:
        yield _Unit("\n".join(texts), steps)


def _pieces(text: str) -> list[str]:
    """`text` in pieces of at most `MAX_CHARS`: between its sentences, a longer sentence
    between its words, a longer word cut."""
    if len(text) <= MAX_CHARS:
        return [text]
    sentences = [s for s in _SENTENCE.split(text) if s.strip()]
    if len(sentences) > 1:
        small = [piece for sentence in sentences for piece in _pieces(sentence)]
        return [" ".join(group) for group in _fitted(small)]
    words = text.split()
    if len(words) > 1:
        small = [piece for word in words for piece in _pieces(word)]
        return [" ".join(group) for group in _fitted(small)]
    return [text[i : i + MAX_CHARS] for i in range(0, len(text), MAX_CHARS)]


def _fitted(texts: Sequence[str]) -> list[list[str]]:
    """`texts`, each at most `MAX_CHARS`, in order in groups each within `MAX_CHARS` once
    joined by one character."""
    groups: list[list[str]] = []
    size = 0
    for text in texts:
        if groups and size + 1 + len(text) <= MAX_CHARS:
            groups[-1].append(text)
            size += 1 + len(text)
        else:
            groups.append([text])
            size = len(text)
    return groups
