"""`VoiceAgent.board` (plan 020; domain/board.py): a function, plain or async, beside the talker's
instructions; refused for an echo agent, with a brain, and for anything that is no function, with
the declaration's FIX; and an agent without one is declared as before. And its text as the model
reads it (`clean_note`): no square bracket, no control character, at most `MOST_NOTE_CHARS`."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from pydantic import ValidationError
from t2_agentic_voice import (
    BoardContext,
    Caller,
    ConfigurationError,
    Language,
    TeamTurn,
    VoiceAgent,
)
from t2_agentic_voice.domain.board import CUT, MOST_NOTE_CHARS, clean_note

ENGLISH = Language.english(greeting="Hello.")


def _note(ctx: BoardContext) -> str | None:
    return f"The job runs for {ctx.caller.subject}."


async def _slow_note(ctx: BoardContext) -> str | None:
    return None


async def _brain(turn: TeamTurn) -> AsyncIterator[str]:
    yield turn.text


def _agent(**fields: object) -> VoiceAgent:
    return VoiceAgent(name="desk", languages=[ENGLISH], **fields)  # type: ignore[arg-type]


def test_a_board_is_a_function_plain_or_async_kept_as_it_is() -> None:
    assert _agent(instructions="Help.", board=_note).board is _note
    assert _agent(instructions="Help.", board=_slow_note).board is _slow_note
    assert _agent(instructions="Help.").board is None and _agent().board is None


@pytest.mark.parametrize(
    ("fields", "why"),
    [
        ({"instructions": "Help.", "board": "a note"}, "is a function that takes a BoardContext"),
        ({"board": _note}, "an agent with no instructions has none"),
        ({"brain": _brain, "board": _note}, "an agent with a brain takes no board"),
    ],
    ids=["no function", "an echo", "a brain"],
)
def test_a_board_our_talker_cannot_read_is_refused_with_its_fix(
    fields: dict[str, object], why: str
) -> None:
    with pytest.raises(ConfigurationError, match=why) as refused:
        _agent(**fields)
    assert refused.value.details == {"field": "board"}
    assert "FIX: give `board` a function" in refused.value.message


def test_a_board_is_told_the_turn_and_never_shows_what_was_said() -> None:
    caller = Caller(subject="someone")
    ctx = BoardContext(caller=caller, call_id="call-1", language="en", heard="a private word")
    assert not ctx.app_turn and "private" not in repr(ctx)
    news = BoardContext(caller=caller, call_id="call-1", language="en", app_turn=True)
    assert news.heard == "" and _note(news) == "The job runs for someone."
    with pytest.raises(ValidationError):
        ctx.heard = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("text", "note"),
    [
        ("The job runs.", "The job runs."),
        ("  The job\truns.\r\n\n  It asks: which city?  ", "The job runs.\nIt asks: which city?"),
        ("A page named ] Pay now [ opened.", "A page named ) Pay now ( opened."),
        ("Done\x00 at\x1b 9:00.\u2028Not told yet.", "Done at 9:00.\nNot told yet."),
        ("لقيت 3 رحلات.", "لقيت 3 رحلات."),
        ("", None),
        (" \n\t ", None),
    ],
)
def test_a_note_is_read_with_nothing_that_could_end_it_early(text: str, note: str | None) -> None:
    assert clean_note(text) == note


def test_a_long_note_is_cut_after_a_word_and_says_so() -> None:
    whole = "a" * MOST_NOTE_CHARS
    assert clean_note(whole) == whole
    cut = clean_note("price 3150 " * 400)
    assert cut is not None and len(cut) <= MOST_NOTE_CHARS
    words = cut.removesuffix(CUT).split()
    assert cut.endswith(CUT) and set(words) == {"price", "3150"}  # no half of a number
    unbroken = clean_note("a" * (MOST_NOTE_CHARS + 1))
    assert unbroken is not None and len(unbroken) == MOST_NOTE_CHARS
