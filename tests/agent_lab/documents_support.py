"""What the Documents page tests share (test_page_documents.py, test_page_groups.py): the fake of
the document routes, each answer made by the routes' own shapes (agent_lab/documents_shapes.py's
models, dumped as the routes dump them), so the page and the routes cannot drift apart while the
routes are built beside it (test_page_real_routes.py holds the real routes' answers equal to
them); a group, a document, `GET /api/groups`' answer, an upload's and the prepare route's; the
steps of an upload, a file input given files by name and size alone; and the elements of a
class within a snapshot, and the words a chip or a mark keeps for screen readers alone."""

from __future__ import annotations

from typing import Any, Final

from agent_lab.documents_shapes import DocumentView, GroupsAnswer, GroupView, UploadAnswer

from tests.agent_lab.page_support import click
from tests.browser import Shown, Step, descendants, text

# The groups and documents the tests hold: made-up ids in their patterns.
GROUP: Final = "grp-p0l1c1e5"
OTHER: Final = "grp-m3nu5000"
DOC: Final = "doc-r3fund50"
SECOND_DOC: Final = "doc-b4ggage1"
ADDED_AT: Final = "2026-11-30T10:00:00+00:00"
POLICIES: Final = "Policies"
ABOUT: Final = "Refunds, baggage and changes to a booking."


def document(doc_id: str, name: str, status: str = "ready", **fields: Any) -> dict[str, Any]:
    """A document as the routes show it."""
    given = {"id": doc_id, "name": name, "size": 2048, "status": status, "added_at": ADDED_AT}
    shown: dict[str, Any] = DocumentView.model_validate(given | fields).model_dump(mode="json")
    return shown


def group(
    group_id: str = GROUP,
    name: str = POLICIES,
    description: str = ABOUT,
    *documents: dict[str, Any],
    agents: int = 0,
    chunks: int = 0,
) -> dict[str, Any]:
    """A group as the routes show it, with `documents`."""
    given = {
        "id": group_id,
        "name": name,
        "description": description,
        "agents": agents,
        "chunks": chunks,
        "documents": list(documents),
    }
    shown: dict[str, Any] = GroupView.model_validate(given).model_dump(mode="json")
    return shown


def listed(
    *groups: dict[str, Any], originals_bytes: int = 0, keywords_alone: str | None = None
) -> list[Any]:
    """`GET /api/groups`' answer of `groups`."""
    answer = GroupsAnswer.model_validate(
        {
            "groups": list(groups),
            "originals_bytes": originals_bytes,
            "keywords_alone": keywords_alone,
        }
    )
    return [200, answer.model_dump(mode="json")]


def uploaded(doc_id: str = DOC) -> list[Any]:
    """An upload's 202 answer: the document queued to be read, as the route answers it."""
    return [202, UploadAnswer(id=doc_id, status="reading").model_dump(mode="json")]


def prepared(groups: dict[str, str]) -> list[Any]:
    """The prepare route's answer for a saved agent ready, with no MCP server, ticking each
    group of `groups` (its id and its state)."""
    return [200, {"state": "ready", "servers": {}, "groups": groups}]


def upload(group_id: str, *files: tuple[str, int]) -> list[Step]:
    """Upload pressed on the group of `group_id`, then `files` (each a name and a size) picked."""
    picked = [{"name": name, "size": size} for name, size in files]
    return [
        click(f"group-{group_id}-upload"),
        {"do": "files", "id": "upload-file", "files": picked},
        {"do": "change", "id": "upload-file"},
    ]


def of_class(seen: Shown, name: str) -> list[Shown]:
    """The elements of the class `name` within `seen`, in document order."""
    return [e for e in descendants(seen) if name in e["attrs"].get("class", "").split()]


def read_aloud(seen: Shown) -> list[str]:
    """The words within `seen` kept for screen readers alone (the class `sr`), in order: a
    chip's whole sentence, a mark's whole state."""
    return [text(e) for e in of_class(seen, "sr")]
