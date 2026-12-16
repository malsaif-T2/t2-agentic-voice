"""How a turn the app started is told to have ended (voice/session/app_turns.py's `end_of`; plan
020): "said" only when its own words played whole, since an app then counts its news as told. The
traps of the critique's 3.3: a reply with no clause, one stopped before its first sound, one whose
model or voice failed, and the error notice, none of which was news heard. Nothing to tell is
silence; a speak-up that fails before a word says nothing, since no one asked; typed words that
fail are told. And at the call's end every one asked for is told its end, once."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import AppTurnEnd
from t2_agentic_voice.agent.talker import ClauseBlocked, ReplyDone, SpokenClause
from t2_agentic_voice.core.app_turns import DROPPED
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.voice.session.commands import HangUp

from tests.t2_agentic_voice.app_turn_fakes import Answers, app_turn_asked, withdraw_asked
from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.voice.session.app_turn_support import (
    NEWS,
    board_call,
    clause,
    heard,
    numbered,
    opens,
)
from tests.t2_agentic_voice.voice.session.session_support import greeted, speaks
from tests.t2_agentic_voice.voice.session.talker_support import Fail, Script, Step, Work, answer

MORE = "It found three made-up trips."
ERROR = "Something went wrong on our side."
DOWN = Fail(ProviderError("server_error", retryable=True))


def _always(*steps: Step) -> Script:
    def script(turn: TalkerTurn) -> list[Step]:
        del turn
        return list(steps)

    return script


async def _begun(io: FakeSessionIO, words: str | None = None) -> Answers[AppTurnEnd]:
    await greeted(io)
    ends = await app_turn_asked(io, words)
    await numbered(io, 0)
    return ends


def test_nothing_to_tell_is_silence_and_never_an_error(settings: VoiceSettings) -> None:
    io, _session, _talker = board_call(settings, _always(ReplyDone()))

    async def drive() -> None:
        assert (await _begun(io)).given == [AppTurnEnd(how="silent")]

    asyncio.run(drive())
    assert speaks(io, 1) == []


@pytest.mark.parametrize("client", [True, False], ids=["button", "call-end"])
def test_a_reply_dropped_before_its_first_sound_was_not_heard(
    settings: VoiceSettings, client: bool
) -> None:
    io, _session, _talker = board_call(settings, _always(Work(5.0), *answer(NEWS)))

    async def drive() -> None:
        ends = await _begun(io)
        await (io.client({"v": 1, "type": "stop"}) if client else io.ending())
        assert ends.given == [DROPPED]

    asyncio.run(drive())


def test_a_reply_cut_tells_the_share_heard_of_all_it_was_to_say(settings: VoiceSettings) -> None:
    io, _session, _talker = board_call(settings, _always(*answer(NEWS, MORE)))

    async def drive() -> None:
        ends = await _begun(io)
        await clause(io, 1)
        await io.client({"v": 1, "type": "stop"})
        (end,) = ends.given
        assert (end.how, end.text) == ("cut", NEWS)
        assert end.played == pytest.approx(len(NEWS) / len(NEWS + MORE))

    asyncio.run(drive())


@pytest.mark.parametrize(
    "steps",
    [
        (DOWN,),
        (ClauseBlocked(language="en", reason="unsupported_id", text="4521"), ReplyDone()),
    ],
    ids=["model", "guard"],
)
def test_a_speak_up_that_fails_before_a_word_fails_in_silence(
    settings: VoiceSettings, steps: tuple[Step, ...]
) -> None:
    io, _session, _talker = board_call(settings, _always(*steps))

    async def drive() -> None:
        assert (await _begun(io)).given == [AppTurnEnd(how="failed")]

    asyncio.run(drive())
    assert speaks(io, 1) == []


def test_typed_words_that_fail_are_told_to_the_caller_and_the_notice_is_no_answer(
    settings: VoiceSettings,
) -> None:
    io, _session, _talker = board_call(settings, _always(DOWN))

    async def drive() -> None:
        ends = await _begun(io, "only made-up brands")
        assert ends.given == []
        await io.clause_queued(1, 0)
        await io.clause_played(1, 0)
        assert ends.given == [AppTurnEnd(how="failed")]

    asyncio.run(drive())
    assert [s.text.startswith(ERROR) for s in speaks(io, 1)] == [True]


def test_a_model_that_fails_after_some_words_was_not_said(settings: VoiceSettings) -> None:
    spoken = SpokenClause(text=NEWS, language="en")
    io, _session, _talker = board_call(settings, _always(spoken, DOWN))

    async def drive() -> None:
        ends = await _begun(io)
        await clause(io, 1)
        await io.clause_queued(1, 1)
        await io.clause_played(1, 1)
        assert ends.given == [AppTurnEnd(how="failed", played=1.0, text=NEWS)]

    asyncio.run(drive())


@pytest.mark.parametrize(
    ("first", "held"), [(NEWS, "I sent it."), ("Good news.", "I have booked the made-up trip.")]
)
def test_a_sentence_the_guard_held_back_counts_as_not_heard(
    settings: VoiceSettings, first: str, held: str
) -> None:
    """So the share tells news that was said from news that was held back."""
    blocked = ClauseBlocked(language="en", reason="unsupported_claim", text=held)
    spoken = SpokenClause(text=first, language="en")
    io, _session, _talker = board_call(settings, _always(spoken, blocked, ReplyDone()))

    async def drive() -> None:
        ends = await _begun(io)
        await clause(io, 1)
        await clause(io, 1, 1)  # the notice
        (end,) = ends.given
        assert (end.how, end.text) == ("failed", first)
        assert end.played == pytest.approx(len(first) / len(first + held))

    asyncio.run(drive())


@pytest.mark.parametrize("trouble", ["failed", "no_audio", "cut_short"])
def test_a_voice_that_fails_was_not_said(settings: VoiceSettings, trouble: str) -> None:
    io, _session, _talker = board_call(settings)

    async def drive() -> None:
        ends = await _begun(io)
        await io.synthesizing(1, 0)
        if trouble == "failed":
            await io.clause_failed(1, 0)
        else:
            await io.clause_queued(1, 0)
            silent = trouble == "no_audio"
            await io.clause_played(1, 0, audio_s=0.0 if silent else 1.0, cut_short=not silent)
        (end,) = ends.given
        assert end.how == "failed" and end.played == (1.0 if trouble == "cut_short" else 0.0)

    asyncio.run(drive())
    assert speaks(io, 2) == []  # no one asked: no error notice out of the blue


def test_at_the_calls_end_each_is_told_once_playing_waiting_or_asked_after(
    settings: VoiceSettings,
) -> None:
    io, session, _talker = board_call(settings)

    async def drive() -> None:
        playing = await _begun(io)
        waiting = await app_turn_asked(io)
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.agent_audio(0.2)
        await io.turn_opened(1)  # they speak over it as the call ends
        typing = await app_turn_asked(io, "wait")
        await io.ending()
        (end,) = playing.given
        assert end.how == "cut" and 0 < end.played < 1
        assert waiting.given == typing.given == [DROPPED]
        assert io.commands.commands[-1] == HangUp(reason="caller_left")

    asyncio.run(drive())
    assert session._turns.turn(0).fate == "rolled_back"  # no clause of it played whole


def test_asked_of_a_call_over_or_ending_at_a_limit_it_is_dropped(settings: VoiceSettings) -> None:
    limits = settings.limits.model_copy(update={"max_call_s": 30.0})
    io, session, _talker = board_call(settings.model_copy(update={"limits": limits}))

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        waiting = await app_turn_asked(io)
        await io.clock.advance(31.0)  # the `ended` notice plays
        assert waiting.given == [DROPPED]
        assert (await app_turn_asked(io)).given == [DROPPED]
        assert opens(io) == []
        await io.ending()
        # an event already in the stream when the session hung up (the Pipecat side drops it)
        io.events.clear()
        io.commands.commands.clear()
        assert (await app_turn_asked(io, "hello")).given == [DROPPED]
        assert (await withdraw_asked(io)).given == [False]

    asyncio.run(drive())
    assert session._close.ended is not None


def test_a_turn_whose_number_comes_as_the_call_ends_at_a_limit_is_dropped(
    settings: VoiceSettings,
) -> None:
    limits = settings.limits.model_copy(update={"max_call_s": 30.0})
    io, _session, talker = board_call(settings.model_copy(update={"limits": limits}))

    async def drive() -> None:
        await greeted(io)
        ends = await app_turn_asked(io)
        await io.clock.advance(31.0)
        await numbered(io, 0)
        assert ends.given == [DROPPED]
        await heard_nothing(io)

    async def heard_nothing(io: FakeSessionIO) -> None:
        await io.turn_opened(1)
        await heard(io, 1, None)

    asyncio.run(drive())
    assert talker.turns == []
