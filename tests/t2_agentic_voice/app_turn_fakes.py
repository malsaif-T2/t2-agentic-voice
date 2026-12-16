"""The fakes of an app's turn (plan 020), apart from the files they serve, each near the size a
module may have: what api's fake entry point answers one with (`FakeAppTurns`, a part of
fakes.py's `FakeCalls`), and its three events handed to a session under test
(`session_fakes.FakeSessionIO`), each answer kept."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from t2_agentic_voice import AppTurnEnd
from t2_agentic_voice.core.app_turns import DROPPED
from t2_agentic_voice.voice.calls import CallPhase
from t2_agentic_voice.voice.session.session_events import (
    AppTurnAsked,
    AppTurnOpened,
    WithdrawAsked,
)

if TYPE_CHECKING:  # it builds on fakes.py, which builds on this
    from tests.t2_agentic_voice.session_fakes import FakeSessionIO


class FakeAppTurns:
    """The app's turns of a fake entry point: each asked of it kept (`app_turns`: the call, the
    words, whether urgent) and ended as `turn_end` says, each read-back withdrawn kept too
    (`withdrawn`); for a call not connected, "dropped" and False, as `VoiceCalls` answers."""

    def __init__(self) -> None:
        self.phases: dict[str, CallPhase] = {}
        self.app_turns: list[tuple[str, str | None, bool]] = []
        self.withdrawn: list[str] = []
        self.turn_end = AppTurnEnd(how="said", played=1.0, text="It is done.")

    async def app_turn(
        self, call_id: str, *, words: str | None = None, urgent: bool = False
    ) -> AppTurnEnd:
        if self.phases.get(call_id) != "connected":
            return DROPPED
        self.app_turns.append((call_id, words, urgent))
        return self.turn_end

    async def withdraw(self, call_id: str) -> bool:
        if self.phases.get(call_id) != "connected":
            return False
        self.withdrawn.append(call_id)
        return True


@dataclass
class Answers[T]:
    """What a session answered one request with, in order (at most one, by its event's word)."""

    given: list[T] = field(default_factory=list)


async def app_turn_asked(
    io: FakeSessionIO, words: str | None = None, *, urgent: bool = False
) -> Answers[AppTurnEnd]:
    """The app asks for a turn now: with `words`, typed; with none, to speak up."""
    ends: Answers[AppTurnEnd] = Answers()
    now = io.clock.now()
    await io._hand(AppTurnAsked(at=now, words=words, urgent=urgent, ended=ends.given.append))
    return ends


async def app_turn_opened(io: FakeSessionIO, turn_id: int | None) -> AppTurnOpened:
    """The bridge gives the app's turn its number now, or refuses it (None)."""
    return await io._hand(AppTurnOpened(at=io.clock.now(), turn_id=turn_id))


async def withdraw_asked(io: FakeSessionIO) -> Answers[bool]:
    """The app asks for the waiting read-back to be withdrawn now."""
    waited: Answers[bool] = Answers()
    await io._hand(WithdrawAsked(at=io.clock.now(), done=waited.given.append))
    return waited
