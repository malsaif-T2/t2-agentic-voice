"""A PDF read into blocks (D-149, parse.py's docstring), by pypdf, page by page: refused when a
password guards it, past `PAGES_CAP` pages before any text is read, and as scanned when its
pages hold under `SCANNED_BELOW` characters each on average. Each page's lines (pdf_lines.py)
become blocks by their font sizes and the space between them: a line in a font past
`HEADING_SIZE` times the body's a heading (the larger, the outer); a line that starts with a
number and a dot (1, or the next of its list), or with a bullet, a procedure's item, the close
lines after it its continuation; the other lines paragraphs, parted where the space between two
lines passes `PARAGRAPH_GAP` times the body's usual one or the page ends. A page whose Arabic
reads reversed (more of the language's common words found reversed than as written) is
flagged, its text kept as it came.
"""

from __future__ import annotations

import io
import itertools
import re
import statistics
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from pypdf import PasswordType, PdfReader

from agent_lab.knowledge.parse_text import Outline
from agent_lab.knowledge.parsed import Block, ParseError, fold
from agent_lab.knowledge.pdf_lines import Line, page_lines

__all__ = ["HEADING_SIZE", "PAGES_CAP", "PARAGRAPH_GAP", "SCANNED_BELOW", "read_pdf"]

# The most pages a PDF may have (the owner's cap of 2026-11-30, plan 013's "Caps for an open
# lab", definition_fields.py's `LIMITS.pdf_pages`), and the fewest characters a page holds on
# average in one that is not scanned.
PAGES_CAP: Final = 300
SCANNED_BELOW: Final = 20
# How many times the body's font size a heading's is at least, and how many times the body's
# usual space between two lines parts two paragraphs.
HEADING_SIZE: Final = 1.05
PARAGRAPH_GAP: Final = 1.1
# A longer line is never a heading; a heading's next line is at most this many times its font
# size below it.
_HEADING_MOST: Final = 160
_HEADING_LINES: Final = 1.6
_NUMBERED: Final = re.compile(r"(\d{1,3})[.)]\s+(.+)")
_BULLETED: Final = re.compile(r"[\u2022\u25aa\u25e6\u2023\u25cf\u25cb\u25a0\u2013-]\s+(.+)")
# The language's common words, for the order check; one that reads the same both ways counts
# only as written.
_COMMON: Final = frozenset(
    (
        "\u0641\u064a",  # fi: feh, yeh
        "\u0645\u0646",  # min: meem, noon
        "\u0639\u0644\u0649",  # ala: ain, lam, alef maksura
        "\u0625\u0644\u0649",  # ila: alef with hamza below, lam, alef maksura
        "\u0627\u0644\u062a\u064a",  # allati: alef, lam, teh, yeh
        "\u0647\u0630\u0647",  # hadhihi: heh, thal, heh
        "\u0639\u0646",  # an: ain, noon
        "\u0623\u0646",  # an: alef with hamza above, noon
        "\u0645\u0639",  # maa: meem, ain
        "\u0627\u0644\u0630\u064a",  # alladhi: alef, lam, thal, yeh
    )
)
_REVERSED: Final = frozenset(w[::-1] for w in _COMMON) - _COMMON
_ARABIC_WORD: Final = re.compile("[\u0621-\u064a\u0671-\u06d3]+")


@dataclass(frozen=True)
class _Placed:
    """A line with its page, from 1."""

    page: int
    line: Line


def read_pdf(data: bytes) -> tuple[tuple[Block, ...], tuple[int, ...]]:
    """`data`'s blocks and the pages whose Arabic reads reversed (the module's docstring); a
    ParseError when it is refused."""
    reader = _opened(data)
    try:
        pages = [page_lines(page) for page in reader.pages]
    except Exception as error:  # a page pypdf cannot read, in any way
        raise ParseError("unreadable") from error
    characters = sum(len("".join(line.text.split())) for lines in pages for line in lines)
    if characters < SCANNED_BELOW * len(pages):
        raise ParseError("scanned")
    flagged = tuple(n for n, lines in enumerate(pages, 1) if _reads_reversed(lines))
    placed = [_Placed(n, line) for n, lines in enumerate(pages, 1) for line in lines]
    return _blocks(placed), flagged


def _opened(data: bytes) -> PdfReader:
    """A reader of `data`, its pages counted against `PAGES_CAP` before any text is read; one
    guarded by a password (any but the empty one) refused."""
    try:
        reader = PdfReader(io.BytesIO(data))
        encrypted = reader.is_encrypted
    except Exception as error:  # not a whole PDF, in any way
        raise ParseError("unreadable") from error
    if encrypted:
        try:
            opened = reader.decrypt("") != PasswordType.NOT_DECRYPTED
        except Exception as error:  # a cipher it cannot open without its password
            raise ParseError("password") from error
        if not opened:
            raise ParseError("password")
    try:
        count = len(reader.pages)
    except Exception as error:  # a page tree pypdf cannot read
        raise ParseError("unreadable") from error
    if count > PAGES_CAP:
        raise ParseError("too_large")
    if count == 0:
        raise ParseError("unreadable")
    return reader


def _reads_reversed(lines: Sequence[Line]) -> bool:
    """Whether a page's Arabic reads reversed (the module's docstring)."""
    words = Counter(_ARABIC_WORD.findall(fold("\n".join(line.text for line in lines))))
    written = sum(words[w] for w in _COMMON)
    return sum(words[w] for w in _REVERSED) > written


def _blocks(placed: Sequence[_Placed]) -> tuple[Block, ...]:
    """The blocks of a PDF's lines (the module's docstring)."""
    sizes = Counter[float]()
    for p in placed:
        sizes[round(p.line.size, 1)] += len(p.line.text)
    body = sizes.most_common(1)[0][0] if sizes else 0.0
    levels = _heading_levels(placed, body)
    gap = PARAGRAPH_GAP * _usual_gap(placed, body)
    outline = Outline()
    heading: tuple[int, list[str], _Placed] | None = None  # a heading being read, by lines
    previous: _Placed | None = None
    for p in placed:
        level = levels.get(round(p.line.size, 1)) if len(p.line.text) <= _HEADING_MOST else None
        wrapped = heading is not None and _close(heading[2], p, _HEADING_LINES * p.line.size)
        if heading is not None and (level != heading[0] or not wrapped):
            outline.heading(heading[0], " ".join(heading[1]))
            heading = None
        outline.page = p.page
        if level is not None:
            heading = (level, [*heading[1], p.line.text] if heading else [p.line.text], p)
        elif (numbered := _NUMBERED.fullmatch(p.line.text)) and outline.next_number(
            int(numbered.group(1))
        ):
            outline.item(numbered.group(2), number=int(numbered.group(1)))
        elif bulleted := _BULLETED.fullmatch(p.line.text):
            outline.item(bulleted.group(1), number=None)
        elif previous is not None and _close(previous, p, gap):
            outline.line(p.line.text)
        else:
            outline.end()
            outline.line(p.line.text)
        previous = p
    if heading is not None:
        outline.heading(heading[0], " ".join(heading[1]))
    outline.end()
    return tuple(outline.blocks)


def _heading_levels(placed: Sequence[_Placed], body: float) -> dict[float, int]:
    """Each heading's font size and its level, the largest the outermost (1)."""
    larger = {
        round(p.line.size, 1)
        for p in placed
        if body > 0 and p.line.size >= HEADING_SIZE * body and len(p.line.text) <= _HEADING_MOST
    }
    return {size: level for level, size in enumerate(sorted(larger, reverse=True), 1)}


def _usual_gap(placed: Sequence[_Placed], body: float) -> float:
    """The usual space between two lines of the body on one page: the median, else the body's
    font size and a half."""
    gaps = [
        above.line.y - below.line.y
        for above, below in itertools.pairwise(placed)
        if above.page == below.page
        and abs(above.line.size - body) < 0.5
        and abs(below.line.size - body) < 0.5
        and 0 < above.line.y - below.line.y < 2 * body
    ]
    return statistics.median(gaps) if gaps else 1.5 * body


def _close(above: _Placed, below: _Placed, points: float) -> bool:
    """Whether `below` follows `above` on its page, at most `points` below it."""
    return above.page == below.page and 0 < above.line.y - below.line.y <= points
