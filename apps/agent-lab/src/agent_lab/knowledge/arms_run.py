"""A run of `poe lab-knowledge` on dev or on held-out (arms.py's command, which checks it first),
its parts (arms_args.py's `PARTS`) made in the order the plan gives:

1. **The set** (every part but `load`): chunked once, every answerable question's span mapped to
   its chunks, refused (exit 2) while any maps to none (arms_set.py); the arms' embedders loaded,
   the local one's reference texts checked, refused past the tolerance; the set indexed in
   `--out`'s `index/`, every embedder's vectors on every chunk, refused otherwise, each
   document's seconds by embedder kept (K3's `rate`).
2. **`arms`**, K1: the pass of the arms, interleaved by question (arms_pass.py).
3. **`warm`**, **`idle`** and **`indexing`**, K2 (arms_timing.py), over the dev queries: the
   model's recorded first queries when `--queries` is given (a no-search question has none),
   else the questions as asked. `indexing` indexes the load document while it searches, a call
   being live for the local embedder.
4. **`load`**, K2: the local model's starts in fresh processes, once the run's own embedders
   are let go of, so no start shares the laptop's memory with the run's model.

Then what it reads as: on dev, K1's metrics and the keep rule (arms_card.py; on K2's warm runs'
times when they ran, else on the pass's own, a stand-in), then K2's and K3's sections
(arms_times.py), into `report.md` and to the output, and every search of the pass in
`searches.jsonl`; on held-out, the one arm's aggregates alone (arms_held_out.py), no search
kept and no question's text, id or verdict written or logged.
"""

from __future__ import annotations

import argparse
import asyncio
import gc
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from t2_agentic_voice import get_logger
from t2_agentic_voice.evals import Checkout, run_refused

from agent_lab.knowledge import arms_args as setup
from agent_lab.knowledge import arms_times as times
from agent_lab.knowledge.arms_card import Read, dev_report, held_out_report, search_lines
from agent_lab.knowledge.arms_parts import RunParts
from agent_lab.knowledge.arms_pass import VARIANTS, Arm, Pass, pass_over
from agent_lab.knowledge.arms_report import Head, SetFacts, head_lines, set_lines
from agent_lab.knowledge.arms_set import (
    chunked,
    expected,
    indexed,
    past_tokens,
    unmapped,
    unvectored,
)
from agent_lab.knowledge.arms_timing import (
    LOAD_FILE,
    AfterIdle,
    Searching,
    Started,
    Timed,
    WhileIndexing,
    after_idle,
    started,
    warm_runs,
    while_indexing,
)
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.embed import Embedder
from agent_lab.knowledge.eval_set import EvalSet, Question
from agent_lab.knowledge.index import KnowledgeIndex
from agent_lab.knowledge.normalize import for_keywords
from agent_lab.knowledge.parse import parse

__all__ = ["Run"]

log = get_logger(__name__)


@dataclass
class _Found:
    """What a run's parts found, each None when its part did not run."""

    seconds: dict[str, dict[str, float]] | None = None
    facts: SetFacts | None = None
    passed: Pass | None = None
    warm: list[list[Timed]] | None = None
    idle: list[AfterIdle] | None = None
    indexing: list[WhileIndexing] | None = None
    starts: tuple[list[Started], int] | None = None


@dataclass(frozen=True)
class Run:
    """One run, checked by arms.py, then made (`measure`): its `parts` in the module's order."""

    args: argparse.Namespace
    parts: RunParts
    checkout: Checkout
    out: Path
    models: Path
    eval_set: EvalSet
    arms: tuple[Arm, ...]
    questions: tuple[Question, ...]
    queries: dict[str, str | None] | None
    base: str | None
    steps: tuple[str, ...]
    live: list[bool] = field(default_factory=lambda: [False])

    async def measure(self) -> int:
        log.info("run_estimate", most_usd=setup.ESTIMATE_USD, cap_usd=self.args.cap_usd)
        found = _Found()
        chunks: dict[str, tuple[Chunk, ...]] = {}
        wanted: dict[str, tuple[str, ...]] = {}
        if any(step != "load" for step in self.steps):
            chunks = chunked(self.eval_set)
            wanted = expected(self.eval_set, chunks)
            if missing := unmapped(wanted):
                raise run_refused(
                    f"{len(missing)} answerable questions map to no chunk ({', '.join(missing)})",
                    "fix the span mapping or the set before any arm runs",
                )
            await self._searched(chunks, wanted, found)
        else:
            self.out.mkdir(parents=True)
        if "load" in self.steps:
            gc.collect()  # the run's own model let go of before any start
            found.starts = await started(self.models, self.parts.spawn)
        lines = self._lines(found, wanted, chunks)
        report = ("\n".join(lines) + "\n").encode("utf-8")
        (self.out / "report.md").write_bytes(report)
        sys.stdout.write(report.decode("utf-8"))  # the command's product, Markdown
        searches = 0 if found.passed is None else len(found.passed.searched)
        log.info("arms_done", searches=searches, held_out=self.args.held_out, parts=self.steps)
        return 0

    async def _searched(
        self,
        chunks: Mapping[str, Sequence[Chunk]],
        wanted: Mapping[str, tuple[str, ...]],
        found: _Found,
    ) -> None:
        """Steps 1 to 3 of the module's docstring, into `found`."""
        embedders: dict[str, Embedder] = {}
        index: KnowledgeIndex | None = None
        try:
            far = await self._embedders(embedders)
            past = None
            if not self.args.held_out and "local" in embedders:
                past = past_tokens(chunks, self.parts.tokenizer(self.models))
            self.out.mkdir(parents=True)
            index = await KnowledgeIndex.open(
                self.out / "index", normalizer=for_keywords, clock=self.parts.clock
            )
            found.seconds = await indexed(
                index,
                self.eval_set,
                chunks,
                embedders,
                clock=self.parts.clock,
                sleep=self.parts.sleep,
            )
            lacking = await unvectored(index, list(embedders))
            if any(lacking.values()):
                raise run_refused("an embedder has no vector for some chunks", "index again")
            n = sum(len(held) for held in chunks.values())
            across = sum(len(held) == 2 for held in wanted.values())
            found.facts = SetFacts(len(self.eval_set.documents), n, lacking, across, past, far)
            await self._timed(index, embedders, found)
        finally:
            for embedder in embedders.values():
                await embedder.aclose()
            embedders.clear()
            if index is not None:
                await index.close()

    async def _timed(
        self, index: KnowledgeIndex, embedders: dict[str, Embedder], found: _Found
    ) -> None:
        """K1's pass and K2's timing parts that the run names, into `found`."""
        groups = tuple(group.id for group in self.eval_set.groups)
        if "arms" in self.steps:
            found.passed = await pass_over(
                index,
                self.questions,
                self.queries,
                self.arms,
                embedders,
                groups,
                clock=self.parts.clock,
                sleep=self.parts.sleep,
            )
        searching = Searching(index, self.arms, embedders, groups, self.parts.clock)
        texts = self._texts()
        if "warm" in self.steps:
            found.warm = await warm_runs(searching, texts)
        if "idle" in self.steps:
            found.idle = await after_idle(searching, texts, self.parts.sleep)
        if "indexing" in self.steps:
            data = (self.eval_set.folder / LOAD_FILE).read_bytes()
            load = await asyncio.to_thread(parse, data, name=LOAD_FILE.name)
            found.indexing = await while_indexing(searching, texts, load, self._set_live)

    async def _embedders(self, embedders: dict[str, Embedder]) -> float | None:
        """The arms' embedders put into `embedders`, the local one's reference check's
        farthest gap returned (None without it)."""
        names = {arm.embedder for arm in self.arms}
        far = None
        if "local" in names:
            embedders["local"] = await self.parts.local(self.models, lambda: self.live[0])
            far = await setup.reference_checked(embedders["local"], self.models)
            log.info("arms_reference_checked", farthest=far)
        if "t2" in names and self.base is not None:
            embedders["t2"] = self.parts.t2(self.base)
        return far

    def _set_live(self, live: bool) -> None:
        self.live[0] = live

    def _texts(self) -> list[str]:
        """The dev queries the timing parts search (the module's docstring)."""
        if self.queries is None:
            return [question.text for question in self.questions]
        return [q for question in self.questions if (q := self.queries[question.id]) is not None]

    def _lines(
        self,
        found: _Found,
        wanted: Mapping[str, tuple[str, ...]],
        chunks: Mapping[str, Sequence[Chunk]],
    ) -> list[str]:
        head = Head(
            self.checkout.commit,
            "held-out" if self.args.held_out else "dev",
            len(self.questions),
            sum(q.answerable for q in self.questions),
            setup.ESTIMATE_USD,
            self.args.cap_usd,
        )
        if found.passed is not None:
            sizes = {each.id: len(each.text) for held in chunks.values() for each in held}
            variants = VARIANTS if self.queries is not None else VARIANTS[:1]
            read = Read(
                self.eval_set, self.questions, self.arms, found.passed, wanted, sizes, variants
            )
            if self.args.held_out:
                return held_out_report(read, head)
            with (self.out / "searches.jsonl").open("wb") as kept:
                kept.writelines(search_lines(found.passed, wanted))
            if found.facts is not None:  # always: the pass runs on the set indexed
                warm = None if found.warm is None else times.warm_timings(found.warm)
                lines, rule = dev_report(read, head, found.facts, warm)
                return lines + self._timing_lines(found, chunks, rule.arm)
        lines = head_lines(head, "K2 and K3, the documents' search's times")
        if found.facts is not None:
            lines += set_lines(found.facts)
        return lines + self._timing_lines(found, chunks, None)

    def _timing_lines(
        self, found: _Found, chunks: Mapping[str, Sequence[Chunk]], kept: str | None
    ) -> list[str]:
        """K2's sections of the parts that ran, then K3's."""
        n = len(self._texts())
        said = "model's recorded first queries" if self.queries is not None else "questions"
        queries = f"the {n} dev {said}" + ("" if self.queries is not None else " as asked")
        lines: list[str] = []
        if found.warm is not None:
            lines += times.warm_lines(found.warm, queries)
        if found.idle is not None:
            lines += times.idle_lines(found.idle)
        if found.indexing is not None:
            lines += times.indexing_lines(found.indexing, kept)
        if found.starts is not None:
            lines += times.load_lines(*found.starts)
        if found.seconds is not None:
            lines += times.rate_lines(self.eval_set, chunks, found.seconds)
        return lines
