"""The builder's Documents section, the call's group lights and a search on the watch, on Agent
Lab's page (apps/agent-lab/web/groups.js, builder.js, form.js, ready.js, lights.js, captions.js;
plan 013), run in the fake browser (tests/browser.py) behind a fake of the document routes
(documents_support.py): a loaded agent's groups kept in its draft, so Save stays off until it
changes and its put still ticks them; each of the lab's groups a row with what it holds, whole in
its tooltip, and its state as a short word whose whole sentence screen readers read; a tick
adding it to the draft and an untick leaving the field out; at most 10 ticked; a ticked group the
lab does not list shown as not on this server, with its Untick, and every ticked one by its name
alone while the groups cannot be read; Add a mock tool off at 7 while a group is ticked;
each ticked group's light from the prepare answer's `groups`, Call left on; and a finished
search's titles in its tool row, whole, in rank order, as text, or that it found nothing."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

from tests.agent_lab.documents_support import (
    ABOUT,
    DOC,
    GROUP,
    OTHER,
    POLICIES,
    document,
    group,
    listed,
    of_class,
    prepared,
    read_aloud,
)
from tests.agent_lab.drafts import mock
from tests.agent_lab.page_support import (
    FIRST,
    MARKUP,
    answers,
    at,
    checked,
    click,
    copied,
    example_pick,
    page,
    press,
    requests,
    stored,
    summary_of,
    ticked,
    typed,
    watched,
    whole,
)
from tests.browser import Shown, descendants, text

OPEN: Final = press("button.agent-open", 0)
EMPTY: Final = "grp-3mpty000"
MENU: Final = "Menu"
TICKS: Final = [{"id": GROUP, "name": POLICIES}]
LAB: Final = (
    group(GROUP, POLICIES, ABOUT, document(DOC, "refunds.pdf")),
    group(
        OTHER,
        MENU,
        "The dishes and their prices.",
        document("doc-m3nu0001", "menu.pdf", "indexing"),
    ),
    group(EMPTY, "Empty", "Nothing yet."),
)


def _ticking(groups: list[dict[str, str]], **fields: Any) -> dict[str, Any]:
    return copied("clinic") | {"document_groups": groups} | fields


def _checks(shown: Shown) -> list[dict[str, Any]]:
    return [r["body"] for r in requests(shown, "POST", "/api/agents/check")]


def test_a_loaded_agents_groups_are_kept_through_save(tmp_path: Path) -> None:
    draft = _ticking(TICKS)
    resaved = stored(FIRST, draft | {"title": "Desk"}, revision=2)
    given = answers(stored(FIRST, draft)) | {
        "GET groups": listed(*LAB),
        "POST check": checked(draft),
        f"PUT {FIRST}": [200, summary_of(resaved)],
    }
    steps = [OPEN, whole(), *typed("title", "Desk"), click("save")]
    shown = page(tmp_path, steps, given)
    (opened,) = shown["snapshots"]
    assert "disabled" in at(opened, "save")["attrs"]  # nothing changed: the ticks were kept
    assert _checks(shown)[0]["document_groups"] == TICKS
    (put,) = requests(shown, "PUT", f"/api/agents/{FIRST}")
    assert put["body"]["document_groups"] == TICKS and put["body"]["title"] == "Desk"


def test_each_group_is_ticked_with_what_it_holds_and_its_state(tmp_path: Path) -> None:
    given = answers() | {"GET groups": listed(*LAB)}
    tick = ticked(f"group-tick-{GROUP}", True)
    untick = ticked(f"group-tick-{GROUP}", False)
    steps = [*example_pick("clinic"), whole(), *tick, *untick]
    shown = page(tmp_path, steps, given)
    (seen,) = shown["snapshots"]
    rows = at(seen, "groups")["children"]
    marks = [of_class(row, "mark")[0] for row in rows]
    words = [text(e) for m in marks for e in m["children"] if e["attrs"].get("aria-hidden")]
    assert words == ["Ready", "Indexing", "Empty"]
    assert [(read_aloud(m), m["attrs"]["title"], m["attrs"]["data-light"]) for m in marks] == [
        (["Ready"], "Ready", "ready"),
        (
            ["Still indexing: a call searches what is ready"],
            "Still indexing: a call searches what is ready",
            "wait",
        ),
        (["Nothing to search yet"], "Nothing to search yet", "fault"),
    ]
    (about,) = of_class(rows[0], "group-description")
    assert (text(about), about["attrs"]["title"]) == (ABOUT, ABOUT) and POLICIES in text(rows[0])
    assert text(at(seen, "groups-note")) == (
        "Tick up to 10. The agent searches them with one tool, which takes a tool slot."
    )
    *_, ticking, unticking = _checks(shown)
    assert ticking["document_groups"] == TICKS
    assert "document_groups" not in unticking  # as a definition with none


def test_at_most_ten_groups_are_ticked(tmp_path: Path) -> None:
    lab = [group(f"grp-g{n:07d}", f"Group {n}", "Some documents.") for n in range(11)]
    draft = _ticking([{"id": each["id"], "name": each["name"]} for each in lab[:10]])
    given = answers(stored(FIRST, draft)) | {"GET groups": listed(*lab)}
    (seen,) = page(tmp_path, [OPEN, whole()], given)["snapshots"]
    boxes = [e for e in descendants(at(seen, "groups")) if e["tag"] == "input"]
    assert ["disabled" in box["attrs"] for box in boxes] == [False] * 10 + [True]
    assert text(at(seen, "groups-note")) == "10 groups are ticked, the most an agent searches."


def test_a_ticked_group_not_on_this_server_is_shown_with_its_untick(tmp_path: Path) -> None:
    draft = _ticking([{"id": GROUP, "name": "Old policies"}, {"id": OTHER, "name": MENU}])
    given = answers(stored(FIRST, draft)) | {"GET groups": listed(LAB[1])}
    steps = [OPEN, whole(), click(f"group-untick-{GROUP}")]
    shown = page(tmp_path, steps, given)
    (seen,) = shown["snapshots"]
    gone = at(seen, f"group-gone-{GROUP}")
    assert text(gone["children"][0]) == "Not on this server: Old policies"
    assert gone["children"][0]["attrs"]["data-light"] == "fault"
    assert _checks(shown)[-1]["document_groups"] == [{"id": OTHER, "name": MENU}]


def test_ticked_groups_show_by_their_names_while_the_groups_cannot_be_read(tmp_path: Path) -> None:
    draft = _ticking(TICKS)
    given = answers(stored(FIRST, draft)) | {"GET groups": [500, {"code": "internal_error"}]}
    (seen,) = page(tmp_path, [OPEN, whole()], given)["snapshots"]
    gone = at(seen, f"group-gone-{GROUP}")
    assert (
        text(gone["children"][0]) == POLICIES and "data-light" not in gone["children"][0]["attrs"]
    )
    assert text(at(seen, "groups-note")) == (
        "The groups could not be read just now, so the ticked ones show by their names alone."
    )


def test_add_a_mock_tool_is_off_at_seven_while_a_group_is_ticked(tmp_path: Path) -> None:
    draft = _ticking(TICKS, tools=[mock(f"tool_{n}") for n in range(7)])
    given = answers(stored(FIRST, draft)) | {
        "GET groups": listed(*LAB),
        "POST check": checked(draft),
    }
    (seen,) = page(tmp_path, [OPEN, whole()], given)["snapshots"]
    assert "disabled" in at(seen, "add-tool")["attrs"]


def test_each_ticked_groups_light_follows_the_prepare_answer(tmp_path: Path) -> None:
    ticks = [
        {"id": GROUP, "name": POLICIES},
        {"id": OTHER, "name": MENU},
        {"id": EMPTY, "name": "Empty"},
    ]
    ticks.append({"id": "grp-g0ne0000", "name": "Gone"})
    states = {GROUP: "ready", OTHER: "indexing", EMPTY: "empty", "grp-g0ne0000": "missing"}
    given = answers(stored(FIRST, _ticking(ticks))) | {
        "GET groups": listed(*LAB),
        "POST prepare": prepared(states),
    }
    (seen,) = page(tmp_path, [OPEN, whole()], given)["snapshots"]
    lights = at(seen, "light-groups")
    assert "hidden" not in lights["attrs"]
    assert [(text(li), li["attrs"]["data-light"]) for li in lights["children"]] == [
        ("Policies: ready", "ready"),
        ("Menu: still indexing; the call searches what is ready", "wait"),
        ("Empty: nothing to search yet; the call still starts", "fault"),
        ("Gone: not on this server; the call leaves it out", "fault"),
    ]
    assert "disabled" not in at(seen, "call-button")["attrs"]  # the call still starts


def _search(n: int, kind: str, **fields: Any) -> dict[str, Any]:
    """A watch line of a search of documents, call t-1 in turn 1."""
    found = {
        "n": n,
        "kind": kind,
        "tool": "search_documents",
        "tool_call_id": "t-1",
        "turn_id": 1,
        "arguments": json.dumps({"query": "refund"}),
        "arguments_cut": False,
    }
    if kind == "finished":
        found |= {"outcome": "worked", "ms": 300, "result": '{"passages": []}', "result_cut": False}
    return found | fields


def test_a_search_on_the_watch_shows_the_titles_it_found(tmp_path: Path) -> None:
    titles = [f"{POLICIES} › refunds.pdf › Refunds", MARKUP]
    for given, shown_titles in ((titles, titles), ([], None)):
        lines = [[_search(1, "started")], [_search(2, "finished", titles=given)]]
        routes = answers(stored(FIRST, copied("clinic"))) | watched(*lines)
        folder = tmp_path / ("found" if given else "none")
        folder.mkdir()
        steps = [OPEN, click("call-button"), {"do": "open"}, whole()]
        (seen,) = page(folder, steps, routes)["snapshots"]
        (row,) = [e for e in at(seen, "captions")["children"] if "tool" in e["attrs"]["class"]]
        fold = row["children"][0]["children"][1]["children"]
        labels = [text(part) for part in fold if "tool-label" in part["attrs"].get("class", "")]
        assert labels == ["Arguments", "Found", "Result"]
        found = fold[[text(part) for part in fold].index("Found") + 1]
        if shown_titles is None:
            assert text(found) == "Nothing found."
        else:
            assert found["tag"] == "ol" and [text(li) for li in found["children"]] == titles
            assert all(li["attrs"]["dir"] == "auto" for li in found["children"])
            assert not any(e["tag"] in {"b", "script"} for e in descendants(found))
