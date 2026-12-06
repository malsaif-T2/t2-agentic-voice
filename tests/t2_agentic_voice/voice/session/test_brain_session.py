"""The session's parts that apply only to an agent with a brain (D-150; voice/session/talking.py,
interrupter.py, call_life.py, books.py, speaker.py): the idle limit waits while their agent
works, and starts again when its answer ends; a repeat request said while the agent is silent,
with no reply in progress, is the session's own replay of what was heard, the waiting line left
out, their agent not asked again, while one said as their agent works restarts it; no early
start on held words; the waiting lines out of the heard history the talker reads, never out of
what the caller heard; and the brain closed at the call's end, its run cancelled."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from t2_agentic_voice import TeamTurn
from t2_agentic_voice.core.config import VoiceSettings

from tests.t2_agentic_voice.agent.brain_support import (
    WORKING,
    BrainTextCall,
    ScriptedBrain,
    Wait,
    brain_agent,
    phrases_of,
    text,
    words_of,
)
from tests.t2_agentic_voice.voice.session.overlap_support import two_step
from tests.t2_agentic_voice.voice.session.session_support import greeted
from tests.t2_agentic_voice.voice.session.talker_support import settle, talker_call

ASKED = "Where is my ticket?"
ANSWER = "Ticket 4521 is open."


def _after(seconds: float) -> ScriptedBrain:
    return ScriptedBrain(lambda turn: [Wait(seconds), *text(f"{ANSWER} ")])


def test_the_idle_limit_waits_while_the_brain_works() -> None:
    settings = VoiceSettings(env="test")
    limits = settings.limits.model_copy(update={"idle_s": 20.0})
    brain = _after(40.0)

    async def scene() -> None:
        async with BrainTextCall(
            brain, language="en", settings=settings.model_copy(update={"limits": limits})
        ) as call:
            turn = await call.user(ASKED)
            await call.advance(45.0)  # past the idle limit twice, the brain at work
            side, _ = call._parts()
            assert side.ended is None and words_of(turn) == [ANSWER]
            await call.advance(30.0)  # then nothing heard for the limit: the call ends
            assert side.ended == "idle"

    asyncio.run(scene())


def test_the_idle_limit_starts_again_when_the_brains_answer_ends() -> None:
    settings = VoiceSettings(env="test")
    limits = settings.limits.model_copy(update={"idle_s": 20.0})
    brain = _after(15.0)  # its answer said a few seconds before the caller's 20 s were up

    async def scene() -> None:
        async with BrainTextCall(
            brain, language="en", settings=settings.model_copy(update={"limits": limits})
        ) as call:
            turn = await call.user(ASKED)
            await call.advance(30.0)  # 20 s after the caller's words, not after the answer
            side, _ = call._parts()
            assert side.ended is None and words_of(turn) == [ANSWER]
            await call.advance(15.0)  # then 20 s with nothing heard after the answer
            assert side.ended == "idle"

    asyncio.run(scene())


def test_a_repeat_said_while_silent_is_the_sessions_replay_with_no_waiting_line() -> None:
    brain = _after(3.0)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            first = await call.user(ASKED)
            await call.advance(5.0)
            line, said = (clause.text for clause in first.clauses)
            assert line in WORKING and said == ANSWER
            again = await call.user("can you say that again")
            await call.advance(5.0)
            assert again.fate == "command"
            assert [clause.text for clause in again.clauses] == [ANSWER]

    asyncio.run(scene())
    assert len(brain.turns) == 1


def test_a_repeat_says_the_last_reply_heard_beyond_its_waiting_line() -> None:
    brain = ScriptedBrain(lambda turn: text(f"{ANSWER} ") if turn.words == ASKED else [Wait(60.0)])

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            await call.user(ASKED)
            await call.advance(3.0)
            other = await call.user("And the other one?")
            await call.advance(3.0)  # its working line played, nothing else
            assert phrases_of(other) and words_of(other) == []
            stop = await call.say("stop")
            assert stop.fate == "command"
            again = await call.user("can you say that again")
            await call.advance(5.0)
            assert [clause.text for clause in again.clauses] == [ANSWER]

    asyncio.run(scene())


def test_a_repeat_said_while_the_brain_works_is_new_words_that_restart_it() -> None:
    brain = _after(10.0)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            await call.user(ASKED)
            await call.advance(1.0)
            again = await call.say("can you say that again")
            await call.advance(12.0)
            assert words_of(again) == [ANSWER]

    asyncio.run(scene())
    assert [(turn.words, turn.earlier) for turn in brain.turns] == [
        (ASKED, ()),
        ("can you say that again", (ASKED,)),
    ]


async def _hi(turn: TeamTurn) -> AsyncIterator[str]:
    del turn
    yield "Hi."


def test_a_brain_agent_has_no_early_start(settings: VoiceSettings) -> None:
    io, _, talker = talker_call(two_step(settings), agent=brain_agent(_hi))

    async def drive() -> None:
        await greeted(io)
        await io.turn_opened(0)
        await io.clock.advance(1.0)
        await io.turn_held(0)
        await io.transcribing(0, part="held")
        await io.clock.advance(0.3)
        await io.transcribed(0, ASKED, language="en", part="held")
        await settle()
        assert talker.turns == []  # held words start nothing
        await io.clock.advance(0.3)
        await io.turn_closed(0)
        await io.transcribed(0, ASKED, language="en")
        await settle()
        assert [turn.words for turn in talker.turns] == [ASKED]
        await io.ending()
        await io.close()

    asyncio.run(drive())


def test_the_brain_reads_no_waiting_line_as_heard_while_the_caller_heard_it() -> None:
    brain = _after(3.0)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            first = await call.user(ASKED)
            await call.advance(5.0)
            assert phrases_of(first)[0] in WORKING and words_of(first) == [ANSWER]
            _, session = call._parts()
            conversation = session.history.conversation(before=first.turn_id + 1)
            (reply,) = [r for r in conversation.replies if r.turn_id == first.turn_id]
            assert [clause.text for clause in reply.clauses] == [ANSWER]

    asyncio.run(scene())


def test_the_brain_is_closed_at_the_calls_end_its_run_cancelled() -> None:
    brain = _after(60.0)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            await call.user(ASKED)
            await call.advance(1.0)
            assert brain.closed == 0

    asyncio.run(scene())
    assert brain.cancelled == [ASKED] and brain.closed == 1
