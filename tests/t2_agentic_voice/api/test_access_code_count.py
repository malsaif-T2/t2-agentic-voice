"""The access-code guard with no daily count (api/access_code.py's `AccessCodeGuard`,
`tokens_per_day=None`, D-141): it mints past any count, the default's or a day's worth, and keeps
none, while every other refusal of the route holds (a body not JSON, too large or not a consent,
a wrong code, an address slowed, the route closed by the hour's wrong codes); the default is
unchanged."""

from __future__ import annotations

from fastapi import FastAPI
from t2_agentic_voice.api.access_code import (
    DAY_S,
    MAX_BODY_BYTES,
    TOKENS_PER_DAY,
    WRONG_PER_HOUR,
)
from t2_agentic_voice.server import AccessCodeGuard, access_code_router

from tests.t2_agentic_voice.api.test_access_code import (
    CALLER,
    CODE,
    WRONG,
    Clock,
    Minter,
    ask,
    client,
    routed,
)

BODY = b'{"consent": {"version": null, "record_audio": false}}'
JSON = {"content-type": "application/json"}


def test_no_daily_count_mints_past_any_count_and_keeps_none() -> None:
    now = [1000.0]
    guard = AccessCodeGuard(clock=lambda: now[0], tokens_per_day=None)
    assert guard.tokens_per_day is None
    for _ in range(TOKENS_PER_DAY * 30):
        assert guard.before_mint() is None
        guard.minted()
        now[0] += 1.0
    assert guard._minted == type(guard._minted)()  # nothing counted, so nothing to keep
    assert AccessCodeGuard().tokens_per_day == TOKENS_PER_DAY  # the default as it was


def test_the_open_route_with_no_count_mints_every_token_asked_for() -> None:
    """Agent Lab's use (D-142): no access code and no daily count."""
    minter, clock = Minter(), Clock()
    app = FastAPI()
    guard = AccessCodeGuard(clock=clock, tokens_per_day=None)
    app.include_router(access_code_router(None, minter, caller=lambda: CALLER, guard=guard))
    for _ in range(TOKENS_PER_DAY + 5):
        assert client(app).post("/token", content=BODY, headers=JSON).status_code == 200
    clock.now += DAY_S
    assert client(app).post("/token", content=BODY, headers=JSON).status_code == 200
    assert len(minter.minted) == TOKENS_PER_DAY + 6


def test_every_other_refusal_holds_with_no_count() -> None:
    minter, clock = Minter(), Clock()
    app = routed(minter, AccessCodeGuard(clock=clock, tokens_per_day=None))
    plain = client(app).post("/token", content=b"{}", headers={"content-type": "text/plain"})
    assert (plain.status_code, plain.json()["code"]) == (415, "unsupported_media_type")
    large = client(app).post("/token", content=b" " * (MAX_BODY_BYTES + 1), headers=JSON)
    assert (large.status_code, large.json()["code"]) == (413, "too_large")
    shaped = client(app).post("/token", content=b'{"code": 7}', headers=JSON)
    assert (shaped.status_code, shaped.json()["code"]) == (400, "invalid_request")
    assert ask(app, code=WRONG).status_code == 403
    slowed = ask(app, code=CODE)
    assert (slowed.status_code, slowed.json()["code"]) == (429, "slowed")
    clock.now += 1.0
    assert ask(app).status_code == 200
    for each in range(WRONG_PER_HOUR - 1):
        assert ask(app, code=WRONG, address=f"192.0.2.{each}").status_code == 403
    closed = ask(app, address="198.51.100.1")
    assert (closed.status_code, closed.json()["code"]) == (503, "closed")
    assert len(minter.minted) == 1
    assert CODE not in closed.text and WRONG not in closed.text
