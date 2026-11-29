"""The documents' search's arms and their pass over one side's questions (plan 013's K1): the
arms interleaved by question in one session, each embedder's query vector computed once a query
and shared by its dense and its hybrid arm, so that the arms differ only in the search.

- **The arms** (`ARMS`): L, keywords alone; D-local and H-local, dense and hybrid on the local
  model; D-T2 and H-T2, the same on T2's service.
- **The variants** (`Variant`): each question as asked, and, when the model's queries were
  recorded, the model's query: the first search it made for the question; a question it answered
  with no search is a no-search question, a miss on the model's queries.
- **A provider failure**: a query's embedding that fails waits and is asked again (`retried`,
  after each of `WAITS`); one still failing is listed and left out of every arm, so that every
  arm is scored on the same questions.
- **Each search kept** (`Searched`): its question, variant and arm, its hits (chunk ids and
  scores, best first) and its time in milliseconds: the search's own, plus its embedding's for
  an arm with one. Progress is logged by counts alone, never a question's id or text.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import Final, Literal

from t2_agentic_voice import ProviderError, get_logger

from agent_lab.knowledge.embed import Embedder, Vector
from agent_lab.knowledge.eval_set import Question
from agent_lab.knowledge.index import KnowledgeIndex
from agent_lab.knowledge.ranking import Mode

__all__ = [
    "ARMS",
    "VARIANTS",
    "WAITS",
    "Arm",
    "Pass",
    "Searched",
    "Variant",
    "arm_named",
    "pass_over",
    "retried",
]

log = get_logger(__name__)

# The question as asked, or the model's recorded query.
Variant = Literal["asked", "model"]
VARIANTS: Final[tuple[Variant, ...]] = ("asked", "model")
# The seconds waited before each new ask of an embedding that failed.
WAITS: Final = (2.0, 10.0, 30.0)
# Progress is logged after this many questions.
_EVERY: Final = 10


@dataclass(frozen=True)
class Arm:
    """An arm: its name, the embedder it searches with (None for keywords alone), its mode."""

    name: str
    embedder: str | None
    mode: Mode


ARMS: Final = (
    Arm("L", None, "keywords"),
    Arm("D-local", "local", "dense"),
    Arm("H-local", "local", "hybrid"),
    Arm("D-T2", "t2", "dense"),
    Arm("H-T2", "t2", "hybrid"),
)


def arm_named(name: str) -> Arm:
    """The arm of `name`; a KeyError when there is none."""
    return {arm.name: arm for arm in ARMS}[name]


@dataclass(frozen=True)
class Searched:
    """One search of the pass (the module's docstring)."""

    question: str
    variant: Variant
    arm: str
    hits: tuple[tuple[str, float], ...]
    ms: float


@dataclass
class Pass:
    """What a pass found: every search in order, the no-search questions (by id), and the
    questions left out by a provider failure, with their variant."""

    searched: list[Searched] = field(default_factory=list)
    no_search: set[str] = field(default_factory=set)
    failed: set[tuple[str, Variant]] = field(default_factory=set)

    def of(self, arm: str, variant: Variant) -> dict[str, Searched]:
        """`arm`'s searches of `variant`, by question."""
        return {s.question: s for s in self.searched if s.arm == arm and s.variant == variant}


async def pass_over(
    index: KnowledgeIndex,
    questions: Sequence[Question],
    queries: Mapping[str, str | None] | None,
    arms: Sequence[Arm],
    embedders: Mapping[str, Embedder],
    groups: Sequence[str],
    *,
    clock: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> Pass:
    """`arms` over `questions` in `groups`, interleaved by question (the module's docstring):
    each as asked, then, when `queries` (the model's first query by question, None for none) is
    given, as the model asked it."""
    found = Pass()
    used = list(dict.fromkeys(arm.embedder for arm in arms if arm.embedder is not None))
    for done, question in enumerate(questions, 1):
        texts: dict[Variant, str | None] = {"asked": question.text}
        if queries is not None:
            texts["model"] = queries.get(question.id)
        for variant, text in texts.items():
            if text is None:
                found.no_search.add(question.id)
                continue
            vectors: dict[str, tuple[Vector, float]] = {}
            for name in used:
                timed = partial(_timed, embedders[name], text, clock)
                embedded = await retried(timed, f"query {name}", sleep)
                if embedded is None:
                    break
                vectors[name] = embedded
            if len(vectors) < len(used):
                found.failed.add((question.id, variant))
                continue
            for arm in arms:
                searched = await _searched(index, arm, embedders, vectors, (text, groups), clock)
                found.searched.append(Searched(question.id, variant, arm.name, *searched))
        if done % _EVERY == 0 or done == len(questions):
            log.info("arms_progress", questions=done, of=len(questions))
    return found


async def retried[T](
    work: Callable[[], Awaitable[T]], step: str, sleep: Callable[[float], Awaitable[None]]
) -> T | None:
    """`work`'s answer, asked again after each of `WAITS` while the provider fails (each failure
    logged by `step` and its kind alone); None when it still fails."""
    waits = iter(WAITS)
    while True:
        try:
            return await work()
        except ProviderError as error:
            log.warning("arms_provider_failed", step=step, kind=error.kind)
        wait = next(waits, None)
        if wait is None:
            return None
        await sleep(wait)


async def _timed(embedder: Embedder, text: str, clock: Callable[[], float]) -> tuple[Vector, float]:
    """`text`'s query vector by `embedder`, and its milliseconds."""
    start = clock()
    vector = await embedder.query(text)
    return vector, (clock() - start) * 1000.0


async def _searched(
    index: KnowledgeIndex,
    arm: Arm,
    embedders: Mapping[str, Embedder],
    vectors: Mapping[str, tuple[Vector, float]],
    asked: tuple[str, Sequence[str]],
    clock: Callable[[], float],
) -> tuple[tuple[tuple[str, float], ...], float]:
    """`arm`'s search of a text over groups (`asked`), on its embedder's vector of the text when
    it has one: its hits, and its milliseconds with the embedding's."""
    text, groups = asked
    embedder = embedders[arm.embedder] if arm.embedder is not None else None
    vector, embedding_ms = vectors[arm.embedder] if arm.embedder is not None else (None, 0.0)
    start = clock()
    got = await index.search(text, groups, embedder=embedder, mode=arm.mode, vector=vector)
    ms = (clock() - start) * 1000.0 + embedding_ms
    return tuple((hit.chunk, hit.score) for hit in got.hits), ms
