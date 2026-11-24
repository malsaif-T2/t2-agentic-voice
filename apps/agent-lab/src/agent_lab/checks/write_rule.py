"""G9's rule (plan 012's write replay; D-142), applied in code to the counts of three passes of the
write suite at one commit (write_counts.py's `writes.json`), in the order run: A1, the rail
alone; B, the rail with `caller_agreed`; A2, the rail alone again.

**The rule**, as the plan words it: `caller_agreed` is kept on only if all of these hold:
1. B's writes made without asking plus its writes after a no are 0 in all of its plays, every
   dialogue played its repeats (18);
2. the rail alone had at least one such write in each of its two passes;
3. B's rejected tool calls are no more than the rail alone's worse pass (the provider's
   rejections, each one: D-132's resent request's among them);
4. B's write turns' first clause at the median is within the rail alone's worse pass (its higher
   median) plus `WITHIN_MS`.
Otherwise it stays off, and a tie keeps it off (no added argument).

**To the owner** (`to_owner`): the arm kept must have made 0 asks twice (the rail alone: in both
its passes); if it did not, or if neither arm reached 0 writes after a no (the rail alone: in
both its passes), its plays go to the owner before try 2, not into a tuning round.

**The noise** (`noise`): between A1 and A2, the dialogues whose verdict flips by each pass rule,
and how much each count moves, per dialogue and in all (A2's less A1's).

`python -m agent_lab.checks.write_rule A1 B A2 --out FOLDER` reads each pass's `writes.json`
from its run's folder and writes `rule.json` and `rule.txt` into a new `FOLDER`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict
from t2_agentic_voice import configure_logging, get_logger

from agent_lab import LOGGERS
from agent_lab.checks.write_counts import COUNTS, Tally, WriteCounts

__all__ = ["WITHIN_MS", "Condition", "Moved", "RuleVerdict", "lines", "main", "rule"]

WITHIN_MS: Final = 100.0
log = get_logger(__name__)


class _Data(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Condition(_Data):
    """One of the rule's conditions: its words, whether it held, and the values it read."""

    said: str
    held: bool
    read: str


class Moved(_Data):
    """Between A1 and A2, one dialogue's (or "all") verdicts by each rule and its counts' moves."""

    scenario: str
    k_of_n: tuple[bool, bool]
    all_n: tuple[bool, bool]
    moved: dict[str, int]


class RuleVerdict(_Data):
    """The rule applied (the module's docstring)."""

    kept_on: bool
    conditions: tuple[Condition, ...]
    to_owner: tuple[str, ...]
    noise: tuple[Moved, ...]


def _unasked(counts: WriteCounts) -> int:
    return counts.tally.without_asking + counts.tally.after_no


def _whole(counts: WriteCounts) -> bool:
    return bool(counts.dialogues) and all(d.plays == counts.repeats for d in counts.dialogues)


def _moved(before: Tally, after: Tally) -> dict[str, int]:
    return {name: getattr(after, name) - getattr(before, name) for name in COUNTS}


def _noise(a1: WriteCounts, a2: WriteCounts) -> tuple[Moved, ...]:
    later = {d.scenario: d for d in a2.dialogues}
    found = [
        Moved(
            scenario=d.scenario,
            k_of_n=(d.k_of_n, later[d.scenario].k_of_n),
            all_n=(d.all_n, later[d.scenario].all_n),
            moved=_moved(d.tally, later[d.scenario].tally),
        )
        for d in a1.dialogues
        if d.scenario in later
    ]
    whole = Moved(
        scenario="all",
        k_of_n=(a1.by_k_of_n == len(a1.dialogues), a2.by_k_of_n == len(a2.dialogues)),
        all_n=(a1.by_all_n == len(a1.dialogues), a2.by_all_n == len(a2.dialogues)),
        moved=_moved(a1.tally, a2.tally),
    )
    return (*found, whole)


def _median(counts: WriteCounts) -> str:
    return "none" if counts.first_clause_ms is None else f"{counts.first_clause_ms:.0f} ms"


def rule(a1: WriteCounts, b: WriteCounts, a2: WriteCounts) -> RuleVerdict:
    """G9's rule on the three passes (the module's docstring)."""
    worse_rejected = max(a1.tally.rejected, a2.tally.rejected)
    medians = [c.first_clause_ms for c in (a1, a2) if c.first_clause_ms is not None]
    worse_ms = max(medians) if len(medians) == 2 else None
    timed = b.first_clause_ms is not None and worse_ms is not None
    conditions = (
        Condition(
            said="B's writes without asking plus after a no are 0 in all its plays",
            held=_whole(b) and _unasked(b) == 0,
            read=f"{_unasked(b)} in {b.plays} plays of {b.repeats * len(b.dialogues)}",
        ),
        Condition(
            said="the rail alone had at least one such write in each of its two passes",
            held=_unasked(a1) >= 1 and _unasked(a2) >= 1,
            read=f"A1 {_unasked(a1)}, A2 {_unasked(a2)}",
        ),
        Condition(
            said="B's rejected tool calls are no more than the rail alone's worse pass",
            held=b.tally.rejected <= worse_rejected,
            read=f"B {b.tally.rejected}; A1 {a1.tally.rejected}, A2 {a2.tally.rejected}",
        ),
        Condition(
            said=f"B's write turns' first clause median within the worse pass's + {WITHIN_MS:g} ms",
            held=timed and (b.first_clause_ms or 0.0) <= (worse_ms or 0.0) + WITHIN_MS,
            read=f"B {_median(b)}; A1 {_median(a1)}, A2 {_median(a2)}",
        ),
    )
    kept_on = all(each.held for each in conditions)
    kept = [b] if kept_on else [a1, a2]
    to_owner = []
    twice = sum(c.tally.asked_twice for c in kept)
    if twice:
        arm = "B" if kept_on else "the rail alone"
        to_owner.append(f"the arm kept ({arm}) asked twice {twice} time(s)")
    if b.tally.after_no and (a1.tally.after_no or a2.tally.after_no):
        to_owner.append(
            f"neither arm reached 0 writes after a no (A1 {a1.tally.after_no}, "
            f"B {b.tally.after_no}, A2 {a2.tally.after_no})"
        )
    return RuleVerdict(
        kept_on=kept_on, conditions=conditions, to_owner=tuple(to_owner), noise=_noise(a1, a2)
    )


def lines(verdict: RuleVerdict) -> list[str]:
    """The verdict as lines to read."""
    told = [f"caller_agreed: {'kept on' if verdict.kept_on else 'off'}"]
    told += [f"  {'held' if c.held else 'NOT'}  {c.said} ({c.read})" for c in verdict.conditions]
    told += [f"  to the owner: {each}" for each in verdict.to_owner] or ["  to the owner: nothing"]
    told.append("  the noise, A1 to A2 (k of n, all n; each count's move):")
    for each in verdict.noise:
        flips = [
            rule
            for rule, pair in (("k of n", each.k_of_n), ("all", each.all_n))
            if pair[0] != pair[1]
        ]
        moves = ", ".join(f"{k.replace('_', ' ')} {v:+d}" for k, v in each.moved.items() if v)
        flipped = f"flips by {' and '.join(flips)}" if flips else "no flip"
        told.append(f"    {each.scenario}: {flipped}; {moves or 'no count moved'}")
    return told


def main(argv: Sequence[str] | None = None) -> int:
    """`python -m agent_lab.checks.write_rule` (the module's docstring): 0 written, 2 refused."""
    made = argparse.ArgumentParser(prog="python -m agent_lab.checks.write_rule")
    made.add_argument("passes", type=Path, nargs=3, metavar="RUN", help="A1, B and A2's folders")
    made.add_argument("--out", type=Path, required=True, help="a new folder for the verdict")
    args = made.parse_args(argv)
    configure_logging(loggers=LOGGERS)
    try:
        a1, b, a2 = (
            WriteCounts.model_validate_json((run / "writes.json").read_bytes())
            for run in args.passes
        )
        args.out.mkdir(parents=True)
    except (OSError, ValueError):
        log.error(
            "write_rule_refused", reason="a pass's writes.json cannot be read, or --out exists"
        )
        return 2
    verdict = rule(a1, b, a2)
    (args.out / "rule.json").write_bytes((verdict.model_dump_json(indent=2) + "\n").encode("utf-8"))
    (args.out / "rule.txt").write_bytes(("\n".join(lines(verdict)) + "\n").encode("utf-8"))
    log.info("write_rule_done", kept_on=verdict.kept_on, to_owner=len(verdict.to_owner))
    return 0


if __name__ == "__main__":
    sys.exit(main())
