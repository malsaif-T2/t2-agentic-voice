"""Plain text and Markdown read into blocks (D-149, parse.py's docstring): read as UTF-8 (a
byte-order mark dropped) or as UTF-16 by its mark, refused otherwise ("not_utf8"). Paragraphs
are parted by blank lines, a paragraph's lines joined by a space; a numbered or bulleted line
starts a procedure's item (a number other than 1 only after a blank line or as the next of
its list), the lines after it its continuation, until a blank line that no item follows.
Markdown adds its `#` lines as headings, its `|` lines as table rows (the line under a header
row dropped, the cells joined by `CELLS`), a fenced block kept as written, and its inline marks
dropped (strong and code marks, a link's or an image's address).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Final

from agent_lab.knowledge.parsed import Block, ParseError, fold

__all__ = ["CELLS", "Outline", "read_text"]

# Between a table row's cells, in its block's text.
CELLS: Final = " | "

_HEADING: Final = re.compile(r"#{1,6}\s+(.*?)(?:\s+#+)?\s*")
_ITEM: Final = re.compile(r"(?:(\d{1,3})[.)]|[-*+\u2022])\s+(.*)")
_RULE: Final = re.compile(r"(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,}")
_DIVIDER: Final = re.compile(r"\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?")
_FENCE: Final = re.compile(r"(```|~~~)")
# A link's or an image's text kept, its address dropped; strong and code marks dropped; an
# escaped mark kept as the mark.
_LINK: Final = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_MARKS: Final = re.compile(r"\*\*|__|`")
_ESCAPED: Final = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|>])")


@dataclass
class Outline:
    """The blocks read so far, the heading path above the next one, and the paragraph and the
    procedure being read. parse_word.py and parse_pdf.py build theirs with it too."""

    blocks: list[Block] = field(default_factory=list)
    headings: list[tuple[int, str]] = field(default_factory=list)
    paragraph: list[str] = field(default_factory=list)
    items: list[list[str]] = field(default_factory=list)
    numbered: bool | None = None
    last: int = 0
    page: int | None = None
    paragraph_page: int | None = None
    item_page: int | None = None

    def path(self) -> tuple[str, ...]:
        """The heading path above the next block, outermost first."""
        return tuple(text for _, text in self.headings)

    def heading(self, level: int, text: str) -> None:
        """A heading at `level` (1 the outermost), which ends what was being read."""
        self.end()
        if folded := fold(text):
            while self.headings and self.headings[-1][0] >= level:
                self.headings.pop()
            self.headings.append((level, folded))
            self.blocks.append(Block("heading", folded, self.path()[:-1], page=self.page))

    def line(self, text: str) -> None:
        """A line of the paragraph being read, or of the item being read when one is."""
        if self.items:
            self.items[-1].append(text)
        else:
            if not self.paragraph:
                self.paragraph_page = self.page
            self.paragraph.append(text)

    def next_number(self, number: int) -> bool:
        """Whether a line numbered `number` goes on a list: the first item of one (1), or the
        next of the numbered one being read; any other number starts a line of text (a number
        at the start of a wrapped line)."""
        return number == 1 or (bool(self.items) and number == self.last + 1)

    def item(self, text: str, *, number: int | None) -> None:
        """The start of a procedure's item, numbered `number` or bulleted (None); a change
        between numbered and bulleted starts another procedure."""
        self.end_paragraph()
        numbered = number is not None
        if self.items and self.numbered != numbered:
            self.end_procedure()
        if not self.items:
            self.item_page = self.page
        self.numbered = numbered
        self.last = number if number is not None else 0
        self.items.append([text])

    def row(self, cells: list[str]) -> None:
        """A table row, its cells in order."""
        self.end()
        if text := CELLS.join(c for c in (fold(cell) for cell in cells) if c):
            self.blocks.append(Block("table_row", text, self.path(), page=self.page))

    def end_paragraph(self) -> None:
        """The paragraph being read ends."""
        if text := fold(_joined(self.paragraph)):
            self.blocks.append(Block("paragraph", text, self.path(), page=self.paragraph_page))
        self.paragraph = []

    def end_procedure(self) -> None:
        """The procedure being read ends."""
        items = tuple(i for i in (fold(_joined(lines)) for lines in self.items) if i)
        if items:
            path = self.path()
            self.blocks.append(Block("procedure", "\n".join(items), path, items, self.item_page))
        self.items, self.numbered, self.last = [], None, 0

    def end(self) -> None:
        """What was being read ends."""
        self.end_paragraph()
        self.end_procedure()


def read_text(data: bytes, *, markdown: bool) -> tuple[Block, ...]:
    """`data`'s blocks, as plain text or as Markdown (the module's docstring)."""
    outline = Outline()
    fence: str | None = None
    blank = False  # whether a blank line came after the item being read
    for raw in _decoded(data).splitlines():
        line = raw.strip()
        if fence is not None:
            if line.startswith(fence):
                fence = None
                outline.end_paragraph()
            else:
                outline.paragraph.append(raw.rstrip())
            continue
        if markdown and (opened := _FENCE.match(line)):
            outline.end()
            fence = opened.group(1)
        elif not line:
            outline.end_paragraph()
            blank = True
        elif markdown and (heading := _HEADING.fullmatch(line)):
            outline.heading(len(line) - len(line.lstrip("#")), _inline(heading.group(1)))
        elif markdown and line.startswith("|"):
            if not _DIVIDER.fullmatch(line):
                outline.row([_inline(c) for c in line.strip("|").split("|")])
        elif _RULE.fullmatch(line):
            outline.end()
        elif (item := _ITEM.fullmatch(line)) and (
            item.group(1) is None or blank or outline.next_number(int(item.group(1)))
        ):
            outline.item(
                _inline(item.group(2)) if markdown else item.group(2),
                number=int(item.group(1)) if item.group(1) is not None else None,
            )
        elif outline.items and blank and raw[:1] not in (" ", "\t"):
            outline.end_procedure()
            outline.line(_inline(line) if markdown else line)
        else:
            outline.line(_inline(line.removeprefix("> ")) if markdown else line)
        blank = blank and not line
    if fence is not None:
        outline.end_paragraph()
    outline.end()
    return tuple(outline.blocks)


def _decoded(data: bytes) -> str:
    """`data` as text: UTF-8, its byte-order mark dropped, or UTF-16 by its mark; a ParseError
    ("not_utf8") for anything else, a NUL character among it."""
    try:
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = data.decode("utf-16")
        else:
            text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ParseError("not_utf8") from error
    if "\x00" in text:
        raise ParseError("not_utf8")
    return text


def _inline(text: str) -> str:
    """A Markdown line's text without its inline marks (the module's docstring)."""
    return _ESCAPED.sub(r"\1", _MARKS.sub("", _LINK.sub(r"\1", text)))


def _joined(lines: list[str]) -> str:
    """A paragraph's or an item's lines as one text: joined by a space, but a line that ends
    in a hyphen after a Latin letter joined to the next with none (a word broken at the line's
    end)."""
    text = ""
    for line in (line.strip() for line in lines):
        if not line:
            continue
        if not text:
            text = line
        elif _BROKEN.search(text):
            text += line
        else:
            text = f"{text} {line}"
    return text


_BROKEN: Final = re.compile(r"[A-Za-z]-$")
