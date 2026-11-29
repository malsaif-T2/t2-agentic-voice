"""The knowledge set's split (plan 013's K1, "Data"; evaluation.md, "Splits"): by item,
stratified, from a salted order, committed as split.json and checked.

**An item** is the questions linked by a shared evidence span (NFKC-folded, all whitespace
removed) or a shared fact id, closed transitively, so that a fact asked in Saudi Arabic, in MSA
and in English lands on one side; a question with no answer is an item of its own. The plan
says "every question that names the same evidence span": the shared fact is the lead's reading
of it, so that no fact is asked on both sides.

**Its strata** are its first question's, by id: the language, and the kind, the first of
no_answer, cross_language, paraphrase and direct that the question's kinds hold.

**Held out**: 4 tenths of the items, the whole set's count rounded to the nearest. Each stratum
holds out its share rounded down; the items left over go to the strata with the largest
remainders, ties broken by the salted order of their names; inside a stratum the items are taken
in the salted order of their ids (their first question's): the SHA-256 of the salt and the id.
It is the Ole5 app's rule (its `evals/split.py`), written again here, since an app imports no
other app. So the split depends only on the questions' ids, spans, facts and strata, and the
salt.

`python -m agent_lab.knowledge.split` writes split.json, every question's side by its id;
`--check` writes nothing and fails (exit 1, with the command to run) when the committed file is
not the one the questions give.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from t2_agentic_voice import configure_logging, get_logger

from agent_lab import LOGGERS
from agent_lab.knowledge.eval_set import (
    SET_FOLDER,
    SPLIT,
    Question,
    SetError,
    Side,
    Split,
    read_questions,
    read_split,
)

__all__ = ["HELD_OUT_TENTHS", "SALT", "Item", "dump", "items", "made", "main", "split_items"]

log = get_logger(__name__)
# The share of the items held out, as tenths, so the arithmetic stays in integers.
HELD_OUT_TENTHS: Final = 4
SALT: Final = "plan-013-2026-11-29"
# An item's kind: the first of these its first question's kinds hold.
KIND_ORDER: Final = ("no_answer", "cross_language", "paraphrase", "direct")
COMMAND: Final = "python -m agent_lab.knowledge.split"


@dataclass(frozen=True)
class Item:
    """Questions that land on one side: their ids in order, and the first one's strata."""

    questions: tuple[str, ...]
    language: str
    kind: str

    @property
    def id(self) -> str:
        return self.questions[0]


def items(questions: Sequence[Question]) -> tuple[Item, ...]:
    """The set's items (the module's docstring), in the order of their ids."""
    by_id = {question.id: question for question in questions}
    root = {name: name for name in by_id}

    def top(name: str) -> str:
        while root[name] != name:
            root[name] = root[root[name]]
            name = root[name]
        return name

    first: dict[str, str] = {}
    for name in sorted(by_id):
        question = by_id[name]
        if not question.answerable or question.span is None:
            continue
        for key in (f"span {_bare(question.span)}", *(f"fact {fact}" for fact in question.facts)):
            if key in first:
                root[top(name)] = top(first[key])
            else:
                first[key] = name
    joined: dict[str, list[str]] = {}
    for name in sorted(by_id):
        joined.setdefault(top(name), []).append(name)
    found = []
    for names in joined.values():
        lead = by_id[names[0]]
        kind = next(kind for kind in KIND_ORDER if kind in lead.kinds)
        found.append(Item(tuple(names), lead.language, kind))
    return tuple(sorted(found, key=lambda item: item.id))


def split_items(found: Sequence[Item], salt: str) -> dict[str, Side]:
    """Each item's side, by its id, 4 tenths held out, stratified by language and kind."""
    strata: dict[str, list[Item]] = {}
    for item in found:
        strata.setdefault(f"{item.language}/{item.kind}", []).append(item)
    target = (HELD_OUT_TENTHS * len(found) + 5) // 10
    held = {name: HELD_OUT_TENTHS * len(each) // 10 for name, each in strata.items()}
    remainders = sorted(
        strata,
        key=lambda name: (-(HELD_OUT_TENTHS * len(strata[name]) % 10), _order(salt, name)),
    )
    for name in remainders[: target - sum(held.values())]:
        held[name] += 1
    sides: dict[str, Side] = {}
    for name, each in strata.items():
        ordered = sorted(each, key=lambda item: _order(salt, item.id))
        for n, item in enumerate(ordered):
            sides[item.id] = "held-out" if n < held[name] else "dev"
    return sides


def made(questions: Sequence[Question], salt: str = SALT) -> Split:
    """The split the questions give: each question on its item's side, by question id."""
    found = items(questions)
    sides = split_items(found, salt)
    by_question = {name: sides[item.id] for item in found for name in item.questions}
    return Split(salt=salt, items=dict(sorted(by_question.items())))


def dump(split: Split) -> bytes:
    """split.json's bytes: UTF-8, indented by two, an LF at the end."""
    return (split.model_dump_json(indent=2) + "\n").encode("utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """`python -m agent_lab.knowledge.split [--check]` (the module's docstring): 0 written or
    fresh, 1 not made or stale."""
    parser = argparse.ArgumentParser(
        prog=COMMAND, description="Write the knowledge set's split, or check the committed one."
    )
    parser.add_argument("--set", type=Path, default=SET_FOLDER, help="the set's folder")
    parser.add_argument("--check", action="store_true", help="only check the committed split")
    args = parser.parse_args(argv)
    configure_logging(loggers=LOGGERS)
    try:
        fresh = made(read_questions(args.set))
    except SetError as error:
        log.error("split_not_made", problem=str(error))
        return 1
    if not args.check:
        (args.set / SPLIT).write_bytes(dump(fresh))
        held_out = sum(side == "held-out" for side in fresh.items.values())
        log.info("split_written", questions=len(fresh.items), held_out=held_out)
        return 0
    fix = f"run `{COMMAND}` and commit {SPLIT}"
    try:
        committed = read_split(args.set)
    except SetError as error:
        log.error("split_stale", problem=str(error), fix=fix)
        return 1
    if committed != fresh:
        named = committed.items.keys() | fresh.items.keys()
        moved = sorted(n for n in named if committed.items.get(n) != fresh.items.get(n))
        same_salt = committed.salt == fresh.salt
        log.error("split_stale", same_salt=same_salt, questions=moved, fix=fix)
        return 1
    log.info("split_fresh", questions=len(fresh.items))
    return 0


def _bare(span: str) -> str:
    """A span as items are linked by it: NFKC-folded, all whitespace removed."""
    return "".join(unicodedata.normalize("NFKC", span).split())


def _order(salt: str, name: str) -> str:
    return hashlib.sha256(f"{salt}\n{name}".encode()).hexdigest()


if __name__ == "__main__":
    sys.exit(main())
