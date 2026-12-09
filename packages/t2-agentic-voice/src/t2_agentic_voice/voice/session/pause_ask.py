"""The second look at a pause Smart Turn called unfinished (`turns.second_look`, plan 018's Fix 2,
D-159), for call.py: `PauseAsks`.

**When.** The Pipecat side hands `PauseWords` `turns.second_look_ms` after the speech detector
heard a pause begin that Smart Turn then called unfinished, once the request sent at that stop
has answered (voice/stt_look.py). The look reads them unless the call has ended or is ending,
the turn has closed, is an overlap or was dropped, or a read-back awaits its answer, whose wait is
D-119's (`excluded`, kept waiting).

**The ways**, each look logged once (`second_look`, its `way`):
- `failed`: the request failed, or the model's did or ran out of time: the silence limit stays.
- `empty`: the words are text from silence (domain/silence.py's `from_silence`, D-063, with the
  call's filter settings; words with no letter always): the turn ends now (`EndPause`), its close
  then heard as nothing, as any turn heard as nothing is.
- `list`: domain/pause_words.py's lists call the words complete: the turn ends now.
- `model`: the lists leave them, and the call has a chat model (`CallSetup.overlap_model`, the
  overlap's path): domain/pause_check.py's request, the end of the agent's last line the caller
  heard (history.py) and the words, within its `TIMEOUT_S` on the call's clock (model_word.py),
  in a cancel scope of its own, its answer landing as a step of the session's (`guarded`), so no
  other step waits on the model; `complete` ends the turn while it is still open, no read-back
  awaits an answer and the call goes on.
- `kept`: anything else (the lists or the model say open, no model, or `excluded`): the silence
  limit stays, as for every unfinished pause before.

`EndPause` asks; the Pipecat side ends the turn only while it is still at that pause with no
speech since (its own line, `second_look_end`), so new speech always wins. The turn's close
cancels its request in flight (`closed`, logged `second_look_dropped`), and so does the call's end
(`end`). Each line holds the call, the turn, the way, whether it asked to end the turn
(`end_asked`, never whether it ended), and its times: `look_ms` from the detector's stop to the
verdict, `words_late_ms` from the look's due time to the words in hand, `model_ms` the model's
time; the words only at DEBUG under `logging.content`, which only `dev` allows (docs/SECURITY.md,
invariant 8). The recording, when kept, has a line of each, with no words, and, for a look that
asked to end the turn, a `second_look_end` line once its outcome is known: `ended` when the turn
then closed at that pause (its close's speech end is the look's stop, as the offline arm reads
it), not when it closed elsewhere or paused again first, the caller having gone on.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Final, Literal

from t2_agentic_voice.core.events import TurnId
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.pause_check import TIMEOUT_S, pause_check_answer, pause_check_request
from t2_agentic_voice.domain.pause_words import pause_verdict
from t2_agentic_voice.domain.ports.chat_model import ChatRequest
from t2_agentic_voice.domain.silence import CAPTIONS, from_silence
from t2_agentic_voice.voice.session.books import CallBooks
from t2_agentic_voice.voice.session.commands import EndPause
from t2_agentic_voice.voice.session.io import CallSetup, Commands, Guarded
from t2_agentic_voice.voice.session.model_word import NoWord, model_word
from t2_agentic_voice.voice.session.read_back import Confirming
from t2_agentic_voice.voice.session.scope import CancelScope
from t2_agentic_voice.voice.session.session_events import PauseWords, TurnClosed
from t2_agentic_voice.voice.session.turn_book import TurnBook

_log = get_logger(__name__)
# How a look decided (the module's docstring).
Way = Literal["list", "model", "empty", "kept", "failed"]
_STEP: Final = "pause_model"


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


@dataclass(frozen=True, kw_only=True)
class _Ask:
    """One request in flight: the look it answers, its words, when it went, and its scope."""

    look: PauseWords
    words: str
    sent_at: float
    scope: CancelScope


class PauseAsks:
    """One call's second looks (the module's docstring): each `look` read by the lists, then the
    model in a scope of its own, its answer landed as a step `guarded` runs; `EndPause` given to
    `commands`; `turns` and `confirming` say whether a turn may still end, `over` whether the
    call has ended or is ending."""

    def __init__(
        self,
        setup: CallSetup,
        books: CallBooks,
        commands: Commands,
        *,
        turns: TurnBook,
        confirming: Confirming,
        over: Callable[[], bool],
        guarded: Guarded,
    ) -> None:
        self._setup, self._books, self._commands = setup, books, commands
        self._turns, self._confirming, self._over, self._guarded = turns, confirming, over, guarded
        stt = setup.settings.stt
        self._no_speech_max = stt.no_speech_max
        self._captions = CAPTIONS if stt.caption_filter else ()
        self._content = setup.settings.logging.content
        self._asks: dict[TurnId, _Ask] = {}
        self._ending: dict[TurnId, float] = {}  # an end asked for, by turn: its pause's stop

    def _open(self, turn_id: TurnId) -> bool:
        """Whether the turn may still end at its pause: the call goes on, the turn is open, no
        overlap and not dropped, and no read-back awaits its answer."""
        turn = self._turns.turn(turn_id)
        excluded = turn.closed or turn.overlap or turn.dropped or self._confirming.active
        return not (self._over() or excluded)

    async def look(self, event: PauseWords) -> None:
        """The words of the pause `event` tells of, read (the module's docstring)."""
        self._came(event.turn_id, event.at, closed_at=None)  # paused again: an end asked missed
        if not self._open(event.turn_id):
            self._told(event, "kept", "", by="excluded")
            return
        transcript = event.words.transcript
        if transcript is None:
            self._told(event, "failed", "", failure=event.words.failure or "no_audio")
            return
        text = transcript.text.strip()
        silent = from_silence(
            text,
            transcript.no_speech_prob,
            no_speech_max=self._no_speech_max,
            captions=self._captions,
        )
        if silent:
            await self._end(event, "empty", text)
            return
        verdict = pause_verdict(text)
        if verdict == "complete":
            await self._end(event, "list", text)
        elif verdict == "open":
            self._told(event, "kept", text, by="list")
        elif self._setup.overlap_model is None:
            self._told(event, "kept", text, by="no_model")
        else:
            self._ask(event, text)

    async def closed(self, event: TurnClosed) -> None:
        """The turn closed (`event`): whether at the pause a look asked to end it at, and its
        request in flight cancelled, deciding nothing."""
        turn_id = event.turn_id
        self._came(turn_id, event.at, closed_at=event.speech_ended_at)
        ask = self._asks.pop(turn_id, None)
        if ask is not None:
            await ask.scope.cancel()
            _log.info("second_look_dropped", call_id=self._setup.call_id, turn_id=turn_id)

    async def end(self) -> None:
        """The call ended: every request in flight cancelled."""
        asks = list(self._asks.values())
        self._asks.clear()
        self._ending.clear()  # no close came: none ended
        for ask in asks:
            await ask.scope.cancel()

    def _came(self, turn_id: TurnId, at: float, *, closed_at: float | None) -> None:
        """Whether the end a look asked for the turn came, now that it is known: the turn
        closed at that pause, its speech ending at the look's stop (`closed_at`); the
        recording's `second_look_end` (the module's docstring)."""
        stopped_at = self._ending.pop(turn_id, None)
        if stopped_at is not None:
            ended = closed_at == stopped_at
            self._books.recorder.line(at, "second_look_end", turn_id=turn_id, ended=ended)

    def _ask(self, look: PauseWords, text: str) -> None:
        last = self._books.history.last_reply()
        request = pause_check_request("" if last is None else last.text, text)
        turn_id, clock = look.turn_id, self._setup.clock
        scope = CancelScope(name=f"pause-check-{turn_id}", clock=clock)
        ask = _Ask(look=look, words=text, sent_at=clock.now(), scope=scope)
        self._asks[turn_id] = ask
        scope.start(self._run(ask, request), name=f"pause-check-ask-{turn_id}")

    async def _run(self, ask: _Ask, request: ChatRequest) -> None:
        """The request, within its timeout on the call's clock, then its answer landed as a
        step of the session's; a cancel stops both."""
        outcome = await model_word(
            self._setup,
            self._books.usage,
            request,
            pause_check_answer,
            scope=ask.scope,
            timeout_s=TIMEOUT_S,
            name="pause-check",
            turn_id=ask.look.turn_id,
            failed_line="pause_model_failed",
        )
        await self._guarded(_STEP, partial(self._landed, ask, outcome))

    async def _landed(self, ask: _Ask, outcome: Literal["complete", "open"] | NoWord) -> None:
        """The model's answer, as a step of the session's: the turn ended on `complete` while
        it may still end; nothing when a cancel took it first."""
        look = ask.look
        if self._asks.get(look.turn_id) is not ask:
            return
        del self._asks[look.turn_id]
        model_ms = _ms(self._setup.clock.now() - ask.sent_at)
        if outcome == "failed" or outcome == "timeout":
            self._told(look, "failed", ask.words, failure=outcome, model_ms=model_ms)
        elif outcome == "complete" and self._open(look.turn_id):
            await self._end(look, "model", ask.words, model_ms=model_ms)
        else:
            by = "model" if outcome == "open" else "excluded"
            self._told(look, "kept", ask.words, by=by, model_ms=model_ms)

    async def _end(self, look: PauseWords, way: Way, text: str, **extra: str | int) -> None:
        """Ask the Pipecat side to end the turn now, at its pause (`EndPause`); whether it ended
        is told once known (`_came`)."""
        self._told(look, way, text, end_asked=True, **extra)
        self._ending[look.turn_id] = look.stopped_at
        await self._commands.run(EndPause(turn_id=look.turn_id, stopped_at=look.stopped_at))

    def _told(
        self, look: PauseWords, way: Way, text: str, *, end_asked: bool = False, **extra: str | int
    ) -> None:
        """The look's line, its words at DEBUG only under `logging.content`, and the
        recording's line, with no words."""
        now, call_id, turn_id = self._setup.clock.now(), self._setup.call_id, look.turn_id
        look_ms, late_ms = _ms(now - look.stopped_at), _ms(look.at - look.due_at)
        _log.info(
            "second_look",
            call_id=call_id,
            turn_id=turn_id,
            way=way,
            end_asked=end_asked,
            look_ms=look_ms,
            words_late_ms=late_ms,
            **extra,
        )
        if self._content and text:
            _log.debug("second_look_words", call_id=call_id, turn_id=turn_id, words=text)
        self._books.recorder.line(now, "second_look", turn_id=turn_id, way=way, end_asked=end_asked)
