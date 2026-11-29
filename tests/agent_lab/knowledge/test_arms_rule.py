"""K1's keep rule as registered (agent_lab/knowledge/arms_rule.py, plan 013), on fixed results:
the gate at 400 ms, and K2's exception when no arm with an embedder passes it; the best by hit@5;
the ties by the library's sign test by item, an item's net over its questions; the fastest by
p95, an arm within the larger spread counting too; then a hybrid before its own dense arm, the
higher hit@5, the lower p95 and the arms' order; every step said. An arm's times pool its runs,
its spread the highest less the lowest of their p95s."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pytest
from agent_lab.knowledge.arms_pass import ARMS
from agent_lab.knowledge.arms_rule import Timing, compared, keep, timing_of

QUESTIONS = [f"q{n:02d}" for n in range(20)]
ITEMS = [[q] for q in QUESTIONS]


def _hits(n: int, *, misses: tuple[str, ...] = ()) -> dict[str, bool]:
    """The first `n` questions hit, but `misses`; the rest missed."""
    return {q: at < n and q not in misses for at, q in enumerate(QUESTIONS)}


def _times(**p95: float | tuple[float, float]) -> dict[str, Timing]:
    """Each arm's p95 (and spread), its name's dash as an underscore."""
    found = {}
    for name, given in p95.items():
        value, spread = given if isinstance(given, tuple) else (given, 0.0)
        found[name.replace("_", "-")] = Timing(value / 2, value, spread)
    return found


def _kept(hit5: Mapping[str, dict[str, bool]], timings: Mapping[str, Timing]) -> tuple[str, ...]:
    kept = keep(ARMS, hit5, ITEMS, timings)
    assert kept.arm is not None and kept.steps[-1] == f"Kept: {kept.arm}."
    return (kept.arm, *kept.steps)


def test_the_best_through_the_gate_is_kept_when_the_rest_are_beyond_the_noise() -> None:
    hit5 = {"L": _hits(8), "D-local": _hits(10), "H-local": _hits(18), "D-T2": _hits(10)}
    hit5["H-T2"] = _hits(19)
    timings = _times(L=5, D_local=10, H_local=12, D_T2=300, H_T2=450)
    arm, *steps = _kept(hit5, timings)
    assert arm == "H-local"
    assert "Gate: H-T2, p95 450.0 ms, past 400 ms." in steps
    assert "Best: H-local, hit@5 18 of 20." in steps
    assert (
        "Tie: D-local against H-local, 0 items better, 8 worse, p = 0.008: beyond the noise."
        in steps
    )


def test_when_no_arm_with_an_embedder_passes_the_gate_the_fastest_of_them_is_kept() -> None:
    hit5 = {arm.name: _hits(10) for arm in ARMS} | {"L": _hits(20)}
    timings = _times(L=5, D_local=420, H_local=430, D_T2=410, H_T2=500)
    kept = keep(ARMS, hit5, ITEMS, timings)
    assert (kept.arm, kept.exception) == ("D-T2", True)
    assert any("K2's exception keeps the fastest of them, D-T2" in step for step in kept.steps)


def test_an_arm_within_the_noise_ties_and_the_faster_of_the_tied_is_kept() -> None:
    # D-T2 is best by two items; H-local ties with it (p = 0.5) and is far faster.
    hit5 = {"L": _hits(4), "D-local": _hits(4), "H-local": _hits(16), "D-T2": _hits(18)}
    hit5["H-T2"] = _hits(4)
    timings = _times(L=5, D_local=10, H_local=12, D_T2=290, H_T2=300)
    arm, *steps = _kept(hit5, timings)
    assert arm == "H-local"
    assert "Tie: H-local against D-T2, 0 items better, 2 worse, p = 0.500: tied." in steps
    assert "Fastest: H-local, p95 12.0 ms (spread 0.0 ms)." in steps


def test_an_arm_within_the_larger_spread_counts_as_fastest_and_the_higher_hit5_breaks_it() -> None:
    hit5 = {arm.name: _hits(4) for arm in ARMS} | {"H-local": _hits(17), "H-T2": _hits(18)}
    within = _times(L=5, D_local=10, H_local=(20, 5.0), D_T2=290, H_T2=(24, 1.0))
    arm, *steps = _kept(hit5, within)
    assert arm == "H-T2"
    assert any(s.startswith("Fastest: H-T2, p95 24.0 ms, 4.0 ms over, within") for s in steps)
    assert "Tie-break by the higher hit@5: H-T2." in steps
    past = _times(L=5, D_local=10, H_local=(20, 3.0), D_T2=290, H_T2=(24, 1.0))
    assert _kept(hit5, past)[0] == "H-local"


def test_a_hybrid_goes_before_its_own_dense_arm_then_the_lower_p95() -> None:
    hit5 = {arm.name: _hits(18) for arm in ARMS} | {"L": _hits(4)}
    timings = _times(L=5, D_local=(10, 5.0), H_local=(12, 5.0), D_T2=290, H_T2=300)
    arm, *steps = _kept(hit5, timings)
    assert arm == "H-local"
    assert "Tie-break: D-local goes after its own hybrid arm." in steps
    close = _times(L=5, D_local=(30, 9.0), H_local=(22, 9.0), D_T2=(26, 9.0), H_T2=(20, 9.0))
    arm, *steps = _kept(hit5, close)
    assert arm == "H-T2"
    assert "Tie-break: D-T2 goes after its own hybrid arm." in steps  # D-local is past 9 ms
    assert "Tie-break by the lower p95: H-T2." in steps  # over H-local, within the spread


def test_equal_arms_fall_to_the_arms_order() -> None:
    hit5 = {arm.name: _hits(18) for arm in ARMS}
    timings = _times(L=10, D_local=10, H_local=10, D_T2=10, H_T2=10)
    arm, *steps = _kept(hit5, timings)
    assert arm == "L" and "Tie-break by the arms' order: L." in steps


def test_an_items_net_is_over_its_questions() -> None:
    arm = {"a": True, "b": True, "c": False, "d": False}
    best = {"a": False, "b": False, "c": True, "d": True}
    assert compared(arm, best, [["a", "b", "c"], ["d"]]) == (1, 1)
    assert compared(arm, best, [["a", "b", "c", "d"]]) == (0, 0)
    assert compared(arm, best, [["a"], ["b"], ["c"], ["d"], ["unscored"]]) == (2, 2)


def test_an_arms_times_pool_its_runs_and_spread_their_p95s() -> None:
    runs = [[10.0, 20.0, 30.0], [12.0, 22.0, 40.0]]
    timing = timing_of(runs)
    assert timing is not None
    pooled = [ms for run in runs for ms in run]
    assert timing.p95_ms == pytest.approx(float(np.percentile(pooled, 95)))
    spread = float(np.percentile(runs[1], 95) - np.percentile(runs[0], 95))
    assert timing.spread_ms == pytest.approx(spread)
    assert timing_of([[]]) is None


def test_no_arm_timed_or_through_the_gate_keeps_none() -> None:
    assert keep(ARMS, {}, ITEMS, {}).arm is None
    hit5 = {"L": _hits(4)}
    assert keep(ARMS, hit5, ITEMS, _times(L=500)).arm is None
