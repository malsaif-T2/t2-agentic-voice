"""The command line of `poe lab-knowledge` (arms.py), and what a run checks before any arm runs:

- **`--models`** (`models_folder`): the local model's folder, checked on its own, since the
  library's `check_out` refuses a folder that exists: absolute, existing, inside neither the
  run's worktree nor any other linked worktree, under the main checkout's git-ignored `var/` or
  outside the repository, and each of the model's two files matching its SHA-256 constant in
  embed.py (embed_local.py's `check_folder`, which names the file and what to run).
- **The reference check** (`reference_checked`), before any arm: the export's reference texts
  (`REFERENCE_TEXTS`, each with its side's prefix, as the export embedded them) embedded through
  the lab's local path, each on its side with its prefix taken off, and refused unless every
  vector is within `TOLERANCE` of torch's (`REFERENCE_VECTORS`), both read from `--models`.
- **`--queries`** (`read_queries`): the model's recorded queries, a JSON object whose `queries`
  gives each question's searches in order by its id (an empty list: it answered with no search);
  the arms search its first. Every question of the run's side must be there, and no id that is
  not the set's.
- **The cost**: the embeddings cost nothing a request (the local model and T2's service), and no
  model request is sent, so the estimate is `ESTIMATE_USD`, refused past `--cap-usd`.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Final

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from t2_agentic_voice.evals import Checkout, Git, run_refused

from agent_lab.checks.run_args import amount
from agent_lab.knowledge.arms_pass import ARMS
from agent_lab.knowledge.embed import MODEL_FILES, Embedder
from agent_lab.knowledge.embed_local import PREFIXES, check_folder
from agent_lab.knowledge.eval_set import EvalSet, Question

__all__ = [
    "CAP_USD",
    "ESTIMATE_USD",
    "REFERENCE_TEXTS",
    "REFERENCE_VECTORS",
    "SET_PATH",
    "TOLERANCE",
    "Recorded",
    "models_folder",
    "parser",
    "read_queries",
    "reference_checked",
]

CAP_USD: Final = 10.0
ESTIMATE_USD: Final = 0.0
# The set, under the run's own tree, so a run measures its commit's.
SET_PATH: Final = Path("apps") / "agent-lab" / "evals" / "knowledge"
REFERENCE_TEXTS: Final = "reference_texts.json"
REFERENCE_VECTORS: Final = "reference_vectors.npy"
TOLERANCE: Final = 1e-5
_TEXTS: Final = TypeAdapter(list[str])


class Recorded(BaseModel):
    """The `--queries` file: each question's searches in order, by its id."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    queries: dict[str, tuple[Annotated[str, Field(min_length=1)], ...]]


def parser() -> argparse.ArgumentParser:
    made = argparse.ArgumentParser(
        prog="poe lab-knowledge",
        description="Run K1: the documents' search's arms over the knowledge set's dev "
        "questions, their retrieval by arm and the keep rule; or the kept arm once on held-out.",
    )
    add = made.add_argument
    add("--models", type=Path, required=True, help="the local model's folder, in full")
    add("--out", type=Path, required=True, help="a new folder, under the main checkout's var/")
    add("--queries", type=Path, help="the model's recorded queries (JSON); else as asked alone")
    add("--held-out", action="store_true", help="held-out, once, on --arm alone: aggregates")
    add("--arm", choices=[arm.name for arm in ARMS], help="the arm dev kept, for --held-out")
    add("--env-file", type=Path, help="the .env EMBEDDING_BASE_URL loads from, the only file read")
    add("--cap-usd", type=amount, default=CAP_USD, help=f"the most it spends ({CAP_USD:g})")
    return made


def models_folder(
    given: Path, checkout: Checkout, git: Git, files: Mapping[str, str] = MODEL_FILES
) -> Path:
    """`given`, resolved, when it is the local model's folder (the module's docstring); refused
    otherwise, before anything is loaded."""
    if not given.is_absolute():
        raise run_refused("--models is not an absolute path", "give the model's folder in full")
    folder = given.resolve()
    if not folder.is_dir():
        raise run_refused("--models names no folder", "give the local model's folder")
    for tree in (checkout.top, *checkout.worktrees):
        if folder.is_relative_to(tree.resolve()) and tree.resolve() != checkout.main.resolve():
            raise run_refused(
                "--models is inside a linked worktree, which is removed after its work",
                "give the folder under the main checkout's var/, or outside the repository",
            )
    main = checkout.main.resolve()
    if folder.is_relative_to(main):
        ignored = git(["check-ignore", "-q", "--", str(folder)], main).returncode == 0
        if not folder.is_relative_to(main / "var") or not ignored:
            raise run_refused(
                "--models is inside the repository, outside its git-ignored var/",
                "give the folder under the main checkout's var/, or outside the repository",
            )
    check_folder(folder, files)
    return folder


async def reference_checked(local: Embedder, folder: Path) -> float:
    """The farthest any of the reference texts' vectors through `local` is from torch's (the
    module's docstring); refused when it is `TOLERANCE` or more, or a file cannot be read."""
    try:
        texts = _TEXTS.validate_json((folder / REFERENCE_TEXTS).read_bytes())
        torch = np.load(folder / REFERENCE_VECTORS, allow_pickle=False)
    except (OSError, ValueError):  # missing, or not their shape (pydantic's error is one)
        raise run_refused(
            f"--models has no readable {REFERENCE_TEXTS} and {REFERENCE_VECTORS}",
            "place the export's reference texts and torch's vectors of them in the folder",
        ) from None
    if torch.shape != (len(texts), local.dimension):
        raise run_refused(
            "the reference vectors are not one row of the model's dimension a text",
            "place the export's reference files of this model in the folder",
        )
    found = []
    for text in texts:
        if text.startswith(PREFIXES["query"]):
            found.append(await local.query(text.removeprefix(PREFIXES["query"])))
        elif text.startswith(PREFIXES["passage"]):
            found.append((await local.documents([text.removeprefix(PREFIXES["passage"])]))[0])
        else:
            raise run_refused(
                "a reference text has no side's prefix", "place the export's reference texts"
            )
    far = float(np.abs(np.stack(found) - torch).max()) if found else 0.0
    if not far < TOLERANCE:
        raise run_refused(
            f"the lab's local path is {far:.1e} from torch's vectors of the reference texts, "
            f"past {TOLERANCE:g}",
            "check the model's files and the lab's tokenizer before any arm runs",
        )
    return far


def read_queries(path: Path, eval_set: EvalSet, side: Sequence[Question]) -> dict[str, str | None]:
    """Each question of `side`'s first recorded query by its id, None for a no-search one, from
    `path` (the module's docstring); refused when it cannot be read or does not fit the set."""
    try:
        recorded = Recorded.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        raise run_refused(
            "--queries cannot be read as the recorded queries",
            'give the recording\'s JSON file: {"queries": {"<question id>": ["<query>", ...]}}',
        ) from None
    known = {question.id for question in eval_set.questions}
    if odd := sorted(set(recorded.queries) - known):
        raise run_refused(f"--queries names {odd[0]}, no question of the set", "record it again")
    if lacking := [q.id for q in side if q.id not in recorded.queries]:
        raise run_refused(f"--queries lacks {lacking[0]}", "record every question of the side")
    return {q.id: next(iter(recorded.queries[q.id]), None) for q in side}
