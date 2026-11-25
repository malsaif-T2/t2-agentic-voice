"""The working line on Agent Lab's two pages (apps/agent-lab/web/captions.js, which call.js and
talk.js both use), run in the fake browser (tests/browser.py) with the library's client: a
caption marked `progress` (the session's under `session.model_progress_line`) is a small line of
its own, with no speaker and the class the pages' CSS mutes, before its reply's words, which keep
their own line; a cut progress line says so on its line; and an unmarked caption joins its reply
as before."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from t2_agentic_voice.voice.protocol import Caption, wire

from tests.agent_lab.page_support import answers, at, copied, first_saved, page, press, whole
from tests.agent_lab.talk_support import CALL, saved, talk
from tests.browser import Shown, receive, text

HEARD = Caption(speaker="caller", text="Is Sunday open?", final=True, turn_id=1)
LINE = Caption(
    speaker="agent", text="Let me check Sunday.", final=True, reply_id=1, clause=0, progress=True
)
SAID = Caption(speaker="agent", text="Sunday is closed.", final=True, reply_id=1, clause=1)
OPEN = press("button.agent-open", 0)
LAB_CALL = [OPEN, {"do": "click", "id": "call-button"}, {"do": "open"}]


def _lines(seen: Shown) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = at(seen, "captions")["children"]
    return lines


def _received(*captions: Caption) -> list[dict[str, Any]]:
    return [receive(wire(caption)) for caption in captions]


def _lab(tmp_path: Path, *captions: Caption) -> Shown:
    steps = [*LAB_CALL, *_received(*captions), whole()]
    (seen,) = page(tmp_path, steps, answers(first_saved()))["snapshots"]
    shown: Shown = seen
    return shown


def _talk(tmp_path: Path, *captions: Caption) -> Shown:
    steps = [*CALL, *_received(*captions), whole()]
    (seen,) = talk(tmp_path, steps, saved(copied("clinic")))["snapshots"]
    shown: Shown = seen
    return shown


def _check(seen: Shown, title: str) -> None:
    caller, line, reply = _lines(seen)
    assert line["attrs"]["class"] == "progress"
    said, note = line["children"]
    assert (text(said), "hidden" in note["attrs"]) == ("Let me check Sunday.", True)
    assert said["attrs"]["dir"] == "auto"
    assert reply["attrs"]["class"] == "agent"
    assert [text(part) for part in reply["children"][:2]] == [title, "Sunday is closed."]
    assert text(caller["children"][1]) == "Is Sunday open?"


def test_the_lab_page_shows_a_progress_line_on_its_own_before_the_reply(tmp_path: Path) -> None:
    _check(_lab(tmp_path, HEARD, LINE, SAID), "Family clinic (copy)")


def test_the_talk_page_shows_a_progress_line_on_its_own_before_the_reply(tmp_path: Path) -> None:
    _check(_talk(tmp_path, HEARD, LINE, SAID), "Family clinic (copy)")


def test_a_progress_line_cut_as_it_played_says_so_on_its_line(tmp_path: Path) -> None:
    cut = LINE.model_copy(update={"cut": True})
    _, line = _lines(_lab(tmp_path, HEARD, LINE, cut))
    assert "hidden" not in line["children"][1]["attrs"]


def test_an_unmarked_line_joins_its_reply_as_before(tmp_path: Path) -> None:
    plain = LINE.model_copy(update={"progress": False})
    _, reply = _lines(_lab(tmp_path, HEARD, plain, SAID))
    assert text(reply["children"][1]) == "Let me check Sunday. Sunday is closed."
