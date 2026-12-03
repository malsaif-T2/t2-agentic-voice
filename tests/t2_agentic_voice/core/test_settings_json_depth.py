"""A settings value nested past the JSON decoder's depth fails as every value that is not JSON
does (the design's 7.4), one ConfigurationError with a FIX line, chained to nothing. Moved out of
test_settings_errors.py, which passed its size cap with the test's CI fix."""

from __future__ import annotations

import json

import pytest
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ConfigurationError

from tests.t2_agentic_voice.core.settings_support import PREFIX


@pytest.fixture(autouse=True)
def _env_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """`env` has no default: every load here gives one."""
    monkeypatch.setenv(f"{PREFIX}ENV", "test")


def test_a_json_value_nested_past_the_decoders_depth_is_not_valid_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """json's RecursionError would otherwise escape from_env raw, with no FIX line. The decoder
    raises it here as it does on a value nested past its depth, because no real value does so
    on every platform: CPython 3.12 parses 2,000 levels but not 3,000 on Windows and about
    8,000 on Linux (5,000 levels parsed there and failed CI), newer versions go by the stack,
    and Windows refuses an environment variable over 32,767 characters."""

    def too_deep(text: str) -> object:
        raise RecursionError("maximum recursion depth exceeded while decoding a JSON array")

    monkeypatch.setattr(json, "loads", too_deep)
    monkeypatch.setenv(f"{PREFIX}SERVER__ALLOWED_ORIGINS", "[" * 5_000 + "]" * 5_000)
    with pytest.raises(ConfigurationError) as raised:
        VoiceSettings.from_env()
    assert f"{PREFIX}SERVER__ALLOWED_ORIGINS (is not valid JSON)" in raised.value.message
    assert (raised.value.__cause__, raised.value.__context__) == (None, None)
