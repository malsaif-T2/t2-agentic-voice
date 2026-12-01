"""A run of a team's agent (adapters/agent_run.py, D-150): it lives apart from its reader, says
its events in order and then ends, is cancelled at once and waited for apart, says nothing once
abandoned, keeps their failure by its type in the log and raises it to the reader, and one run
is live at a time."""

from __future__ import annotations

import asyncio
import logging

import pytest
from t2_agentic_voice.adapters.agent_run import QueuedRun, RunBook, guarded, new_run_id
from t2_agentic_voice.domain.ports.brain import BrainEvent, BrainText

from tests.leaks import holding, shown


def _run() -> QueuedRun:
    return QueuedRun(id=new_run_id(), checkpoint="thread-start")


async def _read(run: QueuedRun) -> list[BrainEvent]:
    found: list[BrainEvent] = []
    while (event := await run.next()) is not None:
        found.append(event)
    return found


def test_a_run_id_is_our_tag() -> None:
    first, second = new_run_id(), new_run_id()
    assert first != second
    assert first.startswith("run-") and len(first) == 20


def test_events_come_in_order_and_end_with_the_run() -> None:
    async def scene() -> tuple[list[BrainEvent], bool]:
        run = _run()

        async def work() -> None:
            run.put(BrainText(text="one "))
            await asyncio.sleep(0)
            run.put(BrainText(text="two"))

        run.drive(guarded(run, work()))
        events = await _read(run)
        return events, run.finish()

    events, whole = asyncio.run(scene())
    assert events == [BrainText(text="one "), BrainText(text="two")]
    assert whole


def test_the_run_goes_on_though_its_reader_stops() -> None:
    async def scene() -> list[str]:
        run = _run()
        done: list[str] = []

        async def work() -> None:
            run.put(BrainText(text="one"))
            await asyncio.sleep(0.05)
            done.append("finished")

        run.drive(guarded(run, work()))
        await run.next()
        await asyncio.sleep(0.2)
        return done

    assert asyncio.run(scene()) == ["finished"]


def test_an_abandoned_run_says_nothing_more_and_its_task_is_cancelled_at_once() -> None:
    async def scene() -> tuple[list[BrainEvent], bool, bool, bool]:
        run = _run()
        go_on = asyncio.Event()

        async def work() -> None:
            run.put(BrainText(text="before"))
            await go_on.wait()
            run.put(BrainText(text="after"))

        run.drive(guarded(run, work()))
        await asyncio.sleep(0.01)
        run.abandon()
        run.put(BrainText(text="late"))
        events = await _read(run)
        ended = await run.wait(wait_s=1.0)
        return events, ended, run.finish(), run.clean

    events, ended, whole, clean = asyncio.run(scene())
    assert events == [] and ended
    assert not whole and not clean


def test_one_live_run_at_a_time() -> None:
    async def scene() -> None:
        book = RunBook()
        assert book.runs() == () and book.live() is None
        first = _run()
        book.begin(first)
        with pytest.raises(RuntimeError, match="one run at a time"):
            book.begin(_run())
        assert book.live() is first
        first.end()
        assert book.live() is None
        second = _run()
        book.begin(second)
        second.abandon()
        assert book.live() is None and book.last is second
        assert book.runs() == (first, second)

    asyncio.run(scene())


def test_a_failure_is_kept_by_its_type_in_the_log_and_raised_to_the_reader(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = "the ticket of caller@example.test"
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")

    async def scene() -> list[BrainEvent]:
        run = _run()

        async def work() -> None:
            run.put(BrainText(text="Let me "))
            raise KeyError(secret)

        run.drive(guarded(run, work()))
        events = await _read(run)
        with pytest.raises(KeyError):
            run.finish()
        assert not run.clean
        return events

    assert asyncio.run(scene()) == [BrainText(text="Let me ")]
    (failed,) = [r for r in caplog.records if r.getMessage() == "team_agent_run_failed"]
    assert vars(failed)["fields"]["error_type"] == "KeyError"
    assert holding(secret, shown(caplog=caplog)) == []


def test_wait_says_whether_the_task_ended_in_time() -> None:
    async def scene() -> tuple[bool, bool, bool]:
        stubborn, plain = _run(), _run()

        async def swallow() -> None:
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                await asyncio.sleep(0.5)

        stubborn.drive(guarded(stubborn, swallow()))
        plain.drive(guarded(plain, asyncio.sleep(10)))
        await asyncio.sleep(0.01)
        stubborn.abandon()
        plain.abandon()
        late = await stubborn.wait(wait_s=0.1)
        on_time = await plain.wait(wait_s=1.0)
        never_driven = await _run().wait(wait_s=0.1)
        await asyncio.sleep(0.6)
        return late, on_time, never_driven

    assert asyncio.run(scene()) == (False, True, True)
