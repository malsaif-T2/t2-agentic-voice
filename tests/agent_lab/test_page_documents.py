"""The Documents area on Agent Lab's page (apps/agent-lab/web/documents.js; plan 013), run in the
fake browser (tests/browser.py) on the page's markup, behind a fake of the document routes whose
answers are their shapes' own (documents_support.py): each group a card with what it holds,
clamped with More when it is long, its counts against its caps and how many saved agents tick
it as chips whose whole sentences screen readers read, each document's status (a dot whose word
screen readers read for ready, its word while busy, "Not indexed" with why under it), type
badge, size and reversed pages, as text, a name holding markup among them, its icon buttons
named; the totals as chips; why the search runs on keywords alone, when it does; a new group
posted and an edited one put, a refusal at its field or in the form; an upload one request a
file, the raw body sent as `application/octet-stream` with its name percent-encoded in
`X-Document-Name`, never in the address, a file past the cap said and not sent, and each refusal
in the lab's words; a document's status asked again every 2 s from reading to indexing to ready,
then no more (real time: repeated 5 times at the merge); and a document and a group deleted only
after the question that names them, a gone one said in its own words."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final
from urllib.parse import quote

import pytest
from agent_lab.answers import Code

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
    read_aloud,
    upload,
    uploaded,
)
from tests.agent_lab.page_support import (
    MARKUP,
    REFERENCE,
    answers,
    at,
    click,
    page,
    refused,
    requests,
    typed,
    whole,
)
from tests.browser import Shown, descendants, text

SAID: Final = f" Reference: {REFERENCE}."
SCANNED: Final = "It looks scanned: this version reads only text, not images of text."
UPLOADS: Final = f"/api/groups/{GROUP}/documents"
ARABIC_NAME: Final = "سياسة الاسترداد.pdf"  # the refund policy


def _given(*groups: dict[str, Any], **routes: Any) -> dict[str, Any]:
    return answers() | {"GET groups": listed(*groups)} | routes


def _mark(seen: Shown, doc_id: str) -> Shown:
    (mark,) = of_class(at(seen, f"document-{doc_id}"), "mark")
    return mark


def _name(seen: Shown, group_id: str = GROUP) -> str:
    (name,) = of_class(at(seen, f"group-{group_id}-item"), "group-name")
    return text(name)


def test_each_group_shows_its_documents_their_status_and_the_caps_as_text(tmp_path: Path) -> None:
    docs = (
        document(DOC, MARKUP, "reading"),
        document(
            SECOND_DOC, "baggage.docx", type="docx", size=3 * 1024 * 1024, reversed_pages=(3, 4)
        ),
        document("doc-sc4nned0", "scan.pdf", "failed", why=SCANNED),
    )
    held = group(GROUP, MARKUP, MARKUP, *docs, agents=2, chunks=340)
    given = answers() | {"GET groups": listed(held, originals_bytes=5 * 1024 * 1024)}
    (seen,) = page(tmp_path, [whole()], given)["snapshots"]
    item = at(seen, f"group-{GROUP}-item")
    (about,) = of_class(item, "group-description")
    assert _name(seen) == MARKUP and text(about) == MARKUP
    assert not any(e["tag"] in {"b", "script"} for e in descendants(at(seen, "documents")))
    (counts,) = of_class(item, "stats")
    assert read_aloud(counts) == [
        "3 of 50 documents",
        "340 of 2,000 passages",
        "2 saved agents tick it",
    ]
    assert [e["attrs"]["title"] for e in counts["children"]] == read_aloud(counts)
    (meter,) = [e for e in descendants(counts) if e["tag"] == "meter"]
    assert (meter["attrs"]["value"], meter["attrs"]["max"]) == ("340", "2000")
    assert (text(_mark(seen, DOC)), _mark(seen, DOC)["attrs"]["data-light"]) == ("Reading…", "wait")
    ready = at(seen, f"document-{SECOND_DOC}")
    assert (
        read_aloud(_mark(seen, SECOND_DOC)),
        _mark(seen, SECOND_DOC)["attrs"]["data-light"],
    ) == (
        ["Ready"],
        "ready",
    )
    (badge,) = of_class(ready, "type")
    assert (text(badge), badge["attrs"]["title"], badge["attrs"]["data-type"]) == (
        "DOCX",
        "Word",
        "docx",
    )
    assert [text(e) for e in of_class(ready, "document-size")] == ["3 MB"]
    assert "Its Arabic reads reversed on pages 3, 4: indexed as it came." in text(ready)
    failed = _mark(seen, "doc-sc4nned0")
    assert (text(failed), failed["attrs"]["data-light"]) == ("Not indexed", "fault")
    assert text(at(seen, "document-doc-sc4nned0-why")) == SCANNED
    labels = {
        f"group-{GROUP}-edit": f"Edit {MARKUP}",
        f"group-{GROUP}-delete": f"Delete the group {MARKUP}",
        f"document-{DOC}-delete": f"Delete {MARKUP}",
    }
    for name, label in labels.items():  # an icon button is named for screen readers
        assert (at(seen, name)["attrs"]["aria-label"], text(at(seen, name))) == (label, "")
    totals = at(seen, "documents-totals")
    assert read_aloud(totals) == ["1 of 30 groups", "5 MB of 1 GB kept for documents"]
    assert text(at(seen, "upload-caps")) == (
        "PDF, Word (.docx), plain text or Markdown, up to 10 MB a file; a PDF up to 300 pages."
    )
    names = [e for e in descendants(item) if "document-name" in e["attrs"].get("class", "")]
    assert [text(e) for e in names] == [MARKUP, "baggage.docx", "scan.pdf"]
    assert all(e["attrs"]["dir"] == "auto" for e in names)
    assert "hidden" in at(seen, "keywords-alone")["attrs"]


def test_a_long_description_is_clamped_and_more_shows_it_all_in_place(tmp_path: Path) -> None:
    long = "Refunds, baggage, changes to a booking, seats, meals, lounges and upgrades, " * 2
    given = answers() | {
        "GET groups": listed(group(GROUP, POLICIES, long), group(OTHER, "Short", ABOUT))
    }
    more = f"group-{GROUP}-more"
    (shut, opened) = page(tmp_path, [whole(), click(more), whole()], given)["snapshots"]
    for seen, words, state in ((shut, "More", "false"), (opened, "Less", "true")):
        assert (text(at(seen, more)), at(seen, more)["attrs"]["aria-expanded"]) == (words, state)
        assert at(seen, more)["attrs"]["aria-controls"] == f"group-{GROUP}-about"
    assert "open" not in at(shut, f"group-{GROUP}-about")["attrs"]["class"].split()
    assert "open" in at(opened, f"group-{GROUP}-about")["attrs"]["class"].split()
    assert of_class(at(shut, f"group-{OTHER}-item"), "more") == []  # a short one has none


def test_the_area_says_why_the_search_runs_on_keywords_alone(tmp_path: Path) -> None:
    # The server's words are a whole sentence (knowledge/embedding.py), shown as they are: the
    # smoke saw a lead-in of the page's own say it twice.
    why = "The documents are searched by keywords alone: AGENT_LAB_EMBEDDER is none."
    given = answers() | {"GET groups": listed(group(), keywords_alone=why)}
    (seen,) = page(tmp_path, [whole()], given)["snapshots"]
    alone = at(seen, "keywords-alone")
    assert "hidden" not in alone["attrs"]
    assert text(alone) == why


def test_a_new_group_is_posted_with_its_name_and_what_it_holds(tmp_path: Path) -> None:
    made = group()
    given = answers() | {
        "POST groups": [201, made],
        "GET groups": {"sequence": [listed(), listed(made)]},
    }
    steps = [
        click("new-group"),
        *typed("group-name", POLICIES),
        *typed("group-description", ABOUT),
        click("group-save"),
        whole(),
    ]
    shown = page(tmp_path, steps, given)
    (seen,) = shown["snapshots"]
    (posted,) = requests(shown, "POST", "/api/groups")
    assert (posted["body"], posted["type"]) == (
        {"name": POLICIES, "description": ABOUT},
        "application/json",
    )
    assert text(at(seen, "documents-note")) == "Policies was made: upload its documents."
    assert "hidden" in at(seen, "group-form")["attrs"]
    assert _name(seen) == POLICIES


@pytest.mark.parametrize("code", ["invalid_request", "group_name_taken", "groups_full"])
def test_a_refused_group_is_said_at_its_field_or_in_the_form(tmp_path: Path, code: Code) -> None:
    problem = ("name", "The name on one line.")
    answer = refused(code, problem) if code == "invalid_request" else refused(code)
    steps = [click("new-group"), *typed("group-name", POLICIES), click("group-save"), whole()]
    (seen,) = page(tmp_path, steps, _given(**{"POST groups": answer}))["snapshots"]
    said, at_name = text(at(seen, "group-form-note")), at(seen, "group-name-problem")
    sentences = {
        "invalid_request": "Not done: fix each problem at its field, then try again.",
        "group_name_taken": "A group of this name is in Agent Lab: pick another name.",
        "groups_full": "Agent Lab holds as many groups as it can: delete one, then make it again.",
    }
    assert said == sentences[code] + SAID
    assert "hidden" not in at(seen, "group-form")["attrs"]  # kept open to fix
    if code == "invalid_request":
        assert text(at_name) == problem[1] and "hidden" not in at_name["attrs"]
    else:
        assert "hidden" in at_name["attrs"]


def test_an_edited_group_is_put_with_its_name_kept(tmp_path: Path) -> None:
    fares = "Fares, refunds and changes."
    given = _given(group(), **{f"PUT {GROUP}": [200, group(GROUP, POLICIES, fares)]})
    steps = [
        click(f"group-{GROUP}-edit"),
        *typed("group-description", fares),
        click("group-save"),
        whole(),
    ]
    shown = page(tmp_path, steps, given)
    (seen,) = shown["snapshots"]
    (put,) = requests(shown, "PUT", f"/api/groups/{GROUP}")
    assert put["body"] == {"name": POLICIES, "description": fares}
    assert text(at(seen, "documents-note")) == "Policies was saved."


def test_an_upload_is_one_raw_request_a_file_its_name_in_a_header(tmp_path: Path) -> None:
    files = (ARABIC_NAME, 2048), ("huge.pdf", 10 * 1024 * 1024 + 1), ("baggage notes.md", 4096)
    given = _given(group(), **{"POST documents": uploaded()})
    shown = page(tmp_path, [*upload(GROUP, *files), whole()], given)
    (seen,) = shown["snapshots"]
    posts = requests(shown, "POST", UPLOADS)
    assert [(p["type"], p["name"], p["body"]) for p in posts] == [
        ("application/octet-stream", quote(name, safe="-_.!~*'()"), {"file": name, "size": size})
        for name, size in (files[0], files[2])
    ]
    assert all("سياسة" not in p["path"] and "baggage" not in p["path"] for p in posts)
    assert len(requests(shown, "GET", "/api/groups")) == 3  # read again after each upload
    assert text(at(seen, f"group-{GROUP}-notes")) == (
        "huge.pdf: Not done: the file is past the most a document may be. Upload a smaller one."
    )


# Each refusal of an upload: its answer, and the page's words after the file's name.
UPLOAD_REFUSALS: Final[dict[str, tuple[list[Any], str]]] = {
    "409 name taken": (
        refused("document_name_taken"),
        "A document of this name is in the group: delete it first." + SAID,
    ),
    "409 group full": (
        refused("group_full"),
        "This group holds as many documents as it can: delete one, then upload again." + SAID,
    ),
    "409 storage full": (
        refused("storage_full"),
        "Agent Lab's documents fill the space kept for them: delete some, then upload again."
        + SAID,
    ),
    "413": (
        refused("file_too_large"),
        "Not done: the file is past the most a document may be. Upload a smaller one." + SAID,
    ),
    "413 from a proxy": (
        [413, None],
        "Not done: the file is past the most a document may be. Upload a smaller one.",
    ),
    "411": (
        refused("length_required"),
        "Not done: the upload did not state its length. Upload the file again." + SAID,
    ),
    "400 name": (
        refused("invalid_request", ("name", "The file's name alone, with no /, \\ or :.")),
        "The file's name alone, with no /, \\ or :." + SAID,
    ),
    "404": (
        refused("not_found"),
        "This group is no longer in Agent Lab: someone may have deleted it." + SAID,
    ),
}


@pytest.mark.parametrize("name", list(UPLOAD_REFUSALS))
def test_a_refused_upload_is_said_in_the_labs_words(tmp_path: Path, name: str) -> None:
    answer, words = UPLOAD_REFUSALS[name]
    given = _given(group(), **{"POST documents": answer})
    (seen,) = page(tmp_path, [*upload(GROUP, ("refunds.pdf", 2048)), whole()], given)["snapshots"]
    assert text(at(seen, f"group-{GROUP}-notes")) == f"refunds.pdf: {words}"


def test_a_documents_status_is_asked_again_from_reading_to_indexing_to_ready(
    tmp_path: Path,
) -> None:
    """Real time: the page's own 2 s poll, waited out."""
    states = ("reading", "indexing", "ready")
    given = answers() | {
        "GET groups": {
            "sequence": [
                listed(group(GROUP, POLICIES, ABOUT, document(DOC, "a.pdf", s))) for s in states
            ]
        }
    }
    wait = {"do": "wait", "ms": 2200}
    steps = [whole(), wait, whole(), wait, whole(), {"do": "wait", "ms": 2500}, whole()]
    shown = page(tmp_path, steps, given)
    assert [text(_mark(seen, DOC)) for seen in shown["snapshots"]] == [
        "Reading…",
        "Indexing…",
        "Ready",
        "Ready",
    ]
    assert len(requests(shown, "GET", "/api/groups")) == 3  # none once it is ready


def test_a_document_is_deleted_only_after_its_question(tmp_path: Path) -> None:
    held = group(GROUP, POLICIES, ABOUT, document(DOC, "refunds.pdf"), agents=2)
    given = _given(held, **{f"DELETE {DOC}": [204, None]})
    delete = click(f"document-{DOC}-delete")
    steps = [
        delete,
        whole(),
        click("documents-no"),
        whole(),
        delete,
        click("documents-yes"),
        whole(),
    ]
    shown = page(tmp_path, steps, given)
    asked, kept, deleted = shown["snapshots"]
    assert "hidden" not in at(asked, "documents-ask")["attrs"]
    assert text(at(asked, "documents-question")) == (
        "Delete refunds.pdf from the group Policies? 2 saved agents tick the group: their calls "
        "will no longer find what you delete. This cannot be undone."
    )
    assert "hidden" in at(kept, "documents-ask")["attrs"]
    order = [(r["method"], r["path"]) for r in shown["requests"]]
    gone = ("DELETE", f"{UPLOADS}/{DOC}")
    assert order.count(gone) == 1
    assert order[order.index(gone) + 1 :].count(("GET", "/api/groups")) == 1  # read again
    assert text(at(deleted, "documents-note")) == "refunds.pdf was deleted."


@pytest.mark.parametrize("answer", [[204, None], refused("not_found")])
def test_a_group_is_deleted_only_after_its_question(tmp_path: Path, answer: list[Any]) -> None:
    held = group(
        GROUP, POLICIES, ABOUT, document(DOC, "a.pdf"), document(SECOND_DOC, "b.pdf"), agents=1
    )
    given = _given(held, **{f"DELETE {GROUP}": answer})
    steps = [click(f"group-{GROUP}-delete"), whole(), click("documents-yes"), whole()]
    shown = page(tmp_path, steps, given)
    asked, after = shown["snapshots"]
    assert text(at(asked, "documents-question")) == (
        "Delete the group Policies and its 2 documents? 1 saved agent ticks the group: its calls "
        "will no longer find what you delete. This cannot be undone."
    )
    assert len(requests(shown, "DELETE", f"/api/groups/{GROUP}")) == 1
    note = text(at(after, "documents-note"))
    if answer[0] == 204:
        assert note == "Policies was deleted."
    else:
        assert note == "This group is no longer in Agent Lab: someone may have deleted it." + SAID
