"""The agent's board as its talker reads it (plan 020; agent/board_reader.py): read once a turn,
told the turn, its note ending the turn's own message; its numbers said, in that turn and the
later ones, and blocked without it; a board that is late on the call's clock, fails or gives no
text leaves its turn as one without a note, logged by its kind alone; and the passage on it in the
prompt of an agent that has one, and only there."""

from __future__ import annotations

import asyncio
import time
from datetime import date
from typing import Any

import pytest
from t2_agentic_voice.actions.tools import Tool
from t2_agentic_voice.agent.clause_gate import CLAIM_HELD_BOARD
from t2_agentic_voice.agent.context import CLAIM_BLOCKED_BOARD
from t2_agentic_voice.agent.events import ReplyDone, TalkerEvent
from t2_agentic_voice.agent.prompt import BOARD_RULES, compose_prompt
from t2_agentic_voice.agent.turn import Turn
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import Conversation, PastTurn, TalkerTurn
from t2_agentic_voice.core.settings.guard import GuardSettings
from t2_agentic_voice.domain.action_declaration import Claims
from t2_agentic_voice.domain.board import READ_LIMIT_S, BoardContext
from t2_agentic_voice.evals import ScriptedLLM, TextCall
from t2_agentic_voice.voice.session.scope import CancelScope

from tests.leaks import holding, shown
from tests.t2_agentic_voice.agent.board_support import (
    ASKED,
    asked_now,
    blocked,
    board_agent,
    board_talker,
    spoken,
)
from tests.t2_agentic_voice.agent.chat_support import (
    CALLER,
    FakeChat,
    agent,
    call,
    calls,
    reply,
    said,
    settle,
)
from tests.t2_agentic_voice.fakes import FakeClock

NOTE = "Searching flights since 9:05. Found one for 3150 riyals, not told yet."


def test_the_note_is_read_afresh_each_turn_and_ends_the_turns_message() -> None:
    asked: list[BoardContext] = []

    async def board(ctx: BoardContext) -> str | None:
        asked.append(ctx)
        return None if len(asked) == 3 else f"Step {len(asked)} [of 9]."

    model = FakeChat(said("Fine."), said("Fine."), said("Fine."))
    chat = board_talker(model, board, language="ar-SA")
    for number in (1, 2, 3):
        reply(chat, TalkerTurn(turn_id=number, words="How is it going now?", language="en"))
    assert [asked_now(request) for request in model.requests] == [
        "How is it going now? [Step 1 (of 9).]",
        "How is it going now? [Step 2 (of 9).]",
        "How is it going now?",
    ]
    assert asked[0] == BoardContext(
        caller=CALLER, call_id="call-1", language="en", heard="How is it going now?"
    )


def test_the_note_is_read_once_though_the_turn_asks_the_model_twice() -> None:
    reads: list[str] = []

    def board(ctx: BoardContext) -> str:  # a plain function
        reads.append(ctx.heard)
        return NOTE

    async def look() -> str:
        return "ok"

    model = FakeChat(calls(call("look")), said("Still searching."))
    reply(board_talker(model, board, Tool.from_function(look, description="Look.")), ASKED)
    assert reads == [ASKED.words] and len(model.requests) == 2
    assert all(
        any(m.content == f"{ASKED.words} [{NOTE}]" for m in request.messages)
        for request in model.requests
    )


def test_its_numbers_are_said_in_that_turn_and_the_later_ones() -> None:
    notes = [NOTE, "Nothing new."]
    said_twice = [said("It costs 3150 riyals."), said("As I said, 3150 riyals.")]
    chat = board_talker(FakeChat(*said_twice), lambda ctx: notes.pop(0))
    assert spoken(reply(chat, ASKED)) == ["It costs 3150 riyals."]
    later = TalkerTurn(turn_id=2, words="How much was it?", language="en")
    assert spoken(reply(chat, later)) == ["As I said, 3150 riyals."]
    assert chat.board_notes == (NOTE, "Nothing new.")


def test_a_number_the_note_does_not_hold_is_blocked_as_ever() -> None:
    events = reply(board_talker(FakeChat(said("It costs 4150 riyals.")), lambda ctx: NOTE), ASKED)
    assert spoken(events) == [] and blocked(events) == ["It costs 4150 riyals."]


def _unread(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    """What the one `board_unread` line of the test logged."""
    (record,) = [each for each in caplog.records if each.getMessage() == "board_unread"]
    return dict(record.fields)  # type: ignore[attr-defined]


def test_a_late_board_leaves_the_turn_without_a_note_at_its_limit(
    caplog: pytest.LogCaptureFixture,
) -> None:
    cancelled: list[bool] = []

    async def slow(ctx: BoardContext) -> str:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(True)
            raise
        return NOTE

    model, clock = FakeChat(said("Let me see.")), FakeClock()

    async def past_the_limit(
        task: asyncio.Task[None], events: list[TalkerEvent], scope: CancelScope, clock: FakeClock
    ) -> None:
        await settle()
        await clock.advance(READ_LIMIT_S - 0.01)
        assert model.requests == []
        await clock.advance(0.02)

    events = reply(board_talker(model, slow, clock=clock), ASKED, steps=past_the_limit)
    assert spoken(events) == ["Let me see."] and cancelled == [True]
    assert asked_now(model.requests[0]) == ASKED.words
    line = _unread(caplog)
    assert (line["failure"], line["turn_id"]) == ("late", 1)


def _raises(ctx: BoardContext) -> str:
    raise RuntimeError("a private word")


def _no_text(ctx: BoardContext) -> Any:
    return {"job": "a private word"}


@pytest.mark.parametrize(("board", "kind"), [(_raises, "RuntimeError"), (_no_text, "not_text")])
def test_a_failing_board_leaves_the_turn_without_a_note_logged_by_its_kind(
    board: Any, kind: str, caplog: pytest.LogCaptureFixture
) -> None:
    model = FakeChat(said("Let me see."))
    events = reply(board_talker(model, board), ASKED)
    assert spoken(events) == ["Let me see."] and asked_now(model.requests[0]) == ASKED.words
    assert _unread(caplog)["failure"] == kind and holding("private", shown(caplog=caplog)) == []


def test_a_stop_while_the_board_is_read_ends_the_reply_and_the_read() -> None:
    reading: list[str] = []

    async def slow(ctx: BoardContext) -> str:
        reading.append("began")
        try:
            await asyncio.Event().wait()
        finally:
            reading.append("ended")
        return NOTE

    model = FakeChat()

    async def stop(
        task: asyncio.Task[None], events: list[TalkerEvent], scope: CancelScope, clock: FakeClock
    ) -> None:
        await settle()
        await scope.cancel()
        await settle()

    assert reply(board_talker(model, slow), ASKED, steps=stop) == []
    assert reading == ["began", "ended"] and model.requests == []


def test_a_slow_plain_board_never_blocks_the_calls_loop() -> None:
    """A plain function runs in a thread, so the loop goes on while it works, and the turn goes
    on without it at the limit."""

    def slow(ctx: BoardContext) -> str:
        time.sleep(0.2)
        return NOTE

    model = FakeChat(said("Let me see."))

    async def past_the_limit(
        task: asyncio.Task[None], events: list[TalkerEvent], scope: CancelScope, clock: FakeClock
    ) -> None:
        await settle()
        await clock.advance(READ_LIMIT_S + 0.01)
        assert len(model.requests) == 1

    reply(board_talker(model, slow), ASKED, steps=past_the_limit)
    assert asked_now(model.requests[0]) == ASKED.words


def test_the_passage_on_the_note_is_in_the_prompt_of_an_agent_with_a_board_alone() -> None:
    day = date(2026, 12, 16)
    with_one = compose_prompt(board_agent(lambda ctx: NOTE), language="en", today=day)
    without = compose_prompt(agent(), language="en", today=day)
    assert with_one.replace(f"\n{BOARD_RULES}", "", 1) == without
    assert BOARD_RULES not in without and NOTE not in with_one


def test_a_past_turns_note_is_never_told_again() -> None:
    model = FakeChat(said("Fine."))
    past = Conversation(turns=(PastTurn(turn_id=1, words="Hello.", fate="rolled_back"),))
    turn = TalkerTurn(turn_id=2, words="And now?", language="en", conversation=past)
    events = reply(board_talker(model, lambda ctx: NOTE), turn)
    assert isinstance(events[-1], ReplyDone)
    assert [m.content for m in model.requests[0].messages[1:]] == ["Hello.", f"And now? [{NOTE}]"]


def test_a_text_call_takes_the_notes_numbers_as_evidence_too() -> None:
    async def board(ctx: BoardContext) -> str:
        return NOTE

    llm = ScriptedLLM([ScriptedLLM.reply("I found one for 3150 riyals.")])

    async def scene() -> tuple[str, ...]:
        async with TextCall(board_agent(board), llm=llm, language="en") as text:
            turn = await text.user("Did you find anything?")
            await text.advance(5.0)
            turn.expect.said(contains="3150")
            return text.violations

    assert asyncio.run(scene()) == ()
    assert asked_now(llm.requests[0]) == f"Did you find anything? [{NOTE}]"


def test_an_agent_without_a_board_reads_none(monkeypatch: pytest.MonkeyPatch) -> None:
    async def never(*_: object) -> None:
        raise AssertionError("no board to read")

    monkeypatch.setattr(Turn, "_noted", never)
    model = FakeChat(said("Fine."))
    reply(board_talker(model, None), ASKED)
    assert asked_now(model.requests[0]) == ASKED.words


async def _book() -> str:
    return "not yet"


# tamma hajz, it has been booked
BOOKS = Tool.from_function(
    _book,
    name="book",
    description="Book it.",
    claims=Claims({"en": ["has been booked"], "ar": ["تم حجز"]}),
)


@pytest.mark.parametrize(
    ("done", "stands"),
    [
        ("The table has been booked.", "The table is booked."),
        # tamma hajz at-tawila; at-tawila mahjuza: the table has been booked; the table is booked
        ("تم حجز الطاولة.", "الطاولة محجوزة."),
    ],
)
def test_a_result_of_the_note_worded_as_done_is_asked_for_as_it_stands(
    done: str, stands: str
) -> None:
    """The worker's result is true, though no action of the call did it: the model is told how to
    say it, never that nothing was done."""
    model = FakeChat(said(done), said(stands))
    settings = VoiceSettings(env="test", guard=GuardSettings(retry_claims=True))
    chat = board_talker(model, lambda ctx: "Done: the table is booked.", BOOKS, settings=settings)
    events = reply(chat, ASKED)
    assert blocked(events) == [done] and spoken(events) == [stands]
    assert CLAIM_HELD_BOARD in [m.content for m in model.requests[1].messages]


def test_the_turn_after_a_claim_held_back_for_good_is_told_the_same() -> None:
    model = FakeChat(said("The table has been booked."), said("The table is booked."))
    chat = board_talker(model, lambda ctx: "Done: the table is booked.", BOOKS)
    reply(chat, ASKED)
    past = Conversation(turns=(PastTurn(turn_id=1, words=ASKED.words, fate="answered"),))
    reply(chat, TalkerTurn(turn_id=2, words="So?", language="en", conversation=past))
    assert CLAIM_BLOCKED_BOARD in [m.content for m in model.requests[1].messages]
