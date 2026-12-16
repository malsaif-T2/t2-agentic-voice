"""How the person's words reach the worker, in three ways behind one switch, to be compared
(plan 020): speech-to-text is not perfect, so the talker may word a request better than it was
heard; and a talker may add what nobody said.

- `caller`: the words as heard. The tools take no text.
- `talker`: the talker's own wording alone.
- `both`: the words as heard, then the talker's reading, labelled as its own, when it differs.
"""

from __future__ import annotations

import re
from typing import Final, Literal, get_args

Words = Literal["caller", "talker", "both"]
WAYS: Final[tuple[Words, ...]] = get_args(Words)
DEFAULT: Final[Words] = "both"


def plain(text: str) -> str:
    """`text` as its letters and digits alone, to tell whether two are the same words."""
    return " ".join(re.findall(r"\w+", text.casefold()))


def carried(words: Words, heard: str, message: str) -> str:
    """What the worker is sent of a turn heard as `heard` that the talker worded as `message`."""
    heard, message = heard.strip(), message.strip()
    if words == "caller" or not message:
        return heard
    if words == "talker" or not heard:
        return message
    return (
        heard if plain(heard) == plain(message) else (f"{heard} (The talker understood: {message})")
    )
