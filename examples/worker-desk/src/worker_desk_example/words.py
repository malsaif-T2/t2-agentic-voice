"""How the person's words reach the worker, in three ways behind one switch, to be compared
(plan 020): speech-to-text is not perfect, so the talker may word a request better than it was
heard; and a talker may add what nobody said. And `only_stop`, whether they are nothing but a stop.

- `caller`: the words as heard. The tools take no text.
- `talker`: the talker's own wording alone.
- `both`: the words as heard, then the talker's reading, labelled as its own, when it differs.
"""

from __future__ import annotations

import re
from typing import Final, Literal, get_args

from t2_agentic_voice import Phrases
from t2_agentic_voice.languages import whole_command

Words = Literal["caller", "talker", "both"]
WAYS: Final[tuple[Words, ...]] = get_args(Words)
DEFAULT: Final[Words] = "both"
_COMMANDS: Final = tuple(Phrases.defaults().words(code) for code in ("ar", "en"))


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


def only_stop(heard: str) -> bool:
    """Whether `heard` asks to stop or wait and for nothing more, in either language, as the
    library reads a whole turn."""
    return any(whole_command(heard, words=words) == "stop" for words in _COMMANDS)
