"""The talker of an agent whose brain is a team's own agent (D-150; domain/ports/brain.py): it
hands each turn to the call's brain and says what the brain gives back, in place of the
library's `ChatTalker`. The session around it is the same: turn-taking, the two-step barge-in, a
stop at any moment, and the restart, which cancels this talker's reply when the caller says new
words and asks it again.

- **Their words, as they come.** The brain's run is read in the reply's cancel scope, on a task
  of its own, so the reply can say a waiting line while it waits; a cancel of the reply cancels
  the run and closes its stream there. Each piece of the answer (`BrainText`) is made speakable
  and cut into clauses as it comes, each clause in the voice of its script (agent/team_speech.py);
  a piece that `ends` (a model call of theirs ended, a tool may run next) has what is pending
  said at once; a line of the brain's own (`BrainLine`) and the question of a pause
  (`BrainPause`) are said apart; a keep-alive (`BrainProgress`) says nothing and is never their
  words. Nothing is added: no prompt, no output guard, no question limit.
- **The restart.** A turn's `TeamTurn` carries the words of the turns whose run new words
  cancelled, and whether a stop came since the last run's turn: a command said alone ("stop",
  "hold on") or the client's Stop (agent/team_turns.py's join rule; the session tells the
  client's, `stopped`).
- **Waiting lines.** The `working` line is due 2.5 s after the caller stopped speaking
  (`TalkerTurn.spoken_at`, the moment the session times a progress line from), but never sooner
  than 1.5 s after their run started (`THEIR_TIME_S`, the time their agent has in a turn that
  closed at once), so a turn that closed late (Smart Turn's "unfinished" and its silence) does
  not have the line said the moment their agent starts, just before its own words; it is given
  only when their agent gave nothing by then: no text with a letter or a digit, no line, no
  pause, even when its first clause has not ended yet, so it never lands right before an answer
  already coming; the session says it at once, unless a clause was asked of the voice by then.
  When that moment is not known, the line is given at the reply's start and the session times
  it, as for the library's own talker. Then, while the brain gives nothing more, the `still`
  line, 10 s after the last thing said (a clause, a line, or the waiting line before), at most
  `MAX_STILL` a reply, never between the clauses of one piece. Both are timed on the call's
  clock, their wordings the agent's languages' (domain/brain_lines.py).
- **Their agent's first words.** Each reply gives `ModelRequested` as it starts and
  `ModelReplied` when their agent's first words came (at its end when none did), named `brain`,
  so the turn's `llm_first_token_ms` is their agent's time, as the model's first token is for the
  library's own talker; the call's usage counts each reply as one request of `brain`.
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
from t2_agentic_voice.agent.events import (
    ModelReplied,
    ModelRequested,
    ProgressDue,
    ReplyDone,
    ReplyScope,
    SpokenClause,
)
from t2_agentic_voice.agent.language import call_register, reply_language, tag_of
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.agent.team_turns import BrainRun, TurnChain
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
    BrainProgress,
    BrainText,
    CallBrain,
    TeamTurn,
)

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
# The least time their run has before the working line: a turn that closes at once starts it
# about 1 s after the caller's speech, leaving it 1.5 s of WORKING_AFTER_S; their agent's first
# words came 0.45 to 0.8 s after its start in the owner's calls of 2026-12-02.
THEIR_TIME_S: Final = 1.5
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
    """One reply's times on `clock` (the module's waiting lines and its timeout): when the
    working line is due (`working_at`), when a still line is, and when the brain has been silent
    too long; and how long their agent's first words took (`first_words_s`)."""

    def __init__(self, clock: Clock, timeout_s: float, *, working_at: float) -> None:
        self._clock, self._timeout_s = clock, timeout_s
        now = clock.now()
        self._started = now
        self._working_at = working_at
        self._still_at = now + WORKING_AFTER_S + STILL_AFTER_S  # after the working line's time
        self._stalled_at = now + timeout_s
        self._lines = 0
        self.first_words_s: float | None = None

    def left(self) -> float:
        """How long until a waiting line or the timeout is due."""
        due = min(self._working_at, self._still_at, self._stalled_at)
        return max(0.0, due - self._clock.now())

    def heard(self) -> None:
        """The brain gave something: its silence starts again."""
        self._stalled_at = self._clock.now() + self._timeout_s

    def theirs(self) -> bool:
        """Their agent gave words: the working line is due no more; True the first time."""
        self._working_at = _NEVER
        if self.first_words_s is not None:
            return False
        self.first_words_s = max(0.0, self._clock.now() - self._started)
        return True

    def working(self) -> bool:
        """Whether the working line is due now; never again once it was."""
        if self._clock.now() < self._working_at - _SLACK_S:
            return False
        self._working_at = _NEVER
        return True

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
    brain's silence that fails a reply. A `Talker`."""

    def __init__(
        self,
        brain: CallBrain,
        *,
        call: TalkerCall,
        spoken: tuple[LanguageTag, ...],
        clock: Clock,
        words: WordSettings | None = None,
        timeout_s: float = TIMEOUT_S,
    ) -> None:
        self._brain, self._call, self._spoken = brain, call, spoken
        self._clock, self._words, self._timeout_s = clock, words, timeout_s
        self._arabic = tag_of("ar", call=call.language, spoken=spoken)
        self._chain = TurnChain()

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
        team_turn = self._team_turn(turn, earlier, stopped, tag)
        running = scope.start(self._run(team_turn, run, queue), name=f"brain-{turn.turn_id}")
        spoken, now = turn.spoken_at, self._clock.now()  # unknown: given now, the session times it
        working_at = now if spoken is None else max(spoken + WORKING_AFTER_S, now + THEIR_TIME_S)
        waits = _Waits(self._clock, self._timeout_s, working_at=working_at)
        yield ModelRequested(model=BRAIN)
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
                    if waits.working():
                        yield ProgressDue(
                            tool=BRAIN, key=WORKING, language=tag, after_s=WORKING_AFTER_S
                        )
                    if waits.still():
                        yield ProgressDue(tool=BRAIN, key=STILL, language=speech.language)
                    continue
                item, got = got.result(), None
                waits.heard()
                if isinstance(item, _Ended):
                    if item.failure is not None:
                        raise item.failure
                    break
                if _theirs(item) and waits.theirs():
                    yield ModelReplied(model=BRAIN, first_token_s=waits.first_words_s)
                for clause in _said(speech, item):
                    yield clause
                    waits.said()
            for clause in speech.close():
                yield clause
            if waits.first_words_s is None:
                yield ModelReplied(model=BRAIN)
            yield ReplyDone()
        finally:
            if got is not None:
                got.cancel()
            running.cancel()

    def _team_turn(
        self, turn: TalkerTurn, earlier: tuple[str, ...], stopped: bool, tag: LanguageTag
    ) -> TeamTurn:
        """The brain's `TeamTurn` of `turn`, its `language` the reply's `tag`: the language our
        own lines are said in, read from the turn's words, not the one the turn was heard in (a
        call's join language while the session holds its speech-to-text language)."""
        return TeamTurn(
            words=turn.words,
            earlier=earlier,
            after_stop=stopped,
            language=tag,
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
        """The client's Stop: the next turn comes after a stop, and the words of the runs it
        cancelled join no later turn."""
        self._chain.stopped()

    async def aclose(self) -> None:
        """Ends the call's brain (the call ended)."""
        await self._brain.aclose()


def _theirs(event: BrainEvent) -> bool:
    """Whether `event` holds their agent's words: a piece with a letter or a digit, a line, or a
    pause; never a keep-alive."""
    if isinstance(event, BrainText):
        return any(char.isalnum() for char in event.text)
    return not isinstance(event, BrainProgress)


def _said(speech: TeamSpeech, event: BrainEvent) -> list[SpokenClause]:
    """The clauses `event` says: a piece of the answer's (and what is pending, when it ends a
    model call of theirs), or a line's or a pause's apart."""
    if isinstance(event, BrainText):
        said = speech.feed(event.text)
        return [*said, *speech.close()] if event.ends else said
    if isinstance(event, BrainLine):
        return speech.line(event.text)
    if isinstance(event, BrainProgress):
        return []  # a keep-alive says nothing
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

    def build(call: TalkerCall, clock: Clock) -> Talker:
        opened = brain.for_call(
            BrainCall(call_id=call.call_id, caller=call.caller, language=call.language)
        )
        return TeamTalker(
            opened, call=call, spoken=spoken, clock=clock, words=words, timeout_s=timeout_s
        )

    return build
