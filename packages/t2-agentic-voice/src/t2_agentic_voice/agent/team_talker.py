"""The talker of an agent whose brain is a team's own agent (D-150; domain/ports/brain.py): it
hands each turn to the call's brain and says what the brain gives back, in place of the
library's `ChatTalker`. The session around it is the same: turn-taking, the two-step barge-in, a
stop at any moment, and the restart, which cancels this talker's reply when the caller says new
words and asks it again.

- **Their words, as they come.** The brain's run is read in the reply's cancel scope, on a task
  of its own, so the reply can say a waiting line while it waits; a cancel of the reply cancels
  the run and closes its stream there. Each piece of the answer (`BrainText`) is made speakable
  and cut into clauses as it comes, each clause in the voice of its script (agent/team_speech.py);
  a line of the brain's own (`BrainLine`) and the question of a pause (`BrainPause`) are said
  apart. Nothing is added: no prompt, no output guard, no question limit.
- **The restart.** A turn's `TeamTurn` carries the words of the turns whose run new words
  cancelled, or a pause said alone, and whether a stop said alone or the client's Stop came
  between (agent/team_turns.py's join rule; the session tells the client's, `stopped`).
- **Waiting lines.** Each reply first gives the `working` line, which the session says 2.5 s
  after the caller's turn if nothing was said by then; then, while the brain gives nothing more,
  the `still` line, 10 s after the last thing said (a clause, a line, or the waiting line before),
  at most `MAX_STILL` a reply, never between the clauses of one piece. Both are timed on the
  call's clock, their wordings the agent's languages' (domain/brain_lines.py).
- **The end.** A run that ends ends the reply with `ReplyDone`, so one that said nothing is told
  as a failure; a brain's error is raised, and the session says the error notice. So is a brain
  that gives nothing for its `timeout_s` (`TIMEOUT_S` unless the brain object has its own): its
  run is cancelled (`BrainTimeoutError`). `aclose` ends the call's brain at the call's end.
- **A function brain.** An async function that takes a `TeamTurn` and yields text
  (`BrainFunction`) is a brain with no memory of the call: `function_brain` makes it one.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from t2_agentic_voice.actions.runner import within
from t2_agentic_voice.agent.events import ProgressDue, ReplyDone, ReplyScope, SpokenClause
from t2_agentic_voice.agent.language import call_register, reply_language, tag_of
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.agent.team_turns import BrainRun, TurnChain, rule_words
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.words import WordSettings
from t2_agentic_voice.domain.brain_lines import STILL, WORKING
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
from t2_agentic_voice.domain.words import Words

if TYPE_CHECKING:  # agent/talker.py builds this module's talkers, so only for the types
    from t2_agentic_voice.agent.talker import Talker, TalkerCall, TalkerEvent

__all__ = ["BrainTimeoutError", "TeamTalker", "function_brain", "team_talkers"]

_log = get_logger(__name__)
# Said when the brain's agent stopped to ask the caller something the brain cannot say.
CANNOT_SAY = "I can't finish that on this call."
# What the waiting lines name as their tool (`ProgressDue.tool`).
BRAIN: Final = "brain"
# The working line's time after the caller's turn, the still line's after the last thing said,
# and the most still lines a reply (D-150).
WORKING_AFTER_S: Final = 2.5
STILL_AFTER_S: Final = 10.0
MAX_STILL: Final = 3
# How long the brain may give nothing before its run is cancelled, unless it says its own.
TIMEOUT_S: Final = 90.0
# The play a clock's sleep may leave, so a time due is never missed by a rounding; a time that
# never comes.
_SLACK_S: Final = 1e-6
_NEVER: Final = float("inf")


class BrainTimeoutError(TimeoutError):
    """The brain gave nothing for its `timeout_s`: its run was cancelled."""


@dataclass(frozen=True)
class _Ended:
    """The brain's run ended: whole, or with its `failure`."""

    failure: Exception | None = None


type _Item = BrainEvent | _Ended


class _Waits:
    """One reply's times on `clock` (the module's waiting lines and its timeout): when a still
    line is due, and when the brain has been silent too long."""

    def __init__(self, clock: Clock, timeout_s: float) -> None:
        self._clock, self._timeout_s = clock, timeout_s
        now = clock.now()
        self._still_at = now + WORKING_AFTER_S + STILL_AFTER_S  # after the working line's time
        self._stalled_at = now + timeout_s
        self._lines = 0

    def left(self) -> float:
        """How long until a still line or the timeout is due."""
        return max(0.0, min(self._still_at, self._stalled_at) - self._clock.now())

    def heard(self) -> None:
        """The brain gave something: its silence starts again."""
        self._stalled_at = self._clock.now() + self._timeout_s

    def said(self) -> None:
        """A clause was said: the next still line counts from it."""
        if self._lines < MAX_STILL:
            self._still_at = self._clock.now() + STILL_AFTER_S

    def stalled(self) -> bool:
        return self._clock.now() >= self._stalled_at - _SLACK_S

    def still(self) -> bool:
        """Whether a still line is due now; counted, and the next timed from it, when it is."""
        if self._lines >= MAX_STILL or self._clock.now() < self._still_at - _SLACK_S:
            return False
        self._lines += 1
        self._still_at = self._clock.now() + STILL_AFTER_S if self._lines < MAX_STILL else _NEVER
        return True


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
    call's brain; `call`, the call; `spoken`, the tags of the agent's languages; `clock`, the
    call's; `words`, the settings the caller's Arabic register is read by; `timeout_s`, the
    brain's silence that fails a reply; `rule`, every word the interruption rule reads in the
    call, which tells a pause said alone from a stop (agent/team_turns.py). A `Talker`."""

    def __init__(
        self,
        brain: CallBrain,
        *,
        call: TalkerCall,
        spoken: tuple[LanguageTag, ...],
        clock: Clock,
        words: WordSettings | None = None,
        timeout_s: float = TIMEOUT_S,
        rule: Words | None = None,
    ) -> None:
        self._brain, self._call, self._spoken = brain, call, spoken
        self._clock, self._words, self._timeout_s = clock, words, timeout_s
        self._arabic = tag_of("ar", call=call.language, spoken=spoken)
        self._chain = TurnChain(rule)

    def reply(self, turn: TalkerTurn, *, scope: ReplyScope) -> AsyncIterator[TalkerEvent]:
        """The reply to `turn`: the working line, what the brain says, clause by clause, a still
        line while it gives nothing, then `ReplyDone` (the module's docstring)."""
        return self._reply(turn, scope)

    async def _reply(self, turn: TalkerTurn, scope: ReplyScope) -> AsyncIterator[TalkerEvent]:
        run, earlier, stopped = self._chain.start(turn)
        tag = reply_language(turn, call=self._call.language, spoken=self._spoken)
        heard = [t.words for t in turn.conversation.turns if t.fate != "dropped" and t.words]
        speech = TeamSpeech(
            language=tag,
            arabic=self._arabic,
            english="en" in self._spoken,
            register=call_register((*heard, turn.words), self._words),
        )
        queue: asyncio.Queue[_Item] = asyncio.Queue()
        team_turn = self._team_turn(turn, earlier, stopped)
        running = scope.start(self._run(team_turn, run, queue), name=f"brain-{turn.turn_id}")
        waits = _Waits(self._clock, self._timeout_s)
        yield ProgressDue(tool=BRAIN, key=WORKING, language=tag, after_s=WORKING_AFTER_S)
        got: asyncio.Task[_Item] | None = None
        try:
            while True:
                got = got or asyncio.ensure_future(queue.get())
                if not got.done():
                    await within(got, waits.left(), self._clock)
                if not got.done():
                    if waits.stalled():
                        self._chain.ended(run)  # failed: the caller hears the error notice
                        raise self._timed_out(turn)
                    if waits.still():
                        yield ProgressDue(tool=BRAIN, key=STILL, language=speech.language)
                    continue
                item, got = got.result(), None
                waits.heard()
                if isinstance(item, _Ended):
                    if item.failure is not None:
                        raise item.failure
                    break
                for clause in _said(speech, item):
                    yield clause
                    waits.said()
            for clause in speech.close():
                yield clause
            yield ReplyDone()
        finally:
            if got is not None:
                got.cancel()
            running.cancel()

    def _team_turn(self, turn: TalkerTurn, earlier: tuple[str, ...], stopped: bool) -> TeamTurn:
        heard = tag_of(turn.language, call=self._call.language, spoken=self._spoken)
        return TeamTurn(
            words=turn.words,
            earlier=earlier,
            after_stop=stopped,
            language=heard,
            call_id=self._call.call_id,
            caller=self._call.caller,
        )

    async def _run(self, turn: TeamTurn, run: BrainRun, queue: asyncio.Queue[_Item]) -> None:
        """The brain's run over `turn`, each event put on `queue` as it comes, then its end (its
        failure, if any); a cancel closes its stream here, and the run never ends."""
        events: AsyncIterator[BrainEvent] | None = None
        failure: Exception | None = None
        try:
            events = self._brain.run(turn)
            async for event in events:
                queue.put_nowait(event)
        except Exception as error:  # their agent's: raised by the reply
            failure = error
        finally:
            close = getattr(events, "aclose", None)  # an async generator's, as a run's is
            if close is not None:
                await close()
        self._chain.ended(run)
        queue.put_nowait(_Ended(failure))

    def _timed_out(self, turn: TalkerTurn) -> BrainTimeoutError:
        call_id, timeout_s = self._call.call_id, self._timeout_s
        _log.warning("brain_timed_out", call_id=call_id, turn_id=turn.turn_id, timeout_s=timeout_s)
        return BrainTimeoutError(f"the brain gave nothing for {timeout_s:g} s")

    def stopped(self) -> None:
        """The client's Stop: the words of the runs it cancelled join no later turn."""
        self._chain.stopped()

    async def aclose(self) -> None:
        """Ends the call's brain (the call ended)."""
        await self._brain.aclose()


def _said(speech: TeamSpeech, event: BrainEvent) -> list[SpokenClause]:
    """The clauses `event` says: a piece of the answer's, or a line's or a pause's apart."""
    if isinstance(event, BrainText):
        return speech.feed(event.text)
    if isinstance(event, BrainLine):
        return speech.line(event.text)
    return speech.line(_pause_line(event))


def _pause_line(pause: BrainPause) -> str:
    return pause.line if pause.line else CANNOT_SAY


def _as_brain(agent: VoiceAgent) -> Brain:
    brain = agent.brain
    if brain is None:
        raise ValueError("the agent has no brain")
    if callable(getattr(brain, "for_call", None)):
        return brain  # type: ignore[return-value]  # a Brain, read by shape
    return function_brain(brain)  # type: ignore[arg-type]  # a BrainFunction, checked when declared


def team_talkers(
    agent: VoiceAgent, words: WordSettings | None = None
) -> Callable[[TalkerCall, Clock], Talker]:
    """The factory of each call's `TeamTalker` of `agent`, an agent with a brain, the caller's
    Arabic register read by `words` (the settings' `words`)."""
    brain = _as_brain(agent)
    spoken = tuple(language.tag for language in agent.languages)
    timeout_s = float(getattr(agent.brain, "timeout_s", TIMEOUT_S))
    rule = rule_words(agent, words)

    def build(call: TalkerCall, clock: Clock) -> Talker:
        opened = brain.for_call(
            BrainCall(call_id=call.call_id, caller=call.caller, language=call.language)
        )
        return TeamTalker(
            opened,
            call=call,
            spoken=spoken,
            clock=clock,
            words=words,
            timeout_s=timeout_s,
            rule=rule,
        )

    return build
