"""The Documents area's drops and files on Agent Lab's page (apps/agent-lab/web/documents.js,
rows.js; plan 013, the owner's asks of 2026-12-01), run in the fake browser (tests/browser.py)
behind the fake document routes (documents_support.py): files dropped on a group's card uploaded
to it, one raw request a file, the card lit while files are over it and a drag of text left
alone; a document's name opening its original in a new tab (a PDF, a text, a Markdown file) and
its icon saving it, any type, once it is uploaded."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import pytest

from tests.agent_lab.documents_support import (
    ABOUT,
    DOC,
    GROUP,
    OTHER,
    POLICIES,
    SECOND_DOC,
    document,
    group,
    listed,
    of_class,
    uploaded,
)
from tests.agent_lab.page_support import answers, at, page, requests, whole
from tests.browser import Shown, text

SCANNED: Final = "It looks scanned: this version reads only text, not images of text."
UPLOADS: Final = f"/api/groups/{GROUP}/documents"


def _given(*groups: dict[str, Any], **routes: Any) -> dict[str, Any]:
    return answers() | {"GET groups": listed(*groups)} | routes


def test_files_dropped_on_a_group_are_uploaded_to_it_its_card_lit_while_over_it(
    tmp_path: Path,
) -> None:
    files = [{"name": "refunds.pdf", "size": 2048}, {"name": "menu.md", "size": 512}]
    item = f"group-{OTHER}-item"
    given = _given(group(), group(OTHER, "Menu"), **{"POST documents": uploaded()})
    steps = [
        {"do": "drag", "id": item, "event": "dragenter"},  # text, not files: left alone
        whole(),
        {"do": "drag", "id": item, "event": "dragenter", "files": files},
        {"do": "drag", "id": item, "event": "dragover", "files": files},
        whole(),
        {"do": "drag", "id": item, "event": "drop", "files": files},
        whole(),
    ]
    shown = page(tmp_path, steps, given)
    text_over, over, dropped = shown["snapshots"]
    lit = [("dropping" in at(seen, item)["attrs"]["class"].split()) for seen in shown["snapshots"]]
    assert lit == [False, True, False]
    assert at(over, item)["attrs"]["data-drop"] == "Drop to upload to Menu"
    posts = requests(shown, "POST", f"/api/groups/{OTHER}/documents")
    assert [(p["name"], p["body"]) for p in posts] == [
        (f["name"], {"file": f["name"], "size": f["size"]}) for f in files
    ]
    assert requests(shown, "POST", UPLOADS) == []
    assert text_over is not None and dropped is not None


def test_a_documents_name_opens_its_original_and_its_icon_saves_it(tmp_path: Path) -> None:
    docs = (
        document(DOC, "refunds.pdf", type="pdf"),
        document(SECOND_DOC, "baggage.docx", "failed", type="docx", why=SCANNED),
        document("doc-upl0ad00", "notes.md", "uploading"),
    )
    (seen,) = page(tmp_path, [whole()], _given(group(GROUP, POLICIES, ABOUT, *docs)))["snapshots"]

    def named(doc_id: str) -> Shown:
        (name,) = of_class(at(seen, f"document-{doc_id}"), "document-name")
        return name

    file = f"api/groups/{GROUP}/documents/{DOC}/file"
    opened = named(DOC)
    assert (opened["tag"], opened["attrs"]["href"], opened["attrs"]["target"]) == (
        "a",
        file,
        "_blank",
    )
    assert opened["attrs"]["rel"] == "noopener" and opened["attrs"]["title"] == "Open refunds.pdf"
    assert named(SECOND_DOC)["tag"] == "span"  # a Word file is saved, not shown
    assert named("doc-upl0ad00")["tag"] == "span"
    for doc_id, name in ((DOC, "refunds.pdf"), (SECOND_DOC, "baggage.docx")):
        saved = at(seen, f"document-{doc_id}-download")
        assert saved["tag"] == "a" and saved["attrs"]["download"] == name
        assert saved["attrs"]["href"] == f"api/groups/{GROUP}/documents/{doc_id}/file"
        assert (saved["attrs"]["aria-label"], text(saved)) == (f"Download {name}", "")
    with pytest.raises(AssertionError):
        at(seen, "document-doc-upl0ad00-download")  # not whole yet
