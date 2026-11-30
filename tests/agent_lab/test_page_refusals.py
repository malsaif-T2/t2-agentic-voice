"""Each of the six refusals Agent Lab's routes give a save, as the page tells it
(apps/agent-lab/web/form.js, app.js), in the fake browser (tests/browser.py): the routes'
answers are the one error shape's model (answers.py's `ErrorBody`, its code's own message),
dumped, so the shapes cannot drift; one save each, the page saying it in its own sentence with
the refusal's reference, at its field when it names one, never raw JSON nor a value the page
sent (plan 012's G16: 6 of 6). A 409 for a save over someone else's reloads the agent; a 404
leaves the draft to be saved as a new agent. The page's sentences (texts.js's `REFUSALS`) are tied
to answers.py's closed list of codes: one for each code, the document routes' among them (plan
013), and beside them the page's own two."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, get_args

import pytest
from agent_lab.answers import CODES, Code
from agent_lab.server import WEB

from tests.agent_lab.drafts import PLANTED
from tests.agent_lab.page_support import (
    FIRST,
    LOCATION,
    REFERENCE,
    answers,
    at,
    click,
    example_pick,
    first_saved,
    page,
    press,
    refused,
    requests,
    typed,
    whole,
)
from tests.browser import browse, text

SAID = f" Reference: {REFERENCE}."
# Each refusal: its code, whether it is a put over the saved agent (else a post of a new one),
# and the page's sentence for it.
REFUSALS: dict[str, tuple[Code, bool, str]] = {
    "400 with problems": (
        "invalid_request",
        False,
        "Not done: fix each problem at its field, then try again.",
    ),
    "409 edited meanwhile": (
        "edited_meanwhile",
        True,
        "Someone saved this agent since you opened it, so it is reloaded with their changes: make "
        "yours again, then save.",
    ),
    "409 full": (
        "full",
        False,
        "Agent Lab holds as many agents as it can: delete one, then save again.",
    ),
    "413": (
        "too_large",
        False,
        "Not done: this agent is too large to send. Shorten its instructions or its tools.",
    ),
    "415": (
        "unsupported_media_type",
        False,
        "Not done: the page sent it in a form the server does not take. Reload the page and try "
        "again.",
    ),
    "404": ("not_found", True, "There is no such agent: someone may have deleted it."),
}
PROBLEM = ("title", "Two agents may not share this title.")
# A module that shows texts.js's sentence for each code, as JSON in one element's text; and the
# page's own codes beside the server's: no answer reached it, or one not in the shape.
REFUSALS_PROBE = """import { REFUSALS } from "./texts.js";

const shown = document.createElement("p");
shown.id = "shown";
shown.textContent = JSON.stringify(REFUSALS);
document.documentElement.append(shown);
"""
PAGES_OWN = frozenset({"network", "failed"})


def test_the_page_has_a_sentence_for_each_code_of_the_one_error_shape(tmp_path: Path) -> None:
    probe = tmp_path / "probe.js"
    probe.write_text(REFUSALS_PROBE, encoding="utf-8")
    files = {"probe.js": probe, "texts.js": WEB / "texts.js"}
    shown = browse(
        tmp_path / "page",
        files,
        entry="probe.js",
        location=LOCATION,
        steps=[{"do": "snapshot", "id": "shown"}],
    )
    (seen,) = shown["snapshots"]
    sentences: dict[str, str] = json.loads(text(seen))
    assert set(get_args(Code)) == set(CODES)
    assert set(sentences) - PAGES_OWN == set(CODES)
    assert set(sentences) >= PAGES_OWN
    assert all(sentence.strip() for sentence in sentences.values())


@pytest.mark.parametrize("name", list(REFUSALS))
def test_a_refused_save_is_said_in_its_own_sentence(tmp_path: Path, name: str) -> None:
    code, put, sentence = REFUSALS[name]
    answer = refused(code, PROBLEM) if code == "invalid_request" else refused(code)
    route = f"PUT {FIRST}" if put else "POST agents"
    given: dict[str, Any] = answers(first_saved()) | {route: answer}
    opened = [press("button.agent-open", 0)] if put else example_pick("clinic")
    shown = page(tmp_path, [*opened, *typed("title", PLANTED), click("save"), whole()], given)
    (seen,) = shown["snapshots"]
    said, problem = text(at(seen, "save-note")), at(seen, "title-problem")
    expected = (
        sentence + SAID + (" Save makes it again as a new agent." if code == "not_found" else "")
    )
    assert said == expected
    assert PLANTED not in said and "{" not in said and '"' not in said
    if code == "invalid_request":  # at its field
        assert text(problem) == PROBLEM[1] and "hidden" not in problem["attrs"]
    else:
        assert "hidden" in problem["attrs"]
    saves = requests(
        shown, "PUT" if put else "POST", f"/api/agents/{FIRST}" if put else "/api/agents"
    )
    assert len(saves) == 1


def test_a_save_over_someone_elses_reloads_the_agent(tmp_path: Path) -> None:
    given = answers(first_saved()) | {f"PUT {FIRST}": refused("edited_meanwhile")}
    steps = [press("button.agent-open", 0), *typed("title", PLANTED), click("save")]
    shown = page(tmp_path, steps, given)
    assert len(requests(shown, "GET", f"/api/agents/{FIRST}")) == 2
    assert requests(shown, "POST", "/api/agents/check")[-1]["body"]["title"] != PLANTED


def test_a_save_of_an_agent_deleted_meanwhile_is_saved_next_as_a_new_one(tmp_path: Path) -> None:
    given = answers(first_saved()) | {f"PUT {FIRST}": refused("not_found")}
    steps = [press("button.agent-open", 0), *typed("title", PLANTED), click("save"), click("save")]
    shown = page(tmp_path, steps, given)
    (posted,) = requests(shown, "POST", "/api/agents")
    assert posted["body"]["title"] == PLANTED
