"""Held-out's aggregates (plan 013's K1; evaluation.md, "Splits"): the kept arm's hit@5 on the
held-out questions, broken down by the question's language, its document's type and each of its
kinds, never a question's text, id or verdict. A group covering fewer than `SMALLEST` items (the
set's items, split.py's: questions that share a span or a fact, counted once) is pooled into
"other" within its breakdown, and "other" is itself left out when it is that small too. A
question is counted only when every variant run scored it (none left out by a provider failure),
so the variants cover the same items.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from agent_lab.knowledge.arms_metrics import K
from agent_lab.knowledge.arms_pass import Variant
from agent_lab.knowledge.eval_set import Question

__all__ = ["OTHER", "SMALLEST", "Shown", "aggregates"]

# The fewest items a group shown covers, and the group the smaller ones are pooled into.
SMALLEST: Final = 5
OTHER: Final = "other"


@dataclass(frozen=True)
class Shown:
    """One group shown: its breakdown and name, the items and questions it covers, and its
    questions with an expected chunk in the top `K` by variant."""

    breakdown: str
    name: str
    items: int
    questions: int
    hits: tuple[tuple[Variant, int], ...]


def aggregates(
    questions: Sequence[Question],
    item_of: Mapping[str, str],
    ranks: Mapping[Variant, Mapping[str, int | None]],
    types: Mapping[str, str],
) -> list[Shown]:
    """The groups shown (the module's docstring), from each variant's first expected rank by
    question (`ranks`), each question's item (`item_of`) and each document's type (`types`)."""
    scored = [q for q in questions if q.answerable and all(q.id in r for r in ranks.values())]
    breakdowns: tuple[tuple[str, Callable[[Question], list[str]]], ...] = (
        ("language", lambda q: [q.language]),
        ("type", lambda q: [types[q.document]]),
        ("kind", lambda q: [kind for kind in q.kinds if kind != "no_answer"]),
    )
    shown: list[Shown] = []
    for breakdown, names in breakdowns:
        groups: dict[str, list[Question]] = {}
        for question in scored:
            for name in names(question):
                groups.setdefault(name, []).append(question)
        pooled: dict[str, Question] = {}
        for name, held in groups.items():
            if _items(held, item_of) >= SMALLEST:
                shown.append(_shown(breakdown, name, held, item_of, ranks))
            else:
                pooled |= {q.id: q for q in held}
        if pooled and _items(list(pooled.values()), item_of) >= SMALLEST:
            shown.append(_shown(breakdown, OTHER, list(pooled.values()), item_of, ranks))
    return shown


def _items(held: Sequence[Question], item_of: Mapping[str, str]) -> int:
    return len({item_of[q.id] for q in held})


def _shown(
    breakdown: str,
    name: str,
    held: Sequence[Question],
    item_of: Mapping[str, str],
    ranks: Mapping[Variant, Mapping[str, int | None]],
) -> Shown:
    hits = tuple(
        (variant, sum((by[q.id] or K + 1) <= K for q in held)) for variant, by in ranks.items()
    )
    return Shown(breakdown, name, _items(held, item_of), len(held), hits)
