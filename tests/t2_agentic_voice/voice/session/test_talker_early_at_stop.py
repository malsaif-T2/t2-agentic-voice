"""The session's side of plan 010's 2.2 on the fake session I/O: under `turns.early_at_stop` a
turn's `held` request goes at the detector's stop, so its `Transcribing` comes before `TurnHeld`,
and one left unused after a pause Smart Turn called unfinished names nothing of the turn: the
report names the language of the request its hold kept, or of the turn's own when no hold came
(turn_book.py); a turn the silence closes, taking the request its unfinished pause kept, is timed
from its close and tells that request's failure once. Under `session.early_over_reply` a turn
held while a reply to an earlier turn is still in progress starts the talker early too: that
reply is stopped first, as the turn's answer would stop it, so the talker reads it as cut and its
turn as rolled back (TD-117), nothing plays before the hold ends, and the turn's own transcript
starts nothing more; speech resumed in the hold drops that early work and the turn is answered
once, whole; while the call is confirming, or with the setting off, the turn starts nothing
early, as before. A finish tool called by the stopped reply while it was kept, which ends in the
gap between the held words' stop and the turn's own transcript, is told start first, then end,
once the reply is let go."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from t2_agentic_voice.agent.talker import (
    ModelRequested,
    ReplyScope,
    TalkerEvent,
    ToolBegan,
    ToolEnded,
)
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.events import Interrupted, LanguageBy, ProviderFailed, ToolStarted
from t2_agentic_voice.core.settings.session import SessionSettings
from t2_agentic_voice.voice.session.read_back import Confirming
from t2_agentic_voice.voice.session.session_events import Transcribing
from t2_agentic_voice.voice.session.yes_turns import YesTurns

from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.voice.session.overlap_support import two_step
from tests.t2_agentic_voice.voice.session.session_support import (
    emitted,
    greeted,
    play,
    report,
    speaks,
)
from tests.t2_agentic_voice.voice.session.talker_support import (
    Step,
    Work,
    answer,
    settle,
    talker_call,
)
from tests.t2_agentic_voice.voice.session.test_talker_kept_steps import (
    SEARCHED,
    WORDS,
    _search,
    _searching,
)


async def _sent(io: FakeSessionIO, turn_id: int, part: str, language: str, by: LanguageBy) -> None:
    """A request of the turn's `part` goes now, naming `language`, chosen `by`."""
    at = io.clock.now()
    held = part == "held"
    event = Transcribing(
        turn_id=turn_id,
        at=at,
        audio_s=2.0,
        part="held" if held else "turn",
        language=language,
        language_by=by,
    )
    await io._hand(event)


@pytest.mark.parametrize("held", [True, False], ids=["a hold kept one", "no hold came"])
def test_a_request_dropped_at_an_unfinished_pause_names_nothing_of_the_turn(
    settings: VoiceSettings, held: bool
) -> None:
    io, session, _ = talker_call(two_step(settings))

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        await io.clock.advance(1.0)
        await _sent(io, 0, "held", "ar", "late")  # at the stop; Smart Turn then says unfinished
        await io.clock.advance(1.0)
        if held:
            await _sent(io, 0, "held", "en", "classified")  # at the next stop
            await io.turn_held(0)
            await io.transcribed(0, "please check my ticket", language="en", part="held")
            await io.clock.advance(0.6)
            await io.turn_closed(0)
        else:  # the fallback ends the turn: its own request goes
            await io.turn_closed(0)
            await _sent(io, 0, "turn", "en", "classified")
        await io.transcribed(0, "please check my ticket", language="en")
        await settle()

    asyncio.run(drive())
    turn = session._turns.turn(0)
    assert (turn.language, turn.language_by) == ("en", "classified")


def test_a_turn_that_takes_its_unfinished_pauses_request_is_timed_from_its_close(
    settings: VoiceSettings,
) -> None:
    """Plan 018's Fix 1: the turn the silence closed takes the request sent at its stop
    (`kept`), so its speech-to-text time runs from the close, not across the silence."""
    io, _, _ = talker_call(two_step(settings))

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        await io.clock.advance(1.0)
        stopped = io.clock.now()
        await _sent(io, 0, "held", "en", "classified")  # at the stop; Smart Turn: unfinished
        await io.clock.advance(3.0)  # the silence ends the turn, its answer in hand
        await io.turn_closed(0, speech_ended_at=stopped)
        await io.clock.advance(0.05)
        await io.transcribed(0, "please check my ticket", language="en", kept=True)
        await settle()
        await play(io, 1)
        await io.ending()
        await io.close()

    asyncio.run(drive())
    (turn,) = report(io).turns
    assert turn.times.stt_ms == pytest.approx(50) and turn.heard == "please check my ticket"
    assert emitted(io, ProviderFailed) == []


def test_a_kept_requests_failure_is_told_once(settings: VoiceSettings) -> None:
    """Its answer was never handed as a `held` transcript, so the turn's tells its failure."""
    io, _, _ = talker_call(two_step(settings))

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        await io.clock.advance(1.0)
        await _sent(io, 0, "held", "en", "classified")
        await io.clock.advance(3.0)
        await io.turn_closed(0)
        await io.transcribed(0, None, failure="timeout", retryable=True, kept=True)
        await settle()

    asyncio.run(drive())
    assert [e.turn_id for e in emitted(io, ProviderFailed)] == [0]


def _over_reply(settings: VoiceSettings, *, on: bool = True) -> VoiceSettings:
    group = SessionSettings(early_over_reply=on)
    return two_step(settings).model_copy(update={"session": group})


async def _held(io: FakeSessionIO, text: str) -> None:
    """Turn 1's hold begins 0.5 s into turn 0's search, and its held words come 0.3 s later."""
    await io.clock.advance(0.5)
    await io.turn_held(1)
    await io.transcribing(1, part="held")
    await io.clock.advance(0.3)
    await io.transcribed(1, text, language="en", part="held")
    await settle()


async def _closed(io: FakeSessionIO, text: str) -> None:
    await io.clock.advance(0.3)
    await io.turn_closed(1)
    await io.transcribed(1, text, language="en")
    await settle()


def test_a_turn_held_over_a_reply_in_progress_starts_early_once_that_reply_is_stopped(
    settings: VoiceSettings,
) -> None:
    io, _, talker = talker_call(_over_reply(settings), _search)
    early: list[list[int]] = []

    async def drive() -> None:
        await _searching(io)
        await _held(io, WORDS)
        early.append([t.turn_id for t in talker.turns])
        assert speaks(io, 2) == []  # nothing asked of the voice before the hold ends
        await _closed(io, WORDS)

    asyncio.run(drive())
    assert early == [[0, 1]]  # started on the held words, in the hold
    handed = talker.turns[1]
    assert (handed.words, handed.cut_reply) == (WORDS, 1)
    assert [(t.turn_id, t.fate) for t in handed.conversation.turns] == [(0, "rolled_back")]
    assert [s.text for s in speaks(io, 2)] == ["Exporting is under Tickets."]
    assert len(talker.turns) == 2  # the turn's own transcript started nothing more
    assert [e.turn_id for e in emitted(io, Interrupted)] == [0]


def test_speech_resumed_after_an_early_start_over_a_reply_answers_the_turn_once(
    settings: VoiceSettings,
) -> None:
    io, _, talker = talker_call(_over_reply(settings), _search)
    whole = f"{WORDS} please"

    async def drive() -> None:
        await _searching(io)
        await _held(io, WORDS)
        await io.hold_resumed(1)  # the early work dropped; turn 0's reply stays stopped
        await settle()
        await io.clock.advance(0.5)
        await io.turn_held(1)
        await io.transcribing(1, part="held")
        await io.transcribed(1, whole, language="en", part="held")
        await settle()
        await _closed(io, whole)

    asyncio.run(drive())
    assert [t.words for t in talker.turns] == [SEARCHED, WORDS, whole]
    assert [s.text for s in speaks(io)][-1] == "Exporting is under Tickets."
    assert {s.reply_id for s in speaks(io)} == {0, 2}  # the dropped start opened no reply
    assert talker.turns[2].cut_reply == 1
    assert [e.turn_id for e in emitted(io, Interrupted)] == [0]


@pytest.mark.parametrize("why", ["off", "confirming"])
def test_off_or_while_confirming_a_turn_over_a_reply_starts_nothing_early(
    settings: VoiceSettings, why: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    io, _, talker = talker_call(_over_reply(settings, on=why != "off"), _search)
    if why == "confirming":  # a read-back current, the turn not the yes rule's
        monkeypatch.setattr(Confirming, "active", property(lambda self: True))
        monkeypatch.setattr(YesTurns, "takes", lambda self, heard, turn: False)
    early: list[list[int]] = []

    async def drive() -> None:
        await _searching(io)
        await _held(io, WORDS)
        early.append([t.turn_id for t in talker.turns])

    asyncio.run(drive())
    assert early == [[0]]


def _booking(turn: TalkerTurn) -> list[Step]:
    """Turn 0's model takes 0.5 s, then calls a booking that runs on; any later turn's says
    one clause."""
    if turn.turn_id == 0:
        return [
            ModelRequested(model="m"),
            Work(0.5),
            ToolBegan(call_id="b-1", tool="book"),
            Work(9),
        ]
    return answer("Exporting is under Tickets.")


def test_a_kept_replys_finish_tool_that_ends_before_it_is_let_go_is_told_start_first(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Turn 1 opens 0.3 s in, so turn 0's reply is kept, and its booking is called while kept;
    the held words stop the reply, the booking ends (its end told to the reply's scope), and
    only then does the turn's own transcript let the reply go: nothing is told before, then the
    booking's start and its end, in that order, with turn 0's id."""
    io, _, talker = talker_call(_over_reply(settings), _booking)
    scopes: list[ReplyScope] = []
    replying = talker.reply

    def scoped(turn: TalkerTurn, *, scope: ReplyScope) -> AsyncIterator[TalkerEvent]:
        scopes.append(scope)
        return replying(turn, scope=scope)

    monkeypatch.setattr(talker, "reply", scoped)
    booked = ToolEnded(call_id="b-1", tool="book", ok=True, ms=900.0, result='{"booked": 1}')
    told: list[list[tuple[str, str, int | None]]] = []

    def rows() -> list[tuple[str, str, int | None]]:
        tools = [e for e in io.emitted if isinstance(e, ToolStarted)]
        return [(type(e).__name__, e.tool, e.turn_id) for e in tools]

    async def drive() -> None:
        await _searching(io)
        await _held(io, WORDS)  # turn 0's reply stopped by the held words
        scopes[0].outlived(booked)
        told.append(rows())
        await _closed(io, WORDS)

    asyncio.run(drive())
    assert told == [[]]
    assert rows() == [("ToolStarted", "book", 0), ("ToolFinished", "book", 0)]
    assert [e.turn_id for e in emitted(io, Interrupted)] == [0]
