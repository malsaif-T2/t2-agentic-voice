"""The app's side of a `TextCall` (testing/text_app.py; plan 020): `speak_up`, `typed` and
`withdraw` on the real session, with the tests' scripted talker: each returns the session's own
answer, and each app's turn is read as any other. One runs the library's own talker over the whole
path: its board read, its news told, and the note's number taken as evidence."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import AppTurnEnd, InvalidRequestError
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.events import AppTurnBegan
from t2_agentic_voice.testing.llm_fakes import ScriptedLLM
from t2_agentic_voice.testing.text_call import TextCall

from tests.t2_agentic_voice.testing.action_support import agent_with
from tests.t2_agentic_voice.testing.text_call_support import AGENT, ScriptedCall, Step, answer

BOOKING = "48291377"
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


def test_the_librarys_own_talker_tells_the_boards_news_and_its_note_is_evidence() -> None:
    """The real talker reads the board, a plain function here, as its turn's request is built,
    and the call's check takes the note's number as the output guard does."""
    note = f"Not told yet: the booking is {BOOKING}."
    agent = AGENT.model_copy(update={"board": lambda ctx: note})

    async def scene() -> None:
        model = ScriptedLLM([ScriptedLLM.reply(f"Your booking is {BOOKING}.")])
        async with TextCall(agent, llm=model, language="en") as call:
            end = await call.speak_up()
            assert end == AppTurnEnd(how="said", played=1.0, text=f"Your booking is {BOOKING}.")
            assert model.requests[0].messages[-1].content.endswith(f"[{note}]")
            assert call.violations == ()

    asyncio.run(scene())


def test_an_agent_with_no_board_has_nothing_to_speak_up_from() -> None:
    async def scene() -> None:
        async with ScriptedCall(_says, language="en") as call:
            with pytest.raises(InvalidRequestError, match="board"):
                await call.speak_up()

    asyncio.run(scene())
