"""How a turn the app started ended (core/app_turns.py): a closed list, a share of 0 to 1, frozen,
and its text, call content, never in its repr."""

from __future__ import annotations

from typing import Any, get_args

import pytest
from pydantic import ValidationError
from t2_agentic_voice import AppTurnEnd
from t2_agentic_voice.core.app_turns import DROPPED, AppTurnHow


def test_an_end_says_how_and_how_much_was_heard() -> None:
    assert get_args(AppTurnHow) == ("said", "silent", "cut", "dropped", "failed")
    cut = AppTurnEnd(how="cut", played=0.4, text="I found a flight.")
    assert (cut.how, cut.played) == ("cut", 0.4) and "flight" not in repr(cut)
    assert (DROPPED.how, DROPPED.played, DROPPED.text) == ("dropped", 0.0, "")
    with pytest.raises(ValidationError):
        cut.played = 1.0  # type: ignore[misc]


@pytest.mark.parametrize(
    "values", [{"how": "told"}, {"how": "said", "played": 1.5}, {"how": "said", "key": "x"}]
)
def test_an_end_refuses_what_is_not_in_its_list(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        AppTurnEnd.model_validate(values)
