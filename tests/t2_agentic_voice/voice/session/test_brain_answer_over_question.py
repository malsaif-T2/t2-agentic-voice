"""A one-word answer said over their agent's question, in a call with a brain
(voice/session/yes_over_question.py; D-155, plan 015's gap 8): under `two_step`, with no setting,
any words of the caller's that the real interruption rule lets the reply go on over (listening
sounds, a short output, too few words) begun over their question's last clause, or in its 0.3 s
tail, are held and answered as the next turn once the reply ends: «ايه», «لا», «تمام», «اوكي» and
"okay" among them, with no yes list. The rest of D-116 stands, each pinned here as it was: no
answer over an earlier clause, nor over a reply with no question, nor for our own echo; of two
held words only the first, unless the later is no listening sound: then it takes the first
back, as a no after a yes does in D-116, and is the one answered. R3, the ticket replica, then
takes «ايه» over its text question as the caller's next turn and reads its ticket digit by
digit. The talker is the tests' fake but in R3's call, and every text is made up."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from t2_agentic_voice import Language, TeamAgent, TeamTurn, VoiceAgent
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.text.speaking import speak_id
from t2_agentic_voice.evals import TextCall
from t2_agentic_voice.testing import text_side
from t2_agentic_voice.voice.session.call import CallSession
from t2_agentic_voice.voice.session.commands import StopSpeaking

from tests.t2_agentic_voice.agent.brain_support import brain_agent, say_now
from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.team_agent.replicas import ASK, ticket_graph, ticket_inputs
from tests.t2_agentic_voice.voice.session.overlap_support import two_step
from tests.t2_agentic_voice.voice.session.session_support import greeted
from tests.t2_agentic_voice.voice.session.talker_support import FakeTalker, talked, talker_call
from tests.t2_agentic_voice.voice.session.yes_question_support import (
    fate,
    handed,
    question_ends,
    said,
    two_clauses,
    waited,
)

REQUEST = "Made-up request."
SAUDI = ("جهزت طلبك عن الطابعة.", "أرفع الطلب؟")  # the summary, then their question
ENGLISH = ("Made-up ticket for a broken printer.", "Shall I submit it?")
# Each made-up answer, its call's language and the language it is heard in.
ANSWERS = [
    ("ايه", "ar-SA", "ar"),  # eeh, yes: short
    ("لا", "ar-SA", "ar"),  # la, no: too few words
    ("تمام", "ar-SA", "ar"),  # tamaam, all right: a listening sound
    ("اوكي", "ar-SA", "ar"),  # okay: a listening sound
    ("okay", "en", "en"),
]


async def _hi(turn: TeamTurn) -> AsyncIterator[str]:
    del turn
    yield "Hi."


def _call(
    settings: VoiceSettings,
    language: LanguageTag,
    *,
    lines: tuple[str, str] | None = None,
) -> tuple[FakeSessionIO, CallSession, FakeTalker]:
    """A brain's call under `two_step` (the setting of D-116 off) in `language`, whose turn 0's
    reply says `lines` (their summary, then their question, by default)."""
    summary, question = lines or (SAUDI if language == "ar-SA" else ENGLISH)
    script = two_clauses(summary, question, language)
    return talker_call(two_step(settings), script, agent=brain_agent(_hi), language=language)


async def _asked(io: FakeSessionIO, heard_in: str) -> None:
    """Greeted; turn 0 heard and answered (reply 1); its summary played whole; their question's
    first audio queued 0.2 s ago."""
    await greeted(io)
    await talked(io, 0, REQUEST, language=heard_in)
    await io.synthesizing(1, 0)
    await io.clause_queued(1, 0)
    await io.clock.advance(1.0)
    await io.clause_played(1, 0, audio_s=1.0)
    await io.synthesizing(1, 1)
    await io.clause_queued(1, 1)
    await io.clock.advance(0.2)


@pytest.mark.parametrize("in_tail", [False, True], ids=["over", "tail"])
@pytest.mark.parametrize(("word", "language", "heard_in"), ANSWERS, ids=lambda x: x)
def test_one_word_over_their_question_or_its_tail_is_answered_as_the_next_turn(
    settings: VoiceSettings, word: str, language: LanguageTag, heard_in: str, in_tail: bool
) -> None:
    io, session, talker = _call(settings, language)

    async def drive() -> None:
        await _asked(io, heard_in)
        if in_tail:
            await question_ends(io)
            await io.clock.advance(0.2)  # within the 0.3 s after it ended
        await said(io, 1, word, language=heard_in)
        await question_ends(io)
        await waited(io)

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST), (1, word)]
    assert io.commands.of(StopSpeaking) == []  # their question was never stopped
    assert fate(session, 1) == "pending"  # answered: its reply asked for


def test_an_answer_over_an_earlier_clause_is_not_answered(settings: VoiceSettings) -> None:
    io, session, talker = _call(settings, "ar-SA")

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, REQUEST, language="ar")
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.clock.advance(0.3)
        await said(io, 1, "ايه", language="ar")  # over the summary
        await io.clause_played(1, 0, audio_s=1.0)
        await io.clause_queued(1, 1)
        await io.clock.advance(0.5)
        await question_ends(io)
        await waited(io)

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST)]
    assert fate(session, 1) == "went_on"


@pytest.mark.parametrize(
    ("lines", "word"),
    [
        ((SAUDI[0], "رفعت الطلب."), "ايه"),  # no question ends the reply
        (SAUDI, "أرفع الطلب"),  # their question heard back: our own echo
    ],
    ids=["no-question", "own-echo"],
)
def test_no_question_or_our_own_echo_is_not_answered(
    settings: VoiceSettings, lines: tuple[str, str], word: str
) -> None:
    io, session, talker = _call(settings, "ar-SA", lines=lines)

    async def drive() -> None:
        await _asked(io, "ar")
        await said(io, 1, word, language="ar")
        await question_ends(io)
        await waited(io)

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST)]
    assert fate(session, 1) == "went_on"


def test_of_two_words_held_over_their_question_only_the_first_is_answered(
    settings: VoiceSettings,
) -> None:
    io, session, talker = _call(settings, "ar-SA")

    async def drive() -> None:
        await _asked(io, "ar")
        await said(io, 1, "ايه", language="ar")
        await said(io, 2, "تمام", language="ar")
        await question_ends(io)
        await waited(io)

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST), (1, "ايه")]
    assert fate(session, 2) == "went_on"


@pytest.mark.parametrize("moment", ["question", "tail"])
@pytest.mark.parametrize("first", ["ايه", "تمام"], ids=["yes", "listening"])
def test_a_later_word_that_is_no_listening_sound_takes_the_held_one_back(
    settings: VoiceSettings, first: str, moment: str
) -> None:
    io, session, talker = _call(settings, "ar-SA")

    async def drive() -> None:
        await _asked(io, "ar")
        await said(io, 1, first, language="ar")
        if moment == "tail":
            await question_ends(io)
            await said(io, 2, "لا", language="ar")  # 0.2 s after the reply ended
        else:
            await said(io, 2, "لا", language="ar")
            await question_ends(io)
        await waited(io)

    asyncio.run(drive())
    assert handed(talker) == [(0, REQUEST), (2, "لا")]  # their agent hears the no, never a yes
    assert (fate(session, 1), fate(session, 2)) == ("went_on", "pending")


def _speaking(call: TextCall, mark: str) -> bool:
    """Whether a clause of the call's ending with `mark` plays now."""
    _side, session = call._parts()
    playing = session.playback.playing()
    if playing is None:
        return False
    reply, index = playing
    return reply.clauses[index].caption.rstrip().endswith(mark)


def test_r3_takes_yes_over_its_text_question_and_reads_its_ticket_digit_by_digit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(text_side, "MAX_WAIT_S", 30.0)  # a moment that never comes fails soon
    ticket = ticket_graph()
    brain = TeamAgent(ticket.graph, speak="final", inputs=ticket_inputs)
    voice = VoiceAgent(
        name="ticket-desk", languages=[Language.saudi_arabic(greeting="هلا.")], brain=brain
    )
    sent: list[str] = []

    async def scene() -> None:
        async with TextCall(voice, language="ar-SA", clock="system") as call:
            first = await call.user("الطابعة ما تطبع")  # the printer will not print
            await call._drive().until(lambda: _speaking(call, "؟"), "their question never played")
            yes = await say_now(call, "ايه")
            side, _session = call._parts()
            assert yes.turn_id in side.overlaps  # said over their question, not after it
            done = "the ticket was never said"
            await call._drive().until(
                lambda: any("T-MOCK" in s.text for s in side.speaks.values()), done
            )
            assert first.clauses[-1].text == ASK.split(". ")[-1]  # their question, heard
            sent.extend(speak.text for speak in side.speaks.values())

    asyncio.run(scene())
    assert ticket.effects.done == ["submitted T-MOCK-20261202-0001"]
    assert ticket.router.inputs[-1][-1] == "human:ايه"  # the next turn, as their router reads it
    ids = (speak_id("20261202", language="ar-SA"), speak_id("0001", language="ar-SA"))
    (said_ticket,) = [text for text in sent if "T-MOCK" in text]
    assert f"T-MOCK-{ids[0]}-{ids[1]}" in said_ticket
