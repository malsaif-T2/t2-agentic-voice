"""The second look's settings (core/settings/turns.py; plan 018's Fix 2, D-159): off by default
at 1200 ms (GP-18); on, they need `turns.early_at_stop`, whose request's words the look reads, a
load refusing them otherwise with the one ConfigurationError that names the setting; and the
look's time is above 0."""

from __future__ import annotations

import pytest
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.core.settings.turns import TurnSettings


def test_off_by_default_at_1200_ms() -> None:
    turns = VoiceSettings(env="test").turns
    assert (turns.second_look, turns.second_look_ms, turns.early_at_stop) == (False, 1200, False)


def test_on_it_loads_with_the_request_at_the_stop() -> None:
    turns = {"early_at_stop": True, "second_look": True, "second_look_ms": 1500}
    loaded = VoiceSettings.model_validate({"env": "test", "turns": turns}).turns
    assert (loaded.second_look, loaded.second_look_ms) == (True, 1500)


def test_on_without_the_request_at_the_stop_it_is_refused() -> None:
    with pytest.raises(ConfigurationError) as raised:
        VoiceSettings.model_validate({"env": "test", "turns": {"second_look": True}})
    text = str(raised.value)
    assert "T2V_TURNS__SECOND_LOOK " in text and "turns.early_at_stop" in text
    assert "FIX: " in text


@pytest.mark.parametrize("ms", [0, -1])
def test_the_looks_time_is_above_zero(ms: int) -> None:
    turns = {"early_at_stop": True, "second_look": True, "second_look_ms": ms}
    with pytest.raises(ConfigurationError, match="T2V_TURNS__SECOND_LOOK_MS"):
        VoiceSettings.model_validate({"env": "test", "turns": turns})


def test_a_group_built_on_its_own_refuses_it_too() -> None:
    with pytest.raises(ValueError, match="early_at_stop"):
        TurnSettings(second_look=True)
