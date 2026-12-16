"""A turn the app starts, through the whole call (voice/app_turns.py, stt_bridge.py's `open_turn`;
plan 020): its number is the bridge's next, refused while the caller's turn is open; and a real
session in the real pipeline, fed digital silence, answers the app's `speak_up`, `typed` and
`withdraw`, with every request answered though the call ends."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import AppTurnEnd, InvalidRequestError
from t2_agentic_voice.core.app_turns import DROPPED
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.identity import Caller, Consent
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.voice import app_turns
from t2_agentic_voice.voice.pipeline import CallPipeline
from t2_agentic_voice.voice.session.call import CallSession
from t2_agentic_voice.voice.session.io import SYSTEM_CLOCK
from t2_agentic_voice.voice.session.session_events import AppTurnAsked, AppTurnOpened, Ending
from t2_agentic_voice.voice.stt_bridge import TurnSTTBridge

from tests.t2_agentic_voice.fakes import Captured, FakeClock, capturing_output
from tests.t2_agentic_voice.session_fakes import AGENT as ECHO
from tests.t2_agentic_voice.voice.kit import Recorder, ToneVAD, until, voice_calls
from tests.t2_agentic_voice.voice.session.app_turn_support import BOARD_AGENT, NEWS, SAID, news
from tests.t2_agentic_voice.voice.session.talker_support import FakeTalker

CALLER, CONSENT = Caller(subject="made-up"), Consent(version=None, record_audio=False)


def _pipeline(
    settings: VoiceSettings, agent: VoiceAgent = BOARD_AGENT
) -> tuple[CallPipeline, FakeTalker]:
    """A call's pipeline of the fakes, whose talker, when its agent runs one, gives `news`."""
    talker = FakeTalker(FakeClock(), news)
    factory = None if agent is ECHO else lambda call, clock: talker
    built = voice_calls(settings, agent=agent, talker=factory)
    pipeline = built.calls._pipeline(
        "call-1",
        (ToneVAD(), None),
        caller=CALLER,
        consent=CONSENT,
        language=agent.languages[0],
        output=capturing_output(Captured()),
    )
    return pipeline, talker


def test_the_bridge_numbers_the_apps_turns_with_the_callers_and_refuses_one_over_theirs(
    settings: VoiceSettings,
) -> None:
    async def scene() -> None:
        pipeline, _talker = _pipeline(settings)
        session = Recorder()
        bridge: TurnSTTBridge = pipeline.stt_bridge
        pipeline.events.start(session)
        bridge.open_turn()
        bridge._open(SYSTEM_CLOCK.now())
        bridge.open_turn()
        bridge._turn = None  # their turn closed
        bridge.open_turn()
        await until(lambda: len(session.of(AppTurnOpened)) == 3)
        assert [event.turn_id for event in session.of(AppTurnOpened)] == [0, None, 2]
        await bridge.drop()
        bridge.open_turn()
        await asyncio.sleep(0.05)
        assert len(session.of(AppTurnOpened)) == 3
        await pipeline.events.close()

    asyncio.run(scene())


def test_the_app_speaks_up_types_and_withdraws_in_a_real_call(settings: VoiceSettings) -> None:
    async def scene() -> None:
        pipeline, talker = _pipeline(settings)
        await pipeline.start(CallSession(pipeline.setup, pipeline.commands))
        pipeline.connect()
        said = await asyncio.wait_for(app_turns.app_turn(pipeline), 20)  # once it has greeted
        assert said == AppTurnEnd(how="said", played=1.0, text=NEWS)
        typed = await asyncio.wait_for(app_turns.app_turn(pipeline, words="how is it"), 20)
        assert typed == AppTurnEnd(how="said", played=1.0, text=SAID)
        assert [(turn.turn_id, turn.words, turn.app) for turn in talker.turns] == [
            (0, "", True),
            (1, "how is it", False),
        ]
        assert not await app_turns.withdraw(pipeline)
        last = asyncio.create_task(app_turns.app_turn(pipeline, words="one more"))
        await asyncio.sleep(0)
        pipeline.leave("server")
        assert (await asyncio.wait_for(last, 20)).how in ("dropped", "cut")
        await pipeline.finished.wait()
        assert await app_turns.app_turn(pipeline) == DROPPED
        assert not await app_turns.withdraw(pipeline)

    asyncio.run(scene())


def test_a_request_the_session_never_answers_ends_with_the_call(settings: VoiceSettings) -> None:
    async def scene() -> None:
        pipeline, _talker = _pipeline(settings)
        session = Recorder()
        await pipeline.start(session)
        asked = asyncio.create_task(app_turns.app_turn(pipeline))
        withdrawn = asyncio.create_task(app_turns.withdraw(pipeline))
        await until(lambda: bool(session.of(AppTurnAsked)))
        pipeline.leave("server")
        assert await asyncio.wait_for(asked, 20) == DROPPED
        assert not await asyncio.wait_for(withdrawn, 20)
        session.of(AppTurnAsked)[0].ended(AppTurnEnd(how="silent"))  # too late: no one waits
        assert session.of(Ending)

    asyncio.run(scene())


def test_only_an_agent_with_a_board_speaks_up(settings: VoiceSettings) -> None:
    async def scene() -> None:
        pipeline, _talker = _pipeline(settings, ECHO)
        with pytest.raises(InvalidRequestError, match="board"):
            await app_turns.app_turn(pipeline)

    asyncio.run(scene())
