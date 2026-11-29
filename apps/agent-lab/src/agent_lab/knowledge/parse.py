"""A document's text out of its file (D-149): a PDF by pypdf, page by page; Word (`.docx`) by
python-docx, its Heading styles as headings, its list styles as list items and each table row as
one line of its cells, no external entity ever resolved; plain text and Markdown read as UTF-8
(a byte-order mark dropped) or as UTF-16 by its mark, Markdown's `#` lines its headings and its
`|` lines its table rows. A type is read from the content (a PDF starts `%PDF-`; a `.docx` is a
zip holding `word/document.xml`), the name's extension matching it. Every text is folded by
NFKC, which turns Arabic presentation forms into letters. It runs in a child process, one
document at a time, with a wall-clock limit (jobs.py), never at a join or a call.

What it gives (`ParsedDocument`): the document's blocks in reading order, each a heading, a
paragraph, a procedure (a numbered or bulleted list, its items in order) or a table row, with the
headings above it and, for a PDF, the page it starts on; and the pages whose Arabic reads
reversed (more of the language's common words found reversed than as written), flagged so the
page can name them, their text kept as it came. What it refuses (`ParseError`, of a closed kind):
a PDF with almost no text (under 20 characters a page on average), one with a password, a Word
file that names an external entity, one with a part that unpacks past its cap, a document past
its caps (plan 013's "Caps for an open lab"), and one that is not whole or not of its type.

To build, with its tests, plan 013's K4 counts over each of the set's six documents in all three
types: the text from Word and from Markdown equal to the written text after normalization, and
from PDF at least 0.98 of its characters by a similarity ratio; a page made reversed for the test
flagged, and no page of the six flagged otherwise; a scanned PDF (a page of an image), a
password, an entity, a part over its cap and a `word/document.xml` over 20 MB each refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

__all__ = ["Block", "BlockKind", "Format", "ParseError", "ParseFault", "ParsedDocument", "parse"]

# The types the first version reads.
Format = Literal["pdf", "docx", "text", "markdown"]
# What a block is.
BlockKind = Literal["heading", "paragraph", "procedure", "table_row"]
# Why a document was refused.
ParseFault = Literal["scanned", "password", "entity", "part_too_large", "too_large", "unreadable"]
# Our words for each refusal, which name no document and hold none of its text.
_SAID: Final[dict[ParseFault, str]] = {
    "scanned": "It looks scanned: this version reads only text, not images of text.",
    "password": "It is protected by a password: upload a copy without one.",
    "entity": "It points to content outside itself, which is never read.",
    "part_too_large": "A part of it unpacks past its cap.",
    "too_large": "It is past the caps for a document.",
    "unreadable": "It could not be read as its type.",
}


@dataclass(frozen=True)
class Block:
    """One block of a document, in reading order: its `kind`; its `text`, NFKC-folded (a
    procedure's items one a line, a table row's cells on one line); a procedure's `items` in
    order (empty for any other kind); the `heading_path` above it, outermost first; and, for a
    PDF, the `page` it starts on, from 1 (None for the other types)."""

    kind: BlockKind
    text: str
    heading_path: tuple[str, ...] = ()
    items: tuple[str, ...] = ()
    page: int | None = None


@dataclass(frozen=True)
class ParsedDocument:
    """A document parsed: its `format`, its `blocks` in reading order, and `reversed_pages`, the
    pages, from 1, whose Arabic reads reversed (empty when none is, and for a type with no
    pages)."""

    format: Format
    blocks: tuple[Block, ...]
    reversed_pages: tuple[int, ...] = ()


class ParseError(Exception):
    """A document refused (the module's docstring): its `fault`, and our words for it
    (`message`), which never hold the document's name or text."""

    def __init__(self, fault: ParseFault) -> None:
        super().__init__(_SAID[fault])
        self.fault: ParseFault = fault
        self.message = _SAID[fault]

    def __reduce__(self) -> tuple[type[ParseError], tuple[ParseFault]]:
        """Rebuilt from its fault, so it crosses back whole from the child process that parses
        (pickle would otherwise call it with its message)."""
        return (ParseError, (self.fault,))


def parse(data: bytes, *, name: str) -> ParsedDocument:
    """`data`, a whole document's bytes, parsed by its type, read from its content with the
    extension of `name` (its base name) matching; a ParseError of its fault otherwise."""
    raise NotImplementedError
