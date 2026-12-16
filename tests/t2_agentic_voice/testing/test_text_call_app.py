"""The app's side of a `TextCall` (testing/text_app.py; plan 020): `speak_up`, `typed` and
`withdraw` on the real session, with the tests' scripted talker: each returns the session's own answer, each
app's turn is read as any other, and a note the board gave counts as evidence. What the library's
own talker makes of a board is its own tests'."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import AppTurnEnd, BoardContext, InvalidRequestError
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.events import AppTurnBegan
from t2_agentic_voice.core.identity import Caller

from tests.t2_agentic_voice.testing.action_support import agent_with
from tests.t2_agentic_voice.testing.text_call_support import AGENT, ScriptedCall, Step, answer

CALLER, BOOKING = Caller(subject="made-up"), "48291377"
NEWS = "Your search is done: 3 trips, the cheapest is 4521 riyals."


def _says(turn: TalkerTurn) -> list[Step]:
    if turn.app:
        return answer(NEWS)
    return answer("Anything else?" if turn.words == "thanks" else "It goes on.")


def test_the_app_speaks_up_and_the_turn_is_read_as_any_other() -> None:
    async def scene() -> None:
        agent = AGENT.model_copy(update={"board": lambda ctx: "The search goes on."})
        async with ScriptedCall(_says, agent=agent, language="en") as call:
            before = await call.user("how is it going")
            end = await call.speak_up()
            after = await call.user("thanks")
            assert end == AppTurnEnd(how="said", played=1.0, text=NEWS)
            (turn,) = call.app_turns
            turn.expect.said(contains="4521")
            assert [each.turn_id for each in (before, turn, after)] == [0, 1, 2]
            assert [e.source for e in call._emitted if isinstance(e, AppTurnBegan)] == ["app"]
            asked_at = call._time.now()
            assert (await call.speak_up()).how == "said"  # "Anything else?" has its five seconds
            assert call._time.now() - asked_at > 5.0

    asyncio.run(scene())


def test_typed_words_are_answered_aloud_and_never_confirm() -> None:
    async def scene() -> None:
        async with ScriptedCall(_says, agent=agent_with(), language="en") as call:
            assert (await call.typed(" only Lenovo ")).text == "It goes on."
            (turn,) = call.app_turns
            turn.expect.said(contains="goes on")
            assert call.talker is not None and call.talker.turns[0].words == "only Lenovo"
            assert not await call.withdraw()

    asyncio.run(scene())


def test_a_note_the_board_gave_is_evidence_for_what_the_talker_says() -> None:
    """A long number the talker says is a violation until the board has noted it."""
    agent = AGENT.model_copy(update={"board": lambda ctx: f"The booking is {BOOKING}."})

    def says(turn: TalkerTurn) -> list[Step]:
        return answer(f"Your booking is {BOOKING}.")

    async def scene() -> None:
        async with ScriptedCall(says, agent=agent, language="en") as call:
            await call.speak_up()
            (violation,) = call.violations
            assert BOOKING in violation
            board = call._noted.board  # what the call's talker is built with, and reads
            assert board is not None
            board_context = BoardContext(caller=CALLER, call_id="text-call", language="en")
            note = board(board_context)
            assert not isinstance(note, str) and note is not None
            assert await note == f"The booking is {BOOKING}."
            assert call.violations == ()

    asyncio.run(scene())


def test_an_agent_with_no_board_has_nothing_to_speak_up_from() -> None:
    async def scene() -> None:
        async with ScriptedCall(_says, language="en") as call:
            with pytest.raises(InvalidRequestError, match="board"):
                await call.speak_up()

    asyncio.run(scene())
