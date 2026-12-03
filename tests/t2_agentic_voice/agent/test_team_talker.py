"""The talker of an agent with a brain (agent/team_talker.py, D-150), held in a `TextCall` with no
chat model: the brain gets each turn as a `TeamTurn`, in the language it is answered in, and
what it yields is said, clause by clause, before its run ends; a line of its own and a pause's
question are said apart; a keep-alive says nothing and is never their words, so the working line
is still said; a brain that fails is told as the error notice, and the call goes on."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from t2_agentic_voice import Language, TeamTurn, VoiceAgent
from t2_agentic_voice.domain.ports.brain import (
    BrainCall,
    BrainEvent,
    BrainLine,
    BrainPause,
    BrainText,
    CallBrain,
)
from t2_agentic_voice.evals import TextCall

from tests.t2_agentic_voice.agent.brain_support import (
    WORKING,
    BrainTextCall,
    ScriptedBrain,
    kept_alive,
    phrases_of,
    text,
    words_of,
)

LANGUAGES = [Language.english(greeting="Hello."), Language.saudi_arabic(greeting="هلا.")]
seen: list[TeamTurn] = []


async def answer(turn: TeamTurn) -> AsyncIterator[str]:
    seen.append(turn)
    for piece in ("Open Settings, ", "then press ", "Reset. Anything else?"):
        yield piece


async def failing(turn: TeamTurn) -> AsyncIterator[str]:
    del turn
    yield "Let me "
    raise RuntimeError("their agent broke")


class _Call:
    def __init__(self, events: list[BrainEvent], closed: list[str]) -> None:
        self._events, self._closed = events, closed

    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        del turn
        for event in self._events:
            yield event

    async def aclose(self) -> None:
        self._closed.append("closed")


class _Brain:
    def __init__(self, events: list[BrainEvent]) -> None:
        self.events, self.calls, self.closed = events, list[BrainCall](), list[str]()

    def for_call(self, call: BrainCall) -> CallBrain:
        self.calls.append(call)
        return _Call(self.events, self.closed)


def _agent(brain: object) -> VoiceAgent:
    return VoiceAgent(name="team", languages=LANGUAGES, brain=brain)  # type: ignore[arg-type]


def test_a_function_brains_words_are_said_clause_by_clause() -> None:
    seen.clear()

    async def scene() -> None:
        async with TextCall(_agent(answer), language="en") as call:
            turn = await call.user("How do I reset my password?")
            await call.advance(10.0)
            # an English reply is said in whole sentences, as the library's talker says one (D-077)
            assert [c.text for c in turn.clauses] == [
                "Open Settings, then press Reset.",
                "Anything else?",
            ]
            assert turn.fate == "answered"

    asyncio.run(scene())
    (turn,) = seen
    assert (turn.words, turn.earlier, turn.after_stop) == ("How do I reset my password?", (), False)
    assert turn.language == "en" and turn.call_id and turn.caller.subject == "text-call"


def test_a_turns_language_is_the_one_it_is_answered_in_not_the_one_it_was_heard_in() -> None:
    seen.clear()

    async def scene() -> None:
        # a call joined in Arabic, whose turns are heard as ar-SA, asked in English
        async with TextCall(_agent(answer), language="ar-SA") as call:
            await call.user("How do I reset my password?")
            await call.advance(10.0)

    asyncio.run(scene())
    (turn,) = seen
    assert turn.language == "en"


def test_a_brains_own_line_and_a_pauses_question_are_said_apart() -> None:
    brain = _Brain(
        [
            BrainText(text="Let me "),
            BrainLine(text="Searching the guides."),
            BrainText(text="check. "),
            BrainPause(line="Which city?"),
        ]
    )

    async def scene() -> None:
        async with TextCall(_agent(brain), language="en") as call:
            turn = await call.user("Book a flight.")
            await call.advance(10.0)
            assert [c.text for c in turn.clauses] == [
                "Let me",
                "Searching the guides.",
                "check.",
                "Which city?",
            ]

    asyncio.run(scene())
    (opened,) = brain.calls
    assert opened.language == "en"


def test_a_pause_the_brain_cannot_say_gets_the_fixed_line() -> None:
    brain = _Brain([BrainPause(line=None)])

    async def scene() -> None:
        async with TextCall(_agent(brain), language="en") as call:
            turn = await call.user("Book it.")
            await call.advance(10.0)
            assert [c.text for c in turn.clauses] == ["I can't finish that on this call."]

    asyncio.run(scene())


def test_a_failing_brain_is_told_as_the_error_notice_and_the_call_goes_on() -> None:
    async def scene() -> None:
        async with TextCall(_agent(failing), language="en") as call:
            turn = await call.user("Hello?")
            await call.advance(10.0)
            assert any(c.phrase for c in turn.clauses), turn.clauses
            again = await call.user("Are you there?")
            await call.advance(10.0)
            assert again.clauses

    asyncio.run(scene())


def test_a_keep_alive_says_nothing_and_is_never_their_words() -> None:
    brain = ScriptedBrain(lambda turn: [*kept_alive(3.0, every_s=1.0), *text("Done. ")])

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user("Check the stock.")
            await call.advance(10.0)
            (working,) = phrases_of(turn)
            assert working in WORKING and words_of(turn) == ["Done."]

    asyncio.run(scene())
