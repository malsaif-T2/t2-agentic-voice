"""The rail a write tool runs behind (agent_lab/rail.py; D-142, the owner's ruling 4), on a
call's events as the runtime gives them, adversarial: a write the model calls on the caller's
first words after the greeting is refused, and so is one with no reply of the agent's to a
caller's turn ended, or no turn of the caller's heard after it; a reply cut by a later turn, or
one a later turn began over (a yes over its closing question, D-116), passes; a refusal starts
it again for that tool alone, so a retry with no new turn is refused again; an ended call's
events are dropped, and at most `MAX_CALLS` calls are kept; and a rail pointed at a new call held
in text (`read_from`: every such call has the same id) keeps nothing of the last one's."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

import pytest
from agent_lab.rail import MAX_CALLS, Made, Rail
from t2_agentic_voice.events import Event

from tests.agent_lab.write_support import CALL, agreed, ended, heard, said, seen


@pytest.mark.parametrize(
    ("events", "passes"),
    [
        ((said(None, "Hello."), heard(0, "Add a note: milk.")), False),  # the first words
        ((said(None, "Hello."), heard(0), said(0)), False),  # no turn after the reply
        ((said(None, "Hello."), heard(0), heard(1)), False),  # no reply to a turn ended
        ((said(None, "Hello."), heard(0), said(0), heard(1)), True),
        ((said(None, "Hello."), heard(0), heard(1), said(0, played=0.4)), True),  # cut by it
        ((said(None, "Hello."), heard(0), heard(1, played="Shall I"), said(0)), True),  # over it
        ((said(None, "Hello."), heard(0), heard(1, played="Other"), said(0)), False),
        ((said(None, "Hello."), heard(0), said(0), heard(1, words="  ")), False),  # none heard
        ((said(None, "Hello."), heard(0), said(0, ""), heard(1)), False),  # cut before a word
    ],
)
def test_the_rail_reads_a_reply_ended_and_the_caller_after_it(
    events: Sequence[Event], passes: bool
) -> None:
    rail = Rail()
    asyncio.run(seen(rail, *events))
    assert rail.passed(CALL, "add_note") is passes


def test_a_reply_cut_before_any_of_it_was_said_answers_nothing_since_a_write() -> None:
    """The clinic call's order, live: a write made, then the reply it was called in stopped
    before any of it played (its end told with no text), then the caller's next turn heard: no
    reply answered since the write, so a repeat of it is still refused (writes.py's line (d))."""
    rail = Rail()

    async def scene() -> bool:
        await seen(rail, *agreed())
        made = rail.seen(CALL)
        await seen(rail, said(1, "", 1.0), heard(2, "Yes, I agree."))
        return rail.answered_since(CALL, made)

    assert asyncio.run(scene()) is False


def test_a_refusal_starts_the_rail_again_so_a_retry_with_no_new_turn_is_refused() -> None:
    rail = Rail()

    async def scene() -> list[bool]:
        await seen(rail, said(None, "Hello."), heard(0), said(0), heard(1))
        found = [rail.passed(CALL, "add_note")]
        rail.refused(CALL, "add_note")
        found.append(rail.passed(CALL, "add_note"))
        found.append(rail.passed(CALL, "delete_note"))  # each tool's own
        await seen(rail, said(1), heard(2))
        found.append(rail.passed(CALL, "add_note"))
        return found

    assert asyncio.run(scene()) == [True, False, True, True]


def test_an_ended_call_is_dropped_and_at_most_max_calls_are_kept() -> None:
    rail = Rail(max_calls=2)

    async def scene() -> None:
        await seen(rail, *agreed())
        assert rail.passed(CALL, "add_note") and len(rail) == 1
        await rail.observed(ended())
        assert len(rail) == 0 and not rail.passed(CALL, "add_note")
        for n in range(3):
            await rail.observed(heard(0).model_copy(update={"call_id": f"call-{n}"}))
        assert len(rail) == 2

    asyncio.run(scene())
    assert MAX_CALLS == 64


def test_a_rail_pointed_at_a_new_call_held_in_text_keeps_nothing_of_the_last() -> None:
    """A suite's plays share one rail and one call id: a refusal's mark, a lock and a write made
    in one play never reach the next, whose asked and agreed write passes."""
    rail = Rail()
    first = [said(None, "Hello."), heard(0, "Add a note."), said(0, "One moment.")]
    rail.read_from(lambda: first)
    assert not rail.passed(CALL, "add_note")
    rail.refused(CALL, "add_note")
    rail.ledger(CALL).locked.add("delete_note")
    rail.ledger(CALL).made.append(Made("add_note", {"text": "milk"}))
    second = list(agreed())
    rail.read_from(lambda: second)
    assert rail.passed(CALL, "add_note")
    kept = rail.ledger(CALL)
    assert (kept.since, kept.locked, kept.made) == ({}, set(), [])
