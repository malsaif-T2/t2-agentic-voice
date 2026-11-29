"""What the arms' runner's tests build on (agent_lab/knowledge/arms.py, plan 013's K1), on scratch
folders alone, nothing sent and nothing of var/ read: a made-up set of two groups, each with one
Markdown document, and eight questions; a fake git's main checkout with the run's linked
worktree holding the set (the scenario checks' `Tree`); the local model's folder outside it,
with two made-up files, their SHA-256 given to the run in place of the real model's, and
reference files the fake local embedder meets; fake embedders for both arms' sides, and a
tokenizer of one piece a word."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Final

import numpy as np
from agent_lab.knowledge.arms import RunParts, main
from agent_lab.knowledge.arms_args import REFERENCE_TEXTS, REFERENCE_VECTORS, SET_PATH
from agent_lab.knowledge.embed import FakeEmbedder, Matrix, Vector
from agent_lab.knowledge.embed_local import PREFIXES
from t2_agentic_voice import ProviderError

from tests.agent_lab.checks.support import Tree

__all__ = [
    "BASE",
    "DEV_IDS",
    "QUESTIONS",
    "Failing",
    "Pieces",
    "Rig",
    "local_embedder",
    "made_set",
    "model_folder",
]

BASE: Final = "https://made-up.example/text_embed/v1"
GROUPS: Final = """\
[[groups]]
id = "grp-bags0001"
name = "Made-up bags"
description = "A made-up airline's bag rules."

[[groups]]
id = "grp-cafe0001"
name = "Made-up cafe"
description = "A made-up cafe's hours and card."

[[documents]]
id = "bags"
group = "grp-bags0001"
title = "Bag rules"
language = "en"
type = "markdown"
file = "made-up-bags.md"
pages = 1

[[documents]]
id = "cafe"
group = "grp-cafe0001"
title = "Cafe answers"
language = "en"
type = "markdown"
file = "made-up-cafe.md"
pages = 1
"""
BAGS: Final = """\
# Bags

## Cabin bags

Each passenger may bring one cabin bag of up to 7 kg.

## Checked bags

| Bag | Fee |
| --- | --- |
| First checked bag | 50 riyals |
"""
CAFE: Final = """\
# Cafe

## Hours

The cafe opens at 7 in the morning and closes at 11 at night.

## Card

Every tenth coffee is free with the loyalty card.
"""
# (id, side, text, document, facts, kind, span or not-covered topic)
QUESTIONS: Final[tuple[tuple[str, str, str, str, list[str], str, str], ...]] = (
    (
        "english-01",
        "dev",
        "How heavy may my cabin bag be?",
        "bags",
        ["bags.f1"],
        "direct",
        "one cabin bag of up to 7 kg",
    ),
    (
        "english-02",
        "dev",
        "What is the fee for a checked bag?",
        "bags",
        ["bags.f2"],
        "paraphrase",
        "First checked bag 50 riyals",
    ),
    (
        "english-03",
        "dev",
        "When does the cafe open?",
        "cafe",
        ["cafe.f1"],
        "direct",
        "The cafe opens at 7 in the morning",
    ),
    ("english-04", "dev", "Do you sell gift cards?", "", [], "no_answer", "none.01"),
    (
        "english-05",
        "held-out",
        "Is every tenth coffee free?",
        "cafe",
        ["cafe.f2"],
        "direct",
        "Every tenth coffee is free",
    ),
    (
        "english-06",
        "held-out",
        "When does the cafe close?",
        "cafe",
        ["cafe.f3"],
        "direct",
        "closes at 11 at night",
    ),
    (
        "english-07",
        "held-out",
        "How many cabin bags may I bring?",
        "bags",
        ["bags.f3"],
        "paraphrase",
        "Each passenger may bring one cabin bag",
    ),
    ("english-08", "held-out", "Is there a lounge?", "", [], "no_answer", "none.02"),
)
DEV_IDS: Final = tuple(q[0] for q in QUESTIONS if q[1] == "dev")


def _questions() -> str:
    tables = []
    for name, _, text, document, facts, kind, tail in QUESTIONS:
        kinds = [kind] if kind == "no_answer" else [kind, "number_or_name"]
        field = "not_covered" if kind == "no_answer" else "span"
        tables.append(
            f'[[questions]]\nid = "{name}"\nlanguage = "english"\ntext = "{text}"\n'
            f'document = "{document}"\nfacts = {json.dumps(facts)}\nkinds = {json.dumps(kinds)}\n'
            f'{field} = "{tail}"\n'
        )
    return "\n".join(tables)


def made_set(tree: Tree) -> None:
    """The made-up set, in the run's worktree where the runner reads it."""
    tree.put(SET_PATH / "outlines.toml", GROUPS)
    tree.put(SET_PATH / "questions.toml", _questions())
    sides = {name: side for name, side, *_ in QUESTIONS}
    tree.put(SET_PATH / "split.json", json.dumps({"salt": "made-up", "items": sides}))
    tree.put(SET_PATH / "documents" / "bags.md", BAGS)
    tree.put(SET_PATH / "documents" / "cafe.md", CAFE)


# The fake local model's reference texts, each with its side's prefix.
REFERENCES: Final = (PREFIXES["query"] + "a made-up question", PREFIXES["passage"] + "made-up text")


def model_folder(folder: Path, *, far: bool = False) -> dict[str, str]:
    """The local model's folder in `folder`: two made-up files, and reference vectors that the
    fake local embedder gives (one off by 0.01 when `far`); their SHA-256 by name."""
    folder.mkdir(parents=True, exist_ok=True)
    files = {"model.onnx": b"made-up model", "sentencepiece.bpe.model": b"made-up tokenizer"}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    local = local_embedder()
    texts = [text.split(": ", 1)[1] for text in REFERENCES]
    vectors = np.stack([local.vector(text) for text in texts])
    if far:
        vectors[1, 0] += 0.01
    (folder / REFERENCE_TEXTS).write_bytes(json.dumps(list(REFERENCES)).encode("utf-8"))
    np.save(folder / REFERENCE_VECTORS, vectors)
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


def local_embedder() -> FakeEmbedder:
    return FakeEmbedder(name="local", dimension=8)


class Pieces:
    """A tokenizer of one piece a word."""

    def encode(self, input: list[str], /) -> list[list[int]]:
        return [[1] * len(text.split()) for text in input]


class Failing(FakeEmbedder):
    """T2's side, whose query fails for each text in `failing` `times` times (every time when
    None), and whose `documents` fails `index_failures` times."""

    def __init__(
        self, failing: Sequence[str] = (), *, times: int | None = None, index_failures: int = 0
    ) -> None:
        super().__init__(name="t2", dimension=16)
        self.failing, self.times, self.left = set(failing), times, index_failures
        self.failed: dict[str, int] = {}

    async def query(self, text: str) -> Vector:
        if text in self.failing and (self.times is None or self.failed.get(text, 0) < self.times):
            self.failed[text] = self.failed.get(text, 0) + 1
            raise ProviderError("timeout", True)
        return await super().query(text)

    async def documents(self, texts: Sequence[str]) -> Matrix:
        if self.left:
            self.left -= 1
            raise ProviderError("server_error", True)
        return await super().documents(texts)


@dataclass
class Rig:
    """A run's rig: the fake tree with the made-up set, the local model's folder beside the main
    checkout (outside the repository), the fake T2 side, and the waits the run took."""

    root: Path
    far: bool = False
    t2: Failing = field(default_factory=Failing)
    waited: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.tree = Tree(self.root)
        made_set(self.tree)
        self.models = self.root / "models"
        self.files = model_folder(self.models, far=self.far)

    def parts(self, **given: Any) -> RunParts:
        """The run's parts on the fakes, on a clock that a wait moves."""
        now = [0.0]

        async def nap(seconds: float) -> None:
            self.waited.append(seconds)
            now[0] += seconds

        async def local(folder: Path) -> FakeEmbedder:
            return local_embedder()

        parts = RunParts(
            folder=self.tree.top,
            git=self.tree.git,
            model_files=self.files,
            base_url=lambda env_file: BASE,
            local=local,
            t2=lambda base: self.t2,
            tokenizer=lambda folder: Pieces(),
            clock=lambda: now[0],
            sleep=nap,
        )
        return replace(parts, **given)

    def run(self, *extra: str, **given: Any) -> int:
        """`poe lab-knowledge` on the rig, its `--models` and `--out` given."""
        argv = ["--models", str(self.models), "--out", str(self.tree.out()), *extra]
        return main(argv, parts=self.parts(**given))

    def report(self) -> str:
        return (self.tree.out() / "report.md").read_bytes().decode("utf-8")
