"""The talker of an agent whose brain is a team's own agent (D-150, D-153; domain/ports/brain.py):
it hands each turn to the call's brain and says what the brain gives back, in place of the
library's `ChatTalker`. The session around it is the same: turn-taking, the two-step barge-in, a
stop at any moment, and the restart, which cancels this talker's reply when the caller says new
words and asks it again.

- **Their words, as they come.** The brain's run is read in the reply's cancel scope, on a task
  of its own, so the reply can say a waiting line while it waits; a cancel of the reply cancels
  the run and closes its stream there. Each piece of the answer (`BrainText`) is made speakable
  and cut into clauses as it comes, each clause in the voice of its script (agent/team_speech.py);
  a piece that `ends` (a model call of theirs ended, a tool may run next) has what is pending
  said at once; a line of the brain's own (`BrainLine`) and the question of a pause
  (`BrainPause`) are said apart. A pause the brain cannot say gets the line for it in the
  reply's language (`Language.progress["cannot_say"]`: the team's wording, else the library's,
  domain/brain_lines.py; the English one for a tag with none). Nothing is added: no prompt, no
  output guard, no question limit.
- **A keep-alive** (`BrainProgress`) says nothing and is never their words; like every event it
  restarts the brain's silence. Its `line`, the team's status line, waits for the next waiting
  slot.
- **The restart.** A turn's `TeamTurn` carries the words of the turns whose run new words
  cancelled, and whether a stop came since the last run's turn: a command said alone ("stop",
  "hold on") or the client's Stop (agent/team_turns.py's join rule; the session tells the
  client's, `stopped`).
- **Waiting lines** (agent/team_waits.py). The `working` line is due 2.5 s after the caller
  stopped speaking (`TalkerTurn.spoken_at`, the moment the session times a progress line from),
  but never sooner than 1.5 s into their run, so a turn that closed late (Smart Turn's
  "unfinished" and its silence) does not have it said just before their agent's own words; only
  when their agent gave nothing by then (no text with a letter or a digit, no line, no pause),
  even when its first clause has not ended yet; the session says it at once, unless a clause was
  asked of the voice by then. When that moment is not known, the line is given at the reply's
  start and the session times it. Then, while the brain gives nothing more, `still` lines back
  off: 10 s after the last thing said, then gaps of 20 s, 40 s and every 60 s. A status line
  pending takes either slot, said as a line, with no `ModelReplied`. Both are timed on the
  call's clock, their wordings the agent's languages' (domain/brain_lines.py).
- **Their agent's first words.** Each reply gives `ModelRequested` as it starts and
  `ModelReplied` when their agent's first words came (at its end when none did), named `brain`,
  so the turn's `llm_first_token_ms` is their agent's time, as the model's first token is for the
  library's own talker; the call's usage counts each reply as one request of `brain`.
- **The end.** A run that ends ends the reply with `ReplyDone`; one that said nothing is silent
  (voice/session/talker_play.py, the owner, 2026-12-03). A brain's error is raised, and the
  session says the error notice, after their first words too. So is a brain that gives no event
  at all for its `timeout_s` (`TIMEOUT_S` unless the brain object has its own): its run is
  cancelled (`BrainTimeoutError`). `aclose` ends the call's brain at the call's end.
- **A function brain** (`BrainFunction`) is made a brain with no memory of the call
  (agent/function_brain.py).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from t2_agentic_voice.actions.runner import within
from t2_agentic_voice.agent.events import (
    ModelReplied,
    ModelRequested,
    ReplyDone,
    ReplyScope,
    SpokenClause,
)
from t2_agentic_voice.agent.function_brain import as_brain
from t2_agentic_voice.agent.language import Register, call_register, reply_language, tag_of
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.agent.team_turns import BrainRun, TurnChain
from t2_agentic_voice.agent.team_waits import (
    BRAIN,
    THEIR_TIME_S,
    TIMEOUT_S,
    WORKING_AFTER_S,
    Slots,
    Statuses,
    Waits,
)
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.words import WordSettings
from t2_agentic_voice.domain.brain_lines import CANNOT_SAY_LINES, cannot_say_lines
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.ports.brain import (
    BrainCall,
    BrainEvent,
    BrainLine,
    BrainProgress,
    BrainText,
    CallBrain,
    TeamTurn,
)

if TYPE_CHECKING:  # agent/talker.py builds this module's talkers, so only for the types
    from t2_agentic_voice.agent.talker import Talker, TalkerCall, TalkerEvent

__all__ = ["BrainTimeoutError", "TeamTalker", "team_talkers"]

_log = get_logger(__name__)


class BrainTimeoutError(TimeoutError):
    """The brain gave nothing for its `timeout_s`: its run was cancelled."""


@dataclass(frozen=True)
class _Ended:
    """The brain's run ended: whole, or with its `failure`."""

    failure: Exception | None = None


type _Item = BrainEvent | _Ended


class TeamTalker:
    """The talker of one call of an agent with a brain (the module's docstring): `brain`, the
    call's brain; `call`, the call; `spoken`, the tags of the agent's languages; `clock`, the
    call's; `words`, the settings the caller's Arabic register is read by; `timeout_s`, the
    brain's silence that fails a reply; `cannot_say`, the line for a pause the brain cannot say,
    by the reply's tag (the library's by default). A `Talker`."""

    def __init__(
        self,
        brain: CallBrain,
        *,
        call: TalkerCall,
        spoken: tuple[LanguageTag, ...],
        clock: Clock,
        words: WordSettings | None = None,
        timeout_s: float = TIMEOUT_S,
        cannot_say: Mapping[LanguageTag, str] = CANNOT_SAY_LINES,
    ) -> None:
        self._brain, self._call, self._spoken = brain, call, spoken
        self._clock, self._words, self._timeout_s = clock, words, timeout_s
        self._cannot_say = cannot_say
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
        register = call_register((*heard, turn.words), self._words)
        speech = self._speech(tag, register)
        queue: asyncio.Queue[_Item] = asyncio.Queue()
        team_turn = self._team_turn(turn, earlier, stopped, tag)
        running = scope.start(self._run(team_turn, run, queue), name=f"brain-{turn.turn_id}")
        spoken, now = turn.spoken_at, self._clock.now()  # unknown: given now, the session times it
        working_at = now if spoken is None else max(spoken + WORKING_AFTER_S, now + THEIR_TIME_S)
        slots = Slots(
            Waits(self._clock, self._timeout_s, working_at=working_at),
            Statuses(),
            self._speech(tag, register),
            tag,
        )
        waits, cannot_say = slots.waits, self._cannot_say.get(tag, CANNOT_SAY_LINES["en"])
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
                    for event in slots.due(speech.language):
                        yield event
                    continue
                item, got = got.result(), None
                waits.heard()
                if isinstance(item, _Ended):
                    if item.failure is not None:
                        raise item.failure
                    break
                if isinstance(item, BrainProgress):
                    slots.statuses.offer(item.line)
                    continue
                if _theirs(item):
                    slots.statuses.drop()
                    if waits.theirs():
                        yield ModelReplied(model=BRAIN, first_token_s=waits.first_words_s)
                for clause in _said(speech, item, cannot_say):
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

    def _speech(self, tag: LanguageTag, register: Register) -> TeamSpeech:
        """A reply's speech in `tag`, its Arabic numbers in the caller's `register`."""
        english = "en" in self._spoken
        return TeamSpeech(language=tag, arabic=self._arabic, english=english, register=register)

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


def _said(speech: TeamSpeech, event: BrainEvent, cannot_say: str) -> list[SpokenClause]:
    """The clauses `event` says: a piece of the answer's (and what is pending, when it ends a
    model call of theirs), or a line's or a pause's apart (`cannot_say` for one the brain cannot
    say)."""
    if isinstance(event, BrainText):
        said = speech.feed(event.text)
        return [*said, *speech.close()] if event.ends else said
    if isinstance(event, BrainLine):
        return speech.line(event.text)
    if isinstance(event, BrainProgress):
        return []  # a keep-alive says nothing
    return speech.line(event.line or cannot_say)


def team_talkers(
    agent: VoiceAgent, words: WordSettings | None = None
) -> Callable[[TalkerCall, Clock], Talker]:
    """The factory of each call's `TeamTalker` of `agent`, an agent with a brain, the caller's
    Arabic register read by `words` (the settings' `words`)."""
    brain = as_brain(agent.brain)
    made = partial(
        TeamTalker,
        spoken=tuple(language.tag for language in agent.languages),
        words=words,
        timeout_s=float(getattr(agent.brain, "timeout_s", TIMEOUT_S)),
        cannot_say=cannot_say_lines(agent.languages),
    )

    def build(call: TalkerCall, clock: Clock) -> Talker:
        opened = brain.for_call(
            BrainCall(call_id=call.call_id, caller=call.caller, language=call.language)
        )
        return made(opened, call=call, clock=clock)

    return build
