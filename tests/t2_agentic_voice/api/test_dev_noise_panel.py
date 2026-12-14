"""The test console's Noise panel (plan 017; api/static/dev-console-noise.js, dev-console.html,
dev-console.js; api/dev_console.py): it starts on its defaults, the browser's steps on and the
server's switches off, the level gate too, and a Start then asks the microphone as before and
sends those switches to `POST dev/noise` before the offer, in the shape the route takes; a
change is remembered in this browser and sent with the next call, a remembered value that no
longer fits falls back; once the microphone is open it shows what the browser applied beside
what was asked; each call it starts is labelled with what it changed from the defaults in the
calls list and its summary, after a reload too; it names the server's own switches; a call
whose Nearfield paused or stopped is flagged in red above the page's call, in the calls list
and in its summary, in amber once it is back; and the console serves its module to this machine
alone, the module reading only ids the page has. The page runs in the fake browser
(tests/browser.py)."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Final

import httpx
import pytest
from t2_agentic_voice.api import dev_console
from t2_agentic_voice.api.dev_noise import NoiseAsk
from t2_agentic_voice.core.settings.server import ServerSettings

from tests.browser import Shown, Step, descendants, text
from tests.t2_agentic_voice.api.runtime_support import LOOPBACK, PREFIX, Harness, dev_settings
from tests.t2_agentic_voice.console_support import STATIC, browse_console, requests_to

KEY = "t2v.dev-console.noise.2"
LABELS = "t2v.dev-console.noise-calls"
ASKED_BEFORE = {
    "echoCancellation": True,
    "noiseSuppression": True,
    "autoGainControl": True,
    "channelCount": 1,
}
SERVER_DEFAULTS = {
    "gate": False,
    "gate_above_room_db": 5,
    "gate_below_caller_db": 12,
    "cleaner": "off",
    "strict_detector": False,
    "nearfield": True,
    "room_rules": False,
}
CHOSEN = {"call_id": "c-1", "offer_secret": "made-up-secret"}
START: Step = {"do": "click", "id": "start"}
AT = "2026-12-09T12:00:00+00:00"
# The feed's one answer: the console's own call started (the fake join's call ID).
FEED = [
    {
        "seq": 1,
        "type": "CallStarted",
        "call_id": "c-1",
        "ended": False,
        "event": {"call_id": "c-1", "at": AT, "turn_id": None},
    }
]


def _snap(name: str) -> Step:
    return {"do": "snapshot", "id": name}


def _set(name: str, value: str) -> list[Step]:
    return [{"do": "set", "id": name, "value": value}, {"do": "change", "id": name}]


def _tick(name: str, on: bool) -> list[Step]:
    return [{"do": "check", "id": name, "value": on}, {"do": "change", "id": name}]


def _console(folder: Path, steps: list[Step], **given: Any) -> Shown:
    answers = given.pop("answers", {})
    if given.pop("feed", False):  # one answer, then none: the console waits before it asks again
        first = {"feed": "f-1", "last": len(FEED), "records": FEED}
        answers["GET feed"] = {"sequence": [[200, first], [404, {}]]}
    return browse_console(folder, steps, answers=answers, **given)


def _lines(node: Shown) -> list[str]:
    return [text(item) for item in descendants(node) if item["tag"] == "li"]


def test_the_panel_starts_on_its_defaults_and_a_start_sends_them(tmp_path: Path) -> None:
    names = ["noise-suppression", "noise-auto-gain", "noise-echo", "noise-isolation"]
    names += ["noise-gate", "noise-strict", "noise-nearfield", "noise-room-rules"]
    values = ["noise-high-pass", "noise-gate-room", "noise-gate-caller", "noise-cleaner"]
    shown = _console(tmp_path, [*map(_snap, names + values), START])
    switches, fields = shown["snapshots"][: len(names)], shown["snapshots"][len(names) :]
    on = [True, True, True, False, False, False, True, False]  # Nearfield on by default (D-161)
    assert [s["checked"] for s in switches] == on
    assert [f["value"] for f in fields] == ["0", "5", "12", "off"]
    assert shown["constraints"] == [{"audio": ASKED_BEFORE}]
    assert shown["transceivers"] == [{"track": "microphone", "stream": "microphone"}]
    paths = [r["path"] for r in shown["requests"] if r["method"] == "POST"]
    assert (
        paths.index("/voice/join") < paths.index("/voice/dev/noise") < paths.index("/voice/offer")
    )
    (sent,) = requests_to(shown, "POST", "/voice/dev/noise")
    assert sent == {**CHOSEN, **SERVER_DEFAULTS}
    NoiseAsk.model_validate(sent)  # the route's own model takes it


def test_a_change_is_remembered_and_sent_with_the_next_call(tmp_path: Path) -> None:
    steps = [*_tick("noise-suppression", False), *_set("noise-high-pass", "120")]
    steps += [
        *_tick("noise-gate", True),
        *_set("noise-gate-room", "45"),
        *_set("noise-cleaner", "detector"),
        *_tick("noise-nearfield", True),
    ]
    steps += [_snap("noise-gate-room"), START, _snap("noise-applied")]
    shown = _console(tmp_path, steps, storage={}, web_audio=True)
    assert shown["snapshots"][0]["value"] == "30"  # brought within the server's bound
    assert shown["constraints"] == [{"audio": {**ASKED_BEFORE, "noiseSuppression": False}}]
    assert shown["transceivers"] == [{"track": "high-pass", "stream": "high-pass"}]
    (sent,) = requests_to(shown, "POST", "/voice/dev/noise")
    chosen = {**SERVER_DEFAULTS, "gate": True, "gate_above_room_db": 30, "cleaner": "detector"}
    chosen["nearfield"] = True
    assert sent == {**CHOSEN, **chosen}
    kept = json.loads(shown["storage"][KEY])
    assert kept["noise"] == chosen
    assert kept["microphone"] == {
        "noiseSuppression": False,
        "autoGainControl": True,
        "echoCancellation": True,
        "voiceIsolation": False,
        "highPassHz": 120,
    }
    assert _lines(shown["snapshots"][1]) == [
        "noise suppression: off (applied: false)",
        "auto gain: on (applied: true)",
        "echo cancellation: on (applied: true)",
        "voice isolation: off (applied: not reported)",
        "high-pass filter: 120 Hz (applied: 120 Hz)",
    ]
    again = _console(tmp_path / "again", [START], storage=shown["storage"])
    assert requests_to(again, "POST", "/voice/dev/noise") == [sent]


def test_a_remembered_value_that_no_longer_fits_falls_back_to_the_default(tmp_path: Path) -> None:
    stale = {
        "microphone": {"noiseSuppression": False, "highPassHz": 999, "echoCancellation": "no"},
        "noise": {"cleaner": "loud", "gate": "yes", "gate_below_caller_db": 6},
    }
    names = ["noise-suppression", "noise-echo", "noise-high-pass", "noise-cleaner"]
    names += ["noise-gate", "noise-gate-caller"]
    shown = _console(tmp_path, [_snap(n) for n in names], storage={KEY: json.dumps(stale)})
    suppression, echo, high_pass, cleaner, gate, caller = shown["snapshots"]
    assert (suppression["checked"], echo["checked"], gate["checked"]) == (False, True, False)
    assert (high_pass["value"], cleaner["value"], caller["value"]) == ("0", "off", "6")
    broken = _console(tmp_path / "broken", [_snap("noise-suppression")], storage={KEY: "{"})
    assert broken["snapshots"][0]["checked"] is True


def test_what_the_browser_ignored_is_marked(tmp_path: Path) -> None:
    remembered = {"microphone": {"noiseSuppression": False, "voiceIsolation": True}}
    shown = _console(
        tmp_path,
        [START, _snap("noise-applied")],
        storage={KEY: json.dumps(remembered)},
        applied={"noiseSuppression": True, "voiceIsolation": None},
    )
    assert shown["constraints"][0]["audio"]["voiceIsolation"] is True
    items = [item for item in descendants(shown["snapshots"][0]) if item["tag"] == "li"]
    marked = [(text(item), item["attrs"].get("class")) for item in items]
    assert marked[0] == ("noise suppression: off (applied: true)", "differs")
    assert marked[3] == ("voice isolation: on (applied: not reported)", None)
    assert marked[4] == ("high-pass filter: off (applied: none)", None)


def test_each_call_this_page_starts_is_labelled_after_a_reload_too(tmp_path: Path) -> None:
    steps = [
        *_set("noise-high-pass", "150"),
        *_tick("noise-gate", True),
        *_tick("noise-echo", False),
    ]
    steps += [START, _snap("calls"), _snap("call-noise")]
    shown = _console(tmp_path, steps, storage={}, feed=True, web_audio=True)
    gate = "gate (room +5 dB, caller −12 dB)"
    label = f"Noise: echo cancellation off · high-pass 150 Hz · {gate}"
    calls, summary = shown["snapshots"]
    assert label in [text(node) for node in descendants(calls)]
    assert text(summary) == label
    assert json.loads(shown["storage"][LABELS]) == {"c-1": label}
    reloaded = _console(
        tmp_path / "reloaded", [_snap("calls")], storage=shown["storage"], feed=True
    )
    assert label in [text(node) for node in descendants(reloaded["snapshots"][0])]
    plain = _console(tmp_path / "plain", [START, _snap("call-noise")], feed=True)
    assert text(plain["snapshots"][0]) == "Noise: defaults"
    own = [*_set("noise-gate-caller", "8"), *_tick("noise-nearfield", False), START]
    numbered = _console(tmp_path / "numbered", [*own, _snap("call-noise")], storage={}, feed=True)
    said = text(numbered["snapshots"][0])
    assert said == "Noise: Nearfield off"  # the gate's numbers alone: it is off
    gated = [*_tick("noise-gate", True), *own]
    shown = _console(tmp_path / "gated", [*gated, _snap("call-noise")], storage={}, feed=True)
    assert text(shown["snapshots"][0]) == "Noise: gate (room +5 dB, caller −8 dB) · Nearfield off"


PAUSED: Final = (
    "Nearfield paused: the server fell behind (more than 2 s of the last 10 s of the caller's audio"
    " went unfiltered); it tries again in 10 s."
)


def _nearfield_feed(*events: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    """The feed's answers: the call started, then each of `events` (its type, its fields)."""
    records = [*FEED]
    for kind, fields in events:
        event = {"call_id": "c-1", "at": AT, "turn_id": None, **fields}
        records.append({"seq": len(records) + 1, "type": kind, "call_id": "c-1", "ended": False})
        records[-1]["event"] = event
    feed = {"feed": "f-1", "last": len(records), "records": records}
    return {"GET feed": {"sequence": [[200, feed], [404, {}]]}}


NEARFIELD_STEPS: Final = [
    {"do": "wait", "ms": 50},
    _snap("nearfield-flag"),
    _snap("calls"),
    _snap("summary"),
]


def test_a_call_whose_nearfield_paused_is_flagged_in_red_then_amber_once_back(
    tmp_path: Path,
) -> None:
    paused = ("NearfieldStopped", {"reason": "behind", "late_ms": 420, "back_in_s": 10})
    shown = browse_console(tmp_path, NEARFIELD_STEPS, answers=_nearfield_feed(paused))
    flag, calls, summary = shown["snapshots"]
    assert "hidden" not in flag["attrs"] and text(flag) == f"Call c-1: {PAUSED}"
    assert flag["attrs"].get("class") == "flag"  # red
    assert "Nearfield paused" in [text(node) for node in descendants(calls)]
    (banner,) = [n for n in descendants(summary) if n["attrs"].get("id") == "call-nearfield"]
    assert text(banner) == PAUSED and banner["attrs"].get("class") == "flag"
    back = ("NearfieldResumed", {"paused_ms": 10_020})
    shown = browse_console(
        tmp_path / "back", NEARFIELD_STEPS, answers=_nearfield_feed(paused, back)
    )
    flag, _, summary = shown["snapshots"]
    said = "Nearfield is back after its pause (paused once in this call)."
    assert text(flag) == f"Call c-1: {said}" and flag["attrs"].get("class") == "flag back"
    quiet = {
        "GET feed": {"sequence": [[200, {"feed": "f-1", "last": 1, "records": FEED}], [404, {}]]}
    }
    plain = browse_console(tmp_path / "plain", NEARFIELD_STEPS[:2], answers=quiet)
    assert "hidden" in plain["snapshots"][0]["attrs"]  # no flag while Nearfield runs


def test_a_call_whose_nearfield_model_could_not_be_made_is_flagged_stopped(
    tmp_path: Path,
) -> None:
    stopped = ("NearfieldStopped", {"reason": "model", "late_ms": None, "back_in_s": None})
    flag, calls, _ = browse_console(tmp_path, NEARFIELD_STEPS, answers=_nearfield_feed(stopped))[
        "snapshots"
    ]
    said = "Nearfield stopped: its model could not be made; the call goes on without it."
    assert text(flag) == f"Call c-1: {said}" and flag["attrs"].get("class") == "flag"
    assert "Nearfield stopped" in [text(node) for node in descendants(calls)]


def test_the_panel_names_the_servers_own_switches(tmp_path: Path) -> None:
    noise = {**SERVER_DEFAULTS, "gate": True, "cleaner": "all"}
    noise |= {"nearfield": True, "room_rules": True}
    setup = {
        "agent": "a",
        "version": None,
        "env": "dev",
        "mode": "echo",
        "languages": ["en"],
        "tools": [],
        "actions": [],
        "ask_on_uncertain_overlaps": False,
        "ask_on_unlisted_answers": False,
        "library": {},
        "settings": {"turns": {"vad_stop_ms": 200}, "noise": noise},
    }
    shown = _console(tmp_path, [_snap("noise-server-own")], answers={"GET setup": [200, setup]})
    assert text(shown["snapshots"][0]) == (
        "The server's own: gate (room +5 dB, caller −12 dB) · cleaner: all audio · Nearfield · "
        "room rules. "
        "A call from this page runs with the panel's instead."
    )
    unknown = _console(tmp_path / "unknown", [_snap("noise-server-own")])
    assert text(unknown["snapshots"][0]) == "The server's own switches are not known (no setup)."


def test_the_panels_script_reads_only_the_pages_ids_and_each_of_its_controls() -> None:
    page = (STATIC / dev_console.PAGE).read_text(encoding="utf-8")
    ids = set(re.findall(r'\bid="([a-z-]+)"', page))
    script = (STATIC / dev_console.NOISE_SCRIPT).read_text(encoding="utf-8")
    read = set(re.findall(r'\$\("([a-z-]+)"\)', script))
    read |= set(re.findall(r'\["(noise-[a-z-]+)", "', script))  # the controls' tables
    assert read <= ids
    assert {name for name in ids if name.startswith("noise-")} == read
    console = (STATIC / dev_console.SCRIPT).read_text(encoding="utf-8")
    assert 'from "./console-noise.js"' in console


@pytest.mark.usefixtures("patched_stores")
@pytest.mark.parametrize(("peer", "served"), [("127.0.0.1", True), ("192.0.2.7", False)])
def test_the_console_serves_the_panels_module_to_this_machine_alone(
    peer: str, served: bool, tmp_path: Path
) -> None:
    harness = Harness(dev_settings(tmp_path, server=ServerSettings(dev_page=True)))
    app = harness.app()

    async def scene() -> httpx.Response:
        transport = httpx.ASGITransport(app=app, client=(peer, LOOPBACK[1]))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:7860") as http,
        ):
            return await http.get(PREFIX + "/dev/console-noise.js")

    answer = asyncio.run(scene())
    if not served:
        assert answer.status_code == 404
        return
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "text/javascript; charset=utf-8"
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert answer.content == (STATIC / dev_console.NOISE_SCRIPT).read_bytes()
