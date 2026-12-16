"""What the session does otherwise for an agent with a board, whose worker goes on while the voice
is silent (plan 020; voice/session/interrupter.py, yes_over_question.py, call_life.py): a stop said
whole while no reply plays is the talker's, and starts it early (the critique's 3.2), while over a
reply it stops the voice as ever; any words said over its question are its answer (D-155); and the
time with nothing heard starts again when a reply that sounded ends. An agent without one keeps
each as it was. On the fake session I/O with the tests' fake talker and the real rule."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.domain.words import PRESET_WORDS
from t2_agentic_voice.voice.session.commands import HangUp

from tests.t2_agentic_voice.app_turn_fakes import app_turn_asked
from tests.t2_agentic_voice.voice.session.app_turn_support import (
    BOARD_AGENT,
    SAID,
    board_call,
    clause,
    heard,
    numbered,
)
from tests.t2_agentic_voice.voice.session.read_back_support import asked, read_whole, reads_back
from tests.t2_agentic_voice.voice.session.session_support import greeted, speaks
from tests.t2_agentic_voice.voice.session.talker_support import (
    AGENT,
    Step,
    answer,
    settle,
    talked,
)
from tests.t2_agentic_voice.voice.session.yes_question_support import (
    question_ends,
    said,
    summary_played,
    two_clauses,
    waited,
)

STOP, WAIT = PRESET_WORDS["en"].stop[0], PRESET_WORDS["en"].wait[0]
AGENTS = pytest.mark.parametrize("board", [True, False], ids=["board", "no-board"])


@AGENTS
@pytest.mark.parametrize("word", [STOP, WAIT])
def test_a_lone_stop_in_silence_is_the_talkers_for_an_agent_with_a_board(
    settings: VoiceSettings, board: bool, word: str
) -> None:
    io, session, talker = board_call(settings, agent=BOARD_AGENT if board else AGENT)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, word)

    asyncio.run(drive())
    assert [turn.words for turn in talker.turns] == ([word] if board else [])
    assert [s.text for s in speaks(io, 1)] == ([SAID] if board else [])
    assert session._turns.turn(0).fate == ("pending" if board else "command")


@AGENTS
def test_its_held_words_start_the_talker_early(settings: VoiceSettings, board: bool) -> None:
    io, _session, talker = board_call(settings, agent=BOARD_AGENT if board else AGENT)

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        await io.turn_held(0)
        await io.transcribing(0, part="held")
        await io.transcribed(0, STOP, language="en", part="held")
        await settle()
        assert len(talker.turns) == int(board)
        await io.turn_closed(0)
        await io.transcribed(0, STOP, language="en")
        await settle()
        assert len(talker.turns) == int(board)

    asyncio.run(drive())


def test_over_a_reply_that_plays_a_stop_stops_the_voice_and_no_more(
    settings: VoiceSettings,
) -> None:
    io, session, talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "how is it going")
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.clock.advance(0.5)
        await said(io, 1, STOP)

    asyncio.run(drive())
    assert len(talker.turns) == 1 and session.playback.in_progress() == []


@AGENTS
def test_in_a_replys_tail_it_stopped_nothing_so_it_is_about_the_work(
    settings: VoiceSettings, board: bool
) -> None:
    io, _session, talker = board_call(settings, agent=BOARD_AGENT if board else AGENT)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "how is it going")
        await clause(io, 1)
        await io.clock.advance(0.1)
        await said(io, 1, STOP)

    asyncio.run(drive())
    assert [turn.words for turn in talker.turns[1:]] == ([STOP] if board else [])


def test_while_a_read_back_waits_it_declines_it_as_before(settings: VoiceSettings) -> None:
    io, session, talker = board_call(settings, reads_back)

    async def drive() -> None:
        await asked(io)
        await read_whole(io)
        await io.clock.advance(1.0)
        await io.turn_opened(1)
        await heard(io, 1, STOP)

    asyncio.run(drive())
    declined = talker.turns[1].declined
    assert declined is not None and declined.kind == "stopped"
    assert not session._confirming.active


@AGENTS
def test_a_short_answer_over_its_question_is_the_next_turn(
    settings: VoiceSettings, board: bool
) -> None:
    script = two_clauses("I found made-up trips from two cities.", "Which city is it?", "en")
    io, _session, talker = board_call(settings, script, agent=BOARD_AGENT if board else AGENT)

    async def drive() -> None:
        await summary_played(io)
        await said(io, 1, "Jeddah")
        news = await app_turn_asked(io) if board else None
        await question_ends(io)
        await waited(io)
        assert news is None or news.given == []  # their answer comes first

    asyncio.run(drive())
    assert [turn.words for turn in talker.turns[1:]] == (["Jeddah"] if board else [])


@AGENTS
@pytest.mark.parametrize("over", ["the sentence after its question", "its tail"])
def test_a_short_answer_after_its_question_is_the_next_turn(
    settings: VoiceSettings, board: bool, over: str
) -> None:
    """A live call, 2026-12-16: "Would you like the weather now, or after it? The booking still
    waits.", then "After it." 0.2 s past its end: an overlap of the tail, let go as no answer."""
    script = two_clauses("Now, or after it?", "The made-up booking still waits.", "en")
    io, _session, talker = board_call(settings, script, agent=BOARD_AGENT if board else AGENT)

    async def drive() -> None:
        await summary_played(io)
        if over == "its tail":
            await question_ends(io)
            await io.clock.advance(0.1)
        await said(io, 1, "After that")
        if over != "its tail":
            await question_ends(io)
        await waited(io)

    asyncio.run(drive())
    assert [turn.words for turn in talker.turns[1:]] == (["After that"] if board else [])


@pytest.mark.parametrize(("words", "answered"), [("Jeddah", True), ("mm-hmm", False)])
def test_words_in_the_tail_of_a_reply_that_asked_nothing(
    settings: VoiceSettings, words: str, answered: bool
) -> None:
    """The voice is silent by then, so there is nothing to go on over: a word of the caller's own
    is a turn, and a listening sound is still none."""
    script = two_clauses("I found a made-up trip.", "It leaves at 9.", "en")
    io, _session, talker = board_call(settings, script, agent=BOARD_AGENT)

    async def drive() -> None:
        await summary_played(io)
        await question_ends(io)
        await io.clock.advance(0.1)
        await said(io, 1, words)
        await waited(io)

    asyncio.run(drive())
    assert [turn.words for turn in talker.turns[1:]] == ([words] if answered else [])


def _quiet(turn: TalkerTurn) -> list[Step]:
    return answer() if turn.app else answer(SAID)


@pytest.mark.parametrize("sounds", [True, False])
def test_the_time_with_nothing_heard_starts_again_at_a_replys_end_when_it_sounded(
    settings: VoiceSettings, sounds: bool
) -> None:
    """A talker that speaks up now and then keeps a quiet caller's call; one asked again and again
    with nothing to tell does not keep an empty room's call for ever."""
    limits = settings.limits.model_copy(update={"idle_s": 20.0})
    limited = settings.model_copy(update={"limits": limits})
    io, _session, _talker = board_call(limited, *(() if sounds else (_quiet,)))

    async def drive() -> None:
        await greeted(io)
        await io.clock.advance(15.0)
        await app_turn_asked(io)
        await numbered(io, 0)
        if sounds:
            await clause(io, 1)
        await io.clock.advance(10.0)
        await settle()
        notices = [s for s in io.commands.commands if getattr(s, "reply_id", 0) == 2]
        assert bool(notices) != sounds  # the `ended` notice
        assert io.commands.of(HangUp) == []

    asyncio.run(drive())
