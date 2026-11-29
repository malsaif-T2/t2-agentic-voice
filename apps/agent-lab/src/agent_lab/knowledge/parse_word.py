"""Word (`.docx`) read into blocks (D-149, parse.py's docstring), by python-docx, only after the
zip's own checks: its parts' declared sizes against the caps (`PARTS_CAP` in all,
`DOCUMENT_CAP` for `word/document.xml`; zipfile never reads past an entry's declared size) and
every part searched for a document type declaration or an entity, refused before any XML is
parsed. Then the body in order, a content control's content in its place: a Heading style a
heading (Title above Heading 1), a list style or a numbered paragraph a procedure's item, each
table row one line of its cells, joined by `CELLS`.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator
from typing import Final

import docx
from docx.document import Document
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from agent_lab.knowledge.parse_text import Outline
from agent_lab.knowledge.parsed import Block, ParseError

__all__ = ["DOCUMENT", "DOCUMENT_CAP", "PARTS_CAP", "read_word"]

# The part that holds the body, and the caps on what the zip's parts unpack to, by their
# declared sizes (plan 013's "Caps for an open lab").
DOCUMENT: Final = "word/document.xml"
DOCUMENT_CAP: Final = 20 * 1024 * 1024
PARTS_CAP: Final = 100 * 1024 * 1024

# A document type declaration or an entity's, in a part of any encoding (UTF-16's zero bytes
# dropped before the search).
_DECLARATION: Final = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)", re.IGNORECASE)
_HEADING: Final = re.compile(r"Heading ([1-9])")


def read_word(data: bytes) -> tuple[Block, ...]:
    """`data`'s blocks, a `.docx` file's (the module's docstring); a ParseError otherwise."""
    _check(data)
    try:
        document = docx.Document(io.BytesIO(data))
        outline = Outline()
        for block in _body(document):
            if isinstance(block, Table):
                for row in block.rows:
                    outline.row(_cells(row.cells))
            else:
                _paragraph(outline, block)
        outline.end()
    except ParseError:
        raise
    except Exception as error:
        raise ParseError("unreadable") from error
    return tuple(outline.blocks)


def _check(data: bytes) -> None:
    """The zip's checks before python-docx reads it (the module's docstring)."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if DOCUMENT not in archive.namelist():
                raise ParseError("unreadable")
            body = archive.getinfo(DOCUMENT).file_size
            if body > DOCUMENT_CAP or sum(e.file_size for e in entries) > PARTS_CAP:
                raise ParseError("part_too_large")
            for entry in entries:
                if _DECLARATION.search(archive.read(entry).replace(b"\x00", b"")):
                    raise ParseError("entity")
    except ParseError:
        raise
    except Exception as error:  # a zip not whole, or not readable, in any way
        raise ParseError("unreadable") from error


def _body(document: Document) -> Iterator[Paragraph | Table]:
    """The body's paragraphs and tables in order, each content control's in its place."""

    def walk(parent: BaseOxmlElement) -> Iterator[Paragraph | Table]:
        for child in parent.iterchildren():
            if child.tag == qn("w:p"):
                yield Paragraph(child, document)
            elif child.tag == qn("w:tbl"):
                yield Table(child, document)
            elif child.tag == qn("w:sdt"):
                for content in child.iterchildren(qn("w:sdtContent")):
                    yield from walk(content)

    yield from walk(document.element.body)


def _paragraph(outline: Outline, paragraph: Paragraph) -> None:
    """One paragraph of the body, read by its style."""
    text = paragraph.text
    if not text.strip():
        outline.end_paragraph()
        return
    style = paragraph.style.name if paragraph.style is not None else None
    style = style or ""
    if heading := _HEADING.fullmatch(style):
        outline.heading(int(heading.group(1)), text)
    elif style == "Title":
        outline.heading(0, text)
    elif style.startswith("List") or _numbered(paragraph):
        outline.item(text, number=None if "Bullet" in style else outline.last + 1)
    else:
        outline.end()
        outline.line(text)
        outline.end_paragraph()


def _numbered(paragraph: Paragraph) -> bool:
    """Whether `paragraph` is numbered by its own properties."""
    properties = paragraph._p.pPr  # python-docx names no paragraph's own numbering
    return properties is not None and properties.numPr is not None


def _cells(cells: tuple[_Cell, ...]) -> list[str]:
    """A row's cells' texts, a cell merged across columns once."""
    texts: list[str] = []
    last: object = None
    for cell in cells:
        if cell._tc is not last:
            texts.append(" ".join(p.text for p in cell.paragraphs))
        last = cell._tc
    return texts
