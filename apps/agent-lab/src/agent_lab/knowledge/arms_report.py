"""The arms' report, in Markdown (plan 013's K1): what `poe lab-knowledge` writes to its out
folder's `report.md` and to its output.

- **On dev** (`dev_lines`): the run's head (its commit, the questions, the cost estimate against
  the cap), the set's checks (the chunks, each embedder's vectors on them, the spans mapped, the
  chunks past the local model's 512 tokens, the reference check), the questions left out by a
  provider failure and the no-search questions (by id: dev is read item by item), then each
  variant's metrics by arm, each arm's times, and the keep rule's every step.
- **On held-out** (`held_out_lines`): the kept arm's aggregates alone, no question's text, id or
  verdict: hit@k and the characters returned by variant, the target, the groups shown
  (arms_held_out.py), and the counts of questions left out and of no-search questions.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from agent_lab.knowledge.arms_held_out import OTHER, SMALLEST, Shown
from agent_lab.knowledge.arms_metrics import ArmMetrics, K, Spread
from agent_lab.knowledge.arms_pass import Variant
from agent_lab.knowledge.arms_rule import GATE_MS, Kept, Timing

__all__ = ["TARGET", "Head", "SetFacts", "dev_lines", "head_lines", "held_out_lines", "set_lines"]

# Held-out's target for the kept arm's hit@5.
TARGET: Final = 0.90
_SAID: Final[Mapping[Variant, str]] = {
    "asked": "the questions as asked",
    "model": "the model's queries",
}
_TIMES: Final = (
    "Each arm's searches in this pass, on every variant run, its first left out, the shared "
    "embedding's time added for an arm with one: one run, so no spread. A stand-in for K2's warm "
    "runs, which were not run (`--only warm`)."
)
_WARM: Final = (
    "K2's warm runs (below): each arm's p50 and p95 over its three runs together, and the spread "
    "of their p95s, which the keep rule reads."
)


@dataclass(frozen=True)
class Head:
    """The run's head: its commit, its side, its questions, its estimate and its cap."""

    commit: str
    side: str
    questions: int
    answerable: int
    estimate_usd: float
    cap_usd: float


@dataclass(frozen=True)
class SetFacts:
    """The set's checks before any arm ran."""

    documents: int
    chunks: int
    unvectored: Mapping[str, int]
    across: int
    past_tokens: int | None
    reference_far: float | None


def set_lines(facts: SetFacts) -> list[str]:
    """The set's section: its checks before any arm ran."""
    vectors = ", ".join(f"{name} {n} missing" for name, n in facts.unvectored.items())
    lines = [
        "",
        "## The set",
        "",
        f"- {facts.documents} documents, {facts.chunks} chunks; each embedder's vectors on the "
        f"same chunk ids ({vectors or 'no embedder'}).",
        f"- Every answerable question's span mapped to its chunks: 0 unmapped, {facts.across} "
        "across two chunks.",
    ]
    if facts.past_tokens is not None:
        share = facts.past_tokens / facts.chunks if facts.chunks else 0.0
        lines.append(
            f"- Chunks past the local model's 512 tokens: {facts.past_tokens} of {facts.chunks} "
            f"({share:.1%})."
        )
    if facts.reference_far is not None:
        lines.append(
            f"- The reference texts through the lab's local path: within "
            f"{facts.reference_far:.2e} of torch's vectors."
        )
    return lines


def dev_lines(
    head: Head,
    facts: SetFacts,
    metrics: Mapping[Variant, Sequence[ArmMetrics]],
    timings: Mapping[str, Timing],
    kept: Kept,
    left_out: tuple[Sequence[str], Sequence[str]],
    *,
    warm: bool = False,
) -> list[str]:
    """The dev report (the module's docstring); `left_out` the questions a provider failure left
    out and the no-search questions, by id; `warm` whether `timings` are K2's warm runs' (else
    the pass's own, a stand-in)."""
    failed, no_search = left_out
    lines = [*head_lines(head, "K1, the documents' search by arm"), *set_lines(facts)]
    lines += [
        f"- Left out of every arm by a provider failure: {_ids(failed)}.",
        f"- No-search questions (the model's queries, a miss there): {_ids(no_search)}.",
    ]
    for variant, held in metrics.items():
        rows = [(each.arm, each) for each in held]
        lines += ["", f"## On {_SAID[variant]}", "", *_hits(rows, "Arm"), "", *_chars(held)]
    lines += ["", "## The times", "", _WARM if warm else _TIMES, "", *_times(timings)]
    rule: Variant = "model" if "model" in metrics else "asked"
    lines += ["", f"## The keep rule, on {_SAID[rule]}", ""]
    lines += [f"- {step}" for step in kept.steps]
    if kept.exception:
        lines.append(f"- A miss to tell: no arm with an embedder is within {GATE_MS:.0f} ms.")
    return lines


def held_out_lines(
    head: Head,
    arm: str,
    metrics: Mapping[Variant, ArmMetrics],
    shown: Sequence[Shown],
    left_out: tuple[int, int],
) -> list[str]:
    """The held-out report (the module's docstring); `left_out` the counts of questions a
    provider failure left out and of no-search questions."""
    lines = [*head_lines(head, f"K1 on held-out, once, arm {arm}"), ""]
    lines += [
        "Aggregates only: no question's text, id or verdict is shown or kept, and no search is "
        "traced.",
        "",
        *_hits([(_SAID[v].capitalize(), m) for v, m in metrics.items()], "Queries"),
        "",
    ]
    for variant, each in metrics.items():
        returned = "n/a" if each.returned is None else _pair(each.returned)
        lines.append(f"Characters returned on {_SAID[variant]} (median, p90): {returned}.")
    rule: Variant = "model" if "model" in metrics else "asked"
    rate = metrics[rule].rate(K)
    if rate is not None:
        said = "met" if rate >= TARGET else "missed"
        lines.append(f"Target: hit@{K} at least {TARGET:.2f} on {_SAID[rule]}: {rate:.3f}, {said}.")
    variants = list(metrics)
    heads = " | ".join(f"hit@{K}, {_SAID[v]}" for v in variants)
    lines += [
        "",
        f"## By group (a group under {SMALLEST} items pooled into {OTHER})",
        "",
    ]
    if shown:
        lines += [
            f"| Breakdown | Group | Items | Questions | {heads} |",
            "| --- | --- | --- | --- | " + " | ".join("---" for _ in variants) + " |",
        ]
    else:
        lines.append(f"No group covers {SMALLEST} items or more.")
    for group in shown:
        rates = " | ".join(_rate(n, group.questions) for _, n in group.hits)
        lines.append(
            f"| {group.breakdown} | {group.name} | {group.items} | {group.questions} | {rates} |"
        )
    failed, no_search = left_out
    lines += [
        "",
        f"Left out by a provider failure: {failed}. No-search questions: {no_search}.",
    ]
    return lines


def head_lines(head: Head, title: str) -> list[str]:
    """The report's title and its run's head."""
    return [
        f"# {title}",
        "",
        f"At {head.commit}, {head.questions} {head.side} questions ({head.answerable} "
        f"answerable, {head.questions - head.answerable} with no answer), the set's groups.",
        f"Estimate: ${head.estimate_usd:.2f} against the ${head.cap_usd:.2f} cap: the embeddings "
        "cost nothing a request, and no model request is sent.",
    ]


def _hits(rows: Sequence[tuple[str, ArmMetrics]], first: str) -> list[str]:
    cells = " | ".join(f"hit@{k}" for k in range(1, K + 1))
    lines = [f"| {first} | {cells} |", "| --- | " + " | ".join("---" for _ in range(K)) + " |"]
    for label, each in rows:
        lines.append(f"| {label} | {' | '.join(_rate(n, each.scored) for n in each.hits)} |")
    return lines


def _chars(held: Sequence[ArmMetrics]) -> list[str]:
    lines = [
        "| Arm | Read at k = 1 to 5 (median chars) | Returned (median, p90) | "
        "Top-1 margin, answerable (p10, p50, p90) | Top-1 margin, no answer (p10, p50, p90) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for each in held:
        read = ", ".join("n/a" if c is None else f"{c:.0f}" for c in each.chars)
        returned = "n/a" if each.returned is None else _pair(each.returned)
        lines.append(
            f"| {each.arm} | {read} | {returned} | {_spread(each.answerable_margin)} | "
            f"{_spread(each.no_answer_margin)} |"
        )
    return lines


def _times(timings: Mapping[str, Timing]) -> list[str]:
    lines = ["| Arm | p50 ms | p95 ms | Spread ms |", "| --- | --- | --- | --- |"]
    for arm, timing in timings.items():
        lines.append(
            f"| {arm} | {timing.p50_ms:.1f} | {timing.p95_ms:.1f} | {timing.spread_ms:.1f} |"
        )
    return lines


def _rate(n: int, of: int) -> str:
    return f"{n / of:.3f} ({n}/{of})" if of else "n/a"


def _pair(values: tuple[float, float]) -> str:
    return f"{values[0]:.0f}, {values[1]:.0f}"


def _spread(spread: Spread | None) -> str:
    if spread is None:
        return "n/a"
    return f"{spread.p10:.4g}, {spread.p50:.4g}, {spread.p90:.4g}"


def _ids(names: Sequence[str]) -> str:
    return f"{len(names)} ({', '.join(names)})" if names else "none"
