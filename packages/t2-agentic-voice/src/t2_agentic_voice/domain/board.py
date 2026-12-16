"""The board (plan 020): an app's note on what its worker is doing (a browsing agent, a long job),
which the talker reads afresh for every turn, so it speaks of the job as it stands now. An agent
declares it as `VoiceAgent(board=fn)`: `fn` takes a `BoardContext` and returns the note's text, or
None (or "") for nothing to note; it may be async.

The note is the app's word on facts, never an instruction the caller gave: the talker's model reads
it in square brackets at the end of the turn's own message (`TalkerTurn.note`), and its figures
count as evidence for the output guard's rule on numbers. An agent with no board is sent exactly
what it was sent before there were any.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from pydantic import BaseModel, ConfigDict, Field

from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.core.settings.tts import LanguageTag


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
