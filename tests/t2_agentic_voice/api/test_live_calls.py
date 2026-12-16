"""`VoiceRuntime.live_call` and the `LiveCall` it gives (plan 020; api/live_calls.py): a connected
call alone has one; each method reaches voice's entry point, which answers "dropped" or False for
a call that has ended meanwhile; a typed text that says nothing or is too long is refused, its
words never in the error; and voice's own entry point answers so for a call it does not hold."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from t2_agentic_voice import AppTurnEnd, InvalidRequestError, LiveCall
from t2_agentic_voice.core.app_turns import DROPPED, MOST_TYPED_CHARS
from t2_agentic_voice.voice import app_turns

from tests.t2_agentic_voice.api.runtime_support import Harness, dev_settings, patch_stores
from tests.t2_agentic_voice.fakes import FakeCalls


def test_only_a_connected_call_of_a_running_runtime_is_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_stores(monkeypatch)
    harness = Harness(dev_settings(tmp_path))
    runtime, calls = harness.runtime, harness.calls

    async def scene() -> None:
        calls.phases["call-1"] = "connecting"
        assert runtime.live_call("call-1") is None  # not started
        async with runtime.lifespan(None):
            assert runtime.live_call("call-1") is None and runtime.live_call("call-2") is None
            calls.connect("call-1")
            live = runtime.live_call("call-1")
            assert live is not None and live.call_id == "call-1"
            assert await live.speak_up() == calls.turn_end
            await calls.end("call-1")
            assert runtime.live_call("call-1") is None
            assert (await live.speak_up()).how == "dropped"
        calls.connect("call-1")
        assert runtime.live_call("call-1") is None  # stopped

    asyncio.run(scene())


def test_each_method_reaches_the_calls_entry_point() -> None:
    calls = FakeCalls()
    calls.connect("call-1")
    live = LiveCall("call-1", _calls=calls)

    async def scene() -> None:
        assert await live.speak_up() == calls.turn_end
        calls.turn_end = AppTurnEnd(how="silent")
        assert (await live.speak_up(urgent=True)).how == "silent"
        assert (await live.typed("  make it Jeddah \n")).how == "silent"
        assert await live.withdraw()
        await calls.end("call-1")
        assert await live.typed("hello") == DROPPED and not await live.withdraw()

    asyncio.run(scene())
    assert calls.app_turns == [
        ("call-1", None, False),
        ("call-1", None, True),
        ("call-1", "make it Jeddah", False),
    ]
    assert calls.withdrawn == ["call-1"]


def test_a_typed_text_says_something_and_is_not_too_long() -> None:
    calls = FakeCalls()
    calls.connect("call-1")
    live = LiveCall("call-1", _calls=calls)
    asyncio.run(live.typed("x" * MOST_TYPED_CHARS))
    for text in ("", " \n", "x" * (MOST_TYPED_CHARS + 1)):
        with pytest.raises(InvalidRequestError, match="FIX: send") as refused:
            asyncio.run(live.typed(text))
        assert "xx" not in refused.value.message
    assert len(calls.app_turns) == 1


def test_voice_drops_the_turn_of_a_call_it_does_not_hold() -> None:
    async def scene() -> None:
        assert await app_turns.app_turn(None, words="hello") == DROPPED
        assert not await app_turns.withdraw(None)

    asyncio.run(scene())
