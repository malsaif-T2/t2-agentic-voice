"""What the tests of the turns an app starts share (plan 020; voice/session/app_turns.py): an agent
with a board, its call on the fake session I/O with the tests' fake talker, which answers as `NEWS`
on a turn the app started, and the steps a speak-up goes through."""

from __future__ import annotations

from typing import Any

from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.voice.session.call import CallSession
from t2_agentic_voice.voice.session.commands import OpenAppTurn

from tests.t2_agentic_voice.app_turn_fakes import app_turn_opened
from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.voice.session.overlap_support import two_step
from tests.t2_agentic_voice.voice.session.talker_support import (
    AGENT,
    FakeTalker,
    Script,
    Step,
    answer,
    phrases,
    settle,
    talker_call,
)

BOARD_AGENT = AGENT.model_copy(update={"board": lambda ctx: "The made-up job goes on."})
NEWS = "The made-up job is done."
SAID = "Made-up answer."


def news(turn: TalkerTurn) -> list[Step]:
    """The talker's news on a turn the app started, else its answer."""
    return answer(NEWS if turn.app else SAID)


def board_call(
    settings: VoiceSettings, script: Script = news, **given: Any
) -> tuple[FakeSessionIO, CallSession, FakeTalker]:
    """A two-step call of `BOARD_AGENT` (unless another is given) whose talker plays `script`."""
    agent = given.pop("agent", BOARD_AGENT)
    return talker_call(two_step(settings), script, agent=agent, phrases=phrases(AGENT), **given)


def opens(io: FakeSessionIO) -> list[str]:
    """The source of each turn the session asked the bridge to number, in order."""
    return [command.source for command in io.commands.of(OpenAppTurn)]


async def numbered(io: FakeSessionIO, turn_id: int | None) -> None:
    """The bridge numbers the turn asked for (None: refuses it), and what that starts runs."""
    await app_turn_opened(io, turn_id)
    await settle()


async def clause(io: FakeSessionIO, reply_id: int, index: int = 0, **given: Any) -> None:
    """The reply's clause plays whole, one second long."""
    await io.synthesizing(reply_id, index)
    await io.clause_queued(reply_id, index)
    await io.clock.advance(1.0)
    await io.clause_played(reply_id, index, **given)
    await settle()


async def heard(io: FakeSessionIO, turn_id: int, text: str | None) -> None:
    """The open turn closes and its transcript comes."""
    await io.turn_closed(turn_id)
    await io.transcribing(turn_id)
    await io.transcribed(turn_id, text, language="en")
    await settle()
