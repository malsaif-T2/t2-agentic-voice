"""The app's side of a `TextCall` (testing/text_call.py; plan 020): what the app that serves a call
does through its `LiveCall`, done in text (`AppSide`, the base of `TextCall`), by the session's own
events, so what begins, waits or is dropped is the session's own word. Each returns once the
session has answered, the clock moved as far as that takes.

The board's notes are kept as they are read (`noted`), since the output guard takes their figures as
evidence, and so do the call's checks (testing/text_checks.py).
"""

from __future__ import annotations

import dataclasses
import inspect
from collections.abc import Callable

from t2_agentic_voice.core.app_turns import AppTurnEnd
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.errors import InvalidRequestError
from t2_agentic_voice.core.events import AppTurnBegan, Event, UserTurnEnded
from t2_agentic_voice.domain.board import BoardContext
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.testing.text_reads import TextReads, TurnSaid
from t2_agentic_voice.testing.text_side import TextDriver, TextSide
from t2_agentic_voice.testing.text_turn import TextTurn
from t2_agentic_voice.voice.session.call import CallSession
from t2_agentic_voice.voice.session.session_events import AppTurnAsked, WithdrawAsked


def noted(agent: VoiceAgent, notes: list[str]) -> VoiceAgent:
    """`agent` with each note its board gives kept in `notes`; `agent` itself with no board."""
    board = agent.board
    if board is None:
        return agent

    async def kept(ctx: BoardContext) -> str | None:
        found = board(ctx)
        note = await found if inspect.isawaitable(found) else found
        if note:
            notes.append(note)
        return note

    return agent.model_copy(update={"board": kept})


class AppSide:
    """What the app does in a text call (the module's docstring): the base of `TextCall`, which
    gives the call's parts."""

    agent: VoiceAgent
    _said: dict[int, TurnSaid]
    _app_turns: list[int]
    _emitted: list[Event]
    _time: Clock
    _parts: Callable[[], tuple[TextSide, CallSession]]
    _drive: Callable[[], TextDriver]
    _failed: Callable[[], None]
    _reads: Callable[[], TextReads]

    async def speak_up(self, *, urgent: bool = False) -> AppTurnEnd:
        """The app has the talker speak up from its agent's board, as `LiveCall.speak_up` does;
        returns once that turn has ended, with how, the clock moved as far as that takes."""
        if self.agent.board is None:
            raise InvalidRequestError("The agent has no board. FIX: VoiceAgent(board=...).")
        return await self._asked(None, urgent=urgent)

    async def typed(self, text: str) -> AppTurnEnd:
        """The caller types `text` into the call, as `LiveCall.typed` hands it; returns once the
        reply to it has ended, with how, the clock moved as far as that takes."""
        return await self._asked(text.strip(), urgent=False)

    async def withdraw(self) -> bool:
        """The app withdraws the read-back that waits for its yes, as `LiveCall.withdraw` does;
        whether one waited."""
        side, _ = self._parts()
        waited: list[bool] = []
        side.hand(WithdrawAsked(at=self._time.now(), done=waited.append))
        await self._drive().until(lambda: bool(waited), "the withdrawal was never answered")
        self._failed()
        return waited[0]

    @property
    def app_turns(self) -> tuple[TextTurn, ...]:
        """The turns the app began so far, typed or spoken up, in order, each read as the
        caller's are."""
        return tuple(TextTurn(self._reads(), turn_id) for turn_id in self._app_turns)

    async def _asked(self, words: str | None, *, urgent: bool) -> AppTurnEnd:
        side, _ = self._parts()
        ends: list[AppTurnEnd] = []
        now = self._time.now()
        side.hand(AppTurnAsked(at=now, words=words, urgent=urgent, ended=ends.append))
        await self._drive().until(lambda: bool(ends), "the app's turn never ended")
        self._failed()
        return ends[0]

    def _emit(self, event: Event) -> None:
        """Keep a public event of the call's, and a turn the app began as one of its turns."""
        self._emitted.append(event)
        if isinstance(event, AppTurnBegan):
            _, session = self._parts()
            now, first = self._time.now(), session.playback.next_id
            self._app_turns.append(event.turn_id)
            self._said[event.turn_id] = TurnSaid(
                turn_id=event.turn_id, text="", handed_at=now, spoke_at=now, first_reply=first
            )
        elif isinstance(event, UserTurnEnded) and event.turn_id in self._app_turns:
            said = self._said[event.turn_id]
            self._said[event.turn_id] = dataclasses.replace(said, text=event.heard)
