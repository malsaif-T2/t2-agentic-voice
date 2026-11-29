"""Made-up PDFs for the parser's tests, written with pypdf alone: pages of text in a font whose
ToUnicode map gives each character a one-byte code, each line drawn as one text object; an
Arabic line drawn right to left as a browser draws it (its characters in visual order), or, for
a page made reversed, in the order it is read, as a PDF that stores Arabic reversed does."""

from __future__ import annotations

import io
from collections.abc import Sequence

from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)

WIDTH, HEIGHT = 595, 842
FIRST_CODE = 0x21


# A line's text, or its text and its font size.
Drawn = str | tuple[str, float]


def text_pdf(
    pages: Sequence[Sequence[Drawn]],
    *,
    reversed_pages: frozenset[int] = frozenset(),
    size: float = 11.0,
    password: str | None = None,
) -> bytes:
    """A PDF of `pages`, each a list of lines from the top, in `size` unless a line gives its
    own; the pages in `reversed_pages` (from 1) drawn with each Arabic line in reading order,
    which reads reversed."""
    sized = [[(d, size) if isinstance(d, str) else d for d in page] for page in pages]
    characters = sorted({c for page in sized for line, _ in page for c in line} - {" "})
    codes = {c: FIRST_CODE + i for i, c in enumerate(characters)} | {" ": 0x20}
    assert max(codes.values()) < 0x100, "a one-byte font holds at most 223 characters"
    writer = PdfWriter()
    font = _font(writer, codes)
    for number, lines in enumerate(sized, 1):
        page = writer.add_blank_page(WIDTH, HEIGHT)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(_content(lines, codes, reversed_=number in reversed_pages))
        page[NameObject("/Contents")] = writer._add_object(stream)
    if password is not None:
        writer.encrypt(user_password=password, owner_password="made-up", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def blank_pdf(pages: int) -> bytes:
    """A PDF of `pages` blank pages: no text at all, as a scan's pages of images hold none."""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(WIDTH, HEIGHT)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def scanned_pdf(pages: int) -> bytes:
    """A PDF of `pages` pages, each one image drawn over the whole page and no text, as a
    scanner writes one (plan 013's K4: "a page of an image")."""
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(WIDTH, HEIGHT)
        image = DecodedStreamObject()
        image.set_data(bytes([128]) * 64)  # 8 by 8 grey pixels
        image.update(
            {
                NameObject("/Type"): NameObject("/XObject"),
                NameObject("/Subtype"): NameObject("/Image"),
                NameObject("/Width"): NumberObject(8),
                NameObject("/Height"): NumberObject(8),
                NameObject("/ColorSpace"): NameObject("/DeviceGray"),
                NameObject("/BitsPerComponent"): NumberObject(8),
            }
        )
        images = DictionaryObject({NameObject("/Im1"): writer._add_object(image)})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): images})
        content = DecodedStreamObject()
        content.set_data(f"q {WIDTH} 0 0 {HEIGHT} 0 0 cm /Im1 Do Q".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(content)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _content(
    lines: Sequence[tuple[str, float]], codes: dict[str, int], *, reversed_: bool
) -> bytes:
    """A page's content: each line one text object, 1.45 times its font size below the last."""
    ops = []
    y = HEIGHT - 72.0
    for line, size in lines:
        arabic = any("؀" <= c <= "ۿ" for c in line)
        drawn = line if reversed_ or not arabic else line[::-1]
        hexed = "".join(f"{codes[c]:02x}" for c in drawn)
        y -= 1.45 * size
        ops.append(f"BT /F1 {size} Tf 72 {y:.2f} Td <{hexed}> Tj ET")
    return "\n".join(ops).encode("ascii")


def _font(writer: PdfWriter, codes: dict[str, int]) -> object:
    """A simple font whose ToUnicode map reads each code as its character, every glyph 500
    units wide."""
    entries = "\n".join(f"<{code:02x}> <{ord(c):04x}>" for c, code in sorted(codes.items()))
    cmap = DecodedStreamObject()
    cmap.set_data(
        (
            "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CMapName /MadeUp def\n/CMapType 2 def\n1 begincodespacerange\n<00> <ff>\n"
            f"endcodespacerange\n{len(codes)} beginbfchar\n{entries}\nendbfchar\n"
            "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n"
        ).encode("ascii")
    )
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/MadeUp"),
            NameObject("/FirstChar"): NumberObject(0x20),
            NameObject("/LastChar"): NumberObject(0xFF),
            NameObject("/Widths"): ArrayObject([NumberObject(500)] * (0xFF - 0x20 + 1)),
            NameObject("/ToUnicode"): writer._add_object(cmap),
        }
    )
    return writer._add_object(font)
