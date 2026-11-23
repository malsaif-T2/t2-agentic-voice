"""Each voice's note on Agent Lab's page (apps/agent-lab/web/choices.js, builder.js), run in the
fake browser (tests/browser.py) on the page's markup: with every provider's key held the menu
offers all nine voices, each shown with its note beside its name (choices.py's `VOICE_NOTES`,
served with the defaults), in the call's voice menu and in the agent's default voice alike, as
text; a note never goes out with a call, whose choice carries the voice's id alone; and a voice
picked for a new agent is the one Save and talk gets ready and calls on (D-142)."""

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
    click,
    example_pick,
    first_saved,
    page,
    picked,
    press,
    requests,
    whole,
)
from tests.agent_lab.test_page_call import CALL, _saving
from tests.browser import text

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


def test_each_voice_is_offered_with_its_note_beside_it(tmp_path: Path) -> None:
    ids = [offer["id"] for offer in MENU["voices"]]
    assert ids == [offer.id for offer in CALL_OPTIONS.voices] and len(ids) == 9
    (seen,) = page(tmp_path, [OPEN, whole()], SAVED)["snapshots"]
    called = [text(option) for option in at(seen, "choice-voice")["children"]]
    assert called == [
        f"{NAMES[id]}{' (default)' if id == 'orpheus' else ''} · {VOICE_NOTES[id]}" for id in ids
    ]
    none, *voiced = (text(option) for option in at(seen, "voice")["children"])
    assert none == "None: the server's own"
    assert voiced == [f"{NAMES[id]} · {VOICE_NOTES[id]}" for id in ids]


def test_a_note_never_goes_out_with_a_call(tmp_path: Path) -> None:
    steps = [OPEN, *picked("choice-voice", "telnyx-huda"), click("call-button"), {"do": "open"}]
    shown = page(tmp_path, steps, SAVED)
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


def test_a_voice_picked_for_a_new_agent_is_kept_through_save_and_talk(tmp_path: Path) -> None:
    steps = [*example_pick("clinic"), *picked("choice-voice", "orpheus-f"), *CALL]
    shown = page(tmp_path, steps, _saving())
    asked = [r["body"] for r in requests(shown, "POST", f"/api/agents/{FIRST}/prepare")]
    assert asked == [{"voice": "orpheus-f"}]
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == {
        "call_id": "c-1",
        "offer_secret": "made-up-secret",
        "agent": FIRST,
        "voice": "orpheus-f",
    }
