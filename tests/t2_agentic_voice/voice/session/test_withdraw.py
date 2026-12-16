"""A read-back the app withdraws (voice/session/app_turns.py's `withdraw`; plan 020), since a button
settled its step: nothing is declined, said or confirmed; what plays of it stops; a later yes is a
turn as any other; and the news that waited behind it is told at once, its question answered by
the button (the live-call critique's conversation 11). On the fake session I/O."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import AppTurnEnd
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.events import ConfirmationAnswered, Interrupted
from t2_agentic_voice.domain.ports.chat_model import ChatRequest
from t2_agentic_voice.evals import FunctionLLM, Pause, ScriptedLLM, ScriptStep
from t2_agentic_voice.voice.session.commands import StopSpeaking

from tests.t2_agentic_voice.app_turn_fakes import app_turn_asked, withdraw_asked
from tests.t2_agentic_voice.voice.session.app_turn_support import (
    BOARD_AGENT,
    NEWS,
    board_call,
    clause,
    heard,
    news,
    numbered,
    opens,
)
from tests.t2_agentic_voice.voice.session.read_back_support import (
    asked,
    read_whole,
    reads_back,
    states,
)
from tests.t2_agentic_voice.voice.session.read_back_support import clause as read_clause
from tests.t2_agentic_voice.voice.session.session_support import emitted, greeted, speaks
from tests.t2_agentic_voice.voice.session.talker_support import Step, settle
from tests.t2_agentic_voice.voice.session.yes_support import FakeJobs


def _script(turn: TalkerTurn) -> list[Step]:
    return news(turn) if turn.turn_id else list(reads_back(turn))


def test_with_none_waiting_nothing_is_withdrawn(settings: VoiceSettings) -> None:
    io, _session, _talker = board_call(settings)

    async def drive() -> None:
        await greeted(io)
        assert (await withdraw_asked(io)).given == [False]

    asyncio.run(drive())


@pytest.mark.parametrize("moment", ["summary", "question", "waiting"])
def test_the_button_pressed_while_the_talker_asks_puts_the_question_away(
    settings: VoiceSettings, moment: str
) -> None:
    """Over the summary, over the question, or once both were said: the voice stops, no word of a
    decline is said, the news that waited begins at once, and a yes said late is the talker's."""
    jobs = FakeJobs()
    io, session, talker = board_call(settings, _script, action_jobs=jobs)

    async def drive() -> None:
        await asked(io)
        if moment == "waiting":
            await read_whole(io)
        else:
            if moment == "question":
                await read_clause(io, 0)
            await read_clause(io, int(moment == "question"), played=False)
        ends = await app_turn_asked(io)
        assert opens(io) == []
        assert (await withdraw_asked(io)).given == [True]
        assert not session._confirming.active and states(io)[-1] == "listening"
        assert opens(io) == ["app"]
        await numbered(io, 1)
        await clause(io, 2)
        assert ends.given == [AppTurnEnd(how="said", played=1.0, text=NEWS)]
        await io.clock.advance(1.0)
        await io.turn_opened(2)
        await heard(io, 2, "yes send it")

    asyncio.run(drive())
    assert len(io.commands.of(StopSpeaking)) == int(moment != "waiting")
    assert emitted(io, ConfirmationAnswered) == [] and emitted(io, Interrupted) == []
    assert jobs.runs == []
    assert [(t.words, t.declined) for t in talker.turns[1:]] == [("", None), ("yes send it", None)]
    assert len(speaks(io, 1)) == 2  # the summary and its question: nothing was added


def test_a_read_back_of_a_speak_ups_own_ends_it_cut(settings: VoiceSettings) -> None:
    io, _session, _talker = board_call(settings, reads_back)

    async def drive() -> None:
        await greeted(io)
        ends = await app_turn_asked(io)
        await numbered(io, 0)
        await read_clause(io, 0)
        await withdraw_asked(io)
        (end,) = ends.given
        assert end.how == "cut" and 0 < end.played < 1

    asyncio.run(drive())


def test_an_answer_a_chat_model_still_judges_decides_nothing_once_withdrawn(
    settings: VoiceSettings,
) -> None:
    def judge(request: ChatRequest) -> list[ScriptStep]:
        del request
        return [Pause(1.0), *ScriptedLLM.reply("yes")]

    llm, jobs = FunctionLLM(judge), FakeJobs()
    agent = BOARD_AGENT.model_copy(update={"ask_on_unlisted_answers": True})
    io, session, _talker = board_call(
        settings, _script, agent=agent, overlap_model=llm, action_jobs=jobs
    )
    llm.clock = io.clock

    async def drive() -> None:
        await asked(io)
        await read_whole(io)
        await io.clock.advance(1.0)
        await io.turn_opened(1)
        await heard(io, 1, "absolutely made-up fine by me")
        assert len(llm.requests) == 1
        assert (await withdraw_asked(io)).given == [True]
        await io.clock.advance(2.0)
        await settle()

    asyncio.run(drive())
    assert jobs.runs == [] and emitted(io, ConfirmationAnswered) == []
    assert session._turns.turn(1).fate == "answered"
