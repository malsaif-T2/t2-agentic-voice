"""The talker of an agent whose brain is a team's own agent (D-150; domain/ports/brain.py): it
hands each turn to the call's brain and says what the brain gives back, in place of the
library's `ChatTalker`. The session around it is the same: turn-taking, the two-step barge-in, a
stop at any moment, and the restart, which cancels this talker's reply when the caller says new
words and asks it again.

- **Their words, as they come.** Each piece of the brain's answer (`BrainText`) goes through the
  streaming clause splitter (domain/text/clauses.py's `ClauseStream`), and each clause is said
  as soon as it is whole; a line of the brain's own (`BrainLine`) and the question of a pause
  (`BrainPause`) are said as clauses of their own. The reply ends with `ReplyDone`, so a brain
  that says nothing is told as a failure; a brain's error raises, and the session says the
  error notice.
- **Nothing added.** No prompt, no output guard, no question limit: their text is theirs.
- **A function brain.** An async function that takes a `TeamTurn` and yields text
  (`BrainFunction`) is a brain with no memory of the call: `function_brain` makes it one.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from typing import TYPE_CHECKING

from t2_agentic_voice.agent.events import ReplyDone, ReplyScope, SpokenClause
from t2_agentic_voice.agent.language import tag_of
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.ports.brain import (
    Brain,
    BrainCall,
    BrainEvent,
    BrainFunction,
    BrainLine,
    BrainPause,
    BrainText,
    CallBrain,
    TeamTurn,
)
from t2_agentic_voice.domain.text.clauses import ClauseStream

if TYPE_CHECKING:  # agent/talker.py builds this module's talkers, so only for the types
    from t2_agentic_voice.agent.talker import Talker, TalkerCall, TalkerEvent

__all__ = ["TeamTalker", "function_brain", "team_talkers"]

# Said when the brain's agent stopped to ask the caller something the brain cannot say.
CANNOT_SAY = "I can't finish that on this call."


class _FunctionCall:
    """One call's brain of a `BrainFunction`: each run is the function's text, as it comes."""

    def __init__(self, function: BrainFunction) -> None:
        self._function = function

    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        async with aclosing(self._function(turn)) as pieces:  # type: ignore[type-var]
            async for piece in pieces:
                yield BrainText(text=piece)

    async def aclose(self) -> None:
        return None


class _FunctionBrain:
    """A `BrainFunction` as a `Brain` with no memory of the call."""

    def __init__(self, function: BrainFunction) -> None:
        self._function = function

    def for_call(self, call: BrainCall) -> CallBrain:
        del call  # a function keeps nothing of the call
        return _FunctionCall(self._function)


def function_brain(function: BrainFunction) -> Brain:
    """`function` as a brain (the module's docstring)."""
    return _FunctionBrain(function)


class TeamTalker:
    """The talker of one call of an agent with a brain (the module's docstring): `brain`, the
    call's brain; `call`, the call; `spoken`, the tags of the agent's languages. A `Talker`."""

    def __init__(self, brain: CallBrain, *, call: TalkerCall, spoken: tuple[LanguageTag, ...]):
        self._brain, self._call, self._spoken = brain, call, spoken

    def reply(self, turn: TalkerTurn, *, scope: ReplyScope) -> AsyncIterator[TalkerEvent]:
        """The reply to `turn`: what the brain says, clause by clause, then `ReplyDone`."""
        del scope  # the brain's run is read in the reply's own task, cancelled with it
        return self._reply(turn)

    async def _reply(self, turn: TalkerTurn) -> AsyncIterator[TalkerEvent]:
        language = self._call.language
        heard = tag_of(turn.language, call=language, spoken=self._spoken)
        team_turn = TeamTurn(
            words=turn.words,
            language=heard,
            call_id=self._call.call_id,
            caller=self._call.caller,
        )
        clauses = ClauseStream(max_chars=None)
        async with aclosing(self._brain.run(team_turn)) as events:  # type: ignore[type-var]
            async for event in events:
                if isinstance(event, BrainText):
                    for clause in clauses.feed(event.text):
                        yield SpokenClause(text=clause, language=language)
                    continue
                for clause in clauses.close():
                    yield SpokenClause(text=clause, language=language)
                line = event.text if isinstance(event, BrainLine) else _pause_line(event)
                yield SpokenClause(text=line, language=language)
        for clause in clauses.close():
            yield SpokenClause(text=clause, language=language)
        yield ReplyDone()

    async def aclose(self) -> None:
        """Ends the call's brain (the call ended)."""
        await self._brain.aclose()


def _pause_line(pause: BrainPause) -> str:
    return pause.line if pause.line else CANNOT_SAY


def _as_brain(agent: VoiceAgent) -> Brain:
    brain = agent.brain
    if brain is None:
        raise ValueError("the agent has no brain")
    if callable(getattr(brain, "for_call", None)):
        return brain  # type: ignore[return-value]  # a Brain, read by shape
    return function_brain(brain)  # type: ignore[arg-type]  # a BrainFunction, checked when declared


def team_talkers(agent: VoiceAgent) -> Callable[[TalkerCall, Clock], Talker]:
    """The factory of each call's `TeamTalker` of `agent`, an agent with a brain."""
    brain = _as_brain(agent)
    spoken = tuple(language.tag for language in agent.languages)

    def build(call: TalkerCall, clock: Clock) -> Talker:
        del clock  # the talker keeps no times of its own yet
        opened = brain.for_call(
            BrainCall(call_id=call.call_id, caller=call.caller, language=call.language)
        )
        return TeamTalker(opened, call=call, spoken=spoken)

    return build
