"""The lines of the conversation the desk keeps (`Chat`), for the worker's understanding, the board
and a page that reloads."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

# The least of a reply that must have played for its news to count as told.
HEARD: Final = 0.5
_LINK = re.compile(r"(?:https?://|www\.)\S+")
_LINES = 60
_LATELY = 6


@dataclass(frozen=True)
class Line:
    """One line of the conversation: who said it, and whether it was spoken or typed."""

    who: Literal["person", "talker"]
    how: Literal["spoken", "typed"]
    text: str


class Chat:
    """The conversation's lines, oldest first."""

    def __init__(self) -> None:
        self.lines: deque[Line] = deque(maxlen=_LINES)

    def said(
        self, who: Literal["person", "talker"], how: Literal["spoken", "typed"], text: str
    ) -> None:
        """Keep a line, unless it says nothing."""
        if text.strip():
            self.lines.append(Line(who, how, text.strip()))

    def lately(self) -> list[str]:
        """The last lines, each with who said it, and every link given before them."""
        last = list(self.lines)[-_LATELY:]
        told = [
            f"{'Person' if line.who == 'person' else 'Assistant'}: {line.text}" for line in last
        ]
        links = [link for link in self.links() if not any(link in line for line in told)]
        return [*(f"Person gave the link {link}" for link in links), *told]

    def links(self) -> list[str]:
        """Every link the person gave, once each."""
        found = (m for line in self.lines if line.who == "person" for m in _LINK.findall(line.text))
        return list(dict.fromkeys(found))

    def given(self) -> Sequence[str]:
        """What the person already gave, for the board: their links, then what they typed last."""
        typed = [line.text for line in self.lines if line.how == "typed" and len(line.text) <= 80]
        return list(dict.fromkeys([*self.links(), *typed[-3:]]))
