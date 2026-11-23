"""The access-code guard's daily count given as None (api/access_code.py's
`AccessCodeGuard.tokens_per_day`, D-141): taken, and in this version counted as the default,
`TOKENS_PER_DAY` tokens a day, the next refused until the first token's day has passed."""

from __future__ import annotations

from t2_agentic_voice.api.access_code import DAY_S, TOKENS_PER_DAY
from t2_agentic_voice.server import AccessCodeGuard


def test_no_daily_count_mints_the_defaults_count_a_day() -> None:
    now = [1000.0]
    guard = AccessCodeGuard(clock=lambda: now[0], tokens_per_day=None)
    assert guard.tokens_per_day is None
    for _ in range(TOKENS_PER_DAY):
        assert guard.before_mint() is None
        guard.minted()
        now[0] += 60.0
    refused = guard.before_mint()
    assert refused is not None and refused[0] == "daily_limit"
    now[0] = 1000.0 + DAY_S  # the first token's day has passed
    assert guard.before_mint() is None
