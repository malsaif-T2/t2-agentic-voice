"""The arms' runner's checks of the local model (agent_lab/knowledge/arms_args.py, plan 013's K1),
in temp folders on a fake git, with made-up files whose SHA-256 stand in for the real model's:
`--models` refused when it is relative, names no folder, lies inside the run's worktree or
another linked worktree, or inside the repository outside its git-ignored var/, or when one of
the two files is missing or differs; taken under the main checkout's var/ and outside the
repository. The reference texts embedded through the local path, each on its side with its
prefix taken off, within 1e-5 of torch's vectors; a far vector, a text with no side's prefix,
vectors of another shape and a folder without the files refused."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from agent_lab.knowledge.arms_args import (
    REFERENCE_TEXTS,
    REFERENCE_VECTORS,
    models_folder,
    reference_checked,
)
from t2_agentic_voice import ConfigurationError, InvalidRequestError
from t2_agentic_voice.evals import Checkout, GitResult

from tests.agent_lab.checks.support import COMMIT, Tree
from tests.agent_lab.knowledge.arms_fakes import local_embedder
from tests.agent_lab.knowledge.arms_support import model_folder


def _checkout(tree: Tree, *others: Path) -> Checkout:
    """The run's checkout: the main one, the run's worktree and `others`, linked too."""
    worktrees = (tree.main, tree.top, *others)
    return Checkout(top=tree.top, main=tree.main, worktrees=worktrees, commit=COMMIT, clean=True)


def _ignoring_none(args: Sequence[str], cwd: Path) -> GitResult:
    return GitResult(1, "")


@pytest.mark.parametrize(
    ("where", "said"),
    [
        ("relative", "not an absolute path"),
        ("missing", "names no folder"),
        ("run", "inside a linked worktree"),
        ("other", "inside a linked worktree"),
        ("repository", "outside its git-ignored var/"),
        ("not ignored", "outside its git-ignored var/"),
    ],
)
def test_a_models_folder_out_of_place_is_refused(tmp_path: Path, where: str, said: str) -> None:
    tree = Tree(tmp_path)
    other = tree.main / ".claude" / "worktrees" / "other"
    folders = {
        "relative": Path("models"),
        "missing": tmp_path / "nowhere",
        "run": tree.top / "models",
        "other": other / "models",
        "repository": tree.main / "models",
        "not ignored": tree.main / "var" / "agent-lab" / "models",
    }
    given = folders[where]
    files = model_folder(given) if given.is_absolute() and where != "missing" else {}
    git = _ignoring_none if where == "not ignored" else tree.git
    with pytest.raises(InvalidRequestError, match=said) as refused:
        models_folder(given, _checkout(tree, other), git, files)
    assert "FIX:" in str(refused.value)


@pytest.mark.parametrize("where", ["var", "outside"])
def test_the_folder_under_var_or_outside_the_repository_is_taken(
    tmp_path: Path, where: str
) -> None:
    tree = Tree(tmp_path)
    given = tree.main / "var" / "agent-lab" / "models" if where == "var" else tmp_path / "models"
    files = model_folder(given)
    assert models_folder(given, _checkout(tree), tree.git, files) == given.resolve()


@pytest.mark.parametrize("fault", ["missing", "differs"])
def test_a_model_file_missing_or_not_the_one_exported_is_refused(
    tmp_path: Path, fault: str
) -> None:
    tree = Tree(tmp_path)
    given = tmp_path / "models"
    files = model_folder(given)
    if fault == "missing":
        (given / "model.onnx").unlink()
    else:
        (given / "sentencepiece.bpe.model").write_bytes(b"another tokenizer")
    with pytest.raises(ConfigurationError) as refused:
        models_folder(given, _checkout(tree), tree.git, files)
    named = "model.onnx" if fault == "missing" else "sentencepiece.bpe.model"
    assert refused.value.details == {"file": named, "fault": fault}
    assert str(tmp_path) not in str(refused.value)


def test_the_reference_texts_through_the_local_path_match_torchs(tmp_path: Path) -> None:
    model_folder(tmp_path)
    local = local_embedder()
    assert asyncio.run(reference_checked(local, tmp_path)) < 1e-5
    assert local.asked == [("query", "a made-up question"), ("passage", "made-up text")]


def test_a_reference_vector_past_the_tolerance_is_refused(tmp_path: Path) -> None:
    model_folder(tmp_path, far=True)
    with pytest.raises(InvalidRequestError, match=r"1\.0e-02 from torch's .* past 1e-05"):
        asyncio.run(reference_checked(local_embedder(), tmp_path))


@pytest.mark.parametrize("fault", ["no prefix", "shape", "no texts", "no vectors"])
def test_reference_files_that_do_not_fit_are_refused(tmp_path: Path, fault: str) -> None:
    model_folder(tmp_path)
    if fault == "no prefix":
        texts = ["a made-up question", "passage: made-up text"]
        (tmp_path / REFERENCE_TEXTS).write_bytes(json.dumps(texts).encode("utf-8"))
    elif fault == "shape":
        np.save(tmp_path / REFERENCE_VECTORS, np.zeros((2, 3), np.float32))
    else:
        (tmp_path / (REFERENCE_TEXTS if fault == "no texts" else REFERENCE_VECTORS)).unlink()
    with pytest.raises(InvalidRequestError, match="The run is refused"):
        asyncio.run(reference_checked(local_embedder(), tmp_path))
