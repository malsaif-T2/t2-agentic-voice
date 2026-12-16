"""How each of the talker's events plays, for voice/session/talking.py, which keeps each reply
of the talker's as a `Talk` (each reply's run is talk_runner.py's `TalkRunner`).

- **Each event** (`TalkPlayer.play`): the events, and what each does, are talking.py's module
  docstring's "Its events, in order". A reply that fails is told so once at most (`tell`): the
  `error` notice when none of it was said, else `cut_off` after a beat. For an agent with a
  brain (D-153) it is always the `error` notice, after a beat when some was said, since their
  run cannot be said again from its start; and a reply of theirs that ends having said nothing
  is silent (the owner, 2026-12-03: "Nothing", never the `error` notice). An action's read-back
  (`ReadBackRequested`) starts confirming as it plays, never as it is written, so an early start
  or a kept reply let go before then leaves nothing (read_back.py); it counts as said, so no
  `error` notice follows a reply that only read back. What the stray-script filter took out of a
  model request's answer (`ModelReplied`'s count and labels) is added to its turn's log, for the
  turn's span, and logged by its count and labels alone. Whether the turn's first model request
  went out on a kept-alive connection (`ModelReplied.warm_connection`) is kept on its turn's log,
  for its record in the call's report and its span, and so is each tag a clause of it is said in,
  each once (`spoken_languages`), for its record. A progress line with several wordings
  (`Language.progress`) is said in one of them, never the one the call said last for its key;
  the model's own line, in its place (`own`, talker_progress.py), with the take made for it.
- **Tool calls of a reply let go** (`dropped`, `outlived`): a reply opened, then kept behind a
  newer turn whose words stopped it, still tells the tool calls it kept, begun or ended, in order
  and with its own turn's id, as it is let go; and the end of a tool call that outlived its reply
  (a `finish` tool's) is told as it comes, once its start was, else kept with what the reply
  kept, so a start is always told before its end.
"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass, field

from t2_agentic_voice.agent.talker import (
    ClauseBlocked,
    LanguageMoved,
    ModelReplied,
    ModelRequested,
    ProgressDue,
    ReadBackRequested,
    ReplyDone,
    ShownCard,
    SpokenClause,
    TalkerEvent,
    ToolBegan,
    ToolEnded,
)
from t2_agentic_voice.core.events import GuardBlocked, ToolFinished, ToolStarted, TurnId
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.tracing_tts import CallTrace
from t2_agentic_voice.domain.declared_phrases import wordings
from t2_agentic_voice.domain.text.scripts import MAX_LABELS
from t2_agentic_voice.voice.protocol import ClauseIndex
from t2_agentic_voice.voice.session.io import CallSetup
from t2_agentic_voice.voice.session.language_moves import tool_moved
from t2_agentic_voice.voice.session.open_reply import OpenReply, language_of
from t2_agentic_voice.voice.session.own_line import MadeLine
from t2_agentic_voice.voice.session.read_back import Confirming
from t2_agentic_voice.voice.session.report import TurnLog
from t2_agentic_voice.voice.session.scope import CancelScope
from t2_agentic_voice.voice.session.turn_book import TurnBook
from t2_agentic_voice.voice.session.usage import Usage

_log = get_logger(__name__)


@dataclass(kw_only=True)
class Talk:
    """One reply of the talker's as the session plays it: the turn and words it answers, its
    scope, its reply once opened (None while the early start holds it), the newer turns it is
    kept behind (`kept_for`: talking.py's kept reply), what was given while held or kept
    (`pending`), whether the talker's stream ended and how (`written`, `failure`), the clauses
    said, whether the guard's line was said, when its last model request went, whether the
    early start began it (`early`), the language it is said in (its last clause's, else its
    turn's), the wait for its progress line (`waiting`: talking.py's progress line), and, for a
    brain's reply, each clause the talker gave (`spoken`) and the indexes the voice was asked for
    of each played (`asked`, by the clause's id; unplayed.py). `app` marks the talker speaking up
    (app_turns.py), which no one asked anything of, and `held_back` counts the characters the
    output guard held back for good, which an app's turn tells as not heard."""

    turn_id: TurnId
    words: str
    scope: CancelScope
    early: bool = False
    reply: OpenReply | None = None
    kept_for: set[TurnId] = field(default_factory=set)
    pending: list[tuple[TalkerEvent, float]] = field(default_factory=list)
    written: bool = False
    failure: Exception | None = None
    said: int = 0
    told: bool = False
    request_at: float | None = None
    language: LanguageTag | None = None
    waiting: asyncio.Task[None] | None = None
    spoken: list[SpokenClause] = field(default_factory=list)
    asked: dict[int, tuple[ClauseIndex, ...]] = field(default_factory=dict)
    app: bool = False
    held_back: int = 0

    @property
    def held(self) -> bool:
        """Whether what its talker gives is kept, not played: its reply not yet opened (the
        early start's hold), or kept behind a newer turn."""
        return self.reply is None or bool(self.kept_for)


class TalkPlayer:
    """Plays the talker's events of one call (`setup`), its model requests counted in `usage`,
    its first token timed on the turns `turns` keeps, its tool calls traced on `trace`, and its
    actions' read-backs said in the call's `confirming` state."""

    def __init__(
        self,
        setup: CallSetup,
        usage: Usage,
        turns: TurnBook,
        trace: CallTrace,
        confirming: Confirming,
    ) -> None:
        self._setup, self._usage, self._turns, self._trace = setup, usage, turns, trace
        self._confirming = confirming
        self._arguments: dict[str, str] = {}  # each tool call's under way, for its end's event
        self._last_line: dict[str, str] = {}  # the wording of each progress line said last

    async def tell(self, talk: Talk, reply: OpenReply, at: float) -> None:
        """The caller told the reply failed, once a reply, in its language (its last clause's,
        else its turn's); but a speak-up that had said nothing fails in silence, marked told all
        the same, since the app that asked for it is told (app_turns.py)."""
        await self._told(talk, reply, talk.language or self._setup.language.tag, at)

    async def _told(self, talk: Talk, reply: OpenReply, tag: LanguageTag, at: float) -> None:
        if not talk.told:
            talk.told = True
            if talk.app and not talk.said:
                return
            language = language_of(self._setup, tag)
            cut = talk.said and self._setup.agent.brain is None  # a brain's: always `error`
            line = language.notices["cut_off" if cut else "error"]
            await reply.add_phrase(line, language=language.tag, at=at, beat_before=talk.said > 0)

    async def play(self, talk: Talk, event: TalkerEvent, at: float) -> None:
        """Play one of the talker's events in `talk`'s reply, given at `at` (talking.py's
        list); nothing while its reply is not open."""
        reply, turn_id = talk.reply, talk.turn_id
        if reply is None:
            return
        wall = self._setup.clock.wall()
        call_id, emit = self._setup.call_id, self._setup.emit
        match event:
            case SpokenClause(text=text, language=tag, caller_register=register):
                talk.said, talk.language = talk.said + 1, tag
                log = self._turns.turn(turn_id)
                if tag not in log.spoken_languages:  # for its record in the call's report
                    log.spoken_languages = (*log.spoken_languages, tag)
                indexes = await reply.add_clause(text, language=tag, at=at, register=register)
                talk.asked[id(event)] = indexes
            case ShownCard(card=card):
                await reply.card(card)
            case ToolBegan():
                self._began(turn_id, event)
            case ToolEnded():
                self._finished(turn_id, event)
            case ProgressDue(key=key, language=tag):
                progress = language_of(self._setup, tag).progress.get(key)
                if progress is not None:
                    line = self._wording(key, wordings(progress))
                    await reply.add_phrase(line, language=tag, at=at, progress=True)
            case ClauseBlocked(text=text, language=tag, reason=reason, sent_again=again):
                emit(GuardBlocked(call_id=call_id, turn_id=turn_id, at=wall, reason=reason))
                if not again:  # its request sent once more answers in its place
                    talk.held_back += len(text)
                    await self._told(talk, reply, tag, at)
            case LanguageMoved(language=tag):
                moved = tool_moved(self._setup, tag, turn_id)
                talk.language = tag if moved is not None else talk.language
            case ReadBackRequested(plan=plan):  # its lines are templates: said, never guarded
                talk.said, talk.language = talk.said + 1, plan.language
                await self._confirming.read(reply, plan, at)
            case ModelRequested(model=model):
                self._usage.chat_requested(model)
                talk.request_at = at
            case ModelReplied(model=model, usage=usage, first_token_s=first):
                self._usage.chat_replied(model, usage)
                log = self._turns.turn(turn_id)
                asked = talk.request_at
                if log.first_token_at is None and first is not None and asked is not None:
                    log.first_token_at = asked + first
                if log.warm_connection is None:  # one chat model a call: its first that says
                    log.warm_connection = event.warm_connection
                self._stray(log, event)
            case ReplyDone():
                silent = self._setup.agent.brain is not None or talk.app  # D-153; nothing to tell
                if not talk.said and not silent:  # an empty answer, or one cut before a word
                    await self.tell(talk, reply, at)
                await reply.finish(at)

    async def own(self, talk: Talk, line: MadeLine, tag: LanguageTag, at: float) -> None:
        """The model's own progress line, `line`, said in `tag`'s voice in `talk`'s reply at
        `at`, in place of the stock line (talker_progress.py); nothing while its reply is not
        open."""
        if talk.reply is not None:
            await talk.reply.add_take(line, language=tag, at=at)

    def dropped(self, talk: Talk) -> None:
        """`talk` let go, its reply opened: the tool calls it kept, begun or ended, told in order
        (the module's tool calls of a reply let go); nothing else of what it kept plays."""
        if talk.reply is None:
            return
        for event, _ in talk.pending:
            if isinstance(event, ToolBegan):
                self._began(talk.turn_id, event)
            elif isinstance(event, ToolEnded):
                self._finished(talk.turn_id, event)

    def outlived(self, talk: Talk, ended: ToolEnded) -> None:
        """A tool call of `talk`'s that outlived its reply ended: told at once once its start
        was, else kept with what `talk` kept (the module's tool calls of a reply let go)."""
        if ended.call_id in self._arguments:
            self._finished(talk.turn_id, ended)
        else:
            talk.pending.append((ended, self._setup.clock.now()))

    def _began(self, turn_id: TurnId, began: ToolBegan) -> None:
        """A tool call of the turn `turn_id` began: its span opened, `ToolStarted` emitted."""
        tool_call, tool, arguments = began.call_id, began.tool, began.arguments
        self._trace.tool_began(turn_id, tool_call, tool=tool, arguments=arguments)
        self._arguments[tool_call] = arguments
        started = ToolStarted(
            call_id=self._setup.call_id,
            turn_id=turn_id,
            at=self._setup.clock.wall(),
            tool=tool,
            tool_call_id=tool_call,
            arguments=arguments,
        )
        self._setup.emit(started)

    def _finished(self, turn_id: TurnId, ended: ToolEnded) -> None:
        """A tool call of the turn `turn_id` ended: its span ended, `ToolFinished` emitted."""
        tool_call, ok, failure, result = ended.call_id, ended.ok, ended.failure, ended.result
        self._trace.tool_ended(tool_call, ok=ok, failure=failure, result=result)
        finished = ToolFinished(
            call_id=self._setup.call_id,
            turn_id=turn_id,
            at=self._setup.clock.wall(),
            tool=ended.tool,
            tool_call_id=tool_call,
            arguments=self._arguments.pop(tool_call, ""),
            ok=ok,
            ms=ended.ms,
            result=result,
            failure=failure,
        )
        self._setup.emit(finished)

    def _wording(self, key: str, said: tuple[str, ...]) -> str:
        """One of the wordings `said` of the progress line `key`, at random, but never the one
        the call said last for it while it has another."""
        fresh = [each for each in said if each != self._last_line.get(key)] or list(said)
        line = self._last_line[key] = secrets.choice(fresh)
        return line

    def _stray(self, log: TurnLog, replied: ModelReplied) -> None:
        """What the stray-script filter took out of a model request's answer, added to its
        turn's log and logged by its count and labels alone, never a character or a word."""
        if not replied.stray_characters:
            return
        log.stray_characters += replied.stray_characters
        labels = sorted({*log.stray_scripts, *replied.stray_scripts})
        log.stray_scripts = tuple(labels[:MAX_LABELS])
        _log.info(
            "talker_stray_script_removed",
            call_id=self._setup.call_id,
            turn_id=log.turn_id,
            characters=replied.stray_characters,
            scripts=replied.stray_scripts,
        )
