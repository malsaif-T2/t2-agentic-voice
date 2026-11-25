"""Agent Lab's builder on its page (apps/agent-lab/web/builder.js, tools.js), run in the fake
browser (tests/browser.py) on the page's markup, the check route answered as check.py answers
it: a problem shown at its field, its control marked, Save off until the check finds none, the
rest of them above Save; each field's limit and the counts; the languages (one Arabic or none,
and English), each ticked one's greeting prefilled from the defaults and an unticked one's
dropped from the draft, then given back when ticked again; "What the model is told" in each of
the agent's languages; a mock tool added, its rows posted, its hints beside it never turning
Save off, and removed; and a save that posts a new agent, then puts it. What the builder holds
is read from the draft it posts to the check route (the fake browser keeps an input's value
out of its snapshot)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_lab.definition import DEFAULT_GREETINGS

from tests.agent_lab.page_support import (
    FIRST,
    answers,
    at,
    checked,
    click,
    copied,
    example_pick,
    page,
    picked,
    requests,
    stored,
    summary_of,
    ticked,
    typed,
    whole,
)
from tests.browser import Shown, descendants, text

BLANK: dict[str, Any] = {
    "format": 1,
    "title": "",
    "languages": ["ar-SA", "en"],
    "greetings": {tag: DEFAULT_GREETINGS[tag] for tag in ("ar-SA", "en")},
    "instructions": "",
    "voice": None,
    "tools": [],
}
FILLED = BLANK | {"title": "Front desk", "instructions": "You answer callers at a front desk."}
NEW = [click("new"), click("new-blank")]


def _checks(shown: Shown) -> list[dict[str, Any]]:
    return [r["body"] for r in requests(shown, "POST", "/api/agents/check")]


def _inputs(node: Shown) -> list[str]:
    return [e["attrs"]["id"] for e in descendants(node) if e["tag"] == "input"]


def test_a_problem_shows_at_its_field_and_save_stays_off_until_none_is_left(
    tmp_path: Path,
) -> None:
    given = answers() | {"POST check": {"sequence": [checked(BLANK), checked(FILLED)]}}
    steps = [*NEW, whole(), *typed("title", "Front desk")]
    steps += [*typed("instructions", FILLED["instructions"]), whole()]
    shown = page(tmp_path, steps, given)
    broken, fixed = shown["snapshots"]
    problem = at(broken, "title-problem")
    assert text(problem) == "Empty." and "hidden" not in problem["attrs"]
    assert text(at(broken, "instructions-problem")) == "Empty."
    assert at(broken, "title")["attrs"]["aria-invalid"] == "true"
    assert "disabled" in at(broken, "save")["attrs"]
    assert "hidden" in at(fixed, "title-problem")["attrs"]
    assert at(fixed, "title")["attrs"]["aria-invalid"] == "false"
    assert "disabled" not in at(fixed, "save")["attrs"]
    assert "hidden" in at(fixed, "draft-problems")["attrs"]
    assert _checks(shown)[0] == BLANK and _checks(shown)[-1] == FILLED


def test_a_problem_no_field_takes_is_said_above_save(tmp_path: Path) -> None:
    given = answers() | {"POST check": checked(BLANK | {"format": 9})}
    (seen,) = page(tmp_path, [*NEW, whole()], given)["snapshots"]
    rest = at(seen, "draft-problems")
    assert text(rest).startswith("format: ") and "hidden" not in rest["attrs"]
    assert "disabled" in at(seen, "save")["attrs"]


def test_each_field_shows_its_limit_and_the_counts(tmp_path: Path) -> None:
    given = answers() | {"POST check": checked(FILLED)}
    (seen,) = page(tmp_path, [*NEW, whole()], given)["snapshots"]
    assert text(at(seen, "title-limit")) == "Up to 60 characters, on one line."
    greetings = text(at(seen, "greetings"))
    assert "Up to 200 characters, on one line: said as it is written." in greetings
    assert text(at(seen, "instructions-count")) == "35 of 6,000 characters, about 9 tokens."
    assert text(at(seen, "tools-count")) == (
        "0 of 8 tools; their descriptions and schemas take 0 of 24,000 characters."
    )


def test_the_languages_set_the_greetings_and_an_unticked_ones_text_comes_back(
    tmp_path: Path,
) -> None:
    steps = [*NEW, *typed("greeting-en", "Hello there."), *ticked("english", False), whole()]
    steps += [*picked("arabic", "ar"), *ticked("english", True), whole()]
    steps += [*picked("arabic", ""), whole()]
    shown = page(tmp_path, steps)
    arabic_only, both, english_only = (at(s, "greetings") for s in shown["snapshots"])
    assert _inputs(arabic_only) == ["greeting-ar-SA"]
    assert _inputs(both) == ["greeting-ar", "greeting-en"]
    assert _inputs(english_only) == ["greeting-en"]
    drafts = _checks(shown)
    assert drafts[2]["languages"] == ["ar-SA"]
    assert drafts[2]["greetings"] == {"ar-SA": DEFAULT_GREETINGS["ar-SA"]}
    assert drafts[-2]["greetings"] == {"ar": DEFAULT_GREETINGS["ar"], "en": "Hello there."}
    assert drafts[-1]["languages"] == ["en"]


def test_what_the_model_is_told_in_each_language(tmp_path: Path) -> None:
    told = checked(copied("clinic"))[1]["told"]
    steps = [*example_pick("clinic"), whole(), *picked("told-language", "en"), whole()]
    arabic, english = page(tmp_path, steps)["snapshots"]
    assert text(at(arabic, "told-text")) == told["ar-SA"]
    assert text(at(english, "told-text")) == told["en"]
    options = at(arabic, "told-language")["children"]
    assert [text(option) for option in options] == ["Saudi Arabic (Najdi)", "English"]
    assert at(arabic, "told-text")["attrs"]["dir"] == "auto"


def test_nothing_is_told_while_problems_remain(tmp_path: Path) -> None:
    given = answers() | {"POST check": checked(BLANK)}
    (seen,) = page(tmp_path, [*NEW, whole()], given)["snapshots"]
    assert text(at(seen, "told-text")) == "Shown once the draft has no problems."


TOOL: dict[str, Any] = {
    "kind": "mock",
    "name": "add_note",
    "description": "Notes.",
    "parameters": [],
    "reply": "",
    "delay_s": 0,
}


def test_a_mock_tool_is_added_its_hints_shown_beside_it_and_removed(tmp_path: Path) -> None:
    hinted = checked(FILLED | {"tools": [TOOL]})
    given = answers() | {"POST check": hinted}
    steps = [*NEW, click("add-tool"), *typed("tool-0-name", "add_note")]
    steps += [*typed("tool-0-description", "Notes."), whole(), click("tool-0-remove"), whole()]
    shown = page(tmp_path, steps, given)
    added, removed = shown["snapshots"]
    hints = [text(item) for item in at(added, "tool-0-hints")["children"]]
    assert hints == [hint["message"] for hint in hinted[1]["hints"] if hint["path"] == "tools[0]"]
    assert hints  # a short description, a changing verb in a name marked as reading
    assert "disabled" not in at(added, "save")["attrs"]  # hints never block
    assert _checks(shown)[-2]["tools"] == [TOOL]
    assert _checks(shown)[-1]["tools"] == [] and at(removed, "tools")["children"] == []


def test_a_mock_tools_parameters_reply_and_delay_are_posted(tmp_path: Path) -> None:
    parameter = {"name": "text", "type": "integer", "required": False, "description": "Its text."}
    steps = [*NEW, click("add-tool"), click("tool-0-add-parameter")]
    steps += [
        *typed("tool-0-parameter-0-name", "text"),
        *picked("tool-0-parameter-0-type", "integer"),
    ]
    steps += [*ticked("tool-0-parameter-0-required", False)]
    steps += [*typed("tool-0-parameter-0-description", "Its text.")]
    steps += [*typed("tool-0-reply", "Noted {text}."), *typed("tool-0-delay", "2.5")]
    shown = page(tmp_path, steps)
    (tool,) = _checks(shown)[-1]["tools"]
    posted = {"parameters": [parameter], "reply": "Noted {text}.", "delay_s": 2.5}
    assert tool == TOOL | {"name": "", "description": ""} | posted


def test_a_save_posts_a_new_agent_then_puts_it(tmp_path: Path) -> None:
    saved = stored(FIRST, copied("clinic"))
    again = stored(FIRST, copied("clinic") | {"title": "Clinic desk"}, revision=2)
    listed = [[200, {"agents": []}], [200, {"agents": [summary_of(saved)]}]]
    given = answers() | {
        "POST agents": [201, summary_of(saved)],
        f"PUT {FIRST}": [200, summary_of(again)],
        "GET agents": {"sequence": listed},
    }
    steps = [*example_pick("clinic"), click("save"), whole()]
    steps += [*typed("title", "Clinic desk"), click("save"), whole()]
    shown = page(tmp_path, steps, given)
    first, second = shown["snapshots"]
    (posted,) = requests(shown, "POST", "/api/agents")
    assert posted["body"] == copied("clinic") and posted["type"] == "application/json"
    assert text(at(first, "save-note")) == "Saved."
    assert "disabled" in at(first, "save")["attrs"]  # unchanged since
    (put,) = requests(shown, "PUT", f"/api/agents/{FIRST}")
    assert put["body"]["title"] == "Clinic desk"
    assert text(at(second, "save-note")) == "Saved."
    assert text(at(second, "agent-list")).startswith("Family clinic (copy)")
