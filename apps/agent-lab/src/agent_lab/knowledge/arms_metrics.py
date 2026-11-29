"""K1's metrics by arm (plan 013's "The measurement, registered before any result"), from a
pass's searches (arms_pass.py), on one variant:

- **hit@k**, for k = 1 to `K`: the answerable questions with an expected chunk among the first k
  returned, of those scored (every answerable one but those a provider failure left out); on the
  model's queries a no-search question is a miss.
- **The characters read at each k**: the median, over the answerable questions searched, of the
  first k passages' text together, each as the search tool hands it over (whole: a chunk is at
  most the tool's `PASSAGE_CHARS`); and **the characters returned**, every passage of a search,
  median and 90th percentile over every question searched.
- **The top-1 margin**: the first result's score less the second's, on the arm's own list's
  scale, at the 10th, 50th and 90th percentiles, for the answerable questions apart from those
  with no answer; reported, not ruled (the search applies no score floor).
- **The no-search questions** of the model's queries, counted apart.

Percentiles are numpy's (linear between ranks). `ranks` gives each scored question's first
expected rank, which the keep rule's sign test and held-out's aggregates read.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np

from agent_lab.knowledge.arms_pass import Pass, Searched, Variant
from agent_lab.knowledge.eval_set import Question
from agent_lab.knowledge.ranking import TOP

__all__ = [
    "ArmMetrics",
    "K",
    "Spread",
    "arm_metrics",
    "first_rank",
    "percentile",
    "ranks",
    "search_ms",
]

# The deepest k reported: every hit a search returns.
K: Final = TOP


@dataclass(frozen=True)
class Spread:
    """A measure's 10th, 50th and 90th percentiles."""

    p10: float
    p50: float
    p90: float


@dataclass(frozen=True)
class ArmMetrics:
    """One arm's K1 metrics on one variant (the module's docstring)."""

    arm: str
    variant: Variant
    scored: int
    hits: tuple[int, ...]
    chars: tuple[float | None, ...]
    returned: tuple[float, float] | None
    answerable_margin: Spread | None
    no_answer_margin: Spread | None
    no_search: int

    def rate(self, k: int) -> float | None:
        """hit@`k` as a share of the questions scored; None when none was."""
        return self.hits[k - 1] / self.scored if self.scored else None


def percentile(values: Sequence[float], q: float) -> float | None:
    """The `q`th percentile of `values` (numpy's, linear); None for no value."""
    return float(np.percentile(np.asarray(values, dtype=np.float64), q)) if values else None


def first_rank(hits: Sequence[tuple[str, float]], wanted: Collection[str]) -> int | None:
    """The rank (from 1) of the first of `hits` that is `wanted`; None when none is."""
    return next((rank for rank, (chunk, _) in enumerate(hits, 1) if chunk in wanted), None)


def ranks(
    found: Pass,
    questions: Sequence[Question],
    expected: Mapping[str, Collection[str]],
    arm: str,
    variant: Variant,
) -> dict[str, int | None]:
    """Each scored answerable question's first expected rank by `arm` on `variant`, by id; None
    for a miss (a no-search question's among them)."""
    searched = found.of(arm, variant)
    kept: dict[str, int | None] = {}
    for question in questions:
        if not question.answerable or (question.id, variant) in found.failed:
            continue
        search = searched.get(question.id)
        kept[question.id] = (
            None if search is None else first_rank(search.hits, expected[question.id])
        )
    return kept


def arm_metrics(
    found: Pass,
    questions: Sequence[Question],
    expected: Mapping[str, Collection[str]],
    sizes: Mapping[str, int],
    arm: str,
    variant: Variant,
) -> ArmMetrics:
    """`arm`'s metrics on `variant` over `questions` (the module's docstring); `sizes` gives each
    chunk's characters by its id."""
    by_rank = ranks(found, questions, expected, arm, variant)
    searched = found.of(arm, variant)
    answerable = [searched[name] for name in by_rank if name in searched]
    every = [searched[q.id] for q in questions if q.id in searched]
    unanswerable = [searched[q.id] for q in questions if not q.answerable and q.id in searched]
    totals = [_chars(search, sizes, K) for search in every]
    median, p90 = percentile(totals, 50), percentile(totals, 90)
    return ArmMetrics(
        arm=arm,
        variant=variant,
        scored=len(by_rank),
        hits=tuple(
            sum(r is not None and r <= k for r in by_rank.values()) for k in range(1, K + 1)
        ),
        chars=tuple(
            percentile([_chars(s, sizes, k) for s in answerable], 50) for k in range(1, K + 1)
        ),
        returned=None if median is None or p90 is None else (median, p90),
        answerable_margin=_margins(answerable),
        no_answer_margin=_margins(unanswerable),
        no_search=sum(q.id in found.no_search for q in questions) if variant == "model" else 0,
    )


def search_ms(found: Pass, arm: str) -> list[float]:
    """`arm`'s searches' milliseconds in the pass's order, its first left out (a warm search)."""
    return [search.ms for search in found.searched if search.arm == arm][1:]


def _chars(search: Searched, sizes: Mapping[str, int], k: int) -> float:
    return float(sum(sizes[chunk] for chunk, _ in search.hits[:k]))


def _margins(searches: Sequence[Searched]) -> Spread | None:
    """The top-1 margins of `searches` with two hits or more, at 10, 50 and 90."""
    margins = [s.hits[0][1] - s.hits[1][1] for s in searches if len(s.hits) >= 2]
    p10, p50, p90 = (percentile(margins, q) for q in (10, 50, 90))
    if p10 is None or p50 is None or p90 is None:
        return None
    return Spread(p10, p50, p90)
