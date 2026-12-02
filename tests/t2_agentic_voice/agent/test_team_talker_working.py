"""When a brain's talker says its working line, and the time of their agent's first words
(agent/team_talker.py, D-150), in a `TextCall` of a scripted brain on the virtual clock:

- **The working line** is said 2.5 s after the caller stopped speaking only when their agent gave
  nothing by then: once text of theirs with a letter or a digit came, or a line of theirs, it is
  not said, even when their first clause ends after its time, so it never lands right before
  an answer already coming; a piece with no letter or digit does not count. Said or not, the
  still line keeps its time. Two of these cases held before the talker timed the line itself
  (a line of theirs; nothing of theirs by its time) and guard that they still do. A turn that
  closed late (its run starting 3 s after the caller's speech) gives their run 1.5 s first, not
  the line at once.
- **Their agent's first words** are the turn's model first token (`llm_first_token_ms`), timed
  from the caller's speech end as the library's own talker's are; a reply with no words has
  none, and the call's usage counts each reply as one request of `brain`.
"""

from __future__ import annotations

import asyncio

from t2_agentic_voice import TeamTurn
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.events import TurnMetrics
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.domain.ports.brain import BrainLine

from tests.t2_agentic_voice.agent.brain_support import (
    STILL,
    WORKING,
    BrainTextCall,
    ScriptedBrain,
    Step,
    Wait,
    phrases_of,
    text,
    words_of,
)

ASKED = "What are the rules for a new password?"
ANSWER = "Your new password must be at least eight characters long."


def test_no_working_line_once_their_text_came_though_its_clause_ends_after_its_time() -> None:
    # their first words 2.0 s after the caller's speech ended, the sentence's end at 3.2 s
    brain = ScriptedBrain(
        lambda turn: [
            Wait(1.8),
            *text("Your new password must be "),
            Wait(1.2),
            *text("at least eight characters long. "),
        ]
    )

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(10.0)
            assert phrases_of(turn) == [] and words_of(turn) == [ANSWER]

    asyncio.run(scene())


def test_no_working_line_after_a_line_of_theirs() -> None:
    brain = ScriptedBrain(
        lambda turn: [
            Wait(1.0),
            BrainLine(text="Searching the guides."),
            Wait(5.0),
            *text(f"{ANSWER} "),
        ]
    )

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(10.0)
            assert phrases_of(turn) == []
            assert words_of(turn) == ["Searching the guides.", ANSWER]

    asyncio.run(scene())


def test_the_working_line_is_said_when_their_agent_gave_no_words_by_its_time() -> None:
    brain = ScriptedBrain(
        lambda turn: [Wait(1.0), *text("\n- "), Wait(3.0), *text(f"{ANSWER} "), Wait(30.0)]
    )

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(2.2)
            assert phrases_of(turn) == []
            await call.advance(0.2)  # 2.5 s after the caller's speech ended
            (working,) = phrases_of(turn)
            assert working in WORKING
            await call.advance(20.0)  # the still line, 10 s after the answer's clause
            assert phrases_of(turn) == [working, STILL] and words_of(turn) == [ANSWER]

    asyncio.run(scene())


# A turn that closes 3 s after the caller's speech ended: the detector's stop that late, as
# Smart Turn's "unfinished" and its silence close one.
LATE = VoiceSettings(env="test", turns=TurnSettings(vad_stop_ms=3000))


def test_a_turn_that_closed_late_gives_their_run_its_time_before_the_working_line() -> None:
    brain = ScriptedBrain(
        lambda turn: [
            Wait(0.8),
            BrainLine(text="Searching the guides."),
            Wait(5.0),
            *text(f"{ANSWER} "),
        ]
    )

    async def scene() -> None:
        async with BrainTextCall(brain, language="en", settings=LATE) as call:
            turn = await call.user(ASKED)  # their run starts now, 3 s after the speech ended
            await call.advance(10.0)
            assert phrases_of(turn) == []
            assert words_of(turn) == ["Searching the guides.", ANSWER]

    asyncio.run(scene())


def test_a_turn_that_closed_late_has_the_working_line_when_their_run_is_silent_for_its_time() -> (
    None
):
    brain = ScriptedBrain(lambda turn: [Wait(4.0), *text(f"{ANSWER} ")])

    async def scene() -> None:
        async with BrainTextCall(brain, language="en", settings=LATE) as call:
            turn = await call.user(ASKED)
            await call.advance(1.4)
            assert phrases_of(turn) == []
            await call.advance(0.2)  # 1.5 s into their run
            (working,) = phrases_of(turn)
            assert working in WORKING
            await call.advance(10.0)
            assert words_of(turn) == [ANSWER]

    asyncio.run(scene())


def _token_ms(call: BrainTextCall, turn_id: int) -> float | None:
    (metrics,) = [
        each for each in call.emitted if isinstance(each, TurnMetrics) and each.turn_id == turn_id
    ]
    return metrics.llm_first_token_ms


def test_their_agents_first_words_are_the_turns_first_token() -> None:
    def script(turn: TeamTurn) -> list[Step]:
        if turn.words == ASKED:
            return [Wait(1.5), BrainLine(text="Searching."), Wait(2.0), *text(f"{ANSWER} ")]
        return [Wait(1.0), *text(" ")]  # no words at all

    brain = ScriptedBrain(script)
    call = BrainTextCall(brain, language="en")

    async def scene() -> None:
        async with call:
            asked = await call.user(ASKED)
            await call.advance(5.0)
            assert asked.first_token_s is not None and 1.5 <= asked.first_token_s <= 1.8
            empty = await call.user("Hello?")
            await call.advance(5.0)
            assert empty.first_token_s is None
            assert asked.model_requests == empty.model_requests == 1

    asyncio.run(scene())
    first = _token_ms(call, 0)  # the turns' times, each told once it settled
    assert first is not None and 1500 <= first <= 1800
    assert _token_ms(call, 1) is None
