"""Agent Lab's call on its page (apps/agent-lab/web/call.js, captions.js, choices.js), run in the
fake browser (tests/browser.py) on the page's markup with the library's client: Call off with its
reason in words in each of five states (problems; unsaved, the button reading Save and talk;
getting ready; the voice refused; ready), and the lights beside it; `prepare` answering 202, then
200, then a refusal; Save and talk saving, preparing and calling in one press, three presses from
the list to the greeting with nothing typed, and a refused save starting nothing; Hear and Think
folded under Options, whose summary names both picks; the agent's saved voice in the choice, a
voice picked in the builder prepared at once and, saved again, the next call's; the agent's id
in the choice; the setup locked during the call and unlocked after it, the agent read again;
captions from the call's own events, as text; Mute; and a refused start told in the library's
words (plan 012's G17)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from t2_agentic_voice.voice.protocol import Caption, Ended, State, wire

from tests.agent_lab.page_support import (
    FIRST,
    MARKUP,
    MENU,
    answers,
    at,
    checked,
    click,
    copied,
    detail_of,
    example_pick,
    first_saved,
    page,
    picked,
    press,
    refused,
    requests,
    stored,
    summary_of,
    whole,
)
from tests.agent_lab.test_page_builder import BLANK
from tests.browser import Shown, descendants, receive, text

READY = "Ready."
PREPARING = (
    "Getting Canopy Labs Orpheus (Groq) ready for this agent: the first time only, up to about a "
    "minute."
)
UNAVAILABLE = (
    "That voice could not get the agent ready just now: try again, or pick another voice. "
    "Reference: made-up-reference-0001."
)
OPEN = press("button.agent-open", 0)
CALL = [click("call-button"), {"do": "open"}]
SAVED = answers(first_saved())
CHOSEN = {"call_id": "c-1", "offer_secret": "made-up-secret"}
NOT_SAVED = "Saves the agent, then calls it."
# Each state: the steps to it, the routes' answers, and the button's label, whether it is on,
# its reason, and the builder's and the voice's lights.
STATES: dict[str, tuple[list[dict[str, Any]], dict[str, Any], tuple[str, bool, str, str, str]]] = {
    "problems": (
        [click("new"), click("new-blank")],
        answers() | {"POST check": checked(BLANK)},
        ("Save and talk", False, "Fix what is marked in the builder first.", "fault", ""),
    ),
    "unsaved": (
        example_pick("clinic"),
        answers(),
        ("Save and talk", True, NOT_SAVED, "wait", ""),
    ),
    "preparing": (
        [OPEN],
        SAVED | {"POST prepare": [202, {"state": "preparing"}]},
        ("Call", False, PREPARING, "ready", "wait"),
    ),
    "the voice refused": (
        [OPEN],
        SAVED | {"POST prepare": refused("voice_unavailable")},
        ("Call", False, UNAVAILABLE, "ready", "fault"),
    ),
    "ready": ([OPEN], SAVED, ("Call", True, READY, "ready", "ready")),
}


def _calls(shown: Shown) -> list[tuple[str, str]]:
    return [(r["method"], r["path"]) for r in shown["requests"]]


@pytest.mark.parametrize("state", list(STATES))
def test_call_is_off_with_its_reason_in_each_state(tmp_path: Path, state: str) -> None:
    steps, given, (label, on, why, builder, voice) = STATES[state]
    shown = page(tmp_path, [*steps, whole()], given)
    (seen,) = shown["snapshots"]
    button = at(seen, "call-button")
    assert (text(button), "disabled" not in button["attrs"]) == (label, on)
    assert text(at(seen, "call-why")) == why
    assert at(seen, "light-builder")["attrs"].get("data-light", "") == builder
    assert at(seen, "light-voice")["attrs"].get("data-light", "") == voice
    if state == "preparing":  # asked again at once six times, then paused
        assert len(requests(shown, "POST", f"/api/agents/{FIRST}/prepare")) == 6


def test_prepare_answers_202_then_200_then_a_refusal(tmp_path: Path) -> None:
    sequence = [
        [202, {"state": "preparing"}],
        [200, {"state": "ready"}],
        refused("voice_unavailable"),
    ]
    given = SAVED | {"POST prepare": {"sequence": sequence}}
    steps = [OPEN, whole(), *picked("voice", "orpheus-f"), whole()]
    shown = page(tmp_path, steps, given)
    ready, refusal = shown["snapshots"]
    assert text(at(ready, "call-why")) == READY
    assert at(refusal, "light-voice")["attrs"]["data-light"] == "fault"
    assert text(at(refusal, "call-why")) == NOT_SAVED  # Save and talk asks again
    asked = [r["body"] for r in requests(shown, "POST", f"/api/agents/{FIRST}/prepare")]
    assert asked == [{"voice": None}, {"voice": None}, {"voice": "orpheus-f"}]


def _resaved(**changes: object) -> dict[str, Any]:
    """The routes' answers with the saved agent, its save again answered as its revision 2."""
    again = stored(FIRST, copied("clinic") | changes, revision=2)
    return SAVED | {f"PUT {FIRST}": [200, summary_of(again)]}


def _saving() -> dict[str, Any]:
    listed = [[200, {"agents": []}], [200, {"agents": [summary_of(first_saved())]}]]
    return answers() | {
        "POST agents": [201, summary_of(first_saved())],
        "GET agents": {"sequence": listed},
        f"GET {FIRST}": [200, detail_of(first_saved())],
    }


def test_three_presses_from_the_list_to_the_greeting_with_nothing_typed(tmp_path: Path) -> None:
    greeting = copied("clinic")["greetings"]["ar-SA"]
    said = Caption(speaker="agent", text=greeting, final=True, reply_id=0, clause=0)
    steps = [*example_pick("clinic"), *CALL, receive(wire(said)), whole()]
    assert [step["do"] for step in steps].count("click") == 3
    assert all(step["do"] != "set" for step in steps)
    shown = page(tmp_path, steps, _saving())
    (line,) = at(shown["snapshots"][0], "captions")["children"]
    assert [text(part) for part in line["children"][:2]] == ["Family clinic (copy)", greeting]
    order = _calls(shown)
    taken = [
        ("POST", "/api/agents"),
        ("POST", f"/api/agents/{FIRST}/prepare"),
        ("POST", "/token"),
        ("POST", "/voice/join"),
        ("POST", "/voice/offer"),
    ]
    assert [order.index(step) for step in taken] == sorted(order.index(step) for step in taken)
    assert order.count(("POST", f"/api/agents/{FIRST}/prepare")) == 1
    (posted,) = requests(shown, "POST", "/api/agents")
    assert posted["body"] == copied("clinic")
    (token,) = requests(shown, "POST", "/token")
    assert token["body"] == {"consent": {"version": None, "record_audio": False}}
    (join,) = requests(shown, "POST", "/voice/join")
    assert join["body"]["language"] == "ar-SA"
    chosen = [r["body"] for r in requests(shown, "POST", "/voice/choices")]
    assert chosen == [CHOSEN | {"agent": FIRST}]  # the client sends the agent (D-141)


def test_a_refused_save_and_talk_starts_nothing_and_says_why(tmp_path: Path) -> None:
    given = _saving() | {
        "POST agents": refused("invalid_request", ("title", "Taken: pick another."))
    }
    shown = page(tmp_path, [*example_pick("clinic"), click("call-button"), whole()], given)
    (seen,) = shown["snapshots"]
    assert text(at(seen, "title-problem")) == "Taken: pick another."
    assert text(at(seen, "save-note")) == (
        "Not done: fix each problem at its field, then try again. "
        "Reference: made-up-reference-0001."
    )
    assert text(at(seen, "call-button")) == "Save and talk"
    assert requests(shown, "POST", "/token") == [] and requests(shown, "POST", "/voice/join") == []


def test_the_agents_id_and_a_changed_voice_go_in_the_choice(tmp_path: Path) -> None:
    steps = [OPEN, *picked("voice", "orpheus-f"), *picked("choice-stt", "whisper"), *CALL]
    shown = page(tmp_path, steps, _resaved(voice="orpheus-f"))
    (put,) = requests(shown, "PUT", f"/api/agents/{FIRST}")
    assert put["body"]["voice"] == "orpheus-f"
    (chosen,) = requests(shown, "POST", "/voice/choices")
    sent = CHOSEN | {"stt": "whisper", "voice": "orpheus-f"}
    assert chosen["body"] == sent | {"agent": FIRST}
    order = _calls(shown)
    join, choose, offer = (("POST", f"/voice/{name}") for name in ("join", "choices", "offer"))
    assert order.index(join) < order.index(choose) < order.index(offer)


def test_the_call_speaks_the_agents_saved_voice(tmp_path: Path) -> None:
    voiced = stored(FIRST, copied("clinic") | {"voice": "telnyx-bayan-f"})
    shown = page(tmp_path, [OPEN, whole(), *CALL], answers(voiced))
    (seen,) = shown["snapshots"]
    assert at(seen, "voice")["value"] == "telnyx-bayan-f"
    assert "hidden" in at(seen, "voice-gone")["attrs"]
    (asked,) = requests(shown, "POST", f"/api/agents/{FIRST}/prepare")
    assert asked["body"] == {"voice": "telnyx-bayan-f"}
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": FIRST, "voice": "telnyx-bayan-f"}
    groq_only = MENU | {"voices": [v for v in MENU["voices"] if v["provider"] == "groq"]}
    given = answers(voiced) | {"GET choices": [200, groq_only]}
    shown = page(tmp_path / "groq", [OPEN, whole(), *CALL], given)
    (seen,) = shown["snapshots"]
    assert text(at(seen, "voice-gone")) == (
        "This agent's voice, Telnyx Bayan (Reem), is not offered on this server: the server's own "
        "is used."
    )
    (asked,) = requests(shown, "POST", f"/api/agents/{FIRST}/prepare")
    assert asked["body"] == {"voice": None}
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": FIRST}


def test_a_resaved_voice_is_the_next_calls_voice(tmp_path: Path) -> None:
    steps = [OPEN, *CALL, receive(wire(Ended(reason="hangup"))), *picked("voice", "telnyx-huda")]
    shown = page(tmp_path, [*steps, *CALL], _resaved(voice="telnyx-huda"))
    first, second = (r["body"] for r in requests(shown, "POST", "/voice/choices"))
    assert first == CHOSEN | {"agent": FIRST}
    assert second == CHOSEN | {"agent": FIRST, "voice": "telnyx-huda"}
    asked = [r["body"] for r in requests(shown, "POST", f"/api/agents/{FIRST}/prepare")]
    assert asked[0] == {"voice": None} and asked[-1] == {"voice": "telnyx-huda"}


def test_hear_and_think_fold_under_options_whose_summary_names_both_picks(
    tmp_path: Path,
) -> None:
    steps = [OPEN, whole(), *picked("choice-stt", "whisper"), whole()]
    before, after = page(tmp_path, steps, SAVED)["snapshots"]
    options = at(before, "choices")
    assert options["tag"] == "details" and "open" not in options["attrs"]
    assert "hidden" not in options["attrs"]
    selects = [each["attrs"]["id"] for each in descendants(options) if each["tag"] == "select"]
    assert selects == ["choice-stt", "choice-model"]
    summary = "Options: {} · gpt-oss-120b (Groq)"
    assert text(at(before, "choices-summary")) == summary.format("ElevenLabs Scribe")
    assert text(at(after, "choices-summary")) == summary.format("Whisper (Groq)")


LOCKED = ("title", "instructions", "add-tool", "tool-0-name", "new", "import", "delete", "export")
MENUS = ("choice-stt", "choice-model", "call-language")


def test_the_setup_is_locked_during_a_call_and_the_agent_read_again_after(tmp_path: Path) -> None:
    renamed = stored(FIRST, copied("clinic") | {"title": "Clinic, renamed"}, revision=2)
    read = {"sequence": [[200, detail_of(first_saved())], [200, detail_of(renamed)]]}
    given = SAVED | {f"GET {FIRST}": read}
    steps = [OPEN, *CALL, whole(), receive(wire(Ended(reason="hangup"))), whole()]
    shown = page(tmp_path, steps, given)
    during, after = shown["snapshots"]
    for name in (*LOCKED, *MENUS, "save"):
        assert "disabled" in at(during, name)["attrs"], name
        assert ("disabled" in at(after, name)["attrs"]) == (name == "save"), name  # unchanged
    for seen, off in ((during, True), (after, False)):
        for item in at(seen, "agent-list")["children"]:
            assert ("disabled" in item["children"][0]["attrs"]) == off
    assert text(at(during, "call-locked")) == "Hang up to change the agent."
    assert "hidden" not in at(during, "call-locked")["attrs"]
    assert "hidden" not in at(during, "hangup")["attrs"]
    assert "hidden" in at(during, "call-button")["attrs"]
    assert "hidden" in at(after, "call-locked")["attrs"]
    assert text(at(after, "call-state")) == "The call has ended."
    assert len(requests(shown, "GET", f"/api/agents/{FIRST}")) == 2
    assert text(at(after, "save-note")) == (
        "Someone saved this agent during the call: their version is loaded."
    )
    assert requests(shown, "POST", "/api/agents/check")[-1]["body"]["title"] == "Clinic, renamed"


def test_captions_come_from_the_calls_events_as_text(tmp_path: Path) -> None:
    heard = Caption(speaker="caller", text="Is Sunday open?", final=True, turn_id=1)
    first = Caption(speaker="agent", text="Let me check.", final=True, reply_id=1, clause=0)
    second = Caption(speaker="agent", text=MARKUP, final=True, reply_id=1, clause=1)
    cut = Caption(speaker="agent", text=MARKUP, final=True, reply_id=1, clause=1, cut=True)
    steps = [OPEN, *CALL, *(receive(wire(c)) for c in (heard, first, second, cut)), whole()]
    (seen,) = page(tmp_path, steps, SAVED)["snapshots"]
    caller, agent = at(seen, "captions")["children"]
    assert [text(part) for part in caller["children"]] == ["You", "Is Sunday open?", "cut short"]
    assert "hidden" in caller["children"][2]["attrs"]
    who, said, note = agent["children"]
    assert (text(who), text(said)) == ("Family clinic (copy)", f"Let me check. {MARKUP}")
    assert said["attrs"]["dir"] == "auto" and "hidden" not in note["attrs"]
    assert said["children"][-1]["attrs"]["class"] == "cut"


def test_mute_silences_the_microphone_and_says_so(tmp_path: Path) -> None:
    listening = receive(wire(State(state="listening")))
    steps = [OPEN, *CALL, listening, click("mute"), {"do": "microphone"}, whole()]
    steps += [click("mute"), {"do": "microphone"}, whole()]
    shown = page(tmp_path, steps, SAVED)
    muted, unmuted = shown["snapshots"]
    assert shown["microphone"] == [[False], [True]]
    mute = at(muted, "mute")
    assert text(mute) == "Unmute" and mute["attrs"]["aria-pressed"] == "true"
    assert text(at(muted, "call-state")) == "Listening · Muted"
    assert text(at(unmuted, "call-state")) == "Listening"


def test_a_call_ended_while_muted_leaves_the_next_one_unmuted(tmp_path: Path) -> None:
    steps = [OPEN, *CALL, click("mute"), receive(wire(Ended(reason="hangup"))), whole()]
    steps += [*CALL, {"do": "microphone"}]
    shown = page(tmp_path, steps, SAVED)
    mute = at(shown["snapshots"][0], "mute")
    assert text(mute) == "Mute" and mute["attrs"]["aria-pressed"] == "false"
    assert shown["microphone"][-1][-1] is True  # the new call's microphone


def test_a_refused_start_is_told_in_the_librarys_words_and_unlocks(tmp_path: Path) -> None:
    words = "This call is still getting ready on that voice: try again in a moment."
    refusal = {"POST choices": [409, {"code": "still_preparing", "message": words}]}
    given = _resaved(voice="orpheus-f") | refusal
    steps = [OPEN, *picked("voice", "orpheus-f"), click("call-button"), whole()]
    (seen,) = page(tmp_path, steps, given)["snapshots"]
    assert text(at(seen, "call-message")) == words
    assert "disabled" not in at(seen, "title")["attrs"]
    assert "hidden" not in at(seen, "call-button")["attrs"]


def test_the_test_consoles_link_shows_where_the_server_serves_it(tmp_path: Path) -> None:
    for at_dev, given in ((False, SAVED), (True, SAVED | {"GET console": [200, {}]})):
        folder = tmp_path / str(at_dev)
        folder.mkdir()
        (seen,) = page(folder, [OPEN, *CALL, whole()], given)["snapshots"]
        line = at(seen, "console-line")
        assert ("hidden" not in line["attrs"]) == at_dev
        assert at(seen, "console")["attrs"]["href"] == "voice/dev/console"


def test_a_button_off_at_its_most_stays_off_after_a_call(tmp_path: Path) -> None:
    draft = copied("clinic")
    tool = draft["tools"][0]
    eight = [tool["parameters"][0] | {"name": f"day_{n}"} for n in range(8)]
    full = stored(FIRST, draft | {"tools": [tool | {"parameters": eight}]})
    steps = [OPEN, whole(), *CALL, receive(wire(Ended(reason="hangup"))), whole()]
    before, after = page(tmp_path, steps, answers(full))["snapshots"]
    for seen in (before, after):
        assert "disabled" in at(seen, "tool-0-add-parameter")["attrs"]
