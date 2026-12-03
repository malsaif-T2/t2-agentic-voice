"""What the tests of a brain's talker share (agent/team_talker.py, D-150): a brain of the tests'
own whose runs follow a script on the call's clock, and a text call of an agent with it.

`ScriptedBrain` gives each turn's run the steps its `script` gives that turn: a brain event,
given (a keep-alive, `BrainProgress`, among them: `kept_alive` writes a long run that sends one
every so often, with the team's status line or none); `Wait(seconds)`, a wait on the call's
clock, as their agent's model or tool would take; `Fail(error)`, raised from the run where it
stands. It keeps each `TeamTurn` it was given
(`turns`), the words of each turn whose run was cancelled (`cancelled`), and how many times the
call's brain was closed (`closed`). `BrainTextCall` is a `TextCall` of an agent with it, which
tells the brain the call's clock and lets the caller say a turn at once, whatever the agent is
doing, a reply still being written among it (`say`, `say_now` for any text call), where `user`
first waits for it to be silent."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from t2_agentic_voice import Language, TeamTurn, VoiceAgent
from t2_agentic_voice.agent.talker import Talker, TalkerCall
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.domain.brain_lines import WAITING_LINES
from t2_agentic_voice.domain.ports.brain import (
    BrainCall,
    BrainEvent,
    BrainProgress,
    BrainText,
    CallBrain,
)
from t2_agentic_voice.evals import TextCall, TextTurn
from t2_agentic_voice.testing.text_parts import hand_typed

LANGUAGES = (Language.english(greeting="Hello."), Language.saudi_arabic(greeting="هلا."))
# What the caller hears while the brain works, in English.
WORKING = WAITING_LINES["working"]["en"]
(STILL,) = WAITING_LINES["still"]["en"]
ERROR = "Something went wrong on our side. Could you say that again?"


@dataclass(frozen=True)
class Wait:
    seconds: float


@dataclass(frozen=True)
class Fail:
    error: Exception


Step = BrainEvent | Wait | Fail
Script = Callable[[TeamTurn], Sequence[Step]]


def text(*pieces: str) -> list[Step]:
    """Their agent's answer, in `pieces` as it streams them."""
    return [BrainText(text=piece) for piece in pieces]


def kept_alive(seconds: float, *, every_s: float, line: str | None = None) -> list[Step]:
    """Their run working `seconds` with nothing to say, a keep-alive (`BrainProgress`) at the
    end of every `every_s`, each with the team's status `line` (None: none); then the rest of
    the time with none."""
    steps: list[Step] = []
    left = seconds
    while left >= every_s:
        steps += [Wait(every_s), BrainProgress(line=line)]
        left -= every_s
    return [*steps, Wait(left)] if left > 0 else steps


@dataclass
class ScriptedBrain:
    """A brain of the tests' (the module's docstring)."""

    script: Script
    clock: Clock | None = None
    turns: list[TeamTurn] = field(default_factory=list)
    cancelled: list[str] = field(default_factory=list)
    closed: int = 0

    def for_call(self, call: BrainCall) -> CallBrain:
        del call
        return _Run(self)


class _Run:
    def __init__(self, brain: ScriptedBrain) -> None:
        self._brain = brain

    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        brain = self._brain
        brain.turns.append(turn)
        try:
            for step in brain.script(turn):
                if isinstance(step, Wait):
                    assert brain.clock is not None
                    await brain.clock.sleep(step.seconds)
                elif isinstance(step, Fail):
                    raise step.error
                else:
                    yield step
        except (asyncio.CancelledError, GeneratorExit):
            brain.cancelled.append(turn.words)
            raise

    async def aclose(self) -> None:
        self._brain.closed += 1


def brain_agent(brain: object, languages: Sequence[Language] = LANGUAGES) -> VoiceAgent:
    return VoiceAgent(name="team", languages=languages, brain=brain)  # type: ignore[arg-type]


class BrainTextCall(TextCall):
    """A text call of an agent whose brain is `brain` (the module's docstring)."""

    def __init__(
        self, brain: ScriptedBrain, *, agent: VoiceAgent | None = None, **given: Any
    ) -> None:
        super().__init__(agent or brain_agent(brain), **given)
        self.brain = brain

    def _talker(self, call: TalkerCall, settings: VoiceSettings, clock: Clock) -> Talker:
        self.brain.clock = clock
        return super()._talker(call, settings, clock)

    async def say(self, words: str) -> TextTurn:
        """The caller says `words` now, with no wait for the agent to be silent."""
        return await say_now(self, words)


async def say_now(call: TextCall, words: str) -> TextTurn:
    """In `call`, the caller says `words` now, with no wait for the agent to be silent."""
    side, session = call._parts()
    turn_id = call._next_turn
    call._next_turn += 1
    call._said[turn_id] = await hand_typed(
        side,
        session,
        call._drive(),
        call._time,
        turn_id=turn_id,
        text=words,
        chars_per_second=call.chars_per_second,
    )
    await call._drive().quiet()
    call._failed()
    return TextTurn(call._reads(), turn_id)


def words_of(turn: TextTurn) -> list[str]:
    """What the turn's reply said of the brain's words: its clauses, its fixed phrases aside."""
    return [clause.text for clause in turn.clauses if not clause.phrase]


def phrases_of(turn: TextTurn) -> list[str]:
    """The fixed phrases of the turn's reply: its waiting lines, or a notice."""
    return [clause.text for clause in turn.clauses if clause.phrase]
