"""Agent Lab's call column on its page (apps/agent-lab/web/index.html, call.js, choices.js), run
in the fake browser (tests/browser.py) on the page's markup: one heading naming the agent in hand;
the agent's own voice in Options beside Hear and Think, hidden with no agent and for one that
cannot be called, a problem at it opening Options, and the summary naming the three picks in
short words, drawn again on a pick and on an agent's load; the dock after the conversation,
holding Call, the talk page's button, Hang up and Mute and the call's lines; and that button for
a saved agent alone (hidden for a draft never saved, for unsaved changes until they are saved and
for an agent that needs a fix), and off during a call and while a press starts it, back after
it. Where each sits on screen, and its look, is the lead's smoke: the fake browser has no
layout."""

from __future__ import annotations

from pathlib import Path
from typing import Final

from agent_lab.check import FieldProblem
from t2_agentic_voice.voice.protocol import Ended, wire

from tests.agent_lab.page_support import (
    FIRST,
    SECOND,
    answers,
    at,
    checked,
    click,
    copied,
    example_pick,
    first_saved,
    page,
    picked,
    press,
    requests,
    stored,
    summary_of,
    typed,
    whole,
)
from tests.browser import Shown, descendants, receive, text

OPEN: Final = press("button.agent-open", 0)
SAVED: Final = answers(first_saved())
TALK: Final = f"talk?agent={FIRST}"
FAULT: Final = (FieldProblem(path="languages", message="a message never shown in the list"),)
# The dock's buttons and lines, in their order.
DOCKED: Final = (
    "call-button", "talk-link", "hangup", "mute", "call-state", "call-why", "call-locked",
    "console-line",
)  # fmt: skip


def _ids(node: Shown) -> list[str]:
    return [each["attrs"]["id"] for each in descendants(node) if "id" in each["attrs"]]


def _talk(seen: Shown) -> str | None:
    """The talk page's button's address in `seen`, found in the dock, or None when hidden."""
    (dock,) = [each for each in descendants(at(seen, "call")) if _is(each, "call-dock")]
    (link,) = [each for each in descendants(dock) if each["attrs"].get("id") == "talk-link"]
    return None if "hidden" in link["attrs"] else str(link["attrs"]["href"])


def _is(node: Shown, name: str) -> bool:
    return name in str(node["attrs"].get("class", "")).split()


def test_the_dock_follows_the_conversation_holding_the_buttons_and_the_lines(
    tmp_path: Path,
) -> None:
    (seen,) = page(tmp_path, [whole()])["snapshots"]
    column = at(seen, "call")["children"]
    named = [each["attrs"].get("id") or each["attrs"].get("class") for each in column]
    assert named[0] == "call-title" and named[-3:] == ["captions", "call-message", "call-dock"]
    assert [name for name in _ids(column[-1]) if name in DOCKED] == list(DOCKED)
    assert "talk-link" not in _ids(at(seen, "agent-actions"))
    link = at(seen, "talk-link")
    assert (link["tag"], text(link)) == ("a", "Open talk page") and _is(link, "button-link")
    assert (link["attrs"]["target"], link["attrs"]["rel"]) == ("_blank", "noopener")


def test_the_heading_names_the_agent_in_hand(tmp_path: Path) -> None:
    steps = [whole(), click("new"), click("new-blank"), whole(), *example_pick("clinic"), whole()]
    steps += [OPEN, whole()]
    shown = page(tmp_path, steps, SAVED)
    named = [text(at(seen, "call-agent")) for seen in shown["snapshots"]]
    assert named == ["no agent yet", "a new agent", "Family clinic (copy)", "Family clinic (copy)"]
    heading = at(shown["snapshots"][-1], "call-title")
    assert heading["tag"] == "h2" and text(heading) == "Call ·Family clinic (copy)"  # data stripped
    assert at(heading, "call-agent")["attrs"]["dir"] == "auto"


def test_options_holds_hear_think_and_the_voice_its_summary_naming_three_picks(
    tmp_path: Path,
) -> None:
    steps = [OPEN, whole(), *picked("choice-stt", "whisper"), whole()]
    steps += [*picked("voice", "telnyx-huda"), whole()]
    before, heard, voiced = page(tmp_path, steps, SAVED)["snapshots"]
    options = at(before, "choices")
    assert options["tag"] == "details" and "open" not in options["attrs"]
    assert "hidden" not in options["attrs"] and "hidden" not in at(before, "voice-field")["attrs"]
    selects = [each["attrs"]["id"] for each in descendants(options) if each["tag"] == "select"]
    assert selects == ["choice-stt", "choice-model", "voice"]
    assert text(at(before, "voice-field")).startswith("Voice · saved with the agent")
    summaries = [text(at(seen, "choices-summary")) for seen in (before, heard, voiced)]
    assert summaries == [
        "Options: Scribe · gpt-oss-120b · Orpheus",  # the server's own voice, by its short name
        "Options: Whisper · gpt-oss-120b · Orpheus",
        "Options: Whisper · gpt-oss-120b · Ultra (Huda)",
    ]
    assert text(at(voiced, "call-button")) == "Save and talk"  # the voice is the agent's: unsaved


def test_the_summary_names_a_saved_voice_once_the_agent_is_loaded(tmp_path: Path) -> None:
    voiced = stored(FIRST, copied("clinic") | {"voice": "telnyx-bayan-f"})
    (seen,) = page(tmp_path, [OPEN, whole()], answers(voiced))["snapshots"]
    assert text(at(seen, "choices-summary")) == "Options: Scribe · gpt-oss-120b · Bayan (Reem)"


def test_the_voice_is_hidden_with_no_agent_and_for_one_that_cannot_be_called(
    tmp_path: Path,
) -> None:
    rows = (first_saved(), stored("lab-n0tread1", None, state="needs_fix", problems=FAULT))
    steps = [whole(), press("button.agent-open", 1), whole(), OPEN, whole()]
    none, unreadable, saved = page(tmp_path, steps, answers(*rows))["snapshots"]
    for seen in (none, unreadable):
        assert "hidden" in at(seen, "voice-field")["attrs"]
        assert text(at(seen, "choices-summary")) == "Options: Scribe · gpt-oss-120b"
    assert "hidden" not in at(saved, "voice-field")["attrs"]


def test_a_problem_at_the_voice_opens_options(tmp_path: Path) -> None:
    gone = checked(copied("clinic") | {"voice": "a-voice-no-longer-offered"})
    (closed, opened) = page(tmp_path, [whole(), OPEN, whole()], SAVED | {"POST check": gone})[
        "snapshots"
    ]
    assert "open" not in at(closed, "choices")["attrs"]
    assert "open" in at(opened, "choices")["attrs"]
    problem = at(opened, "voice-problem")
    assert "hidden" not in problem["attrs"]
    assert text(problem) == "Not one of the voices Agent Lab offers: pick another, or none."


def test_the_talk_button_is_off_during_a_call_and_while_it_starts_and_back_after(
    tmp_path: Path,
) -> None:
    steps = [OPEN, whole(), click("call-button"), whole(), {"do": "open"}, whole()]
    steps += [receive(wire(Ended(reason="hangup"))), whole()]
    before, starting, during, after = page(tmp_path, steps, SAVED)["snapshots"]
    assert [_talk(seen) for seen in (before, starting, during, after)] == [TALK, None, None, TALK]
    for name in ("hangup", "mute"):
        assert "hidden" not in at(during, name)["attrs"] and "hidden" in at(after, name)["attrs"]
    assert "hidden" in at(during, "call-button")["attrs"]


def test_a_saved_agent_has_the_talk_button_a_draft_never_saved_none(tmp_path: Path) -> None:
    steps = [OPEN, whole(), click("new"), click("new-blank"), whole()]
    steps += [*example_pick("clinic"), whole()]
    saved, blank, example = page(tmp_path, steps, SAVED)["snapshots"]
    assert (_talk(saved), _talk(blank), _talk(example)) == (TALK, None, None)


def test_unsaved_changes_hide_the_talk_button_until_they_are_saved(tmp_path: Path) -> None:
    again = stored(FIRST, copied("clinic") | {"title": "Clinic desk"}, revision=2)
    given = SAVED | {f"PUT {FIRST}": [200, summary_of(again)]}
    steps = [OPEN, *typed("title", "Clinic desk"), whole(), click("save"), whole()]
    shown = page(tmp_path, steps, given)
    changed, saved = shown["snapshots"]
    assert _talk(changed) is None
    assert len(requests(shown, "PUT", f"/api/agents/{FIRST}")) == 1
    assert _talk(saved) == TALK


def test_an_agent_that_needs_a_fix_has_no_talk_button(tmp_path: Path) -> None:
    rows = (
        first_saved(),
        stored(SECOND, copied("helper"), state="needs_fix", problems=FAULT),
        stored("lab-n0tread1", None, state="needs_fix", problems=FAULT),
    )
    steps = [OPEN, whole(), press("button.agent-open", 1), whole()]
    steps += [press("button.agent-open", 2), whole()]
    saved, readable, unreadable = page(tmp_path, steps, answers(*rows))["snapshots"]
    assert _talk(saved) == TALK
    for seen in (readable, unreadable):
        assert "hidden" not in at(seen, "agent-actions")["attrs"]
        assert _talk(seen) is None
