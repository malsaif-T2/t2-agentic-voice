"""A tool's progress line with a time set (talking.py's **the progress line**; plan 006, Q27), for
voice/session/talking.py: a `ProgressDue` with an `after_s` waits, in the reply's scope, until
that long after the caller stopped speaking, and is said then only if no clause has been asked of
the voice by then and no notice took its place; a line due while the reply is kept (a listening
sound's turn behind it, plan 017) waits in it and is said as it is let out, still only if no
answer is given behind it, and goes with it when the reply is cancelled; past that time it is said
at once, and once a clause was asked for never, nor when its answer is already given behind it
(a clause or a read-back the early start's hold or a kept reply kept after it, now let out:
the answer then plays at once, not behind the line). Apart from talking.py so each stays within
the size a module may have (ARCH-SIZE).

**The model's own line** (`session.model_progress_line`; a `ProgressDue` whose `line` the guard
passed, agent/tool_line.py): its take is asked for as the line comes, as the tool call lands, in
the reply's scope (own_line.py; the clause cache serves a line said before), and the line is said
at its time, as the stock line would be, once its take is ready: at its time when it is, else as
it comes within `session.model_progress_grace_ms` of the moment it could first be said (its
time, or the call's landing when later). A take not ready by then, or none (a request that
failed), says the stock line in its place, logged by why alone (`progress_own_line_missed`), and
as for the stock line, nothing is said once a clause was asked for or the answer waits behind
it. A take that came is counted in the call's usage: a cache hit as it plays, else its request
as it came. With no `speech` in the call's setup every line is the stock one.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from functools import partial

from t2_agentic_voice.agent.talker import (
    ProgressDue,
    ReadBackRequested,
    SpokenClause,
    TalkerEvent,
)
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.voice.session.io import CallSetup, Guarded, LineSpeech
from t2_agentic_voice.voice.session.open_reply import speech_of
from t2_agentic_voice.voice.session.own_line import MadeLine
from t2_agentic_voice.voice.session.talker_play import Talk, TalkPlayer
from t2_agentic_voice.voice.session.turn_book import TurnBook
from t2_agentic_voice.voice.session.usage import Usage

_log = get_logger(__name__)


class ProgressLines:
    """One call's progress lines with a time set, timed from the turns `turns` keeps on the
    call's clock, each said late by `player` as a step `guarded` runs, the client's state then
    brought up to date by `sync`; the model's own lines' takes counted in `usage`."""

    def __init__(
        self,
        setup: CallSetup,
        turns: TurnBook,
        player: TalkPlayer,
        *,
        guarded: Guarded,
        sync: Callable[[], Awaitable[None]],
        usage: Usage | None = None,
    ) -> None:
        self._setup, self._clock, self._turns, self._player = setup, setup.clock, turns, player
        self._guarded, self._sync, self._usage = guarded, sync, usage
        session = setup.settings.session
        self._speech = setup.speech if session.model_progress_line else None
        self._grace_s = session.model_progress_grace_ms / 1000

    def now(self, talk: Talk, event: TalkerEvent) -> bool:
        """Whether `event` plays now: any but a progress line with a time set, which is said
        now only past its time with no answer begun or given behind it; before its time it
        waits, as the model's own line always does (the module's docstring)."""
        if isinstance(event, ProgressDue) and event.line and self._speech is not None:
            self._own(talk, event, self._speech)
            return False
        if not isinstance(event, ProgressDue) or event.after_s <= 0:
            return True
        if talk.said or talk.told or _answer_behind(talk):
            return False
        now = self._clock.now()
        spoken = self._turns.turn(talk.turn_id).spoken_at
        left = (now if spoken is None else spoken) + event.after_s - now
        if left <= 0:
            return True
        talk.waiting = talk.scope.start(
            self._at(talk, event, left), name=f"progress-{talk.turn_id}"
        )
        return False

    async def _at(self, talk: Talk, event: ProgressDue, left: float) -> None:
        """Say `event`'s line in `left` seconds, as a step of the session's, if it is still
        wanted (the module's docstring)."""
        await self._clock.sleep(left)
        await self._guarded("talker_event", partial(self._said_late, talk, event))

    async def _said_late(
        self, talk: Talk, event: ProgressDue, made: MadeLine | None = None
    ) -> None:
        if talk.said or talk.told:
            return
        if talk.held:  # kept behind a newer turn: said as the reply is let out, if still due
            talk.pending.append((event, self._clock.now()))
            return
        if made is None:
            await self._player.play(talk, event, self._clock.now())
        else:
            await self._player.own(talk, made, event.language, self._clock.now())
        await self._sync()

    def _own(self, talk: Talk, event: ProgressDue, speech: LineSpeech) -> None:
        """The model's own line of `event`: its take asked for now, the line waiting for its
        time and its take (the module's docstring); nothing once the answer began or waits."""
        if talk.said or talk.told or _answer_behind(talk):
            return
        now = self._clock.now()
        spoken = self._turns.turn(talk.turn_id).spoken_at
        due = max(now, (now if spoken is None else spoken) + event.after_s)
        name = f"progress-{talk.turn_id}"
        take = talk.scope.start(self._take(event, speech), name=f"{name}-take")
        talk.waiting = talk.scope.start(self._own_at(talk, event, take, due), name=name)

    async def _take(self, event: ProgressDue, speech: LineSpeech) -> MadeLine | None:
        """`event`'s own line with its take, None when its words ask more than one request or
        no take came; a take requested counted in the call's usage as it came."""
        requests = speech_of(self._setup, event.line or "", event.language)
        if len(requests) != 1:
            return None
        sent, caption = requests[0]
        take = await speech.take(sent, language=event.language)
        if take is None:
            return None
        if not take.held and self._usage is not None:
            self._usage.synthesizing(event.language, len(sent))
        return MadeLine(sent=sent, caption=caption, take=take)

    async def _own_at(
        self, talk: Talk, event: ProgressDue, take: asyncio.Task[MadeLine | None], due: float
    ) -> None:
        """At `due`, `event`'s own line once its `take` is ready within the grace, else its
        stock line, as a step of the session's, if a line is still wanted."""
        left = due - self._clock.now()
        if left > 0:
            await self._clock.sleep(left)
        if not take.done():
            grace = asyncio.ensure_future(self._clock.sleep(self._grace_s))
            try:
                await asyncio.wait({take, grace}, return_when=asyncio.FIRST_COMPLETED)
            finally:
                grace.cancel()
        ready = take.done() and not take.cancelled() and take.exception() is None
        made = take.result() if ready else None
        if made is None:
            why = "late" if not take.done() else "no_take"
            ids = {"call_id": self._setup.call_id, "turn_id": talk.turn_id}
            _log.info("progress_own_line_missed", **ids, tool=event.tool, reason=why)
        await self._guarded("talker_event", partial(self._said_late, talk, event, made))


def _answer_behind(talk: Talk) -> bool:
    """Whether `talk` already holds its answer behind the line: a clause or a read-back kept
    after it, still to be let out (the line is taken from `pending` before it plays)."""
    return any(isinstance(event, SpokenClause | ReadBackRequested) for event, _ in talk.pending)
