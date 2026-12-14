"""The watch (agent_lab/watch.py; D-142), on a fake clock and in memory: each finish's outcome
worked out from writes.py's own fixed lines; at most 400 events a call, each text cut at 2,000
characters with its flag, the last 20 calls, an ended one dropped before a running one; a call
dropped 10 minutes after it ended; one finish
kept per tool call through a real `VoiceRuntime`'s `on`, which hands an observer of `ToolStarted`
its subclass `ToolFinished` too; a claim the first page's, another refused, one before any event
binding the call; a finished search of documents carrying its passages' titles whole; the
call's Nearfield paused, stopped or back a line among its tool lines, in their order, through a
real runtime's `on` too; and no argument or result text in a log line."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import Any, Final

import pytest
from agent_lab.starter import STARTER
from agent_lab.watch import (
    KEPT_S,
    MAX_CALLS,
    MAX_EVENTS,
    MAX_TEXT,
    WATCHED,
    Page,
    Watch,
    outcome,
    titles,
)
from agent_lab.writes import NOT_CONFIRMED, NOT_REACHABLE, NOT_YET, STILL_RUNNING
from t2_agentic_voice import Providers, VoiceRuntime, VoiceSettings
from t2_agentic_voice.api import observers
from t2_agentic_voice.events import (
    CallEnded,
    CallReport,
    Event,
    NearfieldResumed,
    NearfieldStopped,
    ToolFinished,
    ToolStarted,
)

from tests.leaks import holding, shown
from tests.t2_agentic_voice.fakes import FakeSpeechToText, FakeTextToSpeech

AT: Final = datetime(2026, 11, 24, 9, 0, tzinfo=UTC)
CALL: Final = "c-1"
PLANTED: Final = "zx-planted-tool-words-0042"


class Clock:
    """A clock the test moves."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def started(n: int = 0, *, call: str = CALL, arguments: str = '{"text": "milk"}') -> ToolStarted:
    return ToolStarted(
        call_id=call,
        turn_id=1,
        at=AT,
        tool="add_note",
        tool_call_id=f"t-{n}",
        arguments=arguments,
    )


def finished(
    n: int = 0, *, ok: bool = True, result: str = '{"added": true}', call: str = CALL
) -> ToolFinished:
    return ToolFinished(
        call_id=call,
        turn_id=1,
        at=AT,
        tool="add_note",
        tool_call_id=f"t-{n}",
        arguments='{"text": "milk"}',
        ok=ok,
        ms=412.4,
        result=result,
    )


def ended(call: str = CALL) -> CallEnded:
    report = CallReport(call_id=call, agent="lab", started_at=AT, ended_at=AT, ended_by="hangup")
    return CallEnded(call_id=call, at=AT, report=report)


def seen(watch: Watch, *events: Event) -> None:
    async def scene() -> None:
        for event in events:
            await watch.observed(event)

    asyncio.run(scene())


def claimed(watch: Watch, call: str = CALL) -> str:
    secret = watch.mint()
    assert watch.claim(call, secret) == "claimed"
    return secret


def lines(watch: Watch, secret: str, call: str = CALL) -> list[dict[str, Any]]:
    """Every line of the call, page by page."""
    found: list[dict[str, Any]] = []
    while True:
        page = watch.read(call, secret, len(found))
        assert page is not None
        found += page.events
        if not page.events:
            return found


@pytest.mark.parametrize(
    ("ok", "told", "expected"),
    [
        (True, {"added": True}, "worked"),
        (False, {"error": NOT_YET}, "not_run"),
        (False, {"error": NOT_REACHABLE}, "not_run"),
        (False, {"error": STILL_RUNNING}, "not_run"),
        (False, {"error": NOT_CONFIRMED}, "unknown"),
        (False, {"error": "the tool failed"}, "failed"),
        (False, ["not", "an", "error"], "failed"),
        (False, None, "failed"),  # a result that is not JSON
    ],
)
def test_each_outcome_from_the_write_tools_fixed_lines(
    ok: bool, told: object, expected: str
) -> None:
    result = "not json {" if told is None else json.dumps(told)
    assert outcome(finished(ok=ok, result=result)) == expected


def test_a_line_carries_what_the_page_shows_its_texts_cut_with_a_flag() -> None:
    watch = Watch()
    whole, over = "a" * MAX_TEXT, "b" * (MAX_TEXT + 1)
    seen(watch, started(arguments=whole), finished(result=over))
    first, second = lines(watch, claimed(watch))
    assert first == {
        "n": 1,
        "kind": "started",
        "tool": "add_note",
        "tool_call_id": "t-0",
        "turn_id": 1,
        "arguments": whole,
        "arguments_cut": False,
    }
    assert second["kind"] == "finished" and second["outcome"] == "worked" and second["ms"] == 412
    assert second["result"] == over[:MAX_TEXT] and second["result_cut"] is True


def test_nearfield_paused_and_back_are_lines_among_the_calls_tool_lines_in_their_order() -> None:
    paused = NearfieldStopped(call_id=CALL, at=AT, reason="behind", late_ms=240, back_in_s=10)
    back = NearfieldResumed(call_id=CALL, at=AT, paused_ms=10_020)
    watch = Watch()
    seen(watch, started(), paused, finished(), back)
    kept = lines(watch, claimed(watch))
    kinds = ["started", "nearfield_stopped", "finished", "nearfield_resumed"]
    assert [line["kind"] for line in kept] == kinds
    told = {"reason": "behind", "late_ms": 240, "back_in_s": 10}
    assert kept[1] == {"n": 2, "kind": "nearfield_stopped", **told}
    assert kept[3] == {"n": 4, "kind": "nearfield_resumed", "paused_ms": 10_020}


def test_a_finished_search_of_documents_carries_its_passages_titles_whole() -> None:
    long = "Made-up group › made-up.pdf › " + "t" * 170
    found = {"passages": [{"id": "c-1", "title": long, "text": "x" * 3000}, {"title": "Second"}]}
    search = finished(result=json.dumps(found)).model_copy(update={"tool": "search_documents"})
    failed = search.model_copy(update={"ok": False, "result": '{"error": "made up"}'})
    other = finished(result=json.dumps(found))
    watch = Watch()
    seen(watch, search, failed, other)
    first, second, third = lines(watch, claimed(watch))
    assert first["titles"] == [long, "Second"] and first["result_cut"] is True
    assert second["titles"] == []
    assert "titles" not in third
    assert titles("not json {") == [] and titles('{"passages": "none"}') == []


def test_at_most_400_events_a_call_the_rest_counted_and_logged_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    watch = Watch()
    seen(watch, *(started(n) for n in range(MAX_EVENTS + 5)))
    kept = lines(watch, claimed(watch))
    assert len(kept) == MAX_EVENTS and kept[-1]["n"] == MAX_EVENTS
    assert [r.getMessage() for r in caplog.records].count("watch_call_full") == 1


def test_the_last_20_calls_are_kept_and_a_claim_before_any_event_counts_among_them() -> None:
    watch = Watch()
    early = claimed(watch, "c-0")  # claimed before any event: its entry made
    seen(watch, *(started(call=f"c-{n}") for n in range(1, MAX_CALLS)))
    assert len(watch) == MAX_CALLS
    seen(watch, started(call="c-0"))
    assert [line["tool_call_id"] for line in lines(watch, early, "c-0")] == ["t-0"]
    seen(watch, started(call=f"c-{MAX_CALLS}"))  # the oldest made, c-0, is dropped
    assert len(watch) == MAX_CALLS and watch.read("c-0", early, 0) is None


def test_past_20_calls_an_ended_one_goes_before_a_running_one() -> None:
    """Plan 012's whole-plan review: a visitor's running call, claimed first, kept its rows while
    20 newer calls came; an ended call is dropped in its place."""
    watch = Watch()
    running, done = claimed(watch, "c-0"), claimed(watch, "c-1")
    seen(watch, started(call="c-0"), started(call="c-1"), ended("c-1"))
    seen(watch, *(started(call=f"c-{n}") for n in range(2, MAX_CALLS + 1)))
    assert len(watch) == MAX_CALLS and watch.read("c-1", done, 0) is None
    assert [line["tool_call_id"] for line in lines(watch, running, "c-0")] == ["t-0"]


def test_an_ended_call_is_dropped_10_minutes_after_it_ended() -> None:
    clock = Clock()
    watch = Watch(clock=clock)
    secret = claimed(watch)
    seen(watch, started(), finished())
    clock.now = 30.0
    seen(watch, ended(), ended())  # its end kept once
    clock.now = 30.0 + KEPT_S - 1
    page = watch.read(CALL, secret, 0)
    assert page is not None and len(page.events) == 2 and page.ended is True  # none left
    assert watch.read(CALL, secret, 2) == Page((), True)
    clock.now = 30.0 + KEPT_S
    assert watch.read(CALL, secret, 0) is None and len(watch) == 0


def test_one_finish_kept_per_tool_call_through_a_real_runtimes_on() -> None:
    providers = Providers(stt=FakeSpeechToText(), tts=FakeTextToSpeech())
    runtime = VoiceRuntime(STARTER, settings=VoiceSettings(env="test"), providers=providers)
    watch = Watch()
    for kind in WATCHED:
        runtime.on(kind)(watch.observed)

    async def scene() -> None:
        queue: asyncio.Queue[Event] = asyncio.Queue()
        runtime._events = queue  # as the runtime's start sets it
        task = asyncio.create_task(observers._observe(runtime._observers, queue))
        for n in range(3):
            runtime._emit(started(n))
            runtime._emit(finished(n))
        runtime._emit(NearfieldStopped(call_id=CALL, at=AT, reason="model"))
        runtime._emit(ended())
        await queue.join()
        task.cancel()

    secret = claimed(watch)
    asyncio.run(scene())
    kept = lines(watch, secret)
    kinds = [(line["kind"], line.get("tool_call_id")) for line in kept]
    tools = [(kind, f"t-{n}") for n in range(3) for kind in ("started", "finished")]
    assert kinds == [*tools, ("nearfield_stopped", None)]
    assert [line["n"] for line in kept] == [1, 2, 3, 4, 5, 6, 7]  # each counted once
    assert watch.read(CALL, secret, 7) == Page((), True)


def test_another_pages_claim_is_refused_and_a_made_up_secret_reads_nothing() -> None:
    watch = Watch()
    secret = claimed(watch)
    other = watch.mint()
    assert other != secret
    assert watch.claim(CALL, other) == "taken" and watch.claim(CALL, secret) == "claimed"
    assert watch.read(CALL, other, 0) is None
    nonce, _, mac = secret.partition(".")
    for forged in ("", f"{nonce}.{'0' * len(mac)}", f"{nonce}.", "x" * 200, nonce):
        assert watch.claim("c-2", forged) == "refused", forged
        assert watch.read(CALL, forged, 0) is None, forged
    assert Watch().claim("c-2", secret) == "refused"  # another process's key


def test_no_argument_or_result_text_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    watch = Watch()
    secret = claimed(watch)
    planted = json.dumps({"text": PLANTED})
    seen(watch, *(started(n, arguments=planted) for n in range(MAX_EVENTS + 1)))
    seen(watch, finished(ok=False, result=json.dumps({"error": PLANTED})), ended())
    assert PLANTED in json.dumps(lines(watch, secret))
    assert holding(PLANTED, shown(caplog=caplog)) == []
    assert any(r.getMessage() == "watch_claimed" for r in caplog.records)
