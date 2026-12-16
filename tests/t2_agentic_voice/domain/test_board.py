"""`VoiceAgent.board` (plan 020; domain/board.py): a function, plain or async, beside the talker's
instructions; refused for an echo agent, with a brain, and for anything that is no function, with
the declaration's FIX; and an agent without one is declared as before."""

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
