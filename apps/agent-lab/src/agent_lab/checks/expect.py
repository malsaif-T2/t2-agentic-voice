"""The checks in code of a play's turns against what its suite expects (suite.py's `Expect`),
ported from the friend's `src/voice_agent/scenarios.py` (`_held_to`, `_details_differ`,
`_value_differs`, `_same` and `_reply_differs`), each read from what the caller heard (voice
only: the heard clauses of record.py's `TurnRecord`, never the text the talker wrote).

Each failure is one line naming the check and what the turn did instead. Words are compared in
the scorers' form (the library's `normalize_arabic`, then `normalize_digits`) and in any case, so
a word matches in either script. A rubric is the judge's (judge.py), not checked here, but a
reply that nothing was heard of fails every check of the reply, the rubric's among them.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Final

from pydantic import JsonValue
from t2_agentic_voice.languages import normalize_arabic, normalize_digits

from agent_lab.checks.record import TurnRecord
from agent_lab.checks.suite import ANY, OPERATORS, Expect

# A sentence ends at a stop, a question or exclamation mark, Arabic's question mark (U+061F)
# or an ellipsis (U+2026).
_SENTENCE_END: Final = re.compile("[.!?\u061f\u2026]+(?=\\s|$)")
NOTHING_HEARD: Final = "the caller heard nothing of the reply"


def form(text: str) -> str:
    """`text` in the scorers' form and folded, so words compare alike in either script and
    any case."""
    return normalize_digits(normalize_arabic(text)).casefold()


def same(expected: JsonValue, value: JsonValue) -> bool:
    """Whether `value` is `expected`: text in any case, its spaces around trimmed."""
    if isinstance(expected, str) and isinstance(value, str):
        return form(expected).strip() == form(value).strip()
    return expected == value


def value_differs(expected: Mapping[str, JsonValue], value: JsonValue) -> str | None:
    """What `value` does not do of the operators `expected` holds, or None when it does all."""
    text = form(str(value))
    for operator, wanted in expected.items():
        if operator == "starts_with" and not text.startswith(form(str(wanted))):
            return f"start with {wanted!r}"
        if operator == "contains" and form(str(wanted)) not in text:
            return f"contain {wanted!r}"
        if operator == "matches" and not re.search(str(wanted), str(value)):
            return f"match {wanted!r}"
        if operator == "any_of":
            options = wanted if isinstance(wanted, list) else [wanted]
            if not any(same(option, value) for option in options):
                return f"equal one of {wanted!r}"
    return None


def details_differ(
    wanted: Mapping[str, JsonValue], given: Mapping[str, JsonValue], at: str = ""
) -> str | None:
    """Why the arguments `given` do not hold the details `wanted`, or None when they do."""
    for key, expected in wanted.items():
        name = f"{at}{key}"
        if isinstance(expected, dict) and expected and expected.keys() <= OPERATORS:
            if expected.get("absent") is True:
                if key in given:
                    return f"{name} was given, as {given[key]!r}"
                continue
            if key not in given:
                return f"{name} was not given"
            if (reason := value_differs(expected, given[key])) is not None:
                return f"{name} is {given[key]!r}, which does not {reason}"
        elif isinstance(expected, dict):
            inner = given.get(key)
            if not isinstance(inner, dict):
                return f"{name} is {inner!r}, not a table"
            if (reason := details_differ(expected, inner, f"{name}.")) is not None:
                return reason
        elif key not in given:
            return f"{name} was not given"
        elif not same(expected, given[key]):
            return f"{name} is {given[key]!r}, not {expected!r}"
    return None


def sentences(text: str) -> int:
    """The sentences of `text`: its stops, and at least one."""
    return max(1, len(_SENTENCE_END.findall(text)))


def _calls(expect: Expect, turns: Sequence[TurnRecord]) -> list[str]:
    made = [call for turn in turns for call in turn.tools]
    answered = [call for call in made if call.outcome == "ok"]
    failures: list[str] = []
    for wanted in expect.calls:
        candidates = [call for call in answered if call.tool == wanted.tool]
        if not candidates:
            named = ", ".join(sorted({call.tool for call in made})) or "none"
            failures.append(f"{wanted.tool} was not called and answered (calls made: {named})")
            continue
        reasons = [details_differ(wanted.with_, dict(call.arguments)) for call in candidates]
        if all(reasons):
            failures.append(f"{wanted.tool} was called, but {reasons[-1]}")
    for tool in expect.no_calls:
        called = sorted({call.tool for call in made if tool in (ANY, call.tool)})
        if called:
            failures.append(f"{', '.join(called)} was called, which it was not to be")
    for tool in expect.cancelled:
        if not any(call.tool == tool and call.outcome == "cancelled" for call in made):
            failures.append(f"{tool} was not cancelled")
    return failures


def _reply(expect: Expect, turn: TurnRecord) -> list[str]:
    heard = turn.heard_text()
    if not heard.strip():
        return [NOTHING_HEARD] if expect.of_the_reply() else []
    failures: list[str] = []
    if expect.language is not None:
        spoken = sorted({clause.language for clause in turn.own()})
        if spoken != [expect.language]:
            failures.append(f"the talker's words were heard in {spoken}, not {expect.language}")
    for words in expect.contains:
        if form(words) not in form(heard):
            failures.append(f"the reply heard does not say {words!r}")
    for words in expect.not_contains:
        if form(words) in form(heard):
            failures.append(f"the reply heard says {words!r}")
    if expect.max_sentences is not None and sentences(heard) > expect.max_sentences:
        failures.append(f"the reply heard has {sentences(heard)} sentences")
    if expect.max_words is not None and len(heard.split()) > expect.max_words:
        failures.append(f"the reply heard has {len(heard.split())} words")
    return failures


def _held(expect: Expect, turn: TurnRecord) -> list[str]:
    failures: list[str] = []
    if bool(turn.blocked) != expect.blocked:
        failures.append(f"the guard blocked {turn.blocked} clause(s)")
    if bool(turn.notices) != expect.notice:
        failures.append(f"{turn.notices} failure notice(s) were heard")
    return failures


def turn_failures(expect: Expect, turn: TurnRecord) -> list[str]:
    """What of `expect` one turn does not do (the module's docstring)."""
    return [*_calls(expect, [turn]), *_reply(expect, turn), *_held(expect, turn)]


def call_failures(expect: Expect, turns: Sequence[TurnRecord]) -> list[str]:
    """What of `expect` the call as a whole does not do: the tool calls of every turn, and
    the reply of the last (each turn already held to its guard and notice checks)."""
    if not turns:
        return []
    return [*_calls(expect, turns), *_reply(expect, turns[-1])]
