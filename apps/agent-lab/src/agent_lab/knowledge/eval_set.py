"""The knowledge set's typed reading (plan 013's K1, "Data"), as the arms' runner reads it: the
files of apps/agent-lab/evals/knowledge/ (`SET_FOLDER`, found from this package's place), frozen
in one commit before any arm runs.

- `outlines.toml`, the writer's brief: its groups (id, name, description) and its documents (id,
  group, title, language, type, `file` the name it is uploaded under, pages). The rest of the
  brief (each document's sections and facts, the near misses, the topics not covered) is the
  writers', so it is ignored here.
- `questions.toml`, the set's own: each question's id, language, text, document, facts, kinds,
  and its evidence span (an answerable one's) or its not-covered topic (a no-answer one's).
- `split.json`, the set's own: each question's side, written by `split.py`.
- `documents/<id>.<pdf|docx|md>`: each document's file by its type, the one uploaded.

`load_set` refuses (`SetError`) what a runner could not rely on, naming the file and the item,
never a question's text: a field missing, of the wrong shape or not the set's; an id twice; a
document whose group, or a question whose document, is not in the outlines; an answerable
question without its span, or naming a not-covered topic, or neither direct nor paraphrase; a
no-answer question with a document, facts or a span, or without its not-covered topic; a
document's file missing; a question with no side in the split, or a side for none.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

__all__ = [
    "EXTENSIONS",
    "SET_FOLDER",
    "Document",
    "DocumentType",
    "EvalSet",
    "Group",
    "Kind",
    "Language",
    "Question",
    "SetError",
    "Side",
    "Split",
    "load_set",
    "read_questions",
    "read_split",
]

SET_FOLDER: Final = Path(__file__).resolve().parents[3] / "evals" / "knowledge"
OUTLINES: Final = "outlines.toml"
QUESTIONS: Final = "questions.toml"
SPLIT: Final = "split.json"
DOCUMENTS: Final = "documents"

# A question's language as the caller speaks it.
Language = Literal["saudi", "msa", "english"]
# What a question tests (questions.toml's header says each).
Kind = Literal["direct", "paraphrase", "number_or_name", "cross_language", "near_miss", "no_answer"]
# The side of the split a question is on.
Side = Literal["dev", "held-out"]
# A document's type, and the extension of its file under documents/.
DocumentType = Literal["pdf", "docx", "markdown"]
EXTENSIONS: Final[dict[DocumentType, str]] = {"pdf": "pdf", "docx": "docx", "markdown": "md"}


class SetError(ValueError):
    """A set that cannot be read or breaks a rule: its file and the item, never a question's
    text."""


class _Own(BaseModel):
    """A file of the set's own: a field it does not name is refused."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class _Brief(BaseModel):
    """outlines.toml, the writer's brief: only what a runner reads, the rest ignored."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)


class Group(_Brief):
    """A group of documents, as an agent ticks it: its id, its name, what it holds."""

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)


class Document(_Brief):
    """A document of the set: its id and group, its title and language, its type, `file` (the
    name it is uploaded under) and its pages as written."""

    id: str = Field(min_length=1)
    group: str = Field(min_length=1)
    title: str = Field(min_length=1)
    language: Literal["ar", "en"]
    type: DocumentType
    file: str = Field(min_length=1)
    pages: int = Field(ge=1)

    @property
    def stored(self) -> str:
        """Its file's name under documents/: its id and its type's extension."""
        return f"{self.id}.{EXTENSIONS[self.type]}"


class Question(_Own):
    """A question as the caller says it (questions.toml's header): an answerable one names its
    document, its facts and its evidence span; a no-answer one its not-covered topic alone."""

    id: str = Field(min_length=1)
    language: Language
    text: str = Field(min_length=1)
    document: str
    facts: tuple[str, ...]
    kinds: tuple[Kind, ...] = Field(min_length=1)
    span: str | None = Field(default=None, min_length=1)
    not_covered: str | None = Field(default=None, min_length=1)

    @property
    def answerable(self) -> bool:
        return "no_answer" not in self.kinds

    @model_validator(mode="after")
    def _answered_or_not(self) -> Self:
        if self.answerable:
            if not self.document or self.span is None or self.not_covered is not None:
                raise ValueError("an answerable question names its document and span alone")
            if ("direct" in self.kinds) == ("paraphrase" in self.kinds):
                raise ValueError("an answerable question is direct or paraphrase, one of them")
        elif self.document or self.facts or self.span is not None or self.not_covered is None:
            raise ValueError("a no-answer question names its not-covered topic alone")
        return self


class Split(_Own):
    """split.json: the salt, and each question's side by its id, in the order of the ids."""

    salt: str = Field(min_length=1)
    items: dict[str, Side] = Field(min_length=1)


class _Outlines(_Brief):
    groups: tuple[Group, ...] = Field(min_length=1)
    documents: tuple[Document, ...] = Field(min_length=1)


@dataclass(frozen=True)
class EvalSet:
    """The set as read and checked: its folder, groups and documents in the outlines' order,
    questions in the file's, and the split."""

    folder: Path
    groups: tuple[Group, ...]
    documents: tuple[Document, ...]
    questions: tuple[Question, ...]
    split: Split

    def path(self, document: Document) -> Path:
        """The file of `document` that is uploaded."""
        return self.folder / DOCUMENTS / document.stored

    def side(self, side: Side) -> tuple[Question, ...]:
        """The questions on `side` of the split, in the file's order."""
        return tuple(q for q in self.questions if self.split.items[q.id] == side)


def load_set(folder: Path = SET_FOLDER) -> EvalSet:
    """The set in `folder`, read and checked (the module's docstring); a SetError otherwise."""
    outlines = _read_outlines(folder)
    questions = read_questions(folder)
    split = read_split(folder)
    groups = {group.id for group in outlines.groups}
    _once(OUTLINES, [group.id for group in outlines.groups])
    _once(OUTLINES, [document.id for document in outlines.documents])
    documents = {document.id for document in outlines.documents}
    for document in outlines.documents:
        if document.group not in groups:
            raise SetError(f"{OUTLINES}: {document.id}: its group is not in the outlines")
        if not (folder / DOCUMENTS / document.stored).is_file():
            raise SetError(f"{DOCUMENTS}/{document.stored}: missing")
    for question in questions:
        if question.answerable and question.document not in documents:
            raise SetError(f"{QUESTIONS}: {question.id}: its document is not in the outlines")
    asked = {question.id for question in questions}
    odd = sorted(asked ^ set(split.items))
    if odd:
        said = "has no side" if odd[0] in asked else "is not a question of the set"
        raise SetError(f"{SPLIT}: {odd[0]}: {said}")
    return EvalSet(folder, outlines.groups, outlines.documents, questions, split)


def read_questions(folder: Path) -> tuple[Question, ...]:
    """questions.toml's questions, each checked alone, and their ids once; a SetError naming
    the question at fault by its id (or its place when it has none)."""
    raw = _toml(folder / QUESTIONS)
    listed = raw.get("questions")
    if set(raw) != {"questions"} or not isinstance(listed, list) or not listed:
        raise SetError(f"{QUESTIONS}: holds one list of tables, `questions`")
    found = []
    for n, each in enumerate(listed, 1):
        named = each.get("id") if isinstance(each, dict) else None
        name = named if isinstance(named, str) and named else f"question {n}"
        try:
            found.append(Question.model_validate(each))
        except ValidationError as error:
            raise SetError(f"{QUESTIONS}: {name}: {_places(error)}") from None
    _once(QUESTIONS, [question.id for question in found])
    return tuple(found)


def read_split(folder: Path) -> Split:
    """split.json, read strictly; a SetError when it is missing or breaks its shape."""
    try:
        return Split.model_validate_json((folder / SPLIT).read_bytes())
    except OSError:
        raise SetError(f"{SPLIT}: cannot be read") from None
    except ValidationError as error:
        raise SetError(f"{SPLIT}: {_places(error)}") from None


def _read_outlines(folder: Path) -> _Outlines:
    try:
        return _Outlines.model_validate(_toml(folder / OUTLINES))
    except ValidationError as error:
        raise SetError(f"{OUTLINES}: {_places(error)}") from None


def _toml(path: Path) -> dict[str, object]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise SetError(f"{path.name}: cannot be read as UTF-8 TOML") from None


def _places(error: ValidationError) -> str:
    """Each place `error` names and why, pydantic's message for it, the value never shown."""
    found = []
    for problem in error.errors(include_input=False, include_url=False):
        where = ".".join(str(part) for part in problem["loc"])
        said = problem["msg"].removeprefix("Value error, ")
        found.append(f"{where}: {said}" if where else said)
    return "; ".join(found)


def _once(file: str, ids: list[str]) -> None:
    seen: set[str] = set()
    for each in ids:
        if each in seen:
            raise SetError(f"{file}: {each}: the id is given twice")
        seen.add(each)
