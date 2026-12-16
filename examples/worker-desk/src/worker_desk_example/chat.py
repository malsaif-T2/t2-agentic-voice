"""What the desk keeps of the conversation: its lines, for the worker's understanding, the board
and a page that reloads (`Chat`); and the person's turns under way (`Turn`), each with what the
talker was shown for it, so a reply that was heard can settle its news.

**When the person began to speak.** An answer is for the question that was open when its words
began, not for one that opened meanwhile. The library's public events say when a turn ended, not
when it began, so `spoken_s` estimates its length from its words. An error of a second or two is
harmless: a question takes longer than that to say. Typed words carry the question that was on
the page."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

from worker_desk_example.words import plain

# A caller's pace, in characters a second, and the time from their last word to the talker.
_PACE: Final = 14.0
_HEARD_AFTER_S: Final = 0.9
# The least of a reply that must have played for its news to count as told.
HEARD: Final = 0.5
_LINK = re.compile(r"(?:https?://|www\.)\S+")
_LINES = 60
_LATELY = 6
_TURNS = 8


def spoken_s(heard: str) -> float:
    """About how long ago a turn heard as `heard` began, as the talker starts on it."""
    return len(heard) / _PACE + _HEARD_AFTER_S


@dataclass(frozen=True)
class Line:
    """One line of the conversation: who said it, and whether it was spoken or typed."""

    who: Literal["person", "talker"]
    how: Literal["spoken", "typed"]
    text: str


@dataclass
class Turn:
    """A turn of the person's: its words, the question that was open when they began (`question`,
    None for none), its number once it ended, and the news on its board."""

    words: str
    question: int | None
    turn_id: int | None = None
    shown: frozenset[int] = field(default_factory=frozenset)


class Chat:
    """The conversation's lines and the turns under way (the module's docstring)."""

    def __init__(self) -> None:
        self.lines: deque[Line] = deque(maxlen=_LINES)
        self._turns: deque[Turn] = deque(maxlen=_TURNS)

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

    def opened(self, turn: Turn) -> Turn:
        """A turn under way, the newest."""
        self._turns.append(turn)
        return turn

    def turn(self, words: str) -> Turn | None:
        """The newest turn, when these are its words and its reply is not over."""
        newest = self._turns[-1] if self._turns else None
        return newest if newest is not None and plain(newest.words) == plain(words) else None

    def over(self, turn_id: int | None) -> Turn | None:
        """The turn `turn_id`, whose reply has ended, let go."""
        found = next((each for each in self._turns if each.turn_id == turn_id), None)
        if found is None or turn_id is None:
            return None
        self._turns.remove(found)
        return found
