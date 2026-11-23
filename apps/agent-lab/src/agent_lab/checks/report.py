"""A suite run's report (D-142), ported from the friend's `report` in
`src/voice_agent/scenarios.py`, with both pass rules beside each other where theirs gives one: a
scenario passes **k of n** when at least two thirds of its plays passed (2 of 3), and **all n**
when every play did (theirs). Each scenario's plays, how many passed, both rules, and its
distinct failures; the suite's counts by each rule; whether the judge's verdicts are verified
(None when the suite asks for none); and why the run stopped, if it did. A stopped run's
scenarios count the plays made, so a rule read on fewer plays than the repeats says so (`of`).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from agent_lab.checks.record import PlayRecord
from agent_lab.checks.suite import Suite

# Why a run stopped before its end: the cap, the key's day, or an interrupt.
Stopped = Literal["cap", "daily_limit", "interrupted"]


class _Data(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def k_of_n(passed: int, of: int) -> bool:
    """The k-of-n rule: at least two thirds of `of` plays passed (2 of 3); none of none."""
    return of > 0 and 3 * passed >= 2 * of


class ScenarioResult(_Data):
    """One scenario's plays: made, passed, wanted (the repeats), both rules, its failures."""

    scenario: str
    of: int
    passed: int
    repeats: int
    k_of_n: bool
    all_n: bool
    failures: tuple[str, ...]


class Scorecard(_Data):
    """A suite run's report (the module's docstring)."""

    suite: str
    agent: str
    plays: int
    passed: int
    by_k_of_n: int
    by_all_n: int
    verified: bool | None
    stopped: Stopped | None
    scenarios: tuple[ScenarioResult, ...]


def _failures(record: PlayRecord) -> list[str]:
    found = list(record.failures)
    if record.failure is not None:
        found.append(f"the play could not go on ({record.failure})")
    found += [f"a guard check failed: {v}" for v in record.violations]
    for verdict in record.verdicts:
        if not verdict.passed:
            where = "the call" if verdict.turn is None else f"turn {verdict.turn}"
            found.append(f"{where}: the judge failed {verdict.rubric!r}: {verdict.why}")
    return found


def scorecard(
    name: str,
    suite: Suite,
    records: Sequence[PlayRecord],
    *,
    verified: bool | None,
    stopped: Stopped | None,
) -> Scorecard:
    """The report of `records`, the plays of `suite` (named `name`) made so far."""
    results = []
    for scenario in suite.scenarios:
        plays = [r for r in records if r.scenario == scenario.id]
        passed = sum(r.passed for r in plays)
        failures = dict.fromkeys(f for r in plays for f in _failures(r))
        results.append(
            ScenarioResult(
                scenario=scenario.id,
                of=len(plays),
                passed=passed,
                repeats=suite.repeats,
                k_of_n=k_of_n(passed, len(plays)),
                all_n=bool(plays) and passed == len(plays),
                failures=tuple(failures),
            )
        )
    return Scorecard(
        suite=name,
        agent=suite.agent,
        plays=len(records),
        passed=sum(r.passed for r in records),
        by_k_of_n=sum(r.k_of_n for r in results),
        by_all_n=sum(r.all_n for r in results),
        verified=verified,
        stopped=stopped,
        scenarios=tuple(results),
    )


def _mark(held: bool) -> str:
    return "pass" if held else "FAIL"


def lines(card: Scorecard) -> list[str]:
    """The report as lines to read: a line a scenario and its failures, then the counts."""
    told = [f"{card.suite}: {card.agent}, {card.plays} plays"]
    if card.verified is False:
        told.append("  the judge's verdicts are unverified (no calibration met)")
    for result in card.scenarios:
        rules = f"k of n {_mark(result.k_of_n)}, all {_mark(result.all_n)}"
        told.append(f"  {result.passed} of {result.of}  {result.scenario}  ({rules})")
        told += [f"        {failure}" for failure in result.failures]
    count = len(card.scenarios)
    told.append(f"  {card.by_k_of_n} of {count} scenarios pass k of n, {card.by_all_n} pass all")
    if card.stopped is not None:
        told.append(f"  stopped early: {card.stopped}")
    return told
