"""A call's tool lines on Agent Lab's page (apps/agent-lab/web/watch.js, captions.js, call.js),
run in the fake browser (tests/browser.py) on the page's markup with the library's client: the
watch loaded at the call, its secret asked for as the call starts and the call claimed by its
id once it started, the secret in no address or body; a tool call started then finished one
folded row, its summary the tool's name, its outcome and its time, its fold what it was given
and what came back, pretty and as text; a write the rail held drawn "not run", with the words
the model was told; a row still running when the call's lines end said to have no result
reported; and a watch that fails leaving the call and its captions as they are; and the call's
Nearfield paused or stopped (the watch's `nearfield_stopped` line) a red line across the call's
dock, amber once it is back (`nearfield_resumed`), no row, kept after the call ends. The rows'
places, on a probe of captions.js alone: after their caller's line and that turn's earlier
rows, else at the end."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.server import WEB
from agent_lab.writes import NOT_YET
from t2_agentic_voice.voice.protocol import Caption, Ended, wire

from tests.agent_lab.page_support import (
    LOCATION,
    MARKUP,
    WATCH_SECRET,
    answers,
    at,
    click,
    first_saved,
    page,
    press,
    requests,
    watched,
    whole,
)
from tests.browser import browse, descendants, receive, text

OPEN: Final = press("button.agent-open", 0)
CALL: Final = [click("call-button"), {"do": "open"}]
CLAIM: Final = "/api/calls/c-1/watch"
EVENTS: Final = "/api/calls/c-1/events"
ARGUMENTS: Final = json.dumps({"text": MARKUP})


def line(n: int, kind: str = "started", **fields: Any) -> dict[str, Any]:
    """A watch line of `add_note`'s call t-1, in turn 1, as the server answers it."""
    found = {
        "n": n,
        "kind": kind,
        "tool": "add_note",
        "tool_call_id": "t-1",
        "turn_id": 1,
        "arguments": ARGUMENTS,
        "arguments_cut": False,
    }
    if kind == "finished":
        found |= {"outcome": "worked", "ms": 412, "result": '{"added": 3}', "result_cut": False}
    return found | fields


def _given(*lines: list[dict[str, Any]], **routes: Any) -> dict[str, Any]:
    return answers(first_saved()) | watched(*lines) | routes


def _rows(seen: dict[str, Any]) -> list[dict[str, Any]]:
    return [each for each in at(seen, "captions")["children"] if "tool" in each["attrs"]["class"]]


def _fold(row: dict[str, Any]) -> list[str]:
    """A row's fold, each part's text."""
    details = row["children"][0]
    return [text(part) for part in details["children"][1]["children"]]


def test_the_call_is_claimed_by_its_id_once_it_started(tmp_path: Path) -> None:
    shown = page(tmp_path, [OPEN, *CALL], _given())
    order = [(r["method"], r["path"]) for r in shown["requests"]]
    mint, claim, poll = ("POST", "/api/watch"), ("POST", CLAIM), ("GET", EVENTS)
    offer = ("POST", "/voice/offer")
    assert order.index(mint) < order.index(claim) and order.index(offer) < order.index(claim)
    assert order.index(claim) < order.index(poll) and order.count(poll) == 1  # it ended
    assert WATCH_SECRET not in json.dumps(shown["requests"])  # its header's alone
    assert order.index(mint) > order.index(("POST", "/api/agents/lab-k3m9x2pq/prepare"))


def test_a_tool_started_then_finished_is_one_folded_row(tmp_path: Path) -> None:
    lines = [[line(1)], [line(2, "finished")]]
    steps = [OPEN, *CALL, whole()]
    (seen,) = page(tmp_path, steps, _given(*lines))["snapshots"]
    (row,) = _rows(seen)
    details = row["children"][0]
    assert details["tag"] == "details" and "open" not in details["attrs"]
    assert text(details["children"][0]) == "add_note · worked · 412 ms"
    pretty = json.dumps({"text": MARKUP}, indent=2)
    assert _fold(row) == ["Arguments", pretty, "Result", json.dumps({"added": 3}, indent=2)]
    assert all(pre["attrs"]["dir"] == "auto" for pre in descendants(row) if pre["tag"] == "pre")


def test_a_write_the_rail_held_is_not_run_with_the_words_the_model_was_told(
    tmp_path: Path,
) -> None:
    held = line(2, "finished", outcome="not_run", ms=3, result=json.dumps({"error": NOT_YET}))
    cut = line(1, arguments=ARGUMENTS[:20], arguments_cut=True)
    (seen,) = page(tmp_path, [OPEN, *CALL, whole()], _given([cut], [held]))["snapshots"]
    (row,) = _rows(seen)
    assert text(row["children"][0]["children"][0]) == "add_note · not run · 3 ms"
    assert _fold(row)[2:] == ["Error", NOT_YET]


def test_a_cut_text_is_shown_as_it_came_with_its_mark(tmp_path: Path) -> None:
    cut = line(1, arguments=ARGUMENTS[:20], arguments_cut=True)
    (seen,) = page(tmp_path, [OPEN, *CALL, whole()], _given([cut]))["snapshots"]
    (row,) = _rows(seen)
    assert _fold(row) == ["Arguments", ARGUMENTS[:20], "Cut at 2,000 characters."]


def test_a_row_still_running_when_the_lines_end_has_no_result_reported(tmp_path: Path) -> None:
    steps = [OPEN, *CALL, whole(), receive(wire(Ended(reason="hangup"))), whole()]
    during, after = page(tmp_path, steps, _given([line(1)]))["snapshots"]
    assert text(_rows(during)[0]["children"][0]["children"][0]) == "add_note · running"
    assert text(_rows(after)[0]["children"][0]["children"][0]) == "add_note · no result reported"
    assert text(at(after, "call-state")) == "The call has ended."


@pytest.mark.parametrize(
    ("reason", "back_in_s", "said"),
    [
        (
            "behind",
            10,
            "Nearfield paused: the server fell behind (more than 2 s of the last 10 s of the"
            " caller's audio went unfiltered); it tries again in 10 s.",
        ),
        (
            "model",
            None,
            "Nearfield stopped: its model could not be made; the call goes on without it.",
        ),
    ],
)
def test_nearfield_paused_or_stopped_is_a_red_line_across_the_calls_dock(
    tmp_path: Path, reason: str, back_in_s: int | None, said: str
) -> None:
    stopped = {"n": 2, "kind": "nearfield_stopped", "reason": reason, "late_ms": 240}
    stopped["back_in_s"] = back_in_s
    steps = [OPEN, whole(), *CALL, whole(), receive(wire(Ended(reason="hangup"))), whole()]
    before, during, after = page(tmp_path, steps, _given([line(1), stopped]))["snapshots"]
    assert "hidden" in at(before, "call-nearfield")["attrs"]
    flag = at(during, "call-nearfield")
    assert "hidden" not in flag["attrs"] and text(flag) == said
    assert flag["attrs"]["role"] == "alert" and flag["attrs"]["class"] == "flag"
    assert len(_rows(during)) == 1  # the tool's row alone
    assert text(at(after, "call-nearfield")) == said  # kept once the call ended


def test_nearfield_back_after_its_pause_turns_the_line_amber(tmp_path: Path) -> None:
    paused = {"n": 1, "kind": "nearfield_stopped", "reason": "behind", "late_ms": 240}
    paused["back_in_s"] = 10
    back = {"n": 2, "kind": "nearfield_resumed", "paused_ms": 10_020}
    steps = [OPEN, *CALL, whole()]
    (seen,) = page(tmp_path, steps, _given([paused], [back]))["snapshots"]
    flag = at(seen, "call-nearfield")
    assert text(flag) == "Nearfield is back after its pause."
    assert flag["attrs"]["class"] == "flag back" and "hidden" not in flag["attrs"]


@pytest.mark.parametrize("failing", ["POST watch", "GET events"])
def test_a_watch_that_fails_leaves_the_call_and_its_captions_as_they_are(
    tmp_path: Path, failing: str
) -> None:
    heard = Caption(speaker="caller", text="Add milk.", final=True, turn_id=1)
    given = _given([line(1)]) | {failing: [500, {"code": "internal_error", "message": "x"}]}
    steps = [OPEN, *CALL, receive(wire(heard)), whole()]
    shown = page(tmp_path, steps, given)
    (seen,) = shown["snapshots"]
    (caller,) = at(seen, "captions")["children"]
    assert [text(part) for part in caller["children"][:2]] == ["You", "Add milk."]
    assert "hidden" not in at(seen, "hangup")["attrs"] and text(at(seen, "call-message")) == ""
    if failing == "POST watch":
        assert requests(shown, "POST", CLAIM) == []


# A module that drives captions.js alone and shows its log, as the fake browser snapshots it.
PROBE = """import { Captions } from "./captions.js";

const log = document.createElement("ol");
log.id = "log";
document.documentElement.append(log);
const captions = new Captions(log);
captions.clear("Notes desk");
for (const [method, given] of %s) captions[method](given);
"""


def test_a_row_sits_after_its_callers_line_and_that_turns_earlier_rows(tmp_path: Path) -> None:
    said = [
        ["add", {"speaker": "caller", "text": "Add milk.", "turn_id": 1}],
        ["add", {"speaker": "agent", "text": "Adding it.", "reply_id": 1, "clause": 0}],
        ["tool", line(1)],
        ["tool", line(2, tool_call_id="t-2", tool="list_notes")],
        ["tool", line(3, "finished")],
        ["tool", line(4, tool_call_id="t-3", turn_id=7)],  # no caller line of its turn
        ["add", {"speaker": "caller", "text": "Thanks.", "turn_id": 2}],
    ]
    probe = tmp_path / "probe.js"
    probe.write_text(PROBE % json.dumps(said), encoding="utf-8")
    files = {"probe.js": probe} | {
        name: WEB / name for name in ("captions.js", "form.js", "texts.js")
    }
    shown = browse(
        tmp_path / "page",
        files,
        entry="probe.js",
        location=LOCATION,
        steps=[{"do": "snapshot", "id": "log"}],
    )
    (log,) = shown["snapshots"]
    rows = [
        text(item["children"][0]["children"][0])
        if "tool" in item["attrs"]["class"]
        else text(item["children"][1])
        for item in log["children"]
    ]
    assert rows == [
        "Add milk.",
        "add_note · worked · 412 ms",
        "list_notes · running",
        "Adding it.",
        "add_note · running",
        "Thanks.",
    ]
