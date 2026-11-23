"""A suite run's report (agent_lab/checks/report.py): both pass rules beside each other, k of n
(2 of 3) and all n (the friend's), for each scenario and in the suite's counts; each scenario's
failures once, a stuck play, a guard check and a failed rubric among them; unverified verdicts
and an early stop said."""

from __future__ import annotations

from agent_lab.checks.record import PlayRecord, Verdict
from agent_lab.checks.report import k_of_n, lines, scorecard
from agent_lab.checks.suite import Suite

from tests.agent_lab.checks.support import heard, turn

SUITE = Suite.model_validate(
    {
        "agent": "clinic",
        "scenarios": [
            {"id": id_, "language": "en", "turns": [{"says": "Hi."}]}
            for id_ in ("all_three", "two_of_three", "one_of_three")
        ],
    }
)


def _play(scenario: str, repeat: int, *, passed: bool) -> PlayRecord:
    failures = () if passed else ("turn 1: the reply heard does not say 'nine'",)
    return PlayRecord(
        scenario=scenario,
        repeat=repeat,
        turns=(turn("Hi.", *heard("Hello.")),),
        failures=failures,
    )


def test_the_k_of_n_rule_is_two_thirds_of_the_plays() -> None:
    assert [k_of_n(passed, 3) for passed in range(4)] == [False, False, True, True]
    assert (k_of_n(1, 1), k_of_n(0, 1), k_of_n(1, 2), k_of_n(0, 0)) == (True, False, False, False)


def test_both_rules_are_reported_for_each_scenario_and_counted_for_the_suite() -> None:
    passes = {"all_three": (1, 1, 1), "two_of_three": (1, 0, 1), "one_of_three": (0, 0, 1)}
    records = [
        _play(name, repeat, passed=bool(flag))
        for repeat in range(1, 4)
        for name, flags in passes.items()
        for flag in [flags[repeat - 1]]
    ]
    card = scorecard("clinic", SUITE, records, verified=None, stopped=None)
    rows = {r.scenario: (r.passed, r.of, r.k_of_n, r.all_n) for r in card.scenarios}
    assert rows == {
        "all_three": (3, 3, True, True),
        "two_of_three": (2, 3, True, False),
        "one_of_three": (1, 3, False, False),
    }
    assert (card.plays, card.passed, card.by_k_of_n, card.by_all_n) == (9, 6, 2, 1)
    told = lines(card)
    assert "  2 of 3  two_of_three  (k of n pass, all FAIL)" in told
    assert "        turn 1: the reply heard does not say 'nine'" in told
    assert told[-1] == "  2 of 3 scenarios pass k of n, 1 pass all"
    assert told.count("        turn 1: the reply heard does not say 'nine'") == 2  # once each


def test_a_stuck_play_a_guard_check_a_failed_rubric_and_an_early_stop_are_said() -> None:
    record = PlayRecord(
        scenario="all_three",
        repeat=1,
        turns=(turn("Hi."),),
        violations=("rule A: a claim with no record",),
        failure="stuck",
        verdicts=(Verdict(turn=1, rubric="Greets.", passed=False, why="silent", verified=False),),
    )
    card = scorecard("clinic", SUITE, [record], verified=False, stopped="cap")
    (first, *_) = card.scenarios
    assert first.failures == (
        "the play could not go on (stuck)",
        "a guard check failed: rule A: a claim with no record",
        "turn 1: the judge failed 'Greets.': silent",
    )
    told = lines(card)
    assert "  the judge's verdicts are unverified (no calibration met)" in told
    assert told[-1] == "  stopped early: cap"
    assert [r.of for r in card.scenarios] == [1, 0, 0]  # the plays made, not the repeats
