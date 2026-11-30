"""A document's text out of its file (D-149): a PDF by pypdf, page by page (parse_pdf.py, its
lines by pdf_lines.py); Word (`.docx`) by python-docx, its Heading styles as headings, its list
styles as list items and each table row as one line of its cells, no external entity ever
resolved (parse_word.py); plain text and Markdown read as UTF-8 (a byte-order mark dropped) or
as UTF-16 by its mark, Markdown's `#` lines its headings and its `|` lines its table rows
(parse_text.py). A type is read from the content (a PDF starts `%PDF-`; a `.docx` is a zip
holding `word/document.xml`), the name's extension matching it (`.pdf`, `.docx`, `.txt`, `.md`
or `.markdown`). Every text is folded by NFKC, which turns Arabic presentation forms into
letters. It is a pure function of the bytes: it runs in a child process, one document at a
time, with a wall-clock limit (jobs.py), never at a join or a call.

What it gives (`ParsedDocument`): the document's blocks in reading order, each a heading, a
paragraph, a procedure (a numbered or bulleted list, its items in order) or a table row, with the
headings above it and, for a PDF, the page it starts on; and the pages whose Arabic reads
reversed (more of the language's common words found reversed than as written), flagged so the
page can name them, their text kept as it came. What it refuses (`ParseError`, of a closed kind):
a PDF with almost no text (under 20 characters a page on average), one with a password, one past
300 pages before its text is read; a Word file that names an external entity, one with a part
that unpacks past its cap (100 MB in all, 20 MB for `word/document.xml`, by the zip's declared
sizes); text that is not UTF-8 ("not_utf8"); and one that is not whole or not of its type
("unreadable"). The types and the refusal live in parsed.py, so that each reader builds them.
"""

from __future__ import annotations

from typing import Final

from agent_lab.knowledge.parse_pdf import read_pdf
from agent_lab.knowledge.parse_text import read_text
from agent_lab.knowledge.parse_word import read_word
from agent_lab.knowledge.parsed import (
    Block,
    BlockKind,
    Format,
    ParsedDocument,
    ParseError,
    ParseFault,
)

__all__ = ["Block", "BlockKind", "Format", "ParseError", "ParseFault", "ParsedDocument", "parse"]

# Each extension taken, and the type it names.
EXTENSIONS: Final[dict[str, Format]] = {
    "pdf": "pdf",
    "docx": "docx",
    "txt": "text",
    "md": "markdown",
    "markdown": "markdown",
}
_PDF: Final = b"%PDF-"
_ZIP: Final = b"PK\x03\x04"


def parse(data: bytes, *, name: str) -> ParsedDocument:
    """`data`, a whole document's bytes, parsed by its type, read from its content with the
    extension of `name` (its base name) matching; a ParseError of its fault otherwise."""
    kind = EXTENSIONS.get(name.rpartition(".")[2].lower()) if "." in name else None
    if kind is None or _kind_of(data) != ("text" if kind == "markdown" else kind):
        raise ParseError("unreadable")
    if kind == "pdf":
        blocks, flagged = read_pdf(data)
        return ParsedDocument(format="pdf", blocks=blocks, reversed_pages=flagged)
    if kind == "docx":
        return ParsedDocument(format="docx", blocks=read_word(data))
    return ParsedDocument(format=kind, blocks=read_text(data, markdown=kind == "markdown"))


def _kind_of(data: bytes) -> Format:
    """The type `data`'s content says: a PDF by its header, a zip as Word (parse_word.py finds
    its body or refuses it), anything else text (parse_text.py decodes it or refuses it)."""
    if data.startswith(_PDF):
        return "pdf"
    if data.startswith(_ZIP):
        return "docx"
    return "text"
