"""Word (parse_word.py, D-149) on made-up files written by python-docx: each block its styles
name, a content control's text in its place, a merged cell once; and the hostile files refused
before python-docx parses them (an entity in any part, in any encoding; a part over its cap and
`word/document.xml` over 20 MB, by the zip's declared sizes), and files not whole or not Word."""

from __future__ import annotations

import functools
import io
import struct
import zipfile

import docx
import pytest
from agent_lab.knowledge import parse_word
from agent_lab.knowledge.parse import Block, ParseError, parse
from docx.oxml import OxmlElement


@functools.cache
def made_up() -> bytes:
    """A Word file of every kind of block."""
    document = docx.Document()
    document.add_heading("The handbook", level=0)
    document.add_heading("Leave", level=1)
    document.add_paragraph("Annual leave is 21 days.")
    document.add_paragraph("Ask your manager.", style="List Number")
    document.add_paragraph("Fill in the form.", style="List Number")
    document.add_paragraph("Sick leave.", style="List Bullet")
    table = document.add_table(rows=2, cols=3)
    for row, cells in zip(
        table.rows, [["Kind", "Days", ""], ["Annual", "21", "paid"]], strict=True
    ):
        for cell, text in zip(row.cells, cells, strict=True):
            cell.text = text
    table.rows[0].cells[1].merge(table.rows[0].cells[2])
    inside = document.add_paragraph("Inside a content control.")
    control, content = OxmlElement("w:sdt"), OxmlElement("w:sdtContent")
    inside._p.addprevious(control)
    content.append(inside._p)
    control.append(content)
    document.add_heading("Pay", level=2)
    document.add_paragraph("")
    document.add_paragraph("Paid monthly.")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def rewritten(data: bytes, parts: dict[str, bytes]) -> bytes:
    """`data`'s zip with `parts` written over or added."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w") as new:
        for entry in old.infolist():
            if entry.filename not in parts:
                new.writestr(entry, old.read(entry))
        for name, body in parts.items():
            new.writestr(name, body, compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue()


def declared(data: bytes, name: str, size: int) -> bytes:
    """`data`'s zip with the central directory saying `name` unpacks to `size` bytes."""
    raw = bytearray(data)
    at = raw.find(b"PK\x01\x02")
    while at >= 0:
        length = struct.unpack_from("<H", raw, at + 28)[0]
        if raw[at + 46 : at + 46 + length] == name.encode():
            struct.pack_into("<I", raw, at + 24, size)
            return bytes(raw)
        at = raw.find(b"PK\x01\x02", at + 46)
    raise AssertionError(name)


def refused(data: bytes) -> str:
    with pytest.raises(ParseError) as caught:
        parse(data, name="made-up.docx")
    return caught.value.fault


def test_each_block_by_its_style_in_order() -> None:
    parsed = parse(made_up(), name="handbook.docx")
    assert parsed.format == "docx"
    path = ("The handbook", "Leave")
    assert parsed.blocks == (
        Block("heading", "The handbook"),
        Block("heading", "Leave", ("The handbook",)),
        Block("paragraph", "Annual leave is 21 days.", path),
        Block(
            "procedure",
            "Ask your manager.\nFill in the form.",
            path,
            ("Ask your manager.", "Fill in the form."),
        ),
        Block("procedure", "Sick leave.", path, ("Sick leave.",)),
        Block("table_row", "Kind | Days", path),
        Block("table_row", "Annual | 21 | paid", path),
        Block("paragraph", "Inside a content control.", path),
        Block("heading", "Pay", path),
        Block("paragraph", "Paid monthly.", (*path, "Pay")),
    )


@pytest.mark.parametrize(
    ("part", "body"),
    [
        (
            "word/document.xml",
            b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY x SYSTEM "file:///c:/made-up.ini">]>'
            b"<d>&x;</d>",
        ),
        ("word/styles.xml", b"<?xml version='1.0'?><!DOCTYPE s [<!ENTITY y 'z'>]><s/>"),
        ("[Content_Types].xml", '<!DOCTYPE t SYSTEM "x.dtd"><t/>'.encode("utf-16")),
        ("word/media/made-up.bin", b"\x00\x01<!ENTITY lol 'lol'>"),
    ],
)
def test_an_entity_in_any_part_is_refused_before_it_is_parsed(part: str, body: bytes) -> None:
    assert refused(rewritten(made_up(), {part: body})) == "entity"


def test_the_body_over_its_cap_is_refused_by_its_declared_size() -> None:
    data = declared(made_up(), parse_word.DOCUMENT, parse_word.DOCUMENT_CAP + 1)
    assert refused(data) == "part_too_large"


def test_parts_over_their_cap_in_all_are_refused_by_their_declared_sizes() -> None:
    data = rewritten(made_up(), {"word/media/a.bin": b"a", "word/media/b.bin": b"b"})
    half = parse_word.PARTS_CAP // 2
    data = declared(declared(data, "word/media/a.bin", half), "word/media/b.bin", half)
    assert refused(data) == "part_too_large"


def test_a_part_that_unpacks_past_its_declared_size_is_unreadable() -> None:
    """zipfile reads no more than an entry declares: the rest is a bad zip, never read."""
    data = declared(made_up(), "word/styles.xml", 10)
    assert refused(data) == "unreadable"


@pytest.mark.parametrize(
    "data",
    [
        b"PK\x03\x04 not a zip",
        rewritten(made_up(), {}).replace(b"word/document.xml", b"word/documenX.xml"),
    ],
)
def test_a_zip_that_is_not_whole_or_holds_no_body_is_unreadable(data: bytes) -> None:
    assert refused(data) == "unreadable"


def test_a_part_python_docx_cannot_read_is_unreadable() -> None:
    assert refused(rewritten(made_up(), {"word/document.xml": b"<not-closed"})) == "unreadable"
