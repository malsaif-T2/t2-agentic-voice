"""K1's keep rule, as registered (plan 013's "The measurement, registered before any result"),
on dev, each step said as it is taken (`Kept.steps`):

1. **The gate**: the arms whose K2 p95 is at most `GATE_MS`. When no arm with an embedder
   passes it, K2's exception decides: the fastest arm with an embedder is kept, told as a miss.
2. **The best**: of the arms through the gate, the highest hit@5 (on the model's queries), the
   lower p95 then the arms' order between equals.
3. **The ties**: an arm not beyond the noise from the best, by the library's two-sided sign test
   by item (p of `NOISE` or more), ties with it; each item's net is its questions' hits by the
   arm less the best's.
4. **The fastest**: of the tied set (the best and every arm tied with it), the lowest p95; an arm
   whose p95 is within the larger of its own spread and that arm's counts as fastest too (an
   arm's spread: the highest less the lowest of its runs' p95s).
5. **The tie-breaks**, while several remain: a hybrid arm before its own dense arm, then the
   higher hit@5, then the lower p95, then the arms' order.

An arm's times (`Timing`, from its runs' searches in milliseconds, `timing_of`): p50 and p95
over every run's searches together, and the spread.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from t2_agentic_voice.evals import sign_test

from agent_lab.knowledge.arms_metrics import percentile
from agent_lab.knowledge.arms_pass import Arm

__all__ = ["GATE_MS", "NOISE", "Kept", "Timing", "compared", "keep", "timing_of"]

# K2's target for an arm's p95, and the p-value from which an arm ties with the best.
GATE_MS: Final = 400.0
NOISE: Final = 0.05


@dataclass(frozen=True)
class Timing:
    """An arm's search times: p50 and p95 over its runs together, and their spread."""

    p50_ms: float
    p95_ms: float
    spread_ms: float


@dataclass(frozen=True)
class Kept:
    """The arm kept (None when no arm can be), every step said, and whether K2's exception
    kept it (a miss to tell)."""

    arm: str | None
    steps: tuple[str, ...]
    exception: bool = False


def timing_of(runs: Sequence[Sequence[float]]) -> Timing | None:
    """The times of an arm's `runs` (the module's docstring); None for no search."""
    pooled = [ms for run in runs for ms in run]
    p50, p95 = percentile(pooled, 50), percentile(pooled, 95)
    each = [p for run in runs if (p := percentile(run, 95)) is not None]
    if p50 is None or p95 is None:
        return None
    return Timing(p50, p95, max(each) - min(each))


def compared(
    arm: Mapping[str, bool], best: Mapping[str, bool], items: Sequence[Sequence[str]]
) -> tuple[int, int]:
    """The items on which `arm` is better and worse than `best`: each item's net over its
    questions scored by both."""
    better = worse = 0
    for item in items:
        net = sum(int(arm[q]) - int(best[q]) for q in item if q in arm and q in best)
        better, worse = better + (net > 0), worse + (net < 0)
    return better, worse


def keep(
    arms: Sequence[Arm],
    hit5: Mapping[str, Mapping[str, bool]],
    items: Sequence[Sequence[str]],
    timings: Mapping[str, Timing],
) -> Kept:
    """The arm K1's rule keeps (the module's docstring), from each arm's hit@5 by question
    (`hit5`), the set's `items` (their questions' ids) and each arm's `timings`."""
    order = {arm.name: n for n, arm in enumerate(arms)}
    timed = [arm for arm in arms if arm.name in timings and arm.name in hit5]
    steps: list[str] = []
    if not timed:
        return Kept(None, ("No arm was timed and scored: none is kept.",))

    def p95(arm: Arm) -> float:
        return timings[arm.name].p95_ms

    def hits(arm: Arm) -> int:
        return sum(hit5[arm.name].values())

    passed = []
    for arm in timed:
        through = p95(arm) <= GATE_MS
        passed += [arm] if through else []
        said = "at most" if through else "past"
        steps.append(f"Gate: {arm.name}, p95 {p95(arm):.1f} ms, {said} {GATE_MS:.0f} ms.")
    embedded = [arm for arm in timed if arm.embedder is not None]
    if embedded and not any(arm.embedder is not None for arm in passed):
        fastest = min(embedded, key=lambda arm: (p95(arm), order[arm.name]))
        steps.append(
            f"Every arm with an embedder is past {GATE_MS:.0f} ms at p95: K2's exception keeps "
            f"the fastest of them, {fastest.name} at {p95(fastest):.1f} ms, told as a miss with "
            "its step named."
        )
        return Kept(fastest.name, (*steps, f"Kept: {fastest.name}."), exception=True)
    if not passed:
        return Kept(None, (*steps, "No arm is through the gate: none is kept."))
    best = max(passed, key=lambda arm: (hits(arm), -p95(arm), -order[arm.name]))
    of = len(hit5[best.name])
    steps.append(f"Best: {best.name}, hit@5 {hits(best)} of {of}.")
    tied = [best]
    for arm in passed:
        if arm is best:
            continue
        better, worse = compared(hit5[arm.name], hit5[best.name], items)
        p = sign_test(better, worse)
        tied += [arm] if p >= NOISE else []
        said = "tied" if p >= NOISE else "beyond the noise"
        steps.append(
            f"Tie: {arm.name} against {best.name}, {better} items better, {worse} worse, "
            f"p = {p:.3f}: {said}."
        )
    return _fastest(tied, steps, timings, hits, order)


def _fastest(
    tied: list[Arm],
    steps: list[str],
    timings: Mapping[str, Timing],
    hits: Callable[[Arm], int],
    order: Mapping[str, int],
) -> Kept:
    """Steps 4 and 5 of the rule (the module's docstring) over the `tied` set."""

    def p95(arm: Arm) -> float:
        return timings[arm.name].p95_ms

    lowest = min(tied, key=lambda arm: (p95(arm), order[arm.name]))
    spread = timings[lowest.name].spread_ms
    steps.append(f"Fastest: {lowest.name}, p95 {p95(lowest):.1f} ms (spread {spread:.1f} ms).")
    fastest = [lowest]
    for arm in tied:
        if arm is lowest:
            continue
        allowed = max(timings[arm.name].spread_ms, spread)
        gap = p95(arm) - p95(lowest)
        within = gap <= allowed
        fastest += [arm] if within else []
        said = "within" if within else "past"
        steps.append(
            f"Fastest: {arm.name}, p95 {p95(arm):.1f} ms, {gap:.1f} ms over, {said} the larger "
            f"spread, {allowed:.1f} ms: {'fastest too' if within else 'not fastest'}."
        )
    if len(fastest) > 1:
        hybrids = {arm.embedder for arm in fastest if arm.mode == "hybrid"}
        for arm in [a for a in fastest if a.mode == "dense" and a.embedder in hybrids]:
            fastest.remove(arm)
            steps.append(f"Tie-break: {arm.name} goes after its own hybrid arm.")
    if len(fastest) > 1:
        most = max(hits(arm) for arm in fastest)
        fastest = _narrowed(fastest, [a for a in fastest if hits(a) == most], "higher hit@5", steps)
    if len(fastest) > 1:
        low = min(p95(arm) for arm in fastest)
        fastest = _narrowed(fastest, [a for a in fastest if p95(a) == low], "lower p95", steps)
    if len(fastest) > 1:
        first = min(fastest, key=lambda arm: order[arm.name])
        fastest = _narrowed(fastest, [first], "arms' order", steps)
    kept = fastest[0]
    return Kept(kept.name, (*steps, f"Kept: {kept.name}."))


def _narrowed(before: list[Arm], after: list[Arm], by: str, steps: list[str]) -> list[Arm]:
    if len(after) < len(before):
        names = ", ".join(arm.name for arm in after)
        steps.append(f"Tie-break by the {by}: {names}.")
    return after
