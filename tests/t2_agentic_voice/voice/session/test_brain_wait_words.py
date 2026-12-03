"""The wait words of a call with a brain (domain/words.py's `BRAIN_WAIT`, which
voice/session/overlap.py's `call_words` adds; D-155, plan 015's gap 8, the owner's answer to its
open question 11): «استنى» (and Whisper's «استنا»), «شوي» and «ثواني» said over their reply
stop it, and over their question are never held as an answer; each said alone is a command
that their agent never hears, which closes their question (its next turn comes after a stop);
in a sentence, said over their reply, it stops the reply and the whole sentence reaches their
agent, and said while the agent is silent, the sentence is answered. Agents without a brain keep
their lists and D-116 exactly: «لا» over their question is not answered, with the setting on or
off, and «استنى» said alone is words to answer. The real interruption rule judges each; the
talker is the tests' fake but where a brain of the tests' runs, and every text is made up."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from t2_agentic_voice import TeamTurn
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.events import Interrupted
from t2_agentic_voice.domain import words as lists
from t2_agentic_voice.domain.brain_lines import WAITING_LINES
from t2_agentic_voice.domain.words import PRESET_WORDS, WORD_KINDS, rule_form
from t2_agentic_voice.voice.session.call import CallSession
from t2_agentic_voice.voice.session.commands import StopSpeaking

from tests.t2_agentic_voice.agent.brain_support import (
    BrainTextCall,
    ScriptedBrain,
    brain_agent,
    text,
)
from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.voice.session.overlap_support import two_step
from tests.t2_agentic_voice.voice.session.session_support import emitted, greeted
from tests.t2_agentic_voice.voice.session.talker_support import (
    AGENT,
    FakeTalker,
    settle,
    talked,
    talker_call,
)
from tests.t2_agentic_voice.voice.session.yes_question_support import (
    fate,
    handed,
    question_ends,
    said,
    two_clauses,
    waited,
)

REQUEST = "Made-up request."
SUMMARY, QUESTION = "جهزت طلبك عن الطابعة.", "أرفع الطلب؟"
# istanna, wait (Saudi), as written and as Whisper writes it; shway, a bit; thawani, seconds
WAIT_WORDS = ["استنى", "استنا", "شوي", "ثواني"]
SENTENCE = "حجمه كبير شوي"  # hajmuh kabeer shway, it is a bit big


async def _hi(turn: TeamTurn) -> AsyncIterator[str]:
    del turn
    yield "Hi."


def _call(
    settings: VoiceSettings, *, brain: bool = True, on: bool = False
) -> tuple[FakeSessionIO, CallSession, FakeTalker]:
    """A Saudi call under `two_step`, of a brain's agent or our own (`brain`), the setting of
    D-116 `on` or off, whose turn 0's reply says their summary, then their question."""
    agent = brain_agent(_hi) if brain else AGENT
    group = two_step(settings, answer_yes_over_question=on)
    script = two_clauses(SUMMARY, QUESTION, "ar-SA")
    return talker_call(group, script, agent=agent, language="ar-SA")


async def _asked(io: FakeSessionIO, *, question: bool = True) -> None:
    """Greeted; turn 0 heard and answered (reply 1); its summary playing, then, with `question`,
    played whole and their question's first audio queued 0.2 s ago."""
    await greeted(io)
    await talked(io, 0, REQUEST, language="ar")
    await io.synthesizing(1, 0)
    await io.clause_queued(1, 0)
    await io.clock.advance(0.3 if not question else 1.0)
    if question:
        await io.clause_played(1, 0, audio_s=1.0)
        await io.synthesizing(1, 1)
        await io.clause_queued(1, 1)
        await io.clock.advance(0.2)


def test_the_brains_wait_words_are_in_the_rules_form_and_in_no_presets_list() -> None:
    words = lists.BRAIN_WAIT["ar"].wait
    assert [rule_form(word) for word in words] == list(words)
    assert {rule_form(word) for word in WAIT_WORDS} == set(words)
    held = {
        w for preset in PRESET_WORDS.values() for kind in WORD_KINDS for w in getattr(preset, kind)
    }
    assert not held & set(words) and lists.BRAIN_WAIT["en"].wait == ()


@pytest.mark.parametrize("word", WAIT_WORDS)
def test_a_wait_word_over_their_question_stops_it_and_is_never_held(
    settings: VoiceSettings, word: str
) -> None:
    io, session, talker = _call(settings)

    async def drive() -> None:
        await _asked(io)
        await said(io, 1, word, language="ar")
        await waited(io)

    asyncio.run(drive())
    assert len(io.commands.of(StopSpeaking)) == 1
    assert [(e.turn_id, e.kind) for e in emitted(io, Interrupted)] == [(0, "stop")]  # reply 1's
    assert handed(talker) == [(0, REQUEST)]  # a command: their agent never hears it
    assert fate(session, 1) == "command"


@pytest.mark.parametrize("word", WAIT_WORDS)
def test_a_wait_word_said_alone_after_their_question_is_a_command(
    settings: VoiceSettings, word: str
) -> None:
    io, session, talker = _call(settings)

    async def drive() -> None:
        await _asked(io)
        await question_ends(io)
        await waited(io)  # the agent silent
        await talked(io, 1, word, language="ar")

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST)]
    assert fate(session, 1) == "command"


def test_the_saudi_working_line_heard_back_whole_is_its_own_echo_and_goes_on(
    settings: VoiceSettings,
) -> None:
    """The brain's working line, "thawani bas", holds a wait word (open question 13, kept): heard
    back whole it is the agent's own words, and their reply goes on."""
    line = WAITING_LINES["working"]["ar-SA"][2]
    io, session, talker = talker_call(
        two_step(settings),
        two_clauses(line, QUESTION, "ar-SA"),
        agent=brain_agent(_hi),
        language="ar-SA",
    )

    async def drive() -> None:
        await _asked(io)
        await said(io, 1, line.rstrip("."), language="ar")
        await question_ends(io)
        await waited(io)

    asyncio.run(drive())
    assert io.commands.of(StopSpeaking) == []
    assert handed(talker) == [(0, REQUEST)] and fate(session, 1) == "went_on"


def test_a_wait_word_in_a_sentence_stops_their_reply_and_the_sentence_reaches_them_whole(
    settings: VoiceSettings,
) -> None:
    io, _session, talker = _call(settings)

    async def drive() -> None:
        await _asked(io, question=False)
        await said(io, 1, SENTENCE, language="ar")  # over the summary
        await settle()

    asyncio.run(drive())
    assert len(io.commands.of(StopSpeaking)) == 1
    assert handed(talker) == [(0, REQUEST), (1, SENTENCE)]


def test_a_sentence_with_a_wait_word_said_while_the_agent_is_silent_is_answered(
    settings: VoiceSettings,
) -> None:
    io, _session, talker = _call(settings)

    async def drive() -> None:
        await _asked(io)
        await question_ends(io)
        await waited(io)
        await talked(io, 1, SENTENCE, language="ar")

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST), (1, SENTENCE)]


def test_a_wait_word_said_alone_closes_their_question() -> None:
    asked, other = "الطابعة ما تطبع", "ابي اغير الطلب"  # the printer will not print; change it
    brain = ScriptedBrain(lambda turn: text(f"{QUESTION} " if turn.words == asked else "تم. "))

    async def scene() -> None:
        async with BrainTextCall(brain, language="ar-SA") as call:
            await call.user(asked)
            await call.advance(5.0)
            pause = await call.user("شوي")
            assert pause.fate == "command"
            await call.user(other)
            await call.advance(5.0)

    asyncio.run(scene())
    assert [(turn.words, turn.after_stop) for turn in brain.turns] == [
        (asked, False),
        (other, True),  # after a stop: their agent may close the question it asked
    ]


@pytest.mark.parametrize("on", [False, True], ids=["off", "on"])
def test_without_a_brain_no_over_their_question_is_not_answered(
    settings: VoiceSettings, on: bool
) -> None:
    io, session, talker = _call(settings, brain=False, on=on)

    async def drive() -> None:
        await _asked(io)
        await said(io, 1, "لا", language="ar")
        await question_ends(io)
        await waited(io)

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST)]
    assert fate(session, 1) == "went_on"


def test_without_a_brain_istanna_said_alone_is_answered_as_words(settings: VoiceSettings) -> None:
    io, _session, talker = _call(settings, brain=False)

    async def drive() -> None:
        await _asked(io)
        await question_ends(io)
        await waited(io)
        await talked(io, 1, WAIT_WORDS[0], language="ar")

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST), (1, WAIT_WORDS[0])]
