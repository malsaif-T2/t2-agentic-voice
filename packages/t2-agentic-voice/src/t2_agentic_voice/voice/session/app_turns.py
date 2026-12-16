"""The turns an app starts in one call's session (plan 020), for voice/session/call.py: words typed
into the call, and the talker speaking up from its agent's board (`AppTurns`).

- **Asked** (`asked`). Each `AppTurnAsked` waits for its moment; a speak-up asked while one waits
  joins it, urgent once either is, and both hear the same end. A typed text never joins another.
- **Its moment** (`flush`, after each step of the session's). Both wait until every turn of the
  caller's has closed and been heard and no overlap is undecided (interrupter.py's `quiet`), so
  neither is ever said over the caller. Typed words wait for nothing else: they stop a reply in
  progress, as new words do. A speak-up waits besides until no reply is in progress, no read-back
  waits for its answer, no word held over a question is still to be answered
  (yes_over_question.py), and, unless `urgent`, `AFTER_QUESTION_S` after a reply that ended in a
  question, the caller's time to answer it. Typed words go first.
- **Its number.** The speech-to-text bridge numbers every turn, so it is asked for the next one
  (`OpenAppTurn`), and the turn begins at its `AppTurnOpened`. Refused (a turn of the caller's
  opened first), or given once the moment has passed (a turn closed meanwhile, its words still to
  come), the request waits again, and a number given is left unused: no turn ever has it.
- **Begun** (`begin`). From then it is a turn as any other (its log, its history, its reply, its
  stops), marked with its source in the records and never read as speech: no speech-to-text
  request, no speech times. A speak-up is the talker's `TalkerTurn(app=True)`, with no words and no
  caption. Typed words are heard words whose source is `typed`, captioned and answered as any
  words are, but they never answer a read-back: while one waits they decline it first, as a
  correction, so the yes rule never sees them (docs/SECURITY.md, invariant 1). They stop what is
  in progress, but never a confirmed action's outcome that has not sounded yet (`_outcome`): it
  is said once, and as over spoken words it plays and the answer follows it.
- **The caller first** (`opened`). A turn whose speech began before a speak-up's first sound drops
  that speak-up: their own turn reads the same board.
- **Its end** (`reply_ended`), told once its reply has ended, from what the caller heard of it
  (`end_of`). At the call's end a reply under way ends as the end cut it, and whatever still
  waits is dropped (`end`).
- **A read-back withdrawn** (`withdraw`), since a button settled its step: confirming ends with
  nothing declined, what was still playing of it stops, a chat model's word on an answer to it is
  no longer awaited, and its question holds no speak-up back.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final

from t2_agentic_voice.agent.language import script_words
from t2_agentic_voice.agent.talker import SpokenClause
from t2_agentic_voice.core.app_turns import DROPPED, AppTurnEnd, AppTurnSource
from t2_agentic_voice.core.events import ReplyId, TurnId
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.interruption_words import QUESTION_MARKS
from t2_agentic_voice.domain.ports.speech_to_text import Transcript
from t2_agentic_voice.voice.session.books import CallBooks
from t2_agentic_voice.voice.session.commands import OpenAppTurn
from t2_agentic_voice.voice.session.heard import heard_words
from t2_agentic_voice.voice.session.history import HeardReply
from t2_agentic_voice.voice.session.interrupter import Interrupter
from t2_agentic_voice.voice.session.io import CallSetup, Commands, Guarded
from t2_agentic_voice.voice.session.language_moves import follow
from t2_agentic_voice.voice.session.overlap_follow import Answer
from t2_agentic_voice.voice.session.playback import Reply
from t2_agentic_voice.voice.session.read_back import Confirming
from t2_agentic_voice.voice.session.report import TurnLog
from t2_agentic_voice.voice.session.session_events import (
    AppTurnAsked,
    AppTurnOpened,
    Transcribed,
    WithdrawAsked,
)
from t2_agentic_voice.voice.session.speaker import Speaker
from t2_agentic_voice.voice.session.talker_play import Talk
from t2_agentic_voice.voice.session.talking import Talking
from t2_agentic_voice.voice.session.turn_book import TurnBook

_log = get_logger(__name__)
# How long after a reply that ended in a question the talker speaks up at the earliest, unless
# urgent: the caller's time to think and begin an answer (the agent's value, from the live-call
# critique of 2026-12-16; the owner's ear decides).
AFTER_QUESTION_S: Final = 5.0


@dataclass(kw_only=True)
class _Request:
    """One turn asked for: its typed `words` (None to speak up), whether it is `urgent`, when it
    was first asked, and everyone who asked, told its end."""

    words: str | None
    urgent: bool
    at: float
    ended: list[Callable[[AppTurnEnd], None]]

    @property
    def source(self) -> AppTurnSource:
        return "app" if self.words is None else "typed"

    def tell(self, end: AppTurnEnd) -> None:
        for each in self.ended:
            each(end)


def end_of(reply: Reply, heard: HeardReply, talk: Talk | None) -> AppTurnEnd:
    """How the turn `reply` answered ended (core/app_turns.py's `AppTurnEnd`), from what the
    caller `heard` of it and the talker's run of it. Fixed phrases are no part of the reply's
    words: a progress line tells no news, and neither does the line that says it failed. A clause
    kept and never said counts as unheard, and so do one that played with no audio and one the
    output guard held back for good (`Talk.held_back`), since the news may have been in it; a reply
    with no words was heard not at all, never whole."""
    words = [
        (clause, said)
        for clause, said in zip(reply.clauses, heard.clauses, strict=True)
        if not clause.cached and not said.progress
    ]
    shares = [
        said.played_fraction if said.fate == "cut" or clause.audio_s > 0 else 0.0
        for clause, said in words
    ]
    pending = [] if talk is None else [event for event, _ in talk.pending]
    unsaid = sum(len(event.text) for event in pending if isinstance(event, SpokenClause))
    unsaid += 0 if talk is None else talk.held_back
    total = sum(len(said.text) for _, said in words) + unsaid
    played = sum(len(said.text) * share for (_, said), share in zip(words, shares, strict=True))
    voiceless = any(c.played and (c.cut_short or c.audio_s <= 0) for c, _ in words)
    text = " ".join(said.text for (_, said), share in zip(words, shares, strict=True) if share > 0)
    share = min(1.0, played / total) if total else 0.0
    if reply.failed or voiceless or (talk is not None and talk.told):
        return AppTurnEnd(how="failed", played=share, text=text)
    if reply.cut:
        began = any(said.fate != "unplayed" for _, said in words)
        return AppTurnEnd(how="cut", played=share, text=text) if began else DROPPED
    return AppTurnEnd(how="said", played=share, text=text) if words else AppTurnEnd(how="silent")


def _outcome(reply: Reply) -> bool:
    """Whether `reply` is a confirmed action's outcome (action_job.py: it answers no turn) with
    nothing of it heard yet."""
    return reply.kind == "answer" and reply.turn_id is None and reply.started_at is None


class AppTurns:
    """One call's turns the app starts (the module's docstring), numbered through `commands`,
    kept by `turns`, a typed one answered by `answer` (call.py's) and a speak-up by `talking`
    (None in an echo's call, which has none), a step due later run as `guarded` runs it, the
    session's `sync`; `over` says whether the call has ended or is ending."""

    def __init__(
        self,
        setup: CallSetup,
        commands: Commands,
        books: CallBooks,
        *,
        speaker: Speaker,
        turns: TurnBook,
        confirming: Confirming,
        interrupter: Interrupter,
        talking: Talking | None,
        answer: Answer,
        guarded: Guarded,
        sync: Callable[[], Awaitable[None]],
        over: Callable[[], bool],
    ) -> None:
        self._setup, self._commands, self._clock = setup, commands, setup.clock
        self._events, self._history = books.events, books.history
        self._speaker, self._turns, self._confirming = speaker, turns, confirming
        self._interrupter, self._talking, self._answer = interrupter, talking, answer
        self._guarded, self._sync, self._over = guarded, sync, over
        self._waiting: list[_Request] = []
        self._opening: _Request | None = None  # its number is asked of the bridge
        self._running: dict[TurnId, _Request] = {}
        self._settled: ReplyId | None = None  # the last reply when a read-back was withdrawn
        self._waking: asyncio.Task[None] | None = None

    def asked(self, event: AppTurnAsked) -> None:
        """The app asks for a turn: it waits for its moment, or joins the speak-up that does (the
        module's Asked); dropped at once in a call that is ending."""
        if self._over() or (event.words is None and self._talking is None):
            event.ended(DROPPED)
            return
        waiting = [*self._waiting, *([] if self._opening is None else [self._opening])]
        joined = next((r for r in waiting if r.words is None), None)
        if event.words is None and joined is not None:
            joined.urgent = joined.urgent or event.urgent
            joined.ended.append(event.ended)
            return
        self._waiting.append(
            _Request(words=event.words, urgent=event.urgent, at=event.at, ended=[event.ended])
        )

    async def flush(self, at: float) -> None:
        """After each step of the session's, at `at`: the number asked for of the next request
        whose moment it is (the module's Its moment), one at a time; every one dropped once the
        call is ending."""
        if self._over():
            self._drop()
            return
        if self._opening is not None:
            return
        for request in sorted(self._waiting, key=lambda each: each.words is None):  # typed first
            if self._now(request, at):
                self._waiting.remove(request)
                self._opening = request
                await self._commands.run(OpenAppTurn(source=request.source))
                return

    async def begin(self, event: AppTurnOpened) -> None:
        """The bridge numbered the turn asked for, or refused it: begun, or waiting again (the
        module's Its number)."""
        request, self._opening = self._opening, None
        if request is None:
            return
        if self._over():
            request.tell(DROPPED)
            return
        if event.turn_id is None or not self._now(request, event.at):
            self._waiting.insert(0, request)
            return
        self._running[event.turn_id] = request
        _log.info(
            "app_turn_began",
            call_id=self._setup.call_id,
            turn_id=event.turn_id,
            source=request.source,
        )
        if request.words is not None:
            await self._typed(event.turn_id, request.words, request.at, event.at)
        elif self._talking is not None:
            turn = self._turns.began(event.turn_id, source="app", at=event.at)
            await self._talking.speak_up(turn, event.at)

    async def _typed(self, turn_id: TurnId, words: str, asked_at: float, at: float) -> None:
        """Typed `words`, asked at `asked_at`, begin the turn `turn_id` at `at` (the module's
        Begun)."""
        arabic, latin = script_words(words)  # what was typed is certain, as words heard are not
        transcript = Transcript(text=words, language="ar" if arabic and not latin else None)
        event = Transcribed(
            turn_id=turn_id,
            at=at,
            audio_s=0.0,
            sent_at=None,
            transcript=transcript,
            source="typed",
        )
        heard = heard_words(event, speech_at=at)
        turn = self._turns.began(turn_id, source="typed", at=at, asked_at=asked_at, heard=heard)
        if self._confirming.active:  # before anything could take them as its answer
            self._confirming.decline(turn_id, "correction")
            if self._talking is not None:
                await self._talking.yes.asks.cancel()
        progress = self._speaker.playback.in_progress()
        if progress and not all(_outcome(reply) for reply in progress):
            turn.cut_reply = progress[-1].reply_id
            await self._speaker.stop(at, client=False)
            self._events.interrupted(progress[-1].turn_id, "new_words")
        self._interrupter.yes_over.heard(turn, heard, event, answered=True)
        await follow(self._setup, self._commands, turn, heard, event)
        await self._answer(turn, heard, event)
        if turn.reply_id is None and (request := self._running.pop(turn_id, None)) is not None:
            request.tell(AppTurnEnd(how="silent"))  # an echo with nothing to say back

    async def opened(self, turn: TurnLog, at: float) -> None:
        """The caller's `turn` opened: a speak-up it began before the first sound of is dropped
        (the module's The caller first)."""
        began = at if turn.speech_at is None else turn.speech_at
        for turn_id, request in list(self._running.items()):
            reply_id = self._turns.turn(turn_id).reply_id
            reply = None if reply_id is None else self._speaker.playback.reply(reply_id)
            if request.words is not None or reply is None or reply.ended_at is not None:
                continue
            if reply.started_at is not None and reply.started_at <= began:
                continue
            if reply.started_at is not None:  # they began first, heard late: some of it played
                turn.cut_reply = reply.reply_id
            await self._speaker.stop(at, client=False)
            self._events.interrupted(turn_id, "new_words")

    def reply_ended(self, reply: Reply) -> None:
        """`reply` ended, however: the turn of the app's it answered is told its end."""
        if reply.turn_id is None or reply.turn_id not in self._running:
            return
        request = self._running.pop(reply.turn_id)
        talk = None if self._talking is None else self._talking.talk(reply.turn_id)
        end = end_of(reply, self._history.reply(reply.reply_id), talk)
        _log.info(
            "app_turn_ended",
            call_id=self._setup.call_id,
            turn_id=reply.turn_id,
            how=end.how,
            played=round(end.played, 2),
        )
        request.tell(end)

    async def withdraw(self, event: WithdrawAsked) -> None:
        """The app withdraws the read-back that waits (the module's last point); whether one
        did."""
        replies = self._confirming.withdrawn()
        if replies is None:
            event.done(False)
            return
        _log.info("read_back_withdrawn", call_id=self._setup.call_id)
        if self._talking is not None:
            await self._talking.yes.asks.cancel()
        if any(reply.ended_at is None for reply in replies):
            await self._speaker.stop(event.at, client=False)
        self._settled = self._speaker.playback.next_id - 1
        event.done(True)

    def end(self) -> None:
        """The call ended: what still waits, or was never told, is dropped."""
        if self._waking is not None:
            self._waking.cancel()
            self._waking = None
        self._drop()
        running, self._running = list(self._running.values()), {}
        for request in running:
            request.tell(DROPPED)

    def _drop(self) -> None:
        waiting, self._waiting = self._waiting, []
        for request in waiting:
            request.tell(DROPPED)

    def _now(self, request: _Request, at: float) -> bool:
        """Whether `request` may begin at `at` (the module's Its moment); a speak-up that waits
        out a question's quiet is looked at again once it has passed."""
        if not self._interrupter.quiet:
            return False
        if request.words is not None:
            return True
        if self._confirming.active or self._speaker.playback.in_progress():
            return False
        if self._interrupter.yes_over.holding:
            return False
        due = None if request.urgent else self._answer_time()
        if due is None or at >= due:
            return True
        if self._waking is None:
            self._waking = asyncio.create_task(self._woken(due - at), name="app-turn-due")
        return False

    def _answer_time(self) -> float | None:
        """When the caller's time to answer the last reply they heard is over, when it ended in a
        question not withdrawn since; None for any other."""
        last = self._history.last_reply()
        if last is None or (self._settled is not None and last.reply_id <= self._settled):
            return None
        heard = [c.text for c in last.clauses if c.fate != "unplayed" and not c.progress]
        reply = self._speaker.playback.reply(last.reply_id)
        if reply is None or reply.ended_at is None or not heard:
            return None
        asked = heard[-1].rstrip().endswith(QUESTION_MARKS)
        return reply.ended_at + AFTER_QUESTION_S if asked else None

    async def _woken(self, wait: float) -> None:
        await self._clock.sleep(wait)
        self._waking = None
        await self._guarded("app_turn_due", self._sync)
