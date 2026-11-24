"""Each voice's note on Agent Lab's page (apps/agent-lab/web/choices.js, builder.js), run in the
fake browser (tests/browser.py) on the page's markup: with every provider's key held the agent's
one voice list, in the call's Options beside Hear and Think, offers all nine voices, each shown
with its note beside its name (choices.py's `VOICE_NOTES`, served with the defaults), as text; a
note never goes out with a call, whose choice carries the agent's saved voice by its id alone;
and a voice picked for a new agent goes out in its save, its prepare and its call's choice
(D-142)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

from agent_lab.choices import CALL_OPTIONS, VOICE_NOTES

from tests.agent_lab.page_support import (
    FIRST,
    MENU,
    answers,
    at,
    copied,
    example_pick,
    first_saved,
    page,
    picked,
    press,
    requests,
    stored,
    whole,
)
from tests.agent_lab.test_page_call import CALL, _saving
from tests.browser import descendants, text

OPEN: Final = press("button.agent-open", 0)
SAVED: Final = answers(first_saved())
NAMES: Final = {  # texts.js's names of the nine voices
    "orpheus": "Canopy Labs Orpheus (Groq)",
    "orpheus-f": "Canopy Labs Orpheus, Noura and Hannah (Groq)",
    "eleven-v4-turbo": "ElevenLabs v4 Turbo",
    "eleven-v4": "ElevenLabs v4",
    "telnyx-bayan": "Telnyx Bayan (Jasem)",
    "telnyx-bayan-f": "Telnyx Bayan (Reem)",
    "telnyx-bayan-msa": "Telnyx Bayan, formal Arabic (Amir)",
    "telnyx-bayan-msa-f": "Telnyx Bayan, formal Arabic (Salwa)",
    "telnyx-huda": "Telnyx Ultra (Huda)",
}


def test_one_voice_list_in_options_each_voice_with_its_note(tmp_path: Path) -> None:
    ids = [offer["id"] for offer in MENU["voices"]]
    assert ids == [offer.id for offer in CALL_OPTIONS.voices] and len(ids) == 9
    (seen,) = page(tmp_path, [OPEN, whole()], SAVED)["snapshots"]
    none, *voiced = (text(option) for option in at(seen, "voice")["children"])
    assert none == "None: the server's own"
    assert voiced == [f"{NAMES[id]} · {VOICE_NOTES[id]}" for id in ids]
    selects = [each["attrs"].get("id") for each in descendants(seen) if each["tag"] == "select"]
    assert "choice-voice" not in selects and selects.count("voice") == 1
    assert "voice" in [each["attrs"].get("id") for each in descendants(at(seen, "choices"))]


def test_a_note_never_goes_out_with_a_call(tmp_path: Path) -> None:
    huda = stored(FIRST, copied("clinic") | {"voice": "telnyx-huda"})
    shown = page(tmp_path, [OPEN, *CALL], answers(huda))
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == {
        "call_id": "c-1",
        "offer_secret": "made-up-secret",
        "voice": "telnyx-huda",
        "agent": FIRST,
    }
    sent = json.dumps([request.get("body") for request in shown["requests"]], ensure_ascii=False)
    for note in VOICE_NOTES.values():
        assert note not in sent, note


def test_a_voice_picked_for_a_new_agent_goes_out_with_it(tmp_path: Path) -> None:
    steps = [*example_pick("clinic"), *picked("voice", "orpheus-f"), *CALL]
    shown = page(tmp_path, steps, _saving())
    (posted,) = requests(shown, "POST", "/api/agents")
    assert posted["body"]["voice"] == "orpheus-f"
    asked = [r["body"] for r in requests(shown, "POST", f"/api/agents/{FIRST}/prepare")]
    assert asked == [{"voice": "orpheus-f"}]
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == {
        "call_id": "c-1",
        "offer_secret": "made-up-secret",
        "agent": FIRST,
        "voice": "orpheus-f",
    }
