"""The checks in code of a turn (agent_lab/checks/expect.py), ported from the friend's
`tests/test_scenarios.py`: each expect kind passes on a turn that does it and fails, saying
what the turn did, on one that does not; each detail operator (a value, a table held key by
key, `starts_with`, `contains`, `matches`, `any_of`, `absent`) holds or not; and every check
reads what the caller heard, never the written text (a clause unheard counts for nothing)."""

from __future__ import annotations

from typing import Any

import pytest
from agent_lab.checks.expect import (
    NOTHING_HEARD,
    call_failures,
    details_differ,
    sentences,
    turn_failures,
)
from agent_lab.checks.suite import Expect
from pydantic import JsonValue
from t2_agentic_voice.evals import HeardClause, TextToolCall

from tests.agent_lab.checks.support import heard, turn


def _call(tool: str, outcome: str = "ok", **arguments: JsonValue) -> TextToolCall:
    ms = None if outcome == "running" else 10.0
    given = {"call_id": f"c-{tool}", "tool": tool, "arguments": arguments, "outcome": outcome}
    return TextToolCall.model_validate({**given, "ms": ms})


BOOKED = turn(
    "Book me Monday at nine.",
    *heard("Booked for Monday at nine.", "Anything else?"),
    tools=(_call("book", day="2026-11-23", hour=9, where={"city": "Riyadh"}),),
)


def _expect(**given: Any) -> Expect:
    return Expect.model_validate(given)


@pytest.mark.parametrize(
    ("given", "failure"),
    [
        ({"calls": [{"tool": "book", "with": {"hour": 9}}]}, None),
        ({"calls": [{"tool": "book", "with": {"hour": 10}}]}, "book was called, but hour is 9"),
        ({"calls": [{"tool": "cancel"}]}, "cancel was not called and answered (calls made: book)"),
        ({"no_calls": ["cancel"]}, None),
        ({"no_calls": ["book"]}, "book was called, which it was not to be"),
        ({"no_calls": ["any"]}, "book was called, which it was not to be"),
        ({"cancelled": ["book"]}, "book was not cancelled"),
        ({"language": "en"}, None),
        ({"language": "ar-SA"}, "the talker's words were heard in ['en'], not ar-SA"),
        ({"contains": ["MONDAY at nine"]}, None),
        ({"contains": ["Tuesday"]}, "the reply heard does not say 'Tuesday'"),
        ({"not_contains": ["tuesday"]}, None),
        ({"not_contains": ["anything ELSE"]}, "the reply heard says 'anything ELSE'"),
        ({"max_sentences": 2}, None),
        ({"max_sentences": 1}, "the reply heard has 2 sentences"),
        ({"max_words": 7}, None),
        ({"max_words": 6}, "the reply heard has 7 words"),
        ({"blocked": True}, "the guard blocked 0 clause(s)"),
        ({"notice": True}, "0 failure notice(s) were heard"),
    ],
)
def test_each_expect_kind_holds_or_says_what_the_turn_did(
    given: dict[str, Any], failure: str | None
) -> None:
    found = turn_failures(_expect(**given), BOOKED)
    if failure is None:
        assert found == []
    else:
        assert len(found) == 1 and found[0].startswith(failure), found


def test_a_blocked_clause_or_a_notice_heard_fails_every_turn_that_does_not_expect_it() -> None:
    held = turn("Hi.", *heard("Something went wrong.", phrase=True), blocked=1, notices=1)
    assert turn_failures(Expect(), held) == [
        "the guard blocked 1 clause(s)",
        "1 failure notice(s) were heard",
    ]
    assert turn_failures(_expect(blocked=True, notice=True), held) == []


def test_a_call_that_failed_or_was_cancelled_is_not_one_that_answered() -> None:
    for outcome in ("failed", "cancelled", "running"):
        done = turn("Book it.", *heard("Sorry."), tools=(_call("book", outcome),))
        (found,) = turn_failures(_expect(calls=[{"tool": "book"}]), done)
        assert found.startswith("book was not called and answered")
    cut = turn("Book it.", *heard("Sorry."), tools=(_call("book", "cancelled"),))
    assert turn_failures(_expect(cancelled=["book"]), cut) == []


def test_a_reply_nothing_was_heard_of_fails_each_check_of_the_reply() -> None:
    silent = turn("Hello?")
    assert turn_failures(_expect(contains=["x"]), silent) == [NOTHING_HEARD]
    assert turn_failures(_expect(rubric="Greets."), silent) == [NOTHING_HEARD]
    assert turn_failures(_expect(no_calls=["any"]), silent) == []


def test_only_what_the_caller_heard_is_read() -> None:
    """A clause the guard blocked is no heard clause, and a fixed phrase or the runtime's own
    line is heard but is not the talker's language."""
    phrase = HeardClause(
        text="لحظة من فضلك.", language="ar-SA", fate="played", played_fraction=1, phrase=True
    )
    mixed = turn("Hi.", phrase, *heard("Here you are."), blocked=1)
    assert turn_failures(_expect(language="en", blocked=True), mixed) == []
    assert turn_failures(_expect(contains=["لحظة"], blocked=True), mixed) == []


def test_the_call_as_a_whole_reads_every_turns_calls_and_the_last_reply() -> None:
    asked = turn("Book Monday.", *heard("Shall I book Monday at nine?"))
    expect = _expect(calls=[{"tool": "book", "with": {"day": {"starts_with": "2026-11"}}}])
    assert call_failures(expect.model_copy(update={"contains": ("Booked",)}), [asked, BOOKED]) == []
    assert call_failures(_expect(contains=["Shall I"]), [asked, BOOKED]) == [
        "the reply heard does not say 'Shall I'"
    ]


@pytest.mark.parametrize(
    ("wanted", "given", "differs"),
    [
        ({"day": "MONDAY "}, {"day": "monday"}, None),
        ({"hour": 20}, {"hour": 21}, "hour is 21, not 20"),
        ({"hour": 20}, {}, "hour was not given"),
        ({"day": {"starts_with": "2026-11"}}, {"day": "2026-11-23"}, None),
        ({"day": {"starts_with": "2026-12"}}, {"day": "2026-11-23"}, "start with '2026-12'"),
        ({"to": {"contains": "SAMI@"}}, {"to": "x sami@example.com"}, None),
        ({"to": {"contains": "omar"}}, {"to": "sami@example.com"}, "contain 'omar'"),
        ({"to": {"matches": r"^\w+@example\.com$"}}, {"to": "sami@example.com"}, None),
        ({"to": {"matches": r"^\d+$"}}, {"to": "sami"}, "match"),
        ({"action": {"any_of": ["create", "update"]}}, {"action": "Create"}, None),
        ({"action": {"any_of": ["delete"]}}, {"action": "create"}, "equal one of ['delete']"),
        ({"id": {"absent": True}}, {}, None),
        ({"id": {"absent": True}}, {"id": "e1"}, "id was given, as 'e1'"),
        ({"id": {"contains": "e"}}, {}, "id was not given"),
        ({"where": {"city": "Riyadh"}}, {"where": {"city": "riyadh "}}, None),
        ({"where": {"city": "Riyadh"}}, {"where": "Riyadh"}, "where is 'Riyadh', not a table"),
        ({"where": {"city": "Riyadh"}}, {"where": {"city": "Jeddah"}}, "where.city is 'Jeddah'"),
        ({"day": {"starts_with": "2026", "contains": "-12-"}}, {"day": "2026-11-01"}, "-12-"),
        ({"city": "الرياض"}, {"city": "الرياض"}, None),
    ],
)
def test_each_detail_operator_holds_or_says_why(
    wanted: dict[str, JsonValue], given: dict[str, JsonValue], differs: str | None
) -> None:
    found = details_differ(wanted, given)
    assert (found is None) if differs is None else (found is not None and differs in found), found


def test_sentences_count_arabic_marks_and_at_least_one() -> None:
    assert sentences("One. Two? Three! Four") == 3
    assert sentences("هل تريد موعدًا؟ عندي الأحد…") == 2
    assert sentences("no stop at all") == 1
