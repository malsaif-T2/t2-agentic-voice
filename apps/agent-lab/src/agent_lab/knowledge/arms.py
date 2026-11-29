"""`poe lab-knowledge` (plan 013's K1): the documents' search's arms over the knowledge set
(apps/agent-lab/evals/knowledge/, read from the run's own tree), into a new folder, `--out`.
Its command line and its checks are arms_args.py's.

**Refused before anything is embedded** (exit 2): the main checkout as the run's tree, or a dirty
tree (the library's `run_checkout`); an `--out` a run may not write to (`check_out`); a
`--models` that is not the local model's folder (`models_folder`); `--held-out` without `--arm`,
or `--arm` without it; a set that cannot be read (eval_set.py); a `--queries` file that cannot be
read or misses a question; `EMBEDDING_BASE_URL` unset while an arm on T2's service runs (read by
the lab's settings from `--env-file` and the environment, never by uv's reading of a file, which
prints a malformed line of it); an estimate past `--cap-usd`.

**Then**, the estimate logged first: the set chunked once and every answerable question's span
mapped to its chunks, refused (exit 2) while any maps to none (arms_set.py); the local model
loaded and its reference texts checked, refused past the tolerance; the set indexed in `--out`'s
`index/`, every embedder's vectors on every chunk, refused otherwise; the pass of the arms,
interleaved by question (arms_pass.py); then what it reads as (arms_card.py: the metrics by arm,
the keep rule on each arm's times in the pass, the report), written to `report.md` and to the
output; on dev, every search also kept in `searches.jsonl`.

**Held-out** (`--held-out --arm NAME`, once, on the arm dev kept): the held-out questions on that
arm alone, the report its aggregates alone (arms_held_out.py): no search kept, and no question's
text, id or verdict written or logged. Exit 0 when the run is complete, 1 when an indexing
embedding still fails after every wait.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from t2_agentic_voice import ProviderError, T2VoiceError, configure_logging, get_logger
from t2_agentic_voice.evals import Checkout, Git, check_out, run_checkout, run_git, run_refused

from agent_lab import LOGGERS
from agent_lab.knowledge import arms_args as setup
from agent_lab.knowledge.arms_card import Read, dev_report, held_out_report, search_lines
from agent_lab.knowledge.arms_pass import ARMS, VARIANTS, Arm, Pass, arm_named, pass_over
from agent_lab.knowledge.arms_report import Head, SetFacts
from agent_lab.knowledge.arms_set import (
    chunked,
    expected,
    indexed,
    past_tokens,
    unmapped,
    unvectored,
)
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.embed import MODEL_FILES, Embedder
from agent_lab.knowledge.embed_local import Tokenizer, load_local, open_tokenizer
from agent_lab.knowledge.embed_t2 import T2Embedder
from agent_lab.knowledge.eval_set import EvalSet, Question, SetError, load_set
from agent_lab.knowledge.index import KnowledgeIndex
from agent_lab.knowledge.normalize import for_keywords
from agent_lab.settings import load

__all__ = ["RunParts", "main"]

log = get_logger(__name__)


def _here() -> Path:
    return Path(__file__).resolve().parent


def base_url(env_file: Path | None) -> str | None:
    """T2's embedding service's base, by the lab's own settings from `env_file` and the
    environment."""
    return load(env_file).app.embedding_base_url


@dataclass(frozen=True)
class RunParts:
    """What a run is built from, each replaceable by a test's fake: the folder whose checkout
    runs, `git`, the model's files and their SHA-256, T2's base by the lab's settings, the two
    embedders and the local tokenizer, and the clock and the sleep of the pass."""

    folder: Path = field(default_factory=_here)
    git: Git = run_git
    model_files: Mapping[str, str] = field(default_factory=lambda: dict(MODEL_FILES))
    base_url: Callable[[Path | None], str | None] = base_url
    local: Callable[[Path], Awaitable[Embedder]] = load_local
    t2: Callable[[str], Embedder] = T2Embedder
    tokenizer: Callable[[Path], Tokenizer] = open_tokenizer
    clock: Callable[[], float] = time.perf_counter
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep


@dataclass(frozen=True)
class _Run:
    """One run, checked (`_built`), then made (`measure`)."""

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

    async def measure(self) -> int:
        log.info("run_estimate", most_usd=setup.ESTIMATE_USD, cap_usd=self.args.cap_usd)
        chunks = chunked(self.eval_set)
        wanted = expected(self.eval_set, chunks)
        if missing := unmapped(wanted):
            raise run_refused(
                f"{len(missing)} answerable questions map to no chunk ({', '.join(missing)})",
                "fix the span mapping or the set before any arm runs",
            )
        embedders: dict[str, Embedder] = {}
        index: KnowledgeIndex | None = None
        try:
            far = await self._embedders(embedders)
            past = None if self.args.held_out else self._past_tokens(chunks)
            self.out.mkdir(parents=True)
            index = await KnowledgeIndex.open(self.out / "index", normalizer=for_keywords)
            await indexed(index, self.eval_set, chunks, embedders, sleep=self.parts.sleep)
            lacking = await unvectored(index, list(embedders))
            if any(lacking.values()):
                raise run_refused("an embedder has no vector for some chunks", "index again")
            groups = [group.id for group in self.eval_set.groups]
            found = await pass_over(
                index,
                self.questions,
                self.queries,
                self.arms,
                embedders,
                groups,
                clock=self.parts.clock,
                sleep=self.parts.sleep,
            )
        finally:
            for embedder in embedders.values():
                await embedder.aclose()
            if index is not None:
                await index.close()
        facts = SetFacts(
            len(self.eval_set.documents),
            sum(len(held) for held in chunks.values()),
            lacking,
            sum(len(held) == 2 for held in wanted.values()),
            past,
            far,
        )
        lines = self._lines(found, wanted, chunks, facts)
        report = ("\n".join(lines) + "\n").encode("utf-8")
        (self.out / "report.md").write_bytes(report)
        sys.stdout.write(report.decode("utf-8"))  # the command's product, Markdown
        log.info("arms_done", searches=len(found.searched), held_out=self.args.held_out)
        return 0

    async def _embedders(self, embedders: dict[str, Embedder]) -> float | None:
        """The arms' embedders put into `embedders`, the local one's reference check's
        farthest gap returned (None without it)."""
        names = {arm.embedder for arm in self.arms}
        far = None
        if "local" in names:
            embedders["local"] = await self.parts.local(self.models)
            far = await setup.reference_checked(embedders["local"], self.models)
            log.info("arms_reference_checked", farthest=far)
        if "t2" in names and self.base is not None:
            embedders["t2"] = self.parts.t2(self.base)
        return far

    def _past_tokens(self, chunks: Mapping[str, Sequence[Chunk]]) -> int:
        return past_tokens(chunks, self.parts.tokenizer(self.models))

    def _lines(
        self,
        found: Pass,
        wanted: Mapping[str, tuple[str, ...]],
        chunks: Mapping[str, Sequence[Chunk]],
        facts: SetFacts,
    ) -> list[str]:
        sizes = {each.id: len(each.text) for held in chunks.values() for each in held}
        variants = VARIANTS if self.queries is not None else VARIANTS[:1]
        read = Read(self.eval_set, self.questions, self.arms, found, wanted, sizes, variants)
        head = Head(
            self.checkout.commit,
            "held-out" if self.args.held_out else "dev",
            len(self.questions),
            sum(q.answerable for q in self.questions),
            setup.ESTIMATE_USD,
            self.args.cap_usd,
        )
        if self.args.held_out:
            return held_out_report(read, head)
        with (self.out / "searches.jsonl").open("wb") as kept:
            kept.writelines(search_lines(found, wanted))
        return dev_report(read, head, facts)


def _built(args: argparse.Namespace, parts: RunParts) -> _Run:
    checkout = run_checkout(parts.folder, parts.git)
    out = check_out(args.out, checkout, parts.git)
    models = setup.models_folder(args.models, checkout, parts.git, parts.model_files)
    if args.held_out != (args.arm is not None):
        raise run_refused(
            "--held-out runs on one arm, and --arm only on held-out",
            "give both, the arm dev kept, or neither for dev",
        )
    try:
        eval_set = load_set(checkout.top / setup.SET_PATH)
    except SetError as error:
        raise run_refused(f"the set cannot be read ({error})", "fix it, then `poe check`") from None
    arms = (arm_named(args.arm),) if args.held_out else ARMS
    questions = eval_set.side("held-out" if args.held_out else "dev")
    queries = None
    if args.queries is not None:
        queries = setup.read_queries(args.queries, eval_set, questions)
    base = None
    if any(arm.embedder == "t2" for arm in arms):
        base = parts.base_url(args.env_file)
        if base is None:
            raise run_refused(
                "EMBEDDING_BASE_URL is not set, and an arm searches on T2's service",
                "set it in the environment or in the file --env-file names",
            )
    if args.cap_usd < setup.ESTIMATE_USD:
        raise run_refused("the estimate is past --cap-usd", "raise the cap")
    return _Run(args, parts, checkout, out, models, eval_set, arms, questions, queries, base)


def main(argv: Sequence[str] | None = None, *, parts: RunParts | None = None) -> int:
    """`uv run poe lab-knowledge` (the module's docstring): 0 complete, 1 failed, 2 refused."""
    args = setup.parser().parse_args(argv)
    configure_logging(loggers=LOGGERS)
    try:
        run = _built(args, parts or RunParts())
        code = asyncio.run(run.measure())
    except ProviderError as error:  # an indexing embedding still failing after every wait
        log.error("lab_knowledge_failed", kind=error.kind, details=error.details)
        return 1
    except T2VoiceError as error:
        log.error("lab_knowledge_refused", code=error.code, message=error.message)
        return 2
    log.info("lab_knowledge_ended", code=code)
    return code


if __name__ == "__main__":
    sys.exit(main())
