"""Words typed into a call (voice/session/app_turns.py; plan 020): the caller's own turn, captioned,
answered aloud and kept as theirs, its source told. They wait while a turn of the caller's is open,
stop a reply in progress as new words do, and never answer a read-back: while one waits they decline
it as a correction (the critique's 3.9), and a typed yes confirms nothing. On the fake session I/O
with the tests' fake talker."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import AppTurnEnd
from t2_agentic_voice.core.app_turns import MOST_TYPED_CHARS
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.events import (
    AppTurnBegan,
    ConfirmationAnswered,
    Interrupted,
    UserTurnEnded,
)
from t2_agentic_voice.voice.session import read_back, yes_turns
from t2_agentic_voice.voice.session.commands import ListenIn

from tests.t2_agentic_voice.app_turn_fakes import app_turn_asked
from tests.t2_agentic_voice.voice.session.app_turn_support import (
    BOARD_AGENT,
    SAID,
    board_call,
    clause,
    heard,
    numbered,
    opens,
)
from tests.t2_agentic_voice.voice.session.overlap_support import two_step
from tests.t2_agentic_voice.voice.session.read_back_support import (
    ACTION,
    CONSENT,
    asked,
    read_whole,
    reads_back,
)
from tests.t2_agentic_voice.voice.session.read_back_support import clause as read_clause
from tests.t2_agentic_voice.voice.session.session_support import (
    call,
    captions,
    emitted,
    greeted,
    play,
    speaks,
)
from tests.t2_agentic_voice.voice.session.talker_support import AGENT, settle, talked
from tests.t2_agentic_voice.voice.session.yes_support import (
    OUTCOME,
    FakeJobs,
    FakeYesRule,
    play_reply,
    read_back_played,
)

TYPED = "only made-up brands"
ANSWERED = AppTurnEnd(how="said", played=1.0, text=SAID)


@pytest.mark.parametrize("agent", [BOARD_AGENT, AGENT], ids=["board", "no-board"])
def test_typed_words_are_a_turn_of_the_callers_whose_source_is_told(
    settings: VoiceSettings, agent: object
) -> None:
    io, session, talker = board_call(settings, agent=agent)

    async def drive() -> list[AppTurnEnd]:
        await greeted(io)
        ends = await app_turn_asked(io, TYPED)
        assert opens(io) == ["typed"]
        await numbered(io, 0)
        await clause(io, 1)
        return ends.given

    assert asyncio.run(drive()) == [ANSWERED]
    (turn,) = talker.turns
    assert (turn.words, turn.app, turn.declined) == (TYPED, False, None)
    (shown,) = captions(io, "caller")
    assert (shown.text, shown.turn_id, shown.final) == (TYPED, 0, True)
    assert [e.source for e in emitted(io, AppTurnBegan)] == ["typed"]
    assert [(e.heard, e.reply_played) for e in emitted(io, UserTurnEnded)] == [(TYPED, None)]
    assert io.emitted.index(emitted(io, AppTurnBegan)[0]) < io.emitted.index(
        emitted(io, UserTurnEnded)[0]
    )
    record = session._turns.turn(0).record("en")
    assert (record.source, record.heard, record.times.stt_ms) == ("typed", TYPED, None)
    assert session.history.turns()[0].words == TYPED
    assert session._usage.report()[0].requests == 0  # no speech-to-text request


def test_typed_while_the_caller_is_mid_sentence_waits_and_is_answered_after_their_words(
    settings: VoiceSettings,
) -> None:
    """The spoken turn is answered first; the typed words stop that answer at once, and the talker
    reads both."""
    io, session, talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        ends = await app_turn_asked(io, TYPED)
        assert opens(io) == []
        await heard(io, 0, "find me a laptop")
        assert opens(io) == ["typed"]
        await numbered(io, 1)
        await clause(io, 2)
        assert ends.given == [ANSWERED]

    asyncio.run(drive())
    assert [turn.words for turn in talker.turns] == ["find me a laptop", TYPED]
    (before,) = talker.turns[1].conversation.turns
    assert (before.words, before.fate) == ("find me a laptop", "rolled_back")
    assert session.playback.in_progress() == []


def test_typed_over_a_reply_playing_stops_it_as_new_words_do(settings: VoiceSettings) -> None:
    io, _session, talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "how is it going")
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await app_turn_asked(io, TYPED)
        await numbered(io, 1)

    asyncio.run(drive())
    assert talker.turns[1].cut_reply == 1
    assert [(e.turn_id, e.kind) for e in emitted(io, Interrupted)] == [(0, "new_words")]


def test_typed_over_the_greeting_stops_it(settings: VoiceSettings) -> None:
    io, _session, talker = board_call(settings)

    async def drive() -> None:
        await io.connected()
        await io.clause_queued(0, 0)
        await app_turn_asked(io, TYPED)
        await numbered(io, 0)

    asyncio.run(drive())
    assert [turn.words for turn in talker.turns] == [TYPED]
    assert [(e.turn_id, e.kind) for e in emitted(io, Interrupted)] == [(None, "new_words")]


@pytest.mark.parametrize(
    ("words", "kind"),
    [("change it to Amman", "correction"), ("yes please, send it", "correction"), ("no", "no")],
)
@pytest.mark.parametrize("whole", [True, False], ids=["waiting", "reading"])
def test_typed_while_a_read_back_waits_declines_it_and_is_answered_and_never_confirms(
    settings: VoiceSettings, words: str, kind: str, whole: bool
) -> None:
    jobs = FakeJobs()
    io, session, talker = board_call(settings, reads_back, action_jobs=jobs)

    async def drive() -> None:
        await asked(io)
        if whole:
            await read_whole(io)
        else:
            await read_clause(io, 0, played=False)
        waits = [session._confirming.active]
        await app_turn_asked(io, words)
        await numbered(io, 1)
        assert [*waits, session._confirming.active] == [True, False]
        await clause(io, 2)
        await io.turn_opened(2)
        await heard(io, 2, "yes send it")  # to a read-back that is gone

    asyncio.run(drive())
    assert jobs.runs == [] and emitted(io, ConfirmationAnswered) == []
    assert [turn.words for turn in talker.turns[1:]] == [words, "yes send it"]
    declined = talker.turns[1].declined
    assert declined is not None and (declined.action, declined.kind) == (ACTION, kind)


@pytest.mark.parametrize("typed", [False, True], ids=["spoken", "typed"])
def test_words_before_an_outcomes_first_sound_never_take_it_away(
    settings: VoiceSettings, monkeypatch: pytest.MonkeyPatch, typed: bool
) -> None:
    """The caller said yes and the write is done: how it ended is told once, whatever comes
    before its first sound, and the new words are answered after it."""
    monkeypatch.setattr(read_back, "consent_words", lambda code, **given: CONSENT)
    monkeypatch.setattr(yes_turns, "decide", FakeYesRule())
    io, session, talker = board_call(settings, reads_back, action_jobs=FakeJobs(seconds=2.0))

    async def drive() -> None:
        await read_back_played(io)
        await io.turn_opened(1)
        await heard(io, 1, "yes please, send it")
        await play_reply(io, 2)  # the sending line
        await io.clock.advance(2.0)
        await settle()
        if typed:
            await app_turn_asked(io, TYPED)
            await numbered(io, 2)
        else:
            await io.turn_opened(2)
            await heard(io, 2, TYPED)
        waiting = [reply.reply_id for reply in session.playback.in_progress()]
        assert waiting == [3, 4]
        for reply_id in waiting:
            await play_reply(io, reply_id)

    asyncio.run(drive())
    assert [reply.text for reply in session.history.replies()[3:]] == [OUTCOME.text, SAID]
    assert talker.turns[-1].cut_reply is None and emitted(io, Interrupted) == []


def test_words_typed_in_arabic_are_answered_in_it_and_a_switch_typed_moves_the_call(
    settings: VoiceSettings,
) -> None:
    stt = settings.stt.model_copy(update={"live_language": "detected"})
    moving = settings.model_copy(update={"stt": stt})
    io, session, talker = board_call(moving)

    async def drive() -> None:
        await greeted(io)
        await app_turn_asked(io, "وش صار")  # wish sar, what happened
        await numbered(io, 0)
        await clause(io, 1)
        await app_turn_asked(io, "please speak Arabic")
        await numbered(io, 1)

    asyncio.run(drive())
    assert [turn.language for turn in talker.turns] == ["ar", None]
    assert session._turns.turn(0).reply_language == "ar-SA"
    assert session.setup.now.tag == "ar-SA" and io.commands.of(ListenIn)[-1].language == "ar"


def test_an_echo_says_typed_words_back(settings: VoiceSettings) -> None:
    io, _session = call(two_step(settings))

    async def drive() -> None:
        await greeted(io)
        ends = await app_turn_asked(io, TYPED)
        await numbered(io, 0)
        await play(io, 1)
        (end,) = ends.given
        assert end == AppTurnEnd(how="said", played=1.0, text=TYPED)
        news = await app_turn_asked(io)  # it has no talker to speak up
        assert [each.how for each in news.given] == ["dropped"]

    asyncio.run(drive())
    assert TYPED in speaks(io, 1)[-1].text


def test_a_long_text_reaches_the_talker_whole(settings: VoiceSettings) -> None:
    text = ("made-up words " * 400)[:MOST_TYPED_CHARS].strip()
    io, _session, talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        await app_turn_asked(io, text)
        await numbered(io, 0)
        await settle()

    asyncio.run(drive())
    assert talker.turns[0].words == text == captions(io, "caller")[0].text
