"""What a pass of the arms reads as (plan 013's K1): its metrics by arm and variant
(arms_metrics.py), each arm's times and the keep rule on them (arms_rule.py), and the report's
lines (arms_report.py).

- **On dev** (`dev_report`): every arm's metrics on each variant; each arm's times, K2's warm
  runs' when they ran (arms_times.py's `warm_timings`), else the pass's own as a stand-in, its
  searches on both variants together, its first left out; the keep rule on the model's queries
  when they were recorded, else on the questions as asked, each arm's hit@5 by question and the
  set's items (split.py's) for its sign test, and the arm it kept; and every search as a JSON
  line (`search_lines`), with its question's expected chunks, for dev's failure analysis.
- **On held-out** (`held_out_report`): the one arm's metrics on each variant and its aggregates
  by group (arms_held_out.py), nothing by question.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from agent_lab.knowledge.arms_held_out import aggregates
from agent_lab.knowledge.arms_metrics import K, arm_metrics, ranks, search_ms
from agent_lab.knowledge.arms_pass import Arm, Pass, Variant
from agent_lab.knowledge.arms_report import Head, SetFacts, dev_lines, held_out_lines
from agent_lab.knowledge.arms_rule import Kept, Timing, keep, timing_of
from agent_lab.knowledge.eval_set import EvalSet, Question
from agent_lab.knowledge.split import items

__all__ = ["Read", "dev_report", "held_out_report", "search_lines"]


@dataclass(frozen=True)
class Read:
    """A pass and what it is read with: the set, the side's questions, the arms, each answerable
    question's expected chunks, each chunk's characters and the variants run."""

    eval_set: EvalSet
    questions: tuple[Question, ...]
    arms: tuple[Arm, ...]
    found: Pass
    wanted: Mapping[str, tuple[str, ...]]
    sizes: Mapping[str, int]
    variants: tuple[Variant, ...]


def dev_report(
    read: Read, head: Head, facts: SetFacts, warm: Mapping[str, Timing] | None = None
) -> tuple[list[str], Kept]:
    """The dev report's lines and the arm kept (the module's docstring); `warm` each arm's
    times in K2's warm runs, when they ran."""
    found, questions, wanted = read.found, read.questions, read.wanted
    metrics = {
        v: [arm_metrics(found, questions, wanted, read.sizes, arm.name, v) for arm in read.arms]
        for v in read.variants
    }
    timings: dict[str, Timing] = dict(warm or {})
    for arm in read.arms if warm is None else ():
        if (timing := timing_of([search_ms(found, arm.name)])) is not None:
            timings[arm.name] = timing
    rule = read.variants[-1]
    hit5 = {
        arm.name: {
            question: rank is not None and rank <= K
            for question, rank in ranks(found, questions, wanted, arm.name, rule).items()
        }
        for arm in read.arms
    }
    linked = [item.questions for item in items(read.eval_set.questions)]
    kept = keep(read.arms, hit5, linked, timings)
    failed = sorted({question for question, _ in found.failed})
    left = (failed, sorted(found.no_search))
    return dev_lines(head, facts, metrics, timings, kept, left, warm=warm is not None), kept


def held_out_report(read: Read, head: Head) -> list[str]:
    """The held-out report's lines: aggregates alone (the module's docstring)."""
    (arm,) = read.arms
    found, questions, wanted = read.found, read.questions, read.wanted
    metrics = {
        v: arm_metrics(found, questions, wanted, read.sizes, arm.name, v) for v in read.variants
    }
    by_variant = {v: ranks(found, questions, wanted, arm.name, v) for v in read.variants}
    item_of = {q: item.id for item in items(read.eval_set.questions) for q in item.questions}
    types = {document.id: document.type for document in read.eval_set.documents}
    shown = aggregates(questions, item_of, by_variant, types)
    left = (len({question for question, _ in found.failed}), len(found.no_search))
    return held_out_lines(head, arm.name, metrics, shown, left)


def search_lines(found: Pass, wanted: Mapping[str, tuple[str, ...]]) -> Iterator[bytes]:
    """Each of a dev pass's searches as one JSON line, UTF-8 with an LF."""
    for search in found.searched:
        line = {
            "question": search.question,
            "variant": search.variant,
            "arm": search.arm,
            "expected": list(wanted.get(search.question, ())),
            "hits": [list(hit) for hit in search.hits],
            "ms": round(search.ms, 3),
        }
        yield (json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8")
