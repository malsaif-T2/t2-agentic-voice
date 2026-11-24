"""Agent Lab's saved agents on its page (apps/agent-lab/web/agents.js), run in the fake browser
(tests/browser.py) on the page's markup: the list by title, languages, tool count and the time
saved, an agent that needs a fix marked with the fault light and its fields, never its
message, one saved by a newer Agent Lab marked so, each title as text; New offering a blank
agent, the shipped examples and a copy of a saved one, each filling an unsaved draft and never
the list, so ten picks post nothing; Duplicate, an export and an import in one press, posting
the agent's definition as a new agent and opening it; and Delete only after the question that
names the agent is answered "Delete it", beside ruling 5's line; the talk page's link, in a new
tab, for a saved agent alone, hidden for a draft never saved, one with unsaved changes until they
are saved, and one that needs a fix. Export and Import, which need a download and a chosen file,
are the lead's smoke."""

from __future__ import annotations

from pathlib import Path

from agent_lab.check import FieldProblem

from tests.agent_lab.page_support import (
    FIRST,
    MARKUP,
    SECOND,
    answers,
    at,
    click,
    copied,
    example_pick,
    first_saved,
    page,
    press,
    requests,
    stored,
    summary_of,
    typed,
    whole,
)
from tests.browser import Shown, descendants, text

OPEN = press("button.agent-open", 0)
TALK = f"talk?agent={FIRST}"


def _talk(seen: Shown) -> str | None:
    """The talk page's link's address in `seen`, or None when it is hidden."""
    link = at(seen, "talk-link")
    return None if "hidden" in link["attrs"] else str(link["attrs"]["href"])


def test_the_list_shows_each_agent_its_state_and_its_title_as_text(tmp_path: Path) -> None:
    fault = (FieldProblem(path="languages", message="a message never shown in the list"),)
    rows = (
        first_saved(),
        stored(SECOND, copied("helper") | {"title": MARKUP}),
        stored("lab-n0tread1", None, state="needs_fix", problems=fault),
        stored("lab-newer001", None, state="newer"),
    )
    (seen,) = page(tmp_path, [whole()], answers(*rows))["snapshots"]
    agent_list = at(seen, "agent-list")
    clinic, markup, broken, newer = agent_list["children"]
    assert text(clinic).startswith("Family clinic (copy)Saudi Arabic, English · 2 tools · saved ")
    assert text(markup).startswith(MARKUP)  # textContent: markup would throw
    (light,) = [e for e in descendants(broken) if e["attrs"].get("data-light") == "fault"]
    assert text(light) == "Needs a fix: languages"
    assert "a message never shown" not in text(agent_list)
    assert "Saved by a newer Agent Lab" in text(newer)
    options = [text(option) for option in at(seen, "agent-pick")["children"]]
    assert options[:3] == ["Pick a saved agent", "Family clinic (copy)", MARKUP]


def test_an_example_fills_an_unsaved_draft_and_never_the_list(tmp_path: Path) -> None:
    shown = page(tmp_path, [*example_pick("clinic"), whole()])
    (seen,) = shown["snapshots"]
    items = [text(item) for item in at(seen, "agent-list")["children"]]
    assert items == ["No saved agents yet: press New to make one."]
    assert "hidden" in at(seen, "new-menu")["attrs"]
    assert len(requests(shown, "GET", "/api/examples/clinic")) == 1
    assert requests(shown, "POST", "/api/agents/check")[-1]["body"] == copied("clinic")
    assert requests(shown, "POST", "/api/agents") == []
    assert text(at(seen, "call-button")) == "Save and talk"


def test_ten_picks_with_no_save_post_no_agent(tmp_path: Path) -> None:
    steps = []
    for slug in ("helper", "clinic", "order-desk", "helper", "clinic"):
        steps += example_pick(slug)
    steps += [click("new"), click("new-blank")] * 2
    steps += [click("new"), press("button.pick-copy", 0)] * 3
    shown = page(tmp_path, steps, answers(first_saved()))
    assert requests(shown, "POST", "/api/agents") == []
    assert requests(shown, "PUT", f"/api/agents/{FIRST}") == []
    assert len(requests(shown, "GET", "/api/examples/clinic")) == 2
    assert len(requests(shown, "GET", f"/api/agents/{FIRST}")) == 3


def test_new_offers_a_blank_agent_the_examples_and_a_copy(tmp_path: Path) -> None:
    steps = [click("new"), whole(), click("new-blank"), whole()]
    steps += [click("new"), press("button.pick-copy", 0)]
    shown = page(tmp_path, steps, answers(first_saved()))
    offered, drafted = shown["snapshots"]
    menu, blank = at(offered, "new-menu"), at(drafted, "greetings")
    assert "hidden" not in menu["attrs"]
    picks = [text(e) for e in descendants(menu) if e["tag"] == "button"]
    assert picks == [
        "Blank agent",
        "HelperSaudi Arabic, English",
        "Family clinicSaudi Arabic, English",
        "Order deskSaudi Arabic, English",
        "Family clinic (copy)Saudi Arabic, English",
    ]
    greetings = [e["attrs"]["id"] for e in descendants(blank) if e["tag"] == "input"]
    assert greetings == ["greeting-ar-SA", "greeting-en"]
    blank_check, copy_check = (r["body"] for r in requests(shown, "POST", "/api/agents/check"))
    assert blank_check["title"] == "" and blank_check["tools"] == []
    assert copy_check == copied("clinic") | {"title": "Family clinic (copy) (copy)"}


def test_delete_only_after_delete_it(tmp_path: Path) -> None:
    given = answers(first_saved()) | {f"DELETE {FIRST}": [204, None]}
    steps = [press("button.agent-open", 0), click("delete"), whole(), click("delete-no"), whole()]
    steps += [click("delete"), click("delete-yes"), whole()]
    shown = page(tmp_path, steps, given)
    asked, kept, deleted = shown["snapshots"]
    question = at(asked, "delete-ask")
    assert "hidden" not in question["attrs"]
    assert text(at(asked, "delete-question")) == (
        "Delete Family clinic (copy)? This cannot be undone; calls already running keep it to "
        "their end."
    )
    assert "Export it first to keep a copy." in text(question)
    assert "hidden" in at(kept, "delete-ask")["attrs"]
    order = [(r["method"], r["path"]) for r in shown["requests"]]
    assert order.count(("DELETE", f"/api/agents/{FIRST}")) == 1
    gets = [index for index, call in enumerate(order) if call == ("GET", "/api/agents")]
    assert gets[-1] > order.index(("DELETE", f"/api/agents/{FIRST}"))  # the list read again
    assert text(at(deleted, "agents-note")) == "Family clinic (copy) was deleted."
    assert "hidden" not in at(deleted, "builder-empty")["attrs"]
    assert "hidden" in at(deleted, "agent-actions")["attrs"]


def test_duplicate_posts_the_agents_definition_as_a_new_agent_and_opens_it(
    tmp_path: Path,
) -> None:
    twin = stored(SECOND, copied("clinic"))
    given = answers(first_saved(), twin) | {"POST agents": [201, summary_of(twin)]}
    steps = [press("button.agent-open", 0), click("duplicate"), whole()]
    shown = page(tmp_path, steps, given)
    (seen,) = shown["snapshots"]
    (posted,) = requests(shown, "POST", "/api/agents")
    assert posted["body"] == copied("clinic")  # the draft's shape: no id, revision or token
    assert text(at(seen, "agents-note")) == "Duplicated as a new agent: Family clinic (copy)."
    assert len(requests(shown, "GET", f"/api/agents/{SECOND}")) == 1  # opened
    assert "Anyone who opens Agent Lab may change or delete any agent." in text(at(seen, "agents"))


def test_a_saved_agent_links_its_talk_page_in_a_new_tab(tmp_path: Path) -> None:
    (seen,) = page(tmp_path, [OPEN, whole()], answers(first_saved()))["snapshots"]
    link = at(seen, "talk-link")
    assert _talk(seen) == TALK
    assert (link["attrs"]["target"], link["attrs"]["rel"]) == ("_blank", "noopener")
    assert text(link) == "Open its talk page"


def test_a_draft_never_saved_has_no_talk_link(tmp_path: Path) -> None:
    steps = [OPEN, whole(), click("new"), click("new-blank"), whole()]
    steps += [*example_pick("clinic"), whole()]
    saved, blank, example = page(tmp_path, steps, answers(first_saved()))["snapshots"]
    assert (_talk(saved), _talk(blank), _talk(example)) == (TALK, None, None)


def test_unsaved_changes_hide_the_talk_link_until_they_are_saved(tmp_path: Path) -> None:
    again = stored(FIRST, copied("clinic") | {"title": "Clinic desk"}, revision=2)
    given = answers(first_saved()) | {f"PUT {FIRST}": [200, summary_of(again)]}
    steps = [OPEN, *typed("title", "Clinic desk"), whole(), click("save"), whole()]
    shown = page(tmp_path, steps, given)
    changed, saved = shown["snapshots"]
    assert "hidden" not in at(changed, "agent-actions")["attrs"]
    assert _talk(changed) is None
    assert len(requests(shown, "PUT", f"/api/agents/{FIRST}")) == 1
    assert _talk(saved) == TALK


def test_an_agent_that_needs_a_fix_has_no_talk_link(tmp_path: Path) -> None:
    fault = (FieldProblem(path="languages", message="a message never shown in the list"),)
    rows = (
        first_saved(),
        stored(SECOND, copied("helper"), state="needs_fix", problems=fault),
        stored("lab-n0tread1", None, state="needs_fix", problems=fault),
    )
    steps = [OPEN, whole(), press("button.agent-open", 1), whole()]
    steps += [press("button.agent-open", 2), whole()]
    saved, readable, unreadable = page(tmp_path, steps, answers(*rows))["snapshots"]
    assert _talk(saved) == TALK
    for seen in (readable, unreadable):
        assert "hidden" not in at(seen, "agent-actions")["attrs"]
        assert _talk(seen) is None
