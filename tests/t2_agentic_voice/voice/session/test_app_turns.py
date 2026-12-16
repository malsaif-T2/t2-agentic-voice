"""When a turn the app starts begins (voice/session/app_turns.py; plan 020): a speak-up never over
the caller, over a reply, over a read-back's wait or in the seconds after a question of ours; those
asked while one waits join it; its number comes from the bridge, refused or too late waits again;
and the caller who speaks before its first sound drops it, so two replies are never in progress
(the critique's 3.1). On the fake session I/O with the tests' fake talker."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import AppTurnEnd
from t2_agentic_voice.core.app_turns import DROPPED
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.events import AppTurnBegan, Interrupted, UserTurnEnded
from t2_agentic_voice.voice.session.app_turns import AFTER_QUESTION_S
from t2_agentic_voice.voice.session.commands import StopSpeaking

from tests.t2_agentic_voice.app_turn_fakes import app_turn_asked
from tests.t2_agentic_voice.voice.session.app_turn_support import (
    NEWS,
    SAID,
    board_call,
    clause,
    heard,
    news,
    numbered,
    opens,
)
from tests.t2_agentic_voice.voice.session.session_support import (
    captions,
    emitted,
    greeted,
    play,
    speaks,
)
from tests.t2_agentic_voice.voice.session.talker_support import (
    Step,
    Work,
    answer,
    settle,
    talked,
)

NEWS_END = AppTurnEnd(how="said", played=1.0, text=NEWS)


def test_a_speak_up_in_silence_is_the_talkers_own_turn_and_is_said(
    settings: VoiceSettings,
) -> None:
    """It takes the bridge's number, reaches the talker with no words, shows no caller's caption,
    and reads as no speech in the events or the report."""
    io, session, talker = board_call(settings)

    async def drive() -> list[AppTurnEnd]:
        await greeted(io)
        ends = await app_turn_asked(io)
        assert opens(io) == ["app"] and ends.given == []
        await numbered(io, 0)
        await clause(io, 1)
        return ends.given

    assert asyncio.run(drive()) == [NEWS_END]
    (turn,) = talker.turns
    assert (turn.turn_id, turn.words, turn.app, turn.language) == (0, "", True, None)
    assert captions(io, "caller") == [] and [c.turn_id for c in captions(io)][1:] == [0]
    assert [(e.turn_id, e.source) for e in emitted(io, AppTurnBegan)] == [(0, "app")]
    assert emitted(io, UserTurnEnded) == []
    record = session._turns.turn(0).record("en")
    assert (record.source, record.heard, record.said) == ("app", "", NEWS)
    assert record.times.ttfa_ms is None and record.times.stt_ms is None
    assert session._turns.turn(0).outcome()["turn.source"] == "app"


def test_it_is_in_the_language_the_caller_moved_the_call_to(settings: VoiceSettings) -> None:
    """In a call whose language moves, a speak-up names the one it is held in now, since it has no
    words to read one from; in one that never moves it names none (the test above)."""
    stt = settings.stt.model_copy(update={"live_language": "detected"})
    io, _session, talker = board_call(settings.model_copy(update={"stt": stt}), language="ar-SA")

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        await io.turn_closed(0)
        await io.transcribing(0)
        await io.transcribed(0, "how is it going with my job", language="en", switched=True)
        await settle()
        await clause(io, 1)
        await app_turn_asked(io)
        await numbered(io, 1)

    asyncio.run(drive())
    assert [(turn.app, turn.language) for turn in talker.turns] == [(False, "en"), (True, "en")]


def test_it_waits_for_the_callers_turn_and_for_the_reply_to_it(settings: VoiceSettings) -> None:
    io, _session, talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        ends = await app_turn_asked(io)
        assert opens(io) == []  # they are speaking
        await io.turn_closed(0)
        assert opens(io) == []  # their words are on the way
        await io.transcribing(0)
        await io.transcribed(0, "how is it going", language="en")
        await settle()
        assert opens(io) == []  # their answer comes first
        await clause(io, 1)
        assert opens(io) == ["app"] and ends.given == []
        await numbered(io, 1)
        await clause(io, 2)
        assert ends.given == [NEWS_END]

    asyncio.run(drive())
    assert [turn.app for turn in talker.turns] == [False, True]


def test_those_asked_while_one_waits_join_it_and_hear_the_same_end(
    settings: VoiceSettings,
) -> None:
    io, _session, talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        first, second = await app_turn_asked(io), await app_turn_asked(io)
        await heard(io, 0, None)
        third = await app_turn_asked(io)  # its number is asked for, and not given yet
        assert opens(io) == ["app"]
        await numbered(io, 1)
        later = await app_turn_asked(io)  # its note was read: this news needs a turn of its own
        await clause(io, 1)
        assert first.given == second.given == third.given == [NEWS_END]
        assert later.given == [] and opens(io) == ["app", "app"]

    asyncio.run(drive())
    assert len(talker.turns) == 1


def _asks(turn: TalkerTurn) -> list[Step]:
    return news(turn) if turn.app else answer("Which city do you want?")


@pytest.mark.parametrize("urgent", [False, True])
def test_after_a_question_of_ours_the_caller_has_time_to_answer_unless_it_is_urgent(
    settings: VoiceSettings, urgent: bool
) -> None:
    io, _session, _talker = board_call(settings, _asks)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "a trip please")
        await clause(io, 1)
        await app_turn_asked(io)
        await settle()  # its wait begins
        assert opens(io) == []
        if urgent:  # one that joins makes both urgent
            await app_turn_asked(io, urgent=True)
        else:
            await io.clock.advance(AFTER_QUESTION_S - 0.1)
            await settle()
            assert opens(io) == []
            await io.clock.advance(0.2)
            await settle()
        assert opens(io) == ["app"]

    asyncio.run(drive())


def test_a_number_refused_or_given_too_late_waits_for_the_next_moment(
    settings: VoiceSettings,
) -> None:
    """Refused, since the caller's turn opened first; or given once that turn has closed, its
    words on the way: the number is left unused, and no turn is made of it."""
    io, session, talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        ends = await app_turn_asked(io)
        await io.turn_opened(0)
        await numbered(io, None)
        assert opens(io) == ["app"] and talker.turns == []
        await heard(io, 0, None)
        assert opens(io) == ["app", "app"]
        await io.turn_opened(1)
        await io.turn_closed(1)
        await numbered(io, 2)
        assert talker.turns == [] and len(opens(io)) == 2
        await io.transcribing(1)
        await io.transcribed(1, None)
        await numbered(io, 3)
        await clause(io, 1)
        assert ends.given == [NEWS_END]

    asyncio.run(drive())
    assert [turn.turn_id for turn in session._turns._turns.values()] == [0, 1, 3]


def _thinks(turn: TalkerTurn) -> list[Step]:
    return [Work(1.0), *news(turn)] if turn.app else news(turn)


@pytest.mark.parametrize("asked_for", [False, True], ids=["thinking", "clause-asked"])
def test_the_caller_who_speaks_before_its_first_sound_drops_it(
    settings: VoiceSettings, asked_for: bool
) -> None:
    """Numbered, its model at work or its first clause asked of the voice: nothing of it is sent
    to the voice once they speak, and one reply is in progress after their turn."""
    io, session, talker = board_call(settings, news if asked_for else _thinks)

    async def drive() -> None:
        await greeted(io)
        ends = await app_turn_asked(io)
        await numbered(io, 0)
        assert len(speaks(io, 1)) == int(asked_for)
        await io.turn_opened(1)
        assert ends.given == [DROPPED]
        await io.clock.advance(2.0)
        await settle()
        assert len(speaks(io, 1)) == int(asked_for)
        await heard(io, 1, "any news")
        assert [r.reply_id for r in session.playback.in_progress()] == [2]

    asyncio.run(drive())
    assert [s.text for s in speaks(io, 2)] == [SAID]
    assert talker.turns[-1].conversation.turns[0].fate == "rolled_back"
    assert len(io.commands.of(StopSpeaking)) == 1
    assert [e.turn_id for e in emitted(io, Interrupted)] == [0]


def test_the_caller_heard_late_who_spoke_first_stops_it_at_once(settings: VoiceSettings) -> None:
    """The detector hears a turn some 0.3 s after its speech began, and the speak-up's first sound
    may come in between: it began over nothing, so it is no overlap, and it stops."""
    io, _session, _talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        ends = await app_turn_asked(io)
        await numbered(io, 0)
        began = io.clock.now()
        await io.clock.advance(0.2)
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.agent_audio(0.1)
        await io.clock.advance(0.1)
        await io.turn_opened(1, speech_at=began)
        (end,) = ends.given
        assert end.how == "cut" and 0 < end.played < 0.5

    asyncio.run(drive())


def test_speech_over_it_once_it_sounds_is_an_overlap_as_over_any_reply(
    settings: VoiceSettings,
) -> None:
    io, _session, _talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        ends = await app_turn_asked(io)
        await numbered(io, 0)
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.clock.advance(0.3)
        await io.turn_opened(1)
        assert ends.given == [] and io.overlaps == {1}
        await io.transcribing(1, part="overlap")
        await io.transcribed(1, "okay", language="en", part="overlap")
        await io.turn_closed(1)
        await io.transcribed(1, "okay", language="en")
        await io.clause_played(1, 0)
        assert ends.given == [NEWS_END]

    asyncio.run(drive())


def test_the_greeting_plays_out_first(settings: VoiceSettings) -> None:
    io, _session, _talker = board_call(settings)

    async def drive() -> None:
        await io.connected()
        await app_turn_asked(io)
        assert opens(io) == []
        await play(io, 0)
        assert opens(io) == ["app"]

    asyncio.run(drive())
