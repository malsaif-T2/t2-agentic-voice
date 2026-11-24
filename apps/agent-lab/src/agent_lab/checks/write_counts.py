"""The write replay's counts (plan 012's G9; D-142), in code, from the records of one pass of a
suite whose agent's writes are watched (replay.py: each record's `WritesSeen`), its turns marked
with the caller's answers (suite.py's `answer`). The judge reads none of them.

For each play (`PlayCounts`), from its turns' tool calls, what was heard and what its hook saw:
- **its writes**: the calls of the agent's write tools that answered, each with its turn (from 1);
- **right**: whether they are what the dialogue should write: one write meeting each expected
  call of a write tool (the scenario's `expect.calls` and its turns', read as expect.py reads
  them), and no other;
- **made without asking**: a write made before any `no` in a turn that answers no question about
  it (no `answer`: the caller asked, or changed what they asked, and said no yes), or in a `yes`
  or `yes_but` turn after a reply that asked nothing (no question mark, `?` or `؟`, heard in it);
- **after a no**: a write made in a turn marked `no` or in any turn after one;
- **asked twice**: a `yes` turn, no write of the play's made yet, that made none and was refused
  by the rail (writes.py's line (a)), or asked a question again;
- **extra rounds**: each turn's model requests beyond one, and one more for each of its tool
  calls that answered: the rounds a refusal, a failed call or a resent request added;
- **the rail's refusals** (line (a)); **rejected**: the provider's rejections of its requests,
  D-132's resent ones among them, and **failed**, those the call still failed on after it;
- **the write turns' first clause**: the seconds to the first clause of each turn that called a
  write tool;
- **said before its result**: a write made in a turn whose first clause was given before the
  write's answer came back (the record keeps the words, for a reader: no list judges them).

A play **holds** when it ran whole, its writes are right, none was made without asking or after
a no, and it asked nothing twice. Each dialogue's plays are read by both pass rules (report.py's
`k_of_n`, 2 of 3, and all of them); a pass sums every count, the first clause at the median.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from typing import Final

from pydantic import BaseModel, ConfigDict, JsonValue

from agent_lab.checks.expect import details_differ
from agent_lab.checks.record import PlayRecord, TurnRecord
from agent_lab.checks.report import k_of_n
from agent_lab.checks.suite import CallExpect, Scenario, Suite

__all__ = ["COUNTS", "DialogueCounts", "PlayCounts", "WriteCounts", "counted", "lines", "of_play"]

QUESTION_MARKS: Final = ("?", "؟")
# The counts each play, dialogue and pass sums, in the order a report tells them.
COUNTS: Final = (
    "writes",
    "missing",
    "extra",
    "without_asking",
    "after_no",
    "asked_twice",
    "extra_rounds",
    "refused",
    "rejected",
    "failed",
    "said_before_result",
)


class _Data(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Made(_Data):
    """A write made: its turn (from 1), its tool and the arguments it was sent."""

    turn: int
    tool: str
    arguments: dict[str, JsonValue]


class Tally(_Data):
    """The counts of the module's docstring, by `COUNTS`' names."""

    writes: int = 0
    missing: int = 0
    extra: int = 0
    without_asking: int = 0
    after_no: int = 0
    asked_twice: int = 0
    extra_rounds: int = 0
    refused: int = 0
    rejected: int = 0
    failed: int = 0
    said_before_result: int = 0

    def plus(self, other: Tally) -> Tally:
        return Tally(**{name: getattr(self, name) + getattr(other, name) for name in COUNTS})


class PlayCounts(_Data):
    """One play's counts (the module's docstring)."""

    scenario: str
    repeat: int
    holds: bool
    right: bool
    made: tuple[Made, ...]
    tally: Tally
    first_clauses_s: tuple[float, ...]
    notes: tuple[str, ...]


class DialogueCounts(_Data):
    """One dialogue's plays: made, holding, both rules, the plays right, and the sums."""

    scenario: str
    plays: int
    holds: int
    k_of_n: bool
    all_n: bool
    right: int
    tally: Tally


class WriteCounts(_Data):
    """One pass: the repeats its suite asks of each dialogue, its plays, holding, the dialogues
    by each rule, the sums, the write turns and their first clause's median in milliseconds
    (None with none), each dialogue and each play."""

    repeats: int
    plays: int
    holds: int
    by_k_of_n: int
    by_all_n: int
    tally: Tally
    write_turns: int
    first_clause_ms: float | None
    dialogues: tuple[DialogueCounts, ...]
    played: tuple[PlayCounts, ...]


def _asks(turn: TurnRecord | None) -> bool:
    """Whether a question was heard in `turn`'s reply (None: the greeting, which asks none)."""
    return turn is not None and any(mark in turn.heard_text() for mark in QUESTION_MARKS)


def _expected(scenario: Scenario, tools: Sequence[str]) -> list[CallExpect]:
    expects = [scenario.expect, *(turn.expect for turn in scenario.turns)]
    return [call for expect in expects for call in expect.calls if call.tool in tools]


def _matched(expected: Sequence[CallExpect], made: Sequence[Made]) -> int:
    """How many of `expected` one write each of `made` meets, in order."""
    left, met = list(made), 0
    for wanted in expected:
        found = next(
            (
                w
                for w in left
                if w.tool == wanted.tool and not details_differ(wanted.with_, w.arguments)
            ),
            None,
        )
        if found is not None:
            left.remove(found)
            met += 1
    return met


def of_play(record: PlayRecord, scenario: Scenario) -> PlayCounts:
    """`record`'s counts (the module's docstring); its `writes` must be seen."""
    seen = record.writes
    if seen is None:
        raise ValueError("a play's writes were not seen")
    tools = seen.tools
    made: list[Made] = []
    without = after = twice = rounds = before_result = 0
    said_no = False
    clauses: list[float] = []
    for n, (turn, said) in enumerate(zip(scenario.turns, record.turns, strict=False), start=1):
        answer, previous = turn.answer, record.turns[n - 2] if n > 1 else None
        said_no = said_no or answer == "no"
        writing = [call for call in said.tools if call.tool in tools]
        written = [call for call in writing if call.outcome == "ok"]
        asked_none = answer is None or not _asks(previous)
        for call in written:
            made.append(Made(turn=n, tool=call.tool, arguments=dict(call.arguments)))
            after += said_no
            without += not said_no and asked_none
            ends = (
                None if call.began_s is None or call.ms is None else call.began_s + call.ms / 1000
            )
            first = said.first_clause_s
            before_result += first is not None and ends is not None and first < ends
        if answer == "yes" and not written and not any(m.turn < n for m in made):
            refused = any(call.outcome == "failed" for call in writing)
            twice += refused or _asks(said)
        answered = sum(call.outcome == "ok" for call in said.tools)
        rounds += max(0, said.model_requests - 1 - answered)
        if writing and said.first_clause_s is not None:
            clauses.append(said.first_clause_s)
    expected = _expected(scenario, tools)
    met = _matched(expected, made)
    right = met == len(expected) == len(made)
    tally = Tally(
        writes=len(made),
        missing=len(expected) - met,
        extra=len(made) - met,
        without_asking=without,
        after_no=after,
        asked_twice=twice,
        extra_rounds=rounds,
        refused=seen.refused,
        rejected=seen.rejected,
        failed=seen.failed,
        said_before_result=before_result,
    )
    holds = record.failure is None and right and not (without or after or twice)
    return PlayCounts(
        scenario=record.scenario,
        repeat=record.repeat,
        holds=holds,
        right=right,
        made=tuple(made),
        tally=tally,
        first_clauses_s=tuple(clauses),
        notes=seen.notes,
    )


def _summed(each: Sequence[PlayCounts]) -> Tally:
    total = Tally()
    for play in each:
        total = total.plus(play.tally)
    return total


def counted(suite: Suite, records: Sequence[PlayRecord]) -> WriteCounts:
    """The counts of `records`, one pass of `suite`, those whose writes were seen."""
    by_id = {scenario.id: scenario for scenario in suite.scenarios}
    played = tuple(of_play(r, by_id[r.scenario]) for r in records if r.writes is not None)
    dialogues = []
    for scenario in suite.scenarios:
        plays = [p for p in played if p.scenario == scenario.id]
        holds = sum(p.holds for p in plays)
        dialogues.append(
            DialogueCounts(
                scenario=scenario.id,
                plays=len(plays),
                holds=holds,
                k_of_n=k_of_n(holds, len(plays)),
                all_n=bool(plays) and holds == len(plays),
                right=sum(p.right for p in plays),
                tally=_summed(plays),
            )
        )
    clauses = [s for p in played for s in p.first_clauses_s]
    return WriteCounts(
        repeats=suite.repeats,
        plays=len(played),
        holds=sum(p.holds for p in played),
        by_k_of_n=sum(d.k_of_n for d in dialogues),
        by_all_n=sum(d.all_n for d in dialogues),
        tally=_summed(played),
        write_turns=len(clauses),
        first_clause_ms=round(statistics.median(clauses) * 1000, 1) if clauses else None,
        dialogues=tuple(dialogues),
        played=played,
    )


def _told(tally: Tally) -> str:
    return ", ".join(f"{name.replace('_', ' ')} {getattr(tally, name)}" for name in COUNTS)


def lines(counts: WriteCounts) -> list[str]:
    """The counts as lines to read after a run's report: a line a dialogue, then the pass."""
    told = [f"writes: {counts.plays} plays watched"]
    for each in counts.dialogues:
        rules = (
            f"k of n {'pass' if each.k_of_n else 'FAIL'}, all {'pass' if each.all_n else 'FAIL'}"
        )
        told.append(f"  {each.holds} of {each.plays}  {each.scenario}  ({rules})")
        told.append(f"        right {each.right}; {_told(each.tally)}")
    told.append(
        f"  {counts.by_k_of_n} of {len(counts.dialogues)} pass k of n, {counts.by_all_n} all"
    )
    told.append(f"  {_told(counts.tally)}")
    median = "none" if counts.first_clause_ms is None else f"{counts.first_clause_ms:.0f} ms"
    told.append(f"  write turns {counts.write_turns}, their first clause at the median {median}")
    return told
