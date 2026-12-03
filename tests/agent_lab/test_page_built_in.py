"""The built-in flight agent on Agent Lab's page (D-146; apps/agent-lab/web/agents.js, builder.js,
builtin.js, choices.js, call.js), run in the fake browser (tests/browser.py) on the page's markup,
the routes answering his list entry and read-only view as Agent Lab's own code makes them
(built_in_support.py): listed first with a "Built in" mark in place of a time saved and never
offered as a copy; opened, shown read only as text (his title, languages, greetings, tools and
model), the form, Save and Export, Duplicate and Delete hidden; Think on his medium offer and
Options' summary naming it; Call preparing him and sending his id and his model, a model picked
in Think sent instead; a saved agent opened after him back on the server's own model. His voice
in Options as a saved agent's, on the one kept for him: a pick kept on the server at once
(`PUT api/agents/{id}/voice`, nothing checked, nothing left unsaved), prepared and sent with his
call; a refused one put back with its reason under the select, and the voice kept before sent."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tests.agent_lab.built_in_support import SAAD, saad_answers
from tests.agent_lab.page_support import (
    answers,
    at,
    click,
    first_saved,
    page,
    picked,
    press,
    requests,
    whole,
)
from tests.browser import Shown, text

OPEN_SAAD = press("button.agent-open", 0)
OPEN_SAVED = press("button.agent-open", 1)
CALL = [click("call-button"), {"do": "open"}]
CHOSEN = {"call_id": "c-1", "offer_secret": "made-up-secret"}
MEDIUM = "gpt-oss-120b-medium"


def _given(voice: str | None = None, **more: Any) -> dict[str, Any]:
    """The routes' answers: Saad listed first, before the clinic's copy saved as FIRST, his
    view with `voice` kept for him, and `more` beside them."""
    given = answers(first_saved())
    listed = given["GET agents"][1]["agents"]
    summary, view = saad_answers()
    return (
        given
        | {
            "GET agents": [200, {"agents": [summary, *listed]}],
            f"GET {SAAD}": [200, view | {"voice": voice}],
            "PUT voice": [200, view | {"voice": "orpheus-f"}],
        }
        | more
    )


def _hidden(seen: Shown, name: str) -> bool:
    return "hidden" in at(seen, name)["attrs"]


def test_he_is_listed_first_marked_built_in_and_never_offered_as_a_copy(tmp_path: Path) -> None:
    shown = page(tmp_path, [whole(), click("new"), whole()], _given())
    listed, menu = shown["snapshots"]
    saad, saved = at(listed, "agent-list")["children"]
    button = saad["children"][0]
    title, meta, mark = button["children"]
    assert text(title) == "Saad, the flight assistant"
    assert text(meta) == "Saudi Arabic, English · 2 tools"
    assert (text(mark), "data-built-in" in mark["attrs"]) == ("Built in", True)
    assert "saved" in text(saved) and "Built in" not in text(saved)
    copies = [text(item) for item in at(menu, "copies")["children"]]
    assert copies and not any("Saad" in copy for copy in copies)


def test_opened_he_is_shown_read_only_with_nothing_to_save_export_or_delete(
    tmp_path: Path,
) -> None:
    shown = page(tmp_path, [OPEN_SAAD, whole()], _given())
    (seen,) = shown["snapshots"]
    assert _hidden(seen, "form") and _hidden(seen, "builder-empty")
    assert not _hidden(seen, "built-in") and _hidden(seen, "agent-actions")
    view = text(at(seen, "built-in-view"))
    for said in (
        "Saad, the flight assistant",
        "Saudi Arabic (Najdi), English",
        *saad_answers()[1]["greetings"].values(),
        "find_flights",
        "choose_flights",
        "gpt-oss-120b, medium effort (Groq)",
    ):
        assert said in view, said
    assert requests(shown, "POST", "/api/agents/check") == []  # nothing of his is checked
    assert at(seen, "choice-model")["value"] == MEDIUM
    assert text(at(seen, "choices-summary")) == "Options: Scribe · gpt-oss medium · Orpheus"
    assert text(at(seen, "call-agent")) == "Saad, the flight assistant"
    button = at(seen, "call-button")
    assert (text(button), "disabled" in button["attrs"]) == ("Call", False)
    talk = at(seen, "talk-link")
    assert not _hidden(seen, "talk-link") and talk["attrs"]["href"] == f"talk?agent={SAAD}"


def test_his_call_prepares_him_and_sends_his_id_and_his_model(tmp_path: Path) -> None:
    shown = page(tmp_path, [OPEN_SAAD, *CALL], _given())
    (asked,) = requests(shown, "POST", f"/api/agents/{SAAD}/prepare")
    assert asked["body"] == {"voice": None}
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": SAAD, "model": MEDIUM}


def test_a_model_picked_in_think_for_him_is_sent_instead(tmp_path: Path) -> None:
    shown = page(tmp_path, [OPEN_SAAD, *picked("choice-model", "gpt-5.5"), *CALL], _given())
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": SAAD, "model": "gpt-5.5"}


def test_a_saved_agent_opened_after_him_is_back_on_the_servers_own_model(tmp_path: Path) -> None:
    shown = page(tmp_path, [OPEN_SAAD, OPEN_SAVED, whole(), *CALL], _given())
    (seen,) = shown["snapshots"]
    assert at(seen, "choice-model")["value"] == "gpt-oss-120b"
    assert "medium" not in text(at(seen, "choices-summary"))
    assert not _hidden(seen, "form") and _hidden(seen, "built-in")
    assert not _hidden(seen, "agent-actions")
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert "model" not in chosen["body"]


def test_his_voice_is_in_options_on_the_one_kept_for_him(tmp_path: Path) -> None:
    shown = page(tmp_path, [OPEN_SAAD, whole(), *CALL], _given("orpheus-f"))
    (seen,) = shown["snapshots"]
    assert not _hidden(seen, "voice-field") and at(seen, "voice")["value"] == "orpheus-f"
    (asked,) = requests(shown, "POST", f"/api/agents/{SAAD}/prepare")
    assert asked["body"] == {"voice": "orpheus-f"}
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": SAAD, "model": MEDIUM, "voice": "orpheus-f"}


def test_a_voice_picked_for_him_is_kept_at_once_prepared_and_sent(tmp_path: Path) -> None:
    steps = [OPEN_SAAD, *picked("voice", "orpheus-f"), whole(), *CALL]
    shown = page(tmp_path, steps, _given())
    (seen,) = shown["snapshots"]
    (kept,) = requests(shown, "PUT", f"/api/agents/{SAAD}/voice")
    assert kept["body"] == {"voice": "orpheus-f"}
    assert requests(shown, "POST", "/api/agents/check") == []
    assert _hidden(seen, "voice-problem") and _hidden(seen, "form")
    assert text(at(seen, "call-button")) == "Call"  # nothing left to save
    prepared = [r["body"] for r in requests(shown, "POST", f"/api/agents/{SAAD}/prepare")]
    assert prepared[-1] == {"voice": "orpheus-f"}
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": SAAD, "model": MEDIUM, "voice": "orpheus-f"}


def test_a_refused_voice_is_put_back_with_its_reason_and_the_kept_one_sent(
    tmp_path: Path,
) -> None:
    refused = {
        "code": "not_built_in",
        "message": "A saved agent's voice is saved with it.",
        "problems": [],
        "reference": "ref-test",
    }
    given = _given("eleven-v4-turbo", **{"PUT voice": [409, refused]})
    shown = page(tmp_path, [OPEN_SAAD, *picked("voice", "orpheus-f"), whole(), *CALL], given)
    (seen,) = shown["snapshots"]
    assert at(seen, "voice")["value"] == "eleven-v4-turbo"
    assert not _hidden(seen, "voice-problem")
    assert "saved with it" in text(at(seen, "voice-problem"))
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"]["voice"] == "eleven-v4-turbo"
