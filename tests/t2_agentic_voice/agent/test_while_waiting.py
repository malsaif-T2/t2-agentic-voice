"""Our talker while a team's agent works (`while_waiting="talker"`, plan 016, D-158;
agent/team_talker.py, agent/team_company.py), in a `TextCall` of a scripted brain on the virtual
clock: a turn while their run is pending goes to our waiting talker, never to their agent, and
their run goes on; its answer follows our talker's words in the same reply. The waiting talker's
tools cancel their run (the next turn comes after a stop) or restart it with the words joined
(W2's restart, one run at a time); a stop said alone, a stop word over our voice, or the client's
Stop cancels it too (the owner's answer to the plan's open question 1)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence

import pytest
from t2_agentic_voice import TeamTurn

from tests.t2_agentic_voice.agent.brain_support import (
    BrainTextCall,
    ScriptedBrain,
    Step,
    Wait,
    text,
)
from tests.t2_agentic_voice.agent.waiting_support import (
    ADDED,
    CANCELLED,
    HERE,
    note_of,
    played,
    waiting_call,
    waiting_llm,
)

ASKED = "I need my ticket"
ANSWER = "Ticket 4521 is open."
HOURS = "We open at 9."


def _slow(turn: TeamTurn) -> list[Step]:
    """The ticket's run works a minute, then answers; any other turn is answered at once."""
    if turn.words == ASKED:
        return [Wait(60.0), *text(f"{ANSWER} ")]
    return text(f"{HOURS} ")


def test_hello_while_their_agent_works_is_ours_and_their_answer_follows_it() -> None:
    brain, llm = ScriptedBrain(_slow), waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            hello = await call.say("hello?")
            await call.advance(5.0)
            assert played(hello) == [HERE]
            await call.advance(61.0)
            assert played(first) == [] and played(hello) == [HERE, ANSWER]
            hours = await call.user("When do you open?")  # their run ended: theirs again
            await call.advance(5.0)
            assert played(hours) == [HOURS]

    asyncio.run(scene())
    assert brain.cancelled == []
    assert [(turn.words, turn.earlier, turn.after_stop) for turn in brain.turns] == [
        (ASKED, (), False),
        ("When do you open?", (), False),
    ]
    (request,) = llm.requests
    words, note = note_of(request)
    assert words == "hello?"
    assert f'"{ASKED}"' in note and "still working" in note and "do not know" in note
    assert {tool.name for tool in request.tools} == {"cancel_request", "add_to_request"}


@pytest.mark.parametrize("pause_s", [0.5, 4.0])  # their answer while ours plays, or is written
def test_their_answer_that_comes_while_our_talker_answers_plays_after_it(pause_s: float) -> None:
    brain = ScriptedBrain(lambda turn: [Wait(3.0), *text(f"{ANSWER} ")])
    llm = waiting_llm(pause_s=pause_s)

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            hello = await call.say("hello?")
            await call.advance(20.0)
            assert played(first) == [] and played(hello) == [HERE, ANSWER]

    asyncio.run(scene())
    assert brain.cancelled == [] and len(brain.turns) == 1


def test_the_same_question_again_while_pending_starts_no_second_run() -> None:
    brain, llm = ScriptedBrain(_slow), waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            again = await call.say(ASKED)
            await call.advance(70.0)
            assert played(again) == [HERE, ANSWER]

    asyncio.run(scene())
    assert len(brain.turns) == 1 and brain.cancelled == []


def test_never_mind_cancels_their_run_and_the_next_turn_comes_after_a_stop() -> None:
    brain, llm = ScriptedBrain(_slow), waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            never = await call.say("never mind")
            await call.advance(70.0)
            assert played(never) == [CANCELLED]  # nothing of their run
            hours = await call.user("When do you open?")
            await call.advance(5.0)
            assert played(hours) == [HOURS]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    last = brain.turns[-1]
    assert (last.words, last.earlier, last.after_stop) == ("When do you open?", (), True)


def test_an_addition_restarts_their_run_with_the_words_joined_one_run_at_a_time() -> None:
    brain = ScriptedBrain(lambda turn: [Wait(60.0), *text(f"{ANSWER} ")])
    started_after: list[int] = []  # how many runs were cancelled as each started
    script = brain.script

    def counted(turn: TeamTurn) -> Sequence[Step]:
        started_after.append(len(brain.cancelled))
        return script(turn)

    brain.script = counted
    llm = waiting_llm()
    more = "actually make it the printer ticket"

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            added = await call.say(more)
            await call.advance(70.0)
            assert played(added) == [ADDED, ANSWER]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED] and started_after == [0, 1]
    _, joined = brain.turns
    assert (joined.words, joined.earlier, joined.after_stop) == (more, (ASKED,), False)


def test_an_addition_cut_before_our_words_leaves_the_restarted_run_to_the_next_turn() -> None:
    brain = ScriptedBrain(lambda turn: [Wait(60.0), *text(f"{ANSWER} ")])
    llm = waiting_llm(after_tool_s=3.0)  # its words after the tool: the caller speaks first
    more = "actually make it the printer ticket"

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            added = await call.say(more)
            await call.advance(1.0)
            two = await call.say("and for two people")
            await call.advance(70.0)
            assert played(added) == [] and played(two) == [HERE, ANSWER]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    assert [(turn.words, turn.earlier) for turn in brain.turns] == [(ASKED, ()), (more, (ASKED,))]


def test_a_cancel_cut_before_our_words_still_cancels() -> None:
    brain, llm = ScriptedBrain(_slow), waiting_llm(after_tool_s=3.0)

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            await call.say("never mind")
            await call.advance(1.0)
            hours = await call.say("When do you open?")
            await call.advance(70.0)
            assert played(hours) == [HOURS]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    last = brain.turns[-1]
    assert (last.words, last.earlier, last.after_stop) == ("When do you open?", (), True)


async def _stop_alone(call: BrainTextCall) -> None:
    await call.say("stop")


async def _clients_stop(call: BrainTextCall) -> None:
    await call.stop()


async def _stop_over_our_voice(call: BrainTextCall) -> None:
    await call.say("hello?")  # our talker answers, and plays
    await call.user("stop", during="agent_speaking")


@pytest.mark.parametrize("stop", [_stop_alone, _clients_stop, _stop_over_our_voice])
def test_a_stop_cancels_their_run(stop: Callable[[BrainTextCall], Awaitable[None]]) -> None:
    brain, llm = ScriptedBrain(_slow), waiting_llm()

    async def scene() -> None:
        async with waiting_call(brain, llm) as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            await stop(call)
            await call.advance(70.0)
            hours = await call.user("When do you open?")
            await call.advance(5.0)
            assert played(hours) == [HOURS]
            assert ANSWER not in [c.text for c in first.clauses]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    last = brain.turns[-1]
    assert (last.words, last.earlier, last.after_stop) == ("When do you open?", (), True)
