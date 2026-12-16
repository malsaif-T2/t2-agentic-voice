"""The second look in a call's pipeline (voice/pipeline.py; plan 018's Fix 2, D-159): only in a
call with a talker whose held request goes at the detector's stop, with `turns.second_look` on,
does the speech-to-text bridge look `second_look_ms` after an unfinished pause and the hold's
strategy take the look's end; off (the default), with no Smart Turn, or in an echo call, neither;
and the session's `EndPause` for a turn not at that pause ends nothing, logged as such."""

from __future__ import annotations

import asyncio
import logging

import pytest
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.testing.llm_fakes import ScriptedLLM
from t2_agentic_voice.voice.file_transport import file_output
from t2_agentic_voice.voice.pipeline import CallPipeline
from t2_agentic_voice.voice.session.commands import EndPause

from tests.t2_agentic_voice.session_fakes import AGENT as ECHO
from tests.t2_agentic_voice.voice.kit import PauseAnalyzer, ToneVAD
from tests.t2_agentic_voice.voice.test_calls_talker import AGENT, CALLER, CONSENT, _calls

LOOKING = TurnSettings(early_at_stop=True, second_look=True, second_look_ms=900)


def _pipeline(
    settings: VoiceSettings, turns: TurnSettings, *, talker: bool = True, smart_turn: bool = True
) -> CallPipeline:
    given = settings.model_copy(update={"turns": turns})
    agent = AGENT if talker else ECHO
    calls = _calls(given, agent, talker=lambda call, on: object(), chat=ScriptedLLM([]))
    return calls._pipeline(
        "call-1",
        (ToneVAD(), PauseAnalyzer() if smart_turn else None),
        caller=CALLER,
        consent=CONSENT,
        language=agent.languages[0],
        output=file_output(),
    )


def test_on_the_bridge_looks_at_its_time_and_the_strategy_takes_the_end(
    settings: VoiceSettings,
) -> None:
    pipeline = _pipeline(settings, LOOKING)
    looks, pause_end = pipeline.stt_bridge._looks, pipeline.pause_end
    assert looks is not None and looks.seconds == 0.9
    assert pause_end is not None and pause_end._end is not None  # bound to the hold's strategy


@pytest.mark.parametrize(
    ("turns", "talker", "smart_turn"),
    [
        (TurnSettings(early_at_stop=True), True, True),
        (LOOKING, True, False),
        (LOOKING, False, True),
    ],
    ids=["off by default", "no smart turn", "an echo call"],
)
def test_otherwise_nothing_looks(
    settings: VoiceSettings, turns: TurnSettings, talker: bool, smart_turn: bool
) -> None:
    assert TurnSettings().second_look is False
    pipeline = _pipeline(settings, turns, talker=talker, smart_turn=smart_turn)
    assert pipeline.stt_bridge._looks is None and pipeline.pause_end is None


@pytest.mark.parametrize("turns", [LOOKING, TurnSettings()], ids=["on", "off"])
def test_an_end_for_a_turn_not_at_its_pause_ends_nothing(
    settings: VoiceSettings, turns: TurnSettings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    pipeline = _pipeline(settings, turns)
    asyncio.run(pipeline.commands.run(EndPause(turn_id=0, stopped_at=1.0)))
    (line,) = [r for r in caplog.records if r.getMessage() == "second_look_end"]
    assert getattr(line, "fields", {})["ended"] is False
