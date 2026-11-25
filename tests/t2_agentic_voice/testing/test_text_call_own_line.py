"""A `TextCall` says the model's own progress line (`session.model_progress_line`; testing/
text_side.py's `TextTakes`, a take made at once), so a scenario check can hear it: on, the line
the talker gave in the stock line's place, a phrase among the turn's clauses; off, the stock
line."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice.agent.talker import ProgressDue
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn

from tests.t2_agentic_voice.testing.text_call_support import ScriptedCall, Step, Work, answer

OWN = "Let me look up your ticket."
DUE = ProgressDue(tool="search", key="looking", language="en", after_s=0.5, line=OWN)


def _script(turn: TalkerTurn) -> list[Step]:
    return [DUE, Work(2.0), *answer("Found it.")]


@pytest.mark.parametrize(("on", "line"), [(True, OWN), (False, "One moment.")])
def test_the_line_heard_is_the_models_own_with_the_setting_on(on: bool, line: str) -> None:
    settings = VoiceSettings.model_validate({"env": "test", "session": {"model_progress_line": on}})

    async def scene() -> list[tuple[str, bool]]:
        async with ScriptedCall(_script, settings=settings) as call:
            turn = await call.user("Where is my ticket?")
            await call.advance(10.0)
            return [(clause.text, clause.phrase) for clause in turn.clauses]

    assert asyncio.run(scene()) == [(line, True), ("Found it.", False)]
