"""The document routes' shapes (agent_lab/documents_shapes.py; plan 013, D-149):
a group's ask, its name one line of 1 to 60 characters and its description 1 to 400; an upload's
name, the file's base name alone, refused with a path's parts (`../`, `..\\`, `C:`), a control
character or a character that turns the text's direction, and taken as a display string
otherwise (`CON`, `NUL`, Arabic), never repeated in a refusal, each of the twelve characters
that turn the direction refused by its name; the answers as they dump, which a page test's fake
answers with, the search's keywords alone among them, their ids by their patterns; and the new
codes' statuses, the caps in their words (answers.py)."""

from __future__ import annotations

import json
import unicodedata

import pytest
from agent_lab.answers import CODES, Code
from agent_lab.check import FieldProblem, problems
from agent_lab.documents_shapes import (
    DocumentView,
    GroupAsk,
    GroupsAnswer,
    GroupView,
    UploadAnswer,
    UploadAsk,
)
from pydantic import BaseModel, ValidationError

ADDED = "2026-11-30T10:00:00+00:00"


def _refused(model: type[BaseModel], raw: object) -> list[FieldProblem]:
    """`raw`'s problems, read as the routes read a body."""
    with pytest.raises(ValidationError) as refused:
        model.model_validate_json(json.dumps(raw))
    return problems(refused.value)


def test_a_groups_ask_takes_a_name_on_one_line_and_what_it_holds() -> None:
    held = "Each bag's allowance.\nAnd what a fare holds. " * 9
    ask = GroupAsk.model_validate_json(json.dumps({"name": "x" * 60, "description": held[:400]}))
    assert (len(ask.name), len(ask.description)) == (60, 400)
    assert [p.path for p in _refused(GroupAsk, {"name": "x" * 61, "description": "y"})] == ["name"]
    for name in ("Two\nlines", "Tab\tin it", "   "):
        assert [p.path for p in _refused(GroupAsk, {"name": name, "description": "y"})] == ["name"]
    for description in ("y" * 401, "   ", ""):
        found = _refused(GroupAsk, {"name": "Bags", "description": description})
        assert [p.path for p in found] == ["description"]
    assert [p.path for p in _refused(GroupAsk, {"name": "Bags"})] == ["description"]
    extra = _refused(GroupAsk, {"name": "Bags", "description": "y", "id": "grp-abcdefgh"})
    assert [p.path for p in extra] == [""]


@pytest.mark.parametrize(
    "name",
    [
        "../notes.pdf",
        "..\\notes.pdf",
        "C:notes.pdf",
        "C:\\Windows\\notes.pdf",
        "folder/notes.pdf",
        "notes\x00.pdf",
        "notes\n.pdf",
        "\u202ecod.exe",
        "notes\u2067.pdf",
        "\u200fnotes.pdf",
        "x" * 121,
        "",
        "   ",
    ],
)
def test_an_uploads_name_is_the_files_base_name_alone(name: str) -> None:
    (found,) = _refused(UploadAsk, {"name": name})
    assert found.path == "name"
    assert name.strip() == "" or name not in found.message


@pytest.mark.parametrize(
    "turning",
    [
        "ARABIC LETTER MARK",
        "LEFT-TO-RIGHT MARK",
        "RIGHT-TO-LEFT MARK",
        "LEFT-TO-RIGHT EMBEDDING",
        "RIGHT-TO-LEFT EMBEDDING",
        "POP DIRECTIONAL FORMATTING",
        "LEFT-TO-RIGHT OVERRIDE",
        "RIGHT-TO-LEFT OVERRIDE",
        "LEFT-TO-RIGHT ISOLATE",
        "RIGHT-TO-LEFT ISOLATE",
        "FIRST STRONG ISOLATE",
        "POP DIRECTIONAL ISOLATE",
    ],
)
def test_no_character_that_turns_the_direction_is_in_a_name(turning: str) -> None:
    (found,) = _refused(UploadAsk, {"name": f"notes{unicodedata.lookup(turning)}.pdf"})
    assert found.path == "name"


@pytest.mark.parametrize(
    "name", ["CON", "NUL", "NUL.docx", "..", "تقرير الرحلات.pdf", "x" * 120, "notes v2.md"]
)
def test_a_name_that_is_a_display_string_alone_is_taken(name: str) -> None:
    """The original is kept by its id, so a device's name or `..` never reaches a path."""
    assert UploadAsk.model_validate_json(json.dumps({"name": name})).name == name


def test_the_answers_dump_as_the_page_reads_them() -> None:
    document = DocumentView(
        id="doc-a1b2c3d4", name="bags.pdf", type="pdf", size=2048, status="ready", added_at=ADDED
    )
    failed = DocumentView(
        id="doc-e5f6g7h8",
        name="scan.pdf",
        size=10,
        status="failed",
        why="It looks scanned.",
        added_at=ADDED,
    )
    group = GroupView(
        id="grp-k3m9x2pq",
        name="Bags",
        description="Each bag's allowance.",
        agents=2,
        chunks=12,
        documents=(document, failed),
    )
    assert GroupsAnswer(groups=(group,), originals_bytes=2058).model_dump(mode="json") == {
        "groups": [
            {
                "id": "grp-k3m9x2pq",
                "name": "Bags",
                "description": "Each bag's allowance.",
                "agents": 2,
                "chunks": 12,
                "documents": [
                    {
                        "id": "doc-a1b2c3d4",
                        "name": "bags.pdf",
                        "type": "pdf",
                        "size": 2048,
                        "status": "ready",
                        "why": None,
                        "reversed_pages": [],
                        "added_at": ADDED,
                    },
                    {
                        "id": "doc-e5f6g7h8",
                        "name": "scan.pdf",
                        "type": None,
                        "size": 10,
                        "status": "failed",
                        "why": "It looks scanned.",
                        "reversed_pages": [],
                        "added_at": ADDED,
                    },
                ],
            }
        ],
        "originals_bytes": 2058,
        "keywords_alone": None,
    }
    answer = UploadAnswer(id="doc-a1b2c3d4", status="reading")
    assert answer.model_dump(mode="json") == {"id": "doc-a1b2c3d4", "status": "reading"}
    said = "No embedder is set: the search runs on keywords alone."
    assert GroupsAnswer(keywords_alone=said).model_dump(mode="json") == {
        "groups": [],
        "originals_bytes": 0,
        "keywords_alone": said,
    }


@pytest.mark.parametrize(
    ("model", "raw"),
    [
        (GroupView, {"id": "grp-ABCDEFGH", "name": "x", "description": "y"}),
        (GroupView, {"id": "lab-k3m9x2pq", "name": "x", "description": "y"}),
        (UploadAnswer, {"id": "doc-abc", "status": "ready"}),
        (UploadAnswer, {"id": "doc-a1b2c3d4", "status": "done"}),
        (
            DocumentView,
            {"id": "doc-a1b2c3d4", "name": "x", "size": -1, "status": "ready", "added_at": ADDED},
        ),
    ],
)
def test_an_answer_off_its_shape_is_refused(model: type[BaseModel], raw: object) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(raw)


def test_the_document_codes_answer_their_statuses_and_name_the_caps() -> None:
    statuses: dict[Code, int] = {
        "group_name_taken": 409,
        "document_name_taken": 409,
        "group_full": 409,
        "groups_full": 409,
        "storage_full": 409,
        "file_too_large": 413,
        "length_required": 411,
        "unsupported_media_type": 415,
    }
    assert {code: CODES[code][0] for code in statuses} == statuses
    assert "50 documents, or 2,000 passages" in CODES["group_full"][1]
    assert "(30)" in CODES["groups_full"][1]
    assert "1 GB" in CODES["storage_full"][1]
    assert "10 MB" in CODES["file_too_large"][1]
    assert "application/octet-stream" in CODES["unsupported_media_type"][1]
    assert CODES["document_name_taken"][1] == (
        "A document of this name is in the group: delete it first."
    )
