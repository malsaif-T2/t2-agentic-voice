"""The talker of an agent whose brain is a team's own agent (D-150, D-153; domain/ports/brain.py):
it hands each turn to the call's brain and says what the brain gives back, in place of the
library's `ChatTalker`. The session around it is the same: turn-taking, the two-step barge-in, a
stop at any moment, and the restart, which cancels this talker's reply when the caller says new
words and asks it again.

- **Their words, as they come.** The brain's run is read on a task of its own (agent/team_runs.py),
  so the reply can say a waiting line while it waits: under `while_waiting="lines"` in the
  reply's cancel scope, so a cancel of the reply cancels the run and closes its stream there;
  under `"talker"` held by this talker, outside every scope (below). Each piece of the answer
  (`BrainText`) is made speakable and cut into clauses as it comes, each clause in the voice of
  its script (agent/team_speech.py); a piece that `ends` (a model call of theirs ended, a tool
  may run next) has what is pending said at once; a line of the brain's own (`BrainLine`) and
  the question of a pause (`BrainPause`) are said apart. A pause the brain cannot say gets the
  line for it in the reply's language (`Language.progress["cannot_say"]`: the team's wording,
  else the library's, domain/brain_lines.py; the English one for a tag with none). Nothing is
  added: no prompt, no output guard, no question limit.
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
- **While their agent works** (`while_waiting="talker"`, D-158). A turn while their run is
  pending, its end not read or words of it owed, goes to the call's waiting talker
  (agent/team_company.py), our own `ChatTalker`, never to their agent; its reply ends with the
  same reply reading their run: still lines, then their words, the ones owed first. Its tools
  cancel their run (`cancel_request`: nothing more of it is said, and the next turn comes after
  a stop) or restart it with the turn's words joined (`add_to_request`, W2's restart; once their
  run has ended, the words go to a new run at once and its answer is said first). A turn it did
  not judge, its reply stopped before a tool began, joins the next run (agent/team_turns.py's
  `waited`). A stop said alone, or
  the client's Stop, cancels it (`stopped`, the owner's answer to plan 016's open question 1);
  so do its silence past `timeout_s` and the call's end. A reply that reads it and is stopped
  leaves it working (`brain_run_kept`), and the session says which of the reply's clauses did
  not play to their end (`unplayed`): their words among them, and those never given, are said
  by the next reader (`brain_words_returned`), unless their run had ended and part of its answer
  was heard, a barge-in that drops the rest, as in W2. A reader after the waiting talker's reply
  says no working line, and counts no `brain` request unless it starts a run.
- **A function brain** (`BrainFunction`) is made a brain with no memory of the call
  (agent/function_brain.py).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from functools import partial
from typing import TYPE_CHECKING

from t2_agentic_voice.agent.events import ReplyDone, ReplyScope, SpokenClause
from t2_agentic_voice.agent.function_brain import as_brain
from t2_agentic_voice.agent.language import Register, call_register, reply_language, tag_of
from t2_agentic_voice.agent.team_company import ADD, CANCEL, Company
from t2_agentic_voice.agent.team_reader import Reading, RunStalled, read
from t2_agentic_voice.agent.team_runs import (
    Ended,
    HeldRun,
    cancelled,
    dropped,
    ended,
    in_line,
    put_event,
    run_into,
)
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.agent.team_turns import TurnChain
from t2_agentic_voice.agent.team_waits import TIMEOUT_S
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.words import WordSettings
from t2_agentic_voice.domain.brain_lines import CANNOT_SAY_LINES, cannot_say_lines
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.ports.brain import BrainCall, CallBrain, TeamTurn

if TYPE_CHECKING:  # agent/talker.py builds this module's talkers, so only for the types
    from t2_agentic_voice.agent.talker import Talker, TalkerCall, TalkerEvent

__all__ = ["BrainTimeoutError", "TeamTalker", "team_talkers"]

_log = get_logger(__name__)


class BrainTimeoutError(TimeoutError):
    """The brain gave nothing for its `timeout_s`: its run was cancelled."""


class TeamTalker:
    """The talker of one call of an agent with a brain (the module's docstring): `brain`, the
    call's brain; `call`, the call; `spoken`, the tags of the agent's languages; `clock`, the
    call's; `words`, the settings the caller's Arabic register is read by; `timeout_s`, the
    brain's silence that fails a reply; `cannot_say`, the line for a pause the brain cannot say,
    by the reply's tag (the library's by default); `waiting`, the call's waiting talker under
    `while_waiting="talker"` (agent/waiting_talker.py, D-158), None under "lines". A
    `Talker`."""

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
        waiting: Talker | None = None,
    ) -> None:
        self._brain, self._call, self._spoken = brain, call, spoken
        self._clock, self._words, self._timeout_s = clock, words, timeout_s
        self._cannot_say, self.waiting = cannot_say, waiting
        self._arabic = tag_of("ar", call=call.language, spoken=spoken)
        self._chain = TurnChain()
        self._held: HeldRun | None = None  # the run held under "talker" (the module's docstring)

    def reply(self, turn: TalkerTurn, *, scope: ReplyScope) -> AsyncIterator[TalkerEvent]:
        """The reply to `turn`: the working line, what the brain says, clause by clause, a still
        line while it gives nothing, then `ReplyDone`; while their run is pending under
        "talker", the waiting talker's reply first (the module's docstring)."""
        return self._reply(turn, scope)

    async def _reply(self, turn: TalkerTurn, scope: ReplyScope) -> AsyncIterator[TalkerEvent]:
        held = self._held
        if self.waiting is None or held is None or not held.pending:
            async for event in self._read(turn, self._start(turn, scope), fresh=True):
                yield event
            return
        company = Company(self.waiting, self._call, self._clock)
        act = partial(self._act, turn, held, scope)
        try:
            async for event in company.reply(turn, held, scope, act=act):
                yield event
        finally:
            if company.tool is None and company.judged:
                self._chain.judged()
            elif company.tool is None:  # stopped before a tool began, or its model failed
                self._chain.waited(turn)
        restarted = self._held
        if company.tool == CANCEL or (company.tool == ADD and restarted is None):
            yield ReplyDone()
            return
        if company.tool == ADD and restarted is not None:  # by `_act`, the ended run before it
            held, fresh = restarted, True
        else:
            fresh = False
        async for event in self._read(turn, held, fresh=fresh, after=True):
            yield event

    async def _act(self, turn: TalkerTurn, held: HeldRun, scope: ReplyScope, tool: str) -> None:
        """The waiting talker called `tool` (its reply goes on): their run cancelled, the next
        turn after a stop (`cancel_request`), or restarted with `turn`'s words joined
        (`add_to_request`); once it has ended, a new run starts with them, and the ended one's
        answer is said first. Each is done before anything is awaited, so a reply cut then loses
        none of it."""
        if tool == CANCEL:
            self._chain.stopped()
            self._held = None
            await dropped(held, self._clock)
        elif held.done:
            self._start(turn, scope, before=held)
        else:
            closing = cancelled(held)
            self._start(turn, scope, before=held.before, after=closing)

    def _start(
        self,
        turn: TalkerTurn,
        scope: ReplyScope,
        *,
        before: HeldRun | None = None,
        after: asyncio.Task[None] | None = None,
    ) -> HeldRun:
        """The brain's run over `turn` started (agent/team_runs.py), joined as the turn chain
        says: in the reply's scope under "lines", held under "talker", the ended run whose words
        are owed `before` it, once the cancelled run's task (`after`) has closed."""
        run, earlier, stopped = self._chain.start(turn)
        tag = reply_language(turn, call=self._call.language, spoken=self._spoken)
        team_turn = self._team_turn(turn, earlier, stopped, tag)
        now = self._clock.now()
        speech = self._speech(tag, self._register(turn))
        held = HeldRun(run=run, request=team_turn.text, asked_at=now, speech=speech, last_at=now)
        held.before = before
        work, name = self._produce(team_turn, held, after), f"brain-{turn.turn_id}"
        if self.waiting is None:
            held.task = scope.start(work, name=name)
            return held
        held.task = asyncio.create_task(work, name=name)
        self._held = held
        return held

    async def _produce(
        self, turn: TeamTurn, held: HeldRun, after: asyncio.Task[None] | None = None
    ) -> None:
        """The brain's run over `turn`, once the run it replaces (`after`) has closed, its events
        on `held`'s queue, then its end; a cancel closes its stream there, and the run never ends
        in the turn chain."""
        await ended(after, self._clock)
        failure = await run_into(self._brain, turn, put_event(held, self._clock))
        self._chain.ended(held.run)
        held.done = True
        held.queue.put_nowait(Ended(failure))

    async def _read(
        self, turn: TalkerTurn, held: HeldRun, *, fresh: bool = False, after: bool = False
    ) -> AsyncIterator[TalkerEvent]:
        """Read `held`'s run for the reply to `turn` (agent/team_reader.py), the ended runs whose
        words are owed before it first: `fresh`, a run this reply started; `after`, the waiting
        talker's reply; the reply ends with it."""
        tag = reply_language(turn, call=self._call.language, spoken=self._spoken)
        reading = Reading(
            clock=self._clock,
            timeout_s=self._timeout_s,
            call_id=self._call.call_id,
            holds=self.waiting is not None,
            cannot_say=self._cannot_say.get(tag, CANNOT_SAY_LINES["en"]),
            lines=self._speech(tag, self._register(turn)),
        )
        *owed, held = in_line(held)
        try:
            for run in owed:
                async for event in read(reading, turn, run, fresh=False, after=after, last=False):
                    yield event
            async for event in read(reading, turn, held, fresh=fresh, after=after, last=True):
                yield event
        except RunStalled:
            raise await self._timed_out(turn, held) from None

    def _speech(self, tag: LanguageTag, register: Register) -> TeamSpeech:
        """A reply's speech in `tag`, its Arabic numbers in the caller's `register`."""
        english = "en" in self._spoken
        return TeamSpeech(language=tag, arabic=self._arabic, english=english, register=register)

    def _register(self, turn: TalkerTurn) -> Register:
        """The register of the caller's Arabic over the call, `turn` included."""
        heard = [t.words for t in turn.conversation.turns if t.fate != "dropped" and t.words]
        return call_register((*heard, turn.words), self._words)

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

    async def _timed_out(self, turn: TalkerTurn, held: HeldRun) -> BrainTimeoutError:
        """The brain gave nothing for `timeout_s`: its run ended in the chain (the caller hears
        the error notice) and cancelled."""
        self._chain.ended(held.run)
        if held is self._held:
            self._held = None
            await dropped(held, self._clock)
        call_id, timeout_s = self._call.call_id, self._timeout_s
        _log.warning("brain_timed_out", call_id=call_id, turn_id=turn.turn_id, timeout_s=timeout_s)
        return BrainTimeoutError(f"the brain gave nothing for {timeout_s:g} s")

    def stopped(self) -> None:
        """A stop said alone, or the client's Stop: the next turn comes after a stop, and the
        words of the runs it cancelled join no later turn; under "talker", their run pending is
        cancelled and its words owed dropped."""
        self._chain.stopped()
        held, self._held = self._held, None
        if held is not None:
            held.before = None
            cancelled(held)

    def unplayed(self, clauses: Sequence[SpokenClause], *, cut: SpokenClause | None) -> None:
        """The session's word on the last reply, stopped or not: `clauses`, those of its clauses
        that did not play to their end, in order, `cut` the one cut as it played (the module's
        docstring); nothing under "lines"."""
        held = self._held
        if held is None or self.waiting is None:
            return
        owed = held.handed_back(clauses, cut)
        call_id = self._call.call_id
        if held.kept:
            _log.info("brain_words_returned", call_id=call_id, clauses=len(held.kept))
        if not owed:
            self._held = None

    async def aclose(self) -> None:
        """Ends the call's brain (the call ended), a run held cancelled first."""
        held, self._held = self._held, None
        if held is not None:
            await dropped(held, self._clock)
        await self._brain.aclose()


def team_talkers(
    agent: VoiceAgent,
    words: WordSettings | None = None,
    *,
    waiting: Callable[[TalkerCall, Clock], Talker] | None = None,
) -> Callable[[TalkerCall, Clock], Talker]:
    """The factory of each call's `TeamTalker` of `agent`, an agent with a brain, the caller's
    Arabic register read by `words` (the settings' `words`), with the call's waiting talker
    `waiting` builds, if given (agent/talker.py's `brain_talkers`)."""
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
        company = None if waiting is None else waiting(call, clock)
        return made(opened, call=call, clock=clock, waiting=company)

    return build
