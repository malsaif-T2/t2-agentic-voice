"""The knowledge set's split (agent_lab/knowledge/split.py, evaluation.md's "Splits"): the
committed split.json is fresh, every question has a side and no fact or evidence span is on both,
about 60 questions are held out and 90 kept for dev, and `--check` refuses a stale file."""

from __future__ import annotations

import shutil
import unicodedata
from collections import Counter
from pathlib import Path

import pytest
from agent_lab.knowledge import split
from agent_lab.knowledge.eval_set import SET_FOLDER, Side, Split, load_set, read_split


def test_the_committed_split_is_fresh() -> None:
    assert split.main(["--check"]) == 0


def test_every_question_has_a_side_and_no_fact_or_span_is_on_both() -> None:
    loaded = load_set()
    sides = loaded.split.items
    assert list(sides) == sorted(q.id for q in loaded.questions)
    on: dict[str, set[str]] = {}
    for question in loaded.questions:
        if question.span is None:
            continue
        bare = "".join(unicodedata.normalize("NFKC", question.span).split())
        for key in (f"span {bare}", *(f"fact {fact}" for fact in question.facts)):
            on.setdefault(key, set()).add(sides[question.id])
    assert [key for key, found in on.items() if len(found) > 1] == []
    for item in split.items(loaded.questions):
        assert len({sides[name] for name in item.questions}) == 1


def test_60_questions_are_held_out_and_90_kept_for_dev() -> None:
    loaded = load_set()
    found = split.items(loaded.questions)
    held = split.split_items(found, split.SALT)
    assert (len(found), Counter(held.values())["held-out"]) == (98, 39)
    assert Counter(loaded.split.items.values()) == {"dev": 90, "held-out": 60}
    held_out = {q.id for q in loaded.side("held-out")}
    assert sum(not q.answerable for q in loaded.questions if q.id in held_out) == 3


def test_the_split_command_refuses_check_against_a_stale_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copyfile(SET_FOLDER / "questions.toml", tmp_path / "questions.toml")
    command = ["--set", str(tmp_path)]
    assert split.main([*command, "--check"]) == 1  # nothing committed yet
    committed = read_split(SET_FOLDER)
    first = next(iter(committed.items))
    moved: Side = "dev" if committed.items[first] == "held-out" else "held-out"
    stale = Split(salt=committed.salt, items={**committed.items, first: moved})
    (tmp_path / "split.json").write_bytes(split.dump(stale))
    capsys.readouterr()
    assert split.main([*command, "--check"]) == 1
    printed = capsys.readouterr().out
    assert "split_stale" in printed and first in printed
    assert "python -m agent_lab.knowledge.split" in printed
    assert split.main(command) == 0
    assert (tmp_path / "split.json").read_bytes() == (SET_FOLDER / "split.json").read_bytes()
    assert split.main([*command, "--check"]) == 0
