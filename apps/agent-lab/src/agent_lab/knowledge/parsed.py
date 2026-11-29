"""What a parse gives (D-149): a document's blocks, or its refusal, of a closed kind. parse.py
gives these names to the rest of the lab (`from agent_lab.knowledge.parse import Block`); they
live here so that each type's reader (parse_text.py, parse_word.py, parse_pdf.py) builds them
without importing parse.py, which imports the readers.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Final, Literal

__all__ = ["Block", "BlockKind", "Format", "ParseError", "ParseFault", "ParsedDocument", "fold"]

# The types the first version reads.
Format = Literal["pdf", "docx", "text", "markdown"]
# What a block is.
BlockKind = Literal["heading", "paragraph", "procedure", "table_row"]
# Why a document was refused.
ParseFault = Literal[
    "scanned", "password", "entity", "part_too_large", "too_large", "unreadable", "not_utf8"
]
# Our words for each refusal, which name no document and hold none of its text.
_SAID: Final[dict[ParseFault, str]] = {
    "scanned": "It looks scanned: this version reads only text, not images of text.",
    "password": "It is protected by a password: upload a copy without one.",
    "entity": "It points to content outside itself, which is never read.",
    "part_too_large": "A part of it unpacks past its cap.",
    "too_large": "It is past the caps for a document.",
    "unreadable": "It could not be read as its type.",
    "not_utf8": "It is not UTF-8 text: save it as UTF-8 and upload it again.",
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
    """A document refused (parse.py's docstring): its `fault`, and our words for it
    (`message`), which never hold the document's name or text."""

    def __init__(self, fault: ParseFault) -> None:
        super().__init__(_SAID[fault])
        self.fault: ParseFault = fault
        self.message = _SAID[fault]

    def __reduce__(self) -> tuple[type[ParseError], tuple[ParseFault]]:
        """Rebuilt from its fault, so it crosses back whole from the child process that parses
        (pickle would otherwise call it with its message)."""
        return (ParseError, (self.fault,))


def fold(text: str) -> str:
    """`text` NFKC-folded (an Arabic presentation form read as its letter, with no space before
    a mark), each run of spaces made one and each line's ends trimmed; the control and format
    characters no one sees (a bidi mark, a byte-order mark, a soft hyphen) dropped, but for the
    joiners (U+200C, U+200D), which change a word's letters."""
    folded = _SPACED_MARK.sub("", unicodedata.normalize("NFKC", text))
    kept = "".join(c for c in folded if c.isspace() or c in _JOINERS or not _unseen(c))
    lines = (" ".join(line.split()) for line in kept.replace("\r", "\n").split("\n"))
    return "\n".join(line for line in lines if line)


_JOINERS: Final = frozenset("\u200c\u200d")
# A space before an Arabic mark (a haraka, the shadda, the superscript alef), which NFKC writes
# for a mark's isolated presentation form.
_SPACED_MARK: Final = re.compile(" +(?=[\u064b-\u065f\u0670])")


def _unseen(char: str) -> bool:
    """Whether `char` is a control or a format character (Unicode's Cc and Cf)."""
    return unicodedata.category(char) in ("Cc", "Cf")
