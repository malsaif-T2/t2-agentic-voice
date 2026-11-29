"""K2's and K3's report lines (plan 013's "The measurement, registered before any result"), in
Markdown, after K1's on dev (arms_report.py), from arms_timing.py's searches and the set's
indexing (arms_set.py's `indexed`):

- **The warm runs** (`warm_lines`): by arm, p50 and p95 over the runs together, each run's p95
  and their spread, the embedding's share apart (its p50 and p95), and the searches that fell
  back to keywords alone; each arm's `Timing` (`warm_timings`), which the keep rule reads.
- **After an idle wait** (`idle_lines`): by wait and embedder, the median and the most, the
  embedding's median and the fallbacks.
- **While the load document indexes** (`indexing_lines`): by arm, p50 and p95 against K2's gate,
  and where each embedder's indexing stood at its pass's end; the kept arm's p95 there, a miss
  to tell when past the gate.
- **The local model's load** (`load_lines`): each start's imports and steps, and their medians.
- **K3** (`rate_lines`): chunks a second and seconds a page by document type and embedder, the
  pages as the outlines give them.

Recorded, with no rule but K2's gate, which K1's keep rule applies (arms_rule.py).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from agent_lab.knowledge.arms_metrics import percentile
from agent_lab.knowledge.arms_rule import GATE_MS, Timing, timing_of
from agent_lab.knowledge.arms_timing import (
    IDLE,
    RUNS,
    STARTS,
    AfterIdle,
    Started,
    Timed,
    WhileIndexing,
)
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.eval_set import EvalSet

__all__ = [
    "idle_lines",
    "indexing_lines",
    "load_lines",
    "rate_lines",
    "warm_lines",
    "warm_timings",
]

_PATH = (
    "Each search from the query in to its passages read back, its query embedded by the search "
    "itself, so the 1.0 s bound on the embedding and its fallback to keywords alone are in the "
    "time."
)
_PACING = (
    "`local` in batches of 4 at 4 threads, the arena on, waiting after each batch as long as it "
    "took, a call being live; `t2` one passage a request with a 0.25 s pause after each, no "
    "request begun while a search is in flight"
)


def warm_timings(runs: Sequence[Sequence[Timed]]) -> dict[str, Timing]:
    """Each arm's times over the warm `runs`, one list of its searches a run."""
    arms = dict.fromkeys(timed.arm for run in runs for timed in run)
    found = {}
    for arm in arms:
        timing = timing_of([[t.ms for t in run if t.arm == arm] for run in runs])
        if timing is not None:
            found[arm] = timing
    return found


def warm_lines(runs: Sequence[Sequence[Timed]], queries: str) -> list[str]:
    """The warm runs' section; `queries` says which dev queries were searched."""
    lines = [
        "",
        "## K2: the warm runs",
        "",
        f"{RUNS} runs of {queries} on each arm, the arms interleaved by query, each run's first "
        f"search on each arm left out. {_PATH}",
        "",
        "| Arm | Searches | p50 ms | p95 ms | Runs' p95 ms | Spread ms | Embedding p50 ms | "
        "Embedding p95 ms | Fell back |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    timings = warm_timings(runs)
    for arm, timing in timings.items():
        each = [[t for t in run if t.arm == arm] for run in runs]
        pooled = [t for run in each for t in run]
        p95s = ", ".join(_ms(percentile([t.ms for t in run], 95)) for run in each)
        embedded = [t.embedding_ms for t in pooled if t.embedding_ms is not None]
        lines.append(
            f"| {arm} | {len(pooled)} | {timing.p50_ms:.1f} | {timing.p95_ms:.1f} | {p95s} | "
            f"{timing.spread_ms:.1f} | {_ms(percentile(embedded, 50))} | "
            f"{_ms(percentile(embedded, 95))} | {_fell(pooled)} |"
        )
    return lines


def idle_lines(found: Sequence[AfterIdle]) -> list[str]:
    """The idle waits' section."""
    waits = ", ".join(f"{idle_s:g} s {times} times" for idle_s, times in IDLE)
    lines = [
        "",
        "## K2: the first search after an idle wait",
        "",
        f"After each wait ({waits}), nothing searched during it, the next dev query on each "
        f"embedder's hybrid arm, the local one first. {_PATH}",
        "",
        "| Idle | Embedder | Searches | Median ms | Most ms | Embedding median ms | Fell back |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for idle_s, _ in IDLE:
        for embedder in dict.fromkeys(each.embedder for each in found):
            timed = [e.timed for e in found if e.idle_s == idle_s and e.embedder == embedder]
            if not timed:
                continue
            embedded = [t.embedding_ms for t in timed if t.embedding_ms is not None]
            lines.append(
                f"| {idle_s:g} s | {embedder} | {len(timed)} | "
                f"{_ms(percentile([t.ms for t in timed], 50))} | {max(t.ms for t in timed):.1f} | "
                f"{_ms(percentile(embedded, 50))} | {_fell(timed)} |"
            )
    return lines


def indexing_lines(found: Sequence[WhileIndexing], kept: str | None) -> list[str]:
    """The pass while the load document indexes; `kept` the arm K1's rule kept, when it ran."""
    lines = [
        "",
        "## K2: a pass while the 100-page document indexes",
        "",
        "For each embedder, the load document indexed on it in a group of its own, which no query "
        f"searches, at its pacing ({_PACING}), while one pass of the dev queries runs on its arms, "
        f"its first search left out; the indexing stopped at the pass's end. {_PATH}",
        "",
        "| Arm | Searches | While indexing | p50 ms | p95 ms | Embedding p95 ms | Fell back | "
        f"Against {GATE_MS:.0f} ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    p95s: dict[str, float] = {}
    for each in found:
        for arm in dict.fromkeys(t.arm for t in each.searched):
            timed = [t for t in each.searched if t.arm == arm]
            p95 = percentile([t.ms for t in timed], 95)
            embedded = [t.embedding_ms for t in timed if t.embedding_ms is not None]
            gate = "n/a" if p95 is None else ("at most" if p95 <= GATE_MS else "past")
            if p95 is not None:
                p95s[arm] = p95
            lines.append(
                f"| {arm} | {len(timed)} | {sum(t.indexing for t in timed)} | "
                f"{_ms(percentile([t.ms for t in timed], 50))} | {_ms(p95)} | "
                f"{_ms(percentile(embedded, 95))} | {_fell(timed)} | {gate} |"
            )
    lines.append("")
    said = {"under_way": "still under way", "ended": "ended before it", "failed": "failed"}
    lines += [f"- `{e.embedder}`'s indexing at its pass's end: {said[e.indexing]}." for e in found]
    if kept is not None and kept in p95s:
        if p95s[kept] <= GATE_MS:
            lines.append(f"- The kept arm, {kept}: p95 {p95s[kept]:.1f} ms while indexing, met.")
        else:
            lines.append(
                f"- The kept arm, {kept}: p95 {p95s[kept]:.1f} ms while indexing, past "
                f"{GATE_MS:.0f} ms: a miss to tell with its step named; its embedder's indexing "
                "slowed and this pass run again before the documents reach the lab."
            )
    return lines


def load_lines(starts: Sequence[Started], failed: int) -> list[str]:
    """The local model's load, in fresh processes."""
    lines = [
        "",
        "## K2: the local model's load, in fresh processes",
        "",
        f"{STARTS} starts, each a process of its own: onnxruntime imported first, as the lab's "
        "voice runtime has it at its start, then the lab's embedder; then the hash of the model's "
        "two files, the tokenizer's load, the session's load and the first query's embedding, "
        f"each timed apart. Starts that failed: {failed}.",
        "",
        "| Start | onnxruntime s | Other imports s | Hash s | Tokenizer s | Session s | "
        "First query ms | Load s |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for n, each in enumerate(starts, 1):
        lines.append(f"| {n} | " + " | ".join(f"{value:.3f}" for value in _steps(each)) + " |")
    if starts:
        columns = zip(*(_steps(each) for each in starts), strict=True)
        medians = [f"{float(np.median(column)):.3f}" for column in columns]
        lines.append("| Median | " + " | ".join(medians) + " |")
    return lines


def rate_lines(
    eval_set: EvalSet,
    chunks: Mapping[str, Sequence[Chunk]],
    seconds: Mapping[str, Mapping[str, float]],
) -> list[str]:
    """K3's section, from each document's seconds by embedder (`seconds`, by its id)."""
    lines = [
        "",
        "## K3: the indexing rate, by type and embedder",
        "",
        f"Each of the set's {len(eval_set.documents)} documents embedded once on each embedder at "
        "its pacing (`local` in batches of 4 at 4 threads, the arena on, no call live; `t2` one "
        "passage a request with a 0.25 s pause after each), its seconds from its first batch to "
        "its last vector; the pages as the outlines give them.",
        "",
        "| Type | Embedder | Documents | Chunks | Pages | Seconds | Chunks a second | "
        "Seconds a page |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    embedders = dict.fromkeys(name for each in seconds.values() for name in each)
    types = dict.fromkeys(document.type for document in eval_set.documents)
    for embedder in embedders:
        for kind in (*types, "all"):
            held = [d for d in eval_set.documents if kind in ("all", d.type) and d.id in seconds]
            n = sum(len(chunks[d.id]) for d in held)
            pages = sum(d.pages for d in held)
            took = sum(seconds[d.id].get(embedder, 0.0) for d in held)
            rate = f"{n / took:.2f}" if took else "n/a"
            per_page = f"{took / pages:.2f}" if pages else "n/a"
            lines.append(
                f"| {kind} | {embedder} | {len(held)} | {n} | {pages} | {took:.1f} | {rate} | "
                f"{per_page} |"
            )
    return lines


def _steps(each: Started) -> tuple[float, ...]:
    """A start's columns: its imports, its steps and its load."""
    return (
        each.onnxruntime_s,
        each.imports_s,
        each.hash_s,
        each.tokenizer_s,
        each.session_s,
        each.first_query_ms,
        each.load_s,
    )


def _fell(timed: Sequence[Timed]) -> str:
    """The searches of `timed` that fell back to keywords alone, by why."""
    reasons = [t.fallback for t in timed if t.fallback is not None]
    if not reasons:
        return "0"
    counts = {why: reasons.count(why) for why in dict.fromkeys(reasons)}
    return f"{len(reasons)} (" + ", ".join(f"{why} {n}" for why, n in counts.items()) + ")"


def _ms(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}"
