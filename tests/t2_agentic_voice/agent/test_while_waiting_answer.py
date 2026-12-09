"""Their answer is never lost while our talker keeps the caller company (`while_waiting="talker"`,
plan 016, D-158; agent/team_runs.py, voice/session/unplayed.py), in a `TextCall` of a scripted
brain on the virtual clock. Words of theirs a reply gave but the caller never heard whole (kept
behind the caller's speech, asked of the voice and stopped before they played, or cut as they
played while their run still works) are said by the next reply, after our talker's, each once;
once their run has ended and part of its answer was heard, a barge-in drops the rest, as in W2.
Their silence past `timeout_s` while our talker answers ends their run with the error notice,
once; the call's end cancels it; our model's failure leaves their answer to be said."""

from __future__ import annotations

import asyncio

from t2_agentic_voice import TeamTurn

from tests.t2_agentic_voice.agent.brain_support import (
    ERROR,
    ScriptedBrain,
    Step,
    Wait,
    phrases_of,
    text,
)
from tests.t2_agentic_voice.agent.waiting_support import (
    ADDED,
    HERE,
    note_of,
    played,
    waiting_call,
    waiting_llm,
)

ASKED = "I need my ticket"
OPEN, FILED = "Ticket 4521 is open.", "It was filed on Monday."
HOURS = "We open at 9."
LONG = "hello, are you still there, I have been waiting here for a while now"  # 4.5 s of speech


def _soon(turn: TeamTurn) -> list[Step]:
    """The ticket's run answers in 3 s; any other turn at once."""
    if turn.words == ASKED:
        return [Wait(3.0), *text(f"{OPEN} ")]
    return text(f"{HOURS} ")


def test_their_answer_while_the_caller_speaks_waits_and_is_said_once_after_ours() -> None:
    brain, llm = ScriptedBrain(_soon), waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            hello = await call.say(LONG)  # their answer comes at 3 s, under the caller's words
            await call.advance(10.0)
            assert played(first) == [] and played(hello) == [HERE, OPEN]

    asyncio.run(scene())
    assert brain.cancelled == [] and len(brain.turns) == 1
    (request,) = llm.requests
    assert "is ready and is said right after your reply" in note_of(request)[1]


def test_their_words_asked_of_the_voice_then_stopped_before_they_played_are_said_later() -> None:
    brain = ScriptedBrain(lambda turn: [Wait(2.0), *text(f"{OPEN} ", f"{FILED} ")])
    llm = waiting_llm(pause_s=2.0)  # their answer comes while our model writes

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            hello = await call.say("hello?")  # ours, then theirs asked behind it
            urgent = await call.user("and is it urgent", during="agent_speaking")
            await call.advance(20.0)
            assert played(hello) == [] and played(urgent) == [HERE, OPEN, FILED]
            asked = [(c.text, c.fate) for c in hello.clauses if c.text in (OPEN, FILED)]
            assert asked == [(OPEN, "unplayed"), (FILED, "unplayed")]  # asked, never played

    asyncio.run(scene())
    assert brain.cancelled == [] and len(brain.turns) == 1
    assert "is ready and is said right after your reply" in note_of(llm.requests[-1])[1]


def test_new_words_cutting_their_answer_while_it_works_hear_it_again_from_the_cut() -> None:
    brain = ScriptedBrain(
        lambda turn: [Wait(2.0), *text(f"{OPEN} "), Wait(30.0), *text(f"{FILED} ")]
    )
    llm = waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            first = await call.user(ASKED)
            again = await call.user("which ticket is that one again", during="agent_speaking")
            await call.advance(40.0)
            assert [c.fate for c in first.clauses if c.text == OPEN] == ["cut"]
            assert played(again) == [HERE, OPEN, FILED]

    asyncio.run(scene())
    assert brain.cancelled == [] and len(brain.turns) == 1


def test_new_words_cutting_their_answer_once_it_ended_go_to_their_agent_as_in_w2() -> None:
    brain = ScriptedBrain(
        lambda turn: text(f"{OPEN} ", f"{FILED} ") if turn.words == ASKED else text(f"{HOURS} ")
    )
    llm = waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            first = await call.user(ASKED)
            friday = await call.user("when do you open on Friday", during="agent_speaking")
            await call.advance(10.0)
            assert FILED not in played(first) and played(friday) == [HOURS]

    asyncio.run(scene())
    assert llm.requests == [] and len(brain.turns) == 2


def test_an_addition_once_their_answer_is_ready_says_it_then_asks_them_again() -> None:
    brain = ScriptedBrain(
        lambda turn: [Wait(3.0), *text(f"{OPEN} ")] if turn.words == ASKED else text(f"{HOURS} ")
    )
    llm = waiting_llm()
    more = "actually also add my email address to it please"  # 3.3 s: their answer under it

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            added = await call.say(more)
            await call.advance(10.0)
            assert played(added) == [ADDED, OPEN, HOURS]

    asyncio.run(scene())
    assert brain.cancelled == []
    _, after = brain.turns  # their run had ended: a turn of its own
    assert (after.words, after.earlier, after.after_stop) == (more, (), False)


def test_their_silence_past_the_timeout_while_ours_answers_is_told_once() -> None:
    brain = ScriptedBrain(lambda turn: [Wait(200.0)] if turn.words == ASKED else text(f"{HOURS} "))
    llm = waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            hello = await call.say("hello?")
            await call.advance(100.0)
            assert played(hello) == [HERE] and phrases_of(hello)[-1] == ERROR
            assert ERROR not in phrases_of(first)
            hours = await call.user("When do you open?")
            await call.advance(5.0)
            assert played(hours) == [HOURS]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED] and len(brain.turns) == 2


def test_the_calls_end_cancels_their_run_pending() -> None:
    brain, llm = ScriptedBrain(lambda turn: [Wait(200.0)]), waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            await call.say("hello?")
            await call.advance(3.0)

    asyncio.run(scene())
    assert brain.cancelled == [ASKED] and brain.closed == 1


def test_our_models_failure_leaves_their_answer_to_be_said() -> None:
    brain, llm = ScriptedBrain(_soon), waiting_llm(fail=True)

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            hello = await call.say("hello?")
            await call.advance(10.0)
            assert played(hello) == [OPEN] and ERROR not in phrases_of(hello)

    asyncio.run(scene())
    assert brain.cancelled == [] and len(brain.turns) == 1
