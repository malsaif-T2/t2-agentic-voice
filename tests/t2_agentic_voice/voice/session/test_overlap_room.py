"""Room rules over a reply (`noise.room_rules`, plan 017; voice/session/overlap.py,
overlap_ask.py, interrupter.py), on the real rule and a fake chat model, in a call of an agent
that does not ask about uncertain overlaps: a stop on enough words, or on a stop word among
other words, waits for the model, the agent's voice ducked, and goes on at its go_on; its stop,
an unclear answer, a failure or a timeout keep the rule's stop. A stop word said near-alone stops
at once, with no model asked; a window's stop on enough words leaves the overlap open for the
whole overlap's; a stop the turn's own transcript gives after a go-on waits for the model too,
the voice ducked again. With room rules off, or no chat model, nothing new is asked. Each
overlap's every `duck` ends with exactly one `unduck`. The texts are written for these tests."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.events import Interrupted
from t2_agentic_voice.domain.uncertain_overlaps import ROOM_LINE, UNCERTAIN_OVERLAP_INSTRUCTION
from t2_agentic_voice.testing.llm_fakes import Pause, ScriptedLLM, ScriptStep
from t2_agentic_voice.voice.protocol import Duck, Unduck
from t2_agentic_voice.voice.session.call import CallSession
from t2_agentic_voice.voice.session.commands import StopSpeaking

from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.voice.session.overlap_ask_support import (
    GO_ON,
    STOP,
    asking_call,
    over_the_reply,
    two_clauses,
)
from tests.t2_agentic_voice.voice.session.overlap_support import overlap_part, two_step
from tests.t2_agentic_voice.voice.session.session_support import emitted, greeted, sent
from tests.t2_agentic_voice.voice.session.talker_support import (
    AGENT,
    FakeTalker,
    settle,
    talked,
    talker_call,
)

NEW = "book a hotel too"  # the rule's stop on enough words
AMONG = "stop I want Jeddah instead"  # a stop word among other words
STOP_AR = "قف"  # qif, stop: qaf, feh
ASKED_AR = "ابغى رحلة"  # abgha rihla, I want a trip
Call = tuple[FakeSessionIO, CallSession, FakeTalker, ScriptedLLM]


def room(settings: VoiceSettings, *, on: bool = True) -> VoiceSettings:
    """`settings` with room rules on (or off)."""
    noise = settings.noise.model_copy(update={"room_rules": on})
    return settings.model_copy(update={"noise": noise})


def room_call(settings: VoiceSettings, *entries: tuple[ScriptStep, ...], on: bool = True) -> Call:
    """A call of `AGENT`, which never asks about uncertain overlaps, under room rules (unless
    `on` is False), its overlaps' chat model the fake `entries` script."""
    return asking_call(room(settings, on=on), *entries, agent=AGENT)


async def heard_whole(io: FakeSessionIO, text: str) -> None:
    """Turn 1 closes and its own transcript, reusing the whole overlap's, comes; the call
    ends."""
    await io.turn_closed(1)
    await io.transcribed(1, text, language="en")
    await settle()
    await io.ending()
    await io.close()


def test_a_stop_on_enough_words_goes_on_at_the_models_go_on(settings: VoiceSettings) -> None:
    io, session, talker, llm = room_call(settings, GO_ON)

    async def drive() -> None:
        await over_the_reply(io, NEW)
        await heard_whole(io, NEW)

    asyncio.run(drive())
    (request,) = llm.requests
    assert request.messages[0].content == f"{UNCERTAIN_OVERLAP_INSTRUCTION}\n{ROOM_LINE}"
    assert NEW in request.messages[1].content
    assert not io.commands.of(StopSpeaking)
    (went_on,) = emitted(io, Interrupted)
    assert (went_on.kind, went_on.reason) == ("false", "model")
    assert [t.turn_id for t in talker.turns] == [0]
    assert session._turns.turn(1).fate == "went_on"
    assert (len(sent(io, Duck)), len(sent(io, Unduck))) == (1, 1)


def test_a_stop_word_among_other_words_is_confirmed_too(settings: VoiceSettings) -> None:
    io, _session, talker, llm = room_call(settings, GO_ON)

    async def drive() -> None:
        await over_the_reply(io, AMONG)
        await heard_whole(io, AMONG)

    asyncio.run(drive())
    assert len(llm.requests) == 1 and not io.commands.of(StopSpeaking)
    (went_on,) = emitted(io, Interrupted)
    assert (went_on.kind, went_on.reason) == ("false", "model")
    assert [t.turn_id for t in talker.turns] == [0]


@pytest.mark.parametrize(
    "answer",
    [STOP, ScriptedLLM.reply("maybe"), (ProviderError("server_error", True),)],
    ids=["stop", "unclear", "failed"],
)
def test_the_models_stop_an_unclear_answer_or_a_failure_keep_the_rules_stop(
    settings: VoiceSettings, answer: tuple[ScriptStep, ...]
) -> None:
    io, _session, talker, llm = room_call(settings, answer)

    async def drive() -> None:
        await over_the_reply(io, NEW)
        assert io.commands.of(StopSpeaking) == [StopSpeaking(reply_id=1)]
        await heard_whole(io, NEW)

    asyncio.run(drive())
    assert len(llm.requests) == 1
    (stopped,) = emitted(io, Interrupted)
    assert (stopped.kind, stopped.reason) == ("new_words", "enough_words")
    assert [t.words for t in talker.turns][1:] == [NEW]
    assert (len(sent(io, Duck)), len(sent(io, Unduck))) == (1, 1)


def test_a_timeout_keeps_the_rules_stop_the_voice_ducked_until_then(
    settings: VoiceSettings,
) -> None:
    io, _session, talker, _llm = room_call(settings, (Pause(5.0), *GO_ON))

    async def drive() -> None:
        await over_the_reply(io, NEW)
        await io.clock.advance(0.9)
        await settle()
        assert not io.commands.of(StopSpeaking) and not emitted(io, Interrupted)
        assert (len(sent(io, Duck)), len(sent(io, Unduck))) == (1, 0)  # ducked, the reply on
        await io.clock.advance(0.2)
        await settle()
        assert io.commands.of(StopSpeaking) == [StopSpeaking(reply_id=1)]
        assert 1.0 in io.clock.sleeps  # the existing timeout, on the call's clock
        await heard_whole(io, NEW)

    asyncio.run(drive())
    (stopped,) = emitted(io, Interrupted)
    assert (stopped.kind, stopped.reason) == ("new_words", "enough_words")
    assert [t.words for t in talker.turns][1:] == [NEW]
    assert len(sent(io, Unduck)) == 1


@pytest.mark.parametrize(
    ("text", "tag", "code"),
    [("stop", None, "en"), ("please stop", None, "en"), (STOP_AR, "ar-SA", "ar")],
    ids=["stop", "please-stop", "qif"],
)
def test_a_stop_word_said_near_alone_stops_at_once_with_no_model_asked(
    settings: VoiceSettings, text: str, tag: str | None, code: str
) -> None:
    llm = ScriptedLLM([GO_ON])
    given = {} if tag is None else {"language": tag}
    io, _session, _talker = talker_call(
        two_step(room(settings)), two_clauses, agent=AGENT, overlap_model=llm, **given
    )
    llm.clock = io.clock

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, ASKED_AR if code == "ar" else "How do I reset it?", language=code)
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.clock.advance(0.2)
        await io.turn_opened(1)
        await io.clock.advance(0.2)
        await io.transcribing(1, audio_s=0.6, part="overlap")
        await io.transcribed(1, text, language=code, part="overlap")
        await settle()
        assert io.commands.of(StopSpeaking) == [StopSpeaking(reply_id=1)]
        await io.ending()
        await io.close()

    asyncio.run(drive())
    assert llm.requests == []
    (stopped,) = emitted(io, Interrupted)
    assert (stopped.kind, stopped.reason) == ("stop", "stop_word")


def test_a_windows_stop_on_enough_words_waits_for_the_whole_overlap(
    settings: VoiceSettings,
) -> None:
    io, _session, talker, llm = room_call(settings, GO_ON)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "How do I reset my password?")
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.clock.advance(0.2)
        await io.turn_opened(1)
        await overlap_part(io, 1, NEW, part="window", audio_s=0.75)
        await settle()
        assert not io.commands.of(StopSpeaking) and llm.requests == []  # left open
        await overlap_part(io, 1, NEW)
        await settle()
        assert len(llm.requests) == 1
        await heard_whole(io, NEW)

    asyncio.run(drive())
    assert not io.commands.of(StopSpeaking)
    assert [t.turn_id for t in talker.turns] == [0]
    assert (len(sent(io, Duck)), len(sent(io, Unduck))) == (1, 1)


@pytest.mark.parametrize("word", ["go_on", "stop"])
def test_a_windows_stop_left_open_is_confirmed_when_the_whole_overlaps_transcript_fails(
    settings: VoiceSettings, word: str
) -> None:
    """The whole overlap's request fails after the window's stop was left open (the review of
    2026-12-09): the model confirms the window's words, so the stop is not lost to a failure."""
    io, _session, talker, llm = room_call(settings, GO_ON if word == "go_on" else STOP)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "How do I reset my password?")
        await io.synthesizing(1, 0)
        await io.clause_queued(1, 0)
        await io.clock.advance(0.2)
        await io.turn_opened(1)
        await overlap_part(io, 1, AMONG, part="window", audio_s=0.75)
        await settle()
        assert not io.commands.of(StopSpeaking) and llm.requests == []  # left open
        await io.transcribing(1, audio_s=1.6, part="overlap")
        await io.clock.advance(0.2)
        await io.transcribed(1, None, failure="server_error", part="overlap")
        await settle()
        assert len(llm.requests) == 1
        await io.turn_closed(1)
        await io.transcribed(1, None, failure="server_error")
        await settle()
        await io.ending()
        await io.close()

    asyncio.run(drive())
    stopped = io.commands.of(StopSpeaking)
    assert bool(stopped) is (word == "stop")
    kinds = [(e.turn_id, e.kind) for e in emitted(io, Interrupted)]
    assert kinds == [(0, "stop" if word == "stop" else "false")]  # the reply's turn
    assert (len(sent(io, Duck)), len(sent(io, Unduck))) == (1, 1)
    assert [t.turn_id for t in talker.turns][:1] == [0]


@pytest.mark.parametrize("word", ["go_on", "stop"])
def test_a_stop_said_after_a_go_on_in_the_same_turn_waits_for_the_model_ducked_again(
    settings: VoiceSettings, word: str
) -> None:
    """The whole overlap was a listening sound, so the reply went on, its voice back; the turn
    went on with more speech, which its own transcript holds (its own request went): judged
    again, a stop on enough words lowers the voice again and waits for the model."""
    io, session, talker, llm = room_call(settings, (Pause(0.5), *ScriptedLLM.reply(word)))
    whole = f"okay {NEW}"

    async def drive() -> None:
        await over_the_reply(io, "okay")
        assert (len(sent(io, Duck)), len(sent(io, Unduck))) == (1, 1)
        await io.clock.advance(0.8)
        await io.turn_closed(1)
        await io.transcribing(1, audio_s=1.6)
        await io.transcribed(1, whole, language="en")
        await settle()
        assert (len(sent(io, Duck)), len(sent(io, Unduck))) == (2, 1)  # ducked again
        assert [t.turn_id for t in talker.turns] == [0]  # the turn held for the model
        await io.clock.advance(0.6)
        await settle()
        await io.ending()
        await io.close()

    asyncio.run(drive())
    assert len(llm.requests) == 1 and whole in llm.requests[0].messages[1].content
    assert (len(sent(io, Duck)), len(sent(io, Unduck))) == (2, 2)
    reasons = [(e.kind, e.reason) for e in emitted(io, Interrupted)]
    if word == "go_on":
        assert not io.commands.of(StopSpeaking)
        assert reasons == [("false", "listening"), ("false", "model")]
        assert [t.turn_id for t in talker.turns] == [0]
        assert session._turns.turn(1).fate == "went_on"
    else:
        assert io.commands.of(StopSpeaking) == [StopSpeaking(reply_id=1)]
        assert reasons == [("false", "listening"), ("new_words", "enough_words")]
        assert [t.words for t in talker.turns][1:] == [whole]


@pytest.mark.parametrize("why", ["off", "no-model"])
def test_with_room_rules_off_or_no_chat_model_the_rules_stop_is_at_once(
    settings: VoiceSettings, why: str
) -> None:
    if why == "off":
        io, _session, talker, llm = room_call(settings, GO_ON, on=False)
    else:
        io, _session, talker = talker_call(two_step(room(settings)), two_clauses, agent=AGENT)
        llm = ScriptedLLM([])

    async def drive() -> None:
        await over_the_reply(io, NEW)
        assert io.commands.of(StopSpeaking) == [StopSpeaking(reply_id=1)]
        await heard_whole(io, NEW)

    asyncio.run(drive())
    assert llm.requests == []
    (stopped,) = emitted(io, Interrupted)
    assert (stopped.kind, stopped.reason) == ("new_words", "enough_words")
    assert [t.words for t in talker.turns][1:] == [NEW]
