"""A reply of our waiting talker cut at any moment loses neither their answer nor the caller's
words (`while_waiting="talker"`, plan 016, D-158, its review's findings), in a `TextCall` of a
scripted brain on the virtual clock: an addition once their run has ended starts the new run at
once, the ended run's answer said first, kept over a barge-in on our words and handed back
whole; a turn whose reply was stopped before our model's tool began joins the next run, so a
correction said in two parts reaches their agent whole; once our model answers a later turn
with no tool, the turns it did not judge join none."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

import pytest
from t2_agentic_voice import TeamTurn
from t2_agentic_voice.agent.team_turns import TurnChain
from t2_agentic_voice.agent.waiting_talker import ADD
from t2_agentic_voice.core.conversation import Conversation, TalkerTurn
from t2_agentic_voice.domain.ports.chat_model import ChatRequest
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep

from tests.t2_agentic_voice.agent.brain_support import ScriptedBrain, Step, Wait, text
from tests.t2_agentic_voice.agent.waiting_support import (
    HERE,
    played,
    said_of,
    waiting_call,
    waiting_llm,
)

ASKED = "I need my ticket"
OPEN, EMAIL = "Ticket 4521 is open.", "Your email is added."
MORE = "actually also add my email address to it please"  # 3.3 s: their answer under it
FLIGHT, JEDDAH, TWO = "I need a flight to Riyadh", "actually make it Jeddah", "and for two people"
LONG_ADDED = "Okay, I have added that to your request, and their agent is on it again now."


def _ready_soon(turn: TeamTurn) -> list[Step]:
    """The ticket's run answers in 2 s; an addition's in 5 s."""
    if turn.words == ASKED:
        return [Wait(2.0), *text(f"{OPEN} ")]
    return [Wait(5.0), *text(f"{EMAIL} ")]


def _slow_llm(*, pause_s: float) -> FunctionLLM:
    """Our model: `pause_s` before it calls `add_to_request` for the caller's "actually" or
    "and" words, then its long words; "I'm here" to anything else."""

    def answer(request: ChatRequest) -> Sequence[ScriptStep]:
        told = [m for m in request.messages if m.role != "system"]
        if told[-1].role == "tool":
            return list(ScriptedLLM.reply(LONG_ADDED))
        if said_of(request).lower().startswith(("actually", "and ")):
            return [pause_s, *ScriptedLLM.call_tool(ADD)]
        return list(ScriptedLLM.reply(HERE))

    return FunctionLLM(answer)


def test_an_addition_once_their_answer_is_ready_keeps_it_over_a_barge_in_on_our_words() -> None:
    """Their run answers while our model takes 2 s to call `add_to_request`; the caller barges
    in over our words before their answer plays, adding more: it is said next, before the
    newest run's."""
    brain = ScriptedBrain(_ready_soon)
    heard: list[str] = []

    async def scene() -> None:
        async with waiting_call(brain, _slow_llm(pause_s=2.0)) as call:
            first = await call.user(ASKED)
            added = await call.say("actually add my email")
            urgent = await call.user("and please also make it urgent", during="agent_speaking")
            await call.advance(30.0)
            heard.extend(played(first) + played(added) + played(urgent))

    asyncio.run(scene())
    assert OPEN in heard and heard.count(OPEN) == 1
    assert heard.index(OPEN) < heard.index(EMAIL)
    assert brain.turns[1].words == "actually add my email"


def test_an_addition_once_ended_reaches_them_though_our_words_are_cut_as_written() -> None:
    """Our model writes its words 4 s after `add_to_request`; the caller speaks meanwhile: the
    addition reached their agent at the tool's start, and their answer is said, once."""
    brain = ScriptedBrain(_ready_soon)
    heard: list[str] = []

    async def scene() -> None:
        async with waiting_call(brain, waiting_llm(after_tool_s=4.0)) as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            added = await call.say(MORE)
            await call.advance(1.0)
            phone = await call.say("and my phone")
            await call.advance(40.0)
            heard.extend(played(first) + played(added) + played(phone))

    asyncio.run(scene())
    assert [turn.words for turn in brain.turns][:2] == [ASKED, MORE]
    assert brain.turns[1].earlier == ()  # their run had ended: nothing of it joins
    assert heard.count(OPEN) == 1


@pytest.mark.parametrize("pause_s", [0.0, 2.0])
def test_a_correction_in_two_parts_reaches_their_agent_whole(pause_s: float) -> None:
    """'actually make it Jeddah', then at once 'and for two people': our model calls
    `add_to_request` at once or 2 s later, after the second part stopped the first's reply;
    either way their agent's last turn holds both parts, after the request they correct."""
    brain = ScriptedBrain(lambda turn: [Wait(60.0), *text(f"Flights for {turn.words}. ")])

    async def scene() -> None:
        async with waiting_call(brain, _slow_llm(pause_s=pause_s)) as call:
            await call.user(FLIGHT)
            await call.advance(5.0)
            await call.say(JEDDAH)
            await call.say(TWO)
            await call.advance(70.0)

    asyncio.run(scene())
    last = brain.turns[-1]
    assert (last.words, last.earlier) == (TWO, (FLIGHT, JEDDAH))


def _turn(turn_id: int, words: str) -> TalkerTurn:
    return TalkerTurn(turn_id=turn_id, words=words, conversation=Conversation())


def test_the_turns_our_model_did_not_judge_join_the_next_run_until_it_judges_one() -> None:
    chain = TurnChain()
    chain.start(_turn(1, "a"))
    chain.waited(_turn(2, "b"))
    second, earlier, _ = chain.start(_turn(3, "c"))
    assert earlier == ("a", "b")
    chain.waited(_turn(4, "d"))
    chain.judged()  # "d" was judged with no tool; "b", joined into a run, is still the chain's
    assert chain.start(_turn(5, "e"))[1] == ("a", "b", "c")
    chain.ended(second)
    chain.waited(_turn(6, "f"))
    assert chain.start(_turn(7, "g"))[1] == ("e", "f")
