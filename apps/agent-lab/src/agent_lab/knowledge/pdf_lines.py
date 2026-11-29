"""A PDF page's lines in reading order (D-149), from pypdf's pieces of text with their places.

pypdf's plain `extract_text` is not enough for Arabic (plan 013, K4, measured on the set): on a
line mixing Arabic with digits or Latin it gives the pieces in their drawing order, left to
right, with no spaces between them; it reverses the Eastern Arabic digits; and when the
direction changes inside one string it hands the text before the change to its visitor only,
so that text is lost from what it returns. So the page is read through its visitor, which gets
every piece: each piece, built by pypdf in one direction (a right-to-left one reversed into
reading order), is turned back into its drawn, visual order; the pieces on one baseline are one
line, its text objects in their order across the page and each object's pieces in the order
drawn; a line whose Arabic letters outnumber its Latin ones is read right to left, its runs of
Latin letters and digits kept left to right, and its paired marks (brackets, guillemets), drawn
mirrored, swapped back. A text object placed left of one drawn before it (a table's cell after
the cell to its right) is parted from it by a space.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Final

from pypdf import PageObject

__all__ = ["Line", "page_lines", "reading_order"]

# The characters pypdf reads as right to left, and those it leaves in the direction it is in
# (pypdf's `_utils.RTL_CHARACTER_RANGES` and `NEUTRAL_CHARACTER_RANGES`).
_RTL_CHARACTERS: Final = "\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff"
_RTL: Final = re.compile(f"[{_RTL_CHARACTERS}]")
_NEUTRAL: Final = re.compile(
    "[\x00-\x2f\x3a-\x40\u0660-\u066d\u06f0-\u06f9\u2000-\u206f\u20a0-\u21ff]"
)
_ARABIC_LETTER: Final = re.compile("[\u0620-\u064a\u066e-\u06d3\u06d5\ufb50-\ufdff\ufe70-\ufefc]")
_LATIN_LETTER: Final = re.compile("[A-Za-z\u00c0-\u024f]")
# What reads left to right inside a right-to-left line: Latin letters and digits, Western or
# Eastern; two runs are one when a Latin letter is on either side of what parts them (a space,
# a hyphen) and no right-to-left character is, or when one number separator parts two numbers.
_UNIT: Final = re.compile("[A-Za-z\u00c0-\u024f0-9\u0660-\u0669\u06f0-\u06f9]+")
_SEPARATORS: Final = frozenset(".,:/\u066b\u066c")
# The paired marks a right-to-left line draws mirrored.
_MIRRORED: Final = str.maketrans("()[]{}<>\u00ab\u00bb", ")(][}{><\u00bb\u00ab")
# A right-to-left run inside a left-to-right line.
_RTL_RUN: Final = re.compile(f"[{_RTL_CHARACTERS}](?:[^A-Za-z0-9]*[{_RTL_CHARACTERS}])?")
# A space before a punctuation mark that ends a word (pypdf puts one where a glyph moves).
_SPACED_MARK: Final = re.compile(r"(?<=\S) +(?=[.,;:!?\u060c\u061b\u061f](?:\s|$))")


@dataclass(frozen=True)
class Line:
    """One line of a page: its baseline's height (`y`, up the page), its font size, and its
    text in reading order."""

    y: float
    size: float
    text: str


@dataclass
class _Piece:
    """One piece pypdf's visitor gave: its text object, its order drawn, its place, its font
    size, and its text in visual order."""

    group: int
    order: int
    x: float
    y: float
    size: float
    visual: str


@dataclass
class _Row:
    """The pieces on one baseline, by their text objects, and its largest font size."""

    y: float
    size: float
    groups: dict[int, list[_Piece]] = field(default_factory=dict)


def page_lines(page: PageObject) -> list[Line]:
    """`page`'s lines, top to bottom (the module's docstring)."""
    rows: list[_Row] = []
    for piece in _pieces(page):
        near = max(1.0, 0.25 * piece.size)
        row = next((r for r in rows if abs(r.y - piece.y) <= near), None)
        if row is None:
            row = _Row(piece.y, piece.size)
            rows.append(row)
        row.size = max(row.size, piece.size)
        row.groups.setdefault(piece.group, []).append(piece)
    lines = []
    for row in sorted(rows, key=lambda r: -r.y):
        text = _SPACED_MARK.sub("", " ".join(reading_order(_visual(row)).split()))
        if text:
            lines.append(Line(row.y, row.size, text))
    return lines


def reading_order(visual: str) -> str:
    """A line's text, drawn left to right as `visual`, in reading order (the module's
    docstring)."""
    if len(_ARABIC_LETTER.findall(visual)) <= len(_LATIN_LETTER.findall(visual)):
        return _RTL_RUN.sub(lambda m: m.group()[::-1].translate(_MIRRORED), visual)
    turned = visual[::-1]
    parts, done = [], 0
    for start, end in _ltr_runs(turned):
        parts += [turned[done:start].translate(_MIRRORED), turned[start:end][::-1]]
        done = end
    parts.append(turned[done:].translate(_MIRRORED))
    return "".join(parts)


def _pieces(page: PageObject) -> list[_Piece]:
    """The page's pieces of text, each in visual order (the module's docstring)."""
    pieces: list[_Piece] = []
    group = 0
    rtl = False  # the direction pypdf is in, which a neutral character leaves as it is

    def before(operator: bytes, *_: object) -> None:
        nonlocal group
        if operator == b"BT":
            group += 1

    def visit(text: str, cm: list[float], tm: list[float], _font: object, size: float) -> None:
        nonlocal rtl
        if any(_RTL.match(c) for c in text):
            rtl = True
        elif any(not _RTL.match(c) and not _NEUTRAL.match(c) for c in text):
            rtl = False
        if kept := text.replace("\n", ""):
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            scale = math.hypot(tm[2] * cm[0] + tm[3] * cm[2], tm[2] * cm[1] + tm[3] * cm[3])
            visual = kept[::-1] if rtl else kept
            pieces.append(_Piece(group, len(pieces), x, y, size * scale, visual))

    page.extract_text(visitor_operand_before=before, visitor_text=visit)
    return pieces


def _visual(row: _Row) -> str:
    """A row's text left to right: its text objects by place, a space between two where the
    one on the right was drawn first."""
    text = ""
    last: list[_Piece] | None = None
    for pieces in sorted(row.groups.values(), key=lambda ps: ps[0].x):
        joined = "".join(p.visual for p in pieces)
        drawn_before = last is not None and pieces[0].order < last[-1].order
        if drawn_before and text and not text[-1].isspace() and not joined[0].isspace():
            text += " "
        text += joined
        last = pieces
    return text


def _ltr_runs(text: str) -> list[tuple[int, int]]:
    """Where `text`'s left-to-right runs are (the module's docstring)."""
    runs: list[tuple[int, int, bool]] = []
    for unit in _UNIT.finditer(text):
        start, end = unit.span()
        latin = bool(_LATIN_LETTER.search(unit.group()))
        if runs:
            first, last, latin_before = runs[-1]
            gap = text[last:start]
            if (len(gap) == 1 and gap in _SEPARATORS) or (
                (latin or latin_before) and not _RTL.search(gap)
            ):
                runs[-1] = (first, end, latin or latin_before)
                continue
        runs.append((start, end, latin))
    return [(start, end) for start, end, _ in runs]
