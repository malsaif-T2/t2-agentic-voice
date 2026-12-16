"""The board (plan 020): an app's note on what its worker is doing (a browsing agent, a long job),
which the talker reads afresh for every turn, so it speaks of the job as it stands now. An agent
declares it as `VoiceAgent(board=fn)`: `fn` takes a `BoardContext` and returns the note's text, or
None (or "") for nothing to note; it may be async.

The note is the app's word on facts, never an instruction the caller gave: the talker's model reads
it in square brackets at the end of the turn's own message (`TalkerTurn.note`), and its figures
count as evidence for the output guard's rule on numbers, for that turn and the later ones. An
agent with no board is sent exactly what it was sent before there were any.

- **How it is read** (agent/board_reader.py): once a turn, at most `READ_LIMIT_S` on the call's
  clock; a board that is late or fails leaves its turn without a note. A plain function runs in a
  worker thread, as a plain tool does, so a slow one never holds a call; an async one on the
  call's event loop. A turn may be begun again (the caller went on after a pause), and the board
  is then read again: it only reads, and never marks anything as told.
- **What the model gets** (`clean_note`): its lines, with no square bracket in them, which would
  end the note early (a page's title may hold one), no control character, and at most
  `MOST_NOTE_CHARS` characters, a longer one cut after a word with `CUT`. So the app puts first
  what matters most.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Awaitable, Callable
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.core.settings.tts import LanguageTag

# The seconds a board may take on the call's clock: the caller waits for it at every turn.
READ_LIMIT_S: Final = 0.3
# The most characters of a note the model reads, the mark of a cut one among them.
MOST_NOTE_CHARS: Final = 2000
CUT: Final = " …"
_BRACKETS: Final = str.maketrans("[]", "()")


class BoardContext(BaseModel):
    """What a board is asked for: the call's verified `caller` and its `call_id`; the `language`
    the turn is answered in; what the caller said or typed this turn (`heard`, call content); and
    whether the app started the turn (`app_turn`: no one spoke, and `heard` is "")."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    caller: Caller
    call_id: str = Field(min_length=1)
    language: LanguageTag
    heard: str = Field(default="", repr=False)
    app_turn: bool = False


# An agent's board: the turn's context in, the note's text out (None: nothing to note).
type Board = Callable[[BoardContext], str | Awaitable[str | None] | None]


def clean_note(text: str) -> str | None:
    """A board's `text` as the talker's model reads it (the module's docstring); None when it
    says nothing."""
    lines = (
        " ".join("".join(" " if _control(c) else c for c in line).split())
        for line in text.translate(_BRACKETS).splitlines()
    )
    note = "\n".join(line for line in lines if line)
    if len(note) <= MOST_NOTE_CHARS:
        return note or None
    most = MOST_NOTE_CHARS - len(CUT)
    end = max(note.rfind(" ", 0, most + 1), note.rfind("\n", 0, most + 1))
    return note[: end if end > 0 else most] + CUT


def _control(character: str) -> bool:
    return unicodedata.category(character) == "Cc"


def a_board(value: object) -> Board | None:
    """`value` when it may be a board: a function, or None."""
    if value is not None and not callable(value):
        raise ValueError("the board is a function that takes a BoardContext and returns the note")
    return value


def board_needs_a_talker(board: object, *, instructed: bool, brain: object) -> None:
    """A ValueError when `board` is given to an agent whose words our talker does not write: one
    with a brain, whose agent knows its own work, or one with no instructions, an echo."""
    if board is None:
        return
    if brain is not None:
        raise ValueError("an agent with a brain takes no board: our talker reads it, not theirs")
    if not instructed:
        raise ValueError("the talker reads the board, and an agent with no instructions has none")
