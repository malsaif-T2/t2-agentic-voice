"""The browser's noise switches (plan 017; api/static/t2v-client.js's `microphone` and
`noiseChoice`): with neither, the microphone is asked for as before (echo cancellation, noise
suppression and auto gain on, no voice isolation, no filter); each is asked as given; a
high-pass filter sends its own track, which push-to-talk turns off with the microphone's, and
the call's end, which the microphone's own track still brings, stops both and takes the graph
apart; `noiseChoice` goes to `POST dev/noise` between the join and the offer, its switches
alone; and `client_stats` says what the browser applied, which the server's strict model takes,
an older client's message still valid. Run in the fake browser (tests/browser.py) on the client
alone."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import pytest
from t2_agentic_voice.core.call_report import ClientConnection
from t2_agentic_voice.core.errors import InvalidRequestError
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.voice.protocol import ClientStats, parse_client_message
from t2_agentic_voice.voice.session.report import merged

from tests.browser import Shown, Step, browse

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT / "packages" / "t2-agentic-voice" / "src" / "t2_agentic_voice" / "api" / "static"
ASKED_BEFORE = {
    "echoCancellation": True,
    "noiseSuppression": True,
    "autoGainControl": True,
    "channelCount": 1,
}
MICROPHONE = {"track": "microphone", "stream": "microphone"}
FILTERED = {"track": "high-pass", "stream": "high-pass"}


def _started(
    folder: Path,
    options: dict[str, Any],
    *after: Step,
    web_audio: bool = False,
    applied: dict[str, object] | None = None,
) -> Shown:
    return browse(
        folder,
        {"t2v-client.js": CLIENT / "t2v-client.js"},
        entry="t2v-client.js",
        location="http://127.0.0.1:7860/",
        steps=[{"do": "start", "options": options}, *after],
        answers={"POST noise": [204, None]},
        web_audio=web_audio,
        applied=applied,
    )


def _paths(shown: Shown) -> list[str]:
    return [r["path"] for r in shown["requests"] if r["method"] == "POST"]


def _stats(shown: Shown) -> list[dict[str, Any]]:
    return [message for message in shown["sent"] if message["type"] == "client_stats"]


def test_with_no_option_the_microphone_is_asked_for_as_before(tmp_path: Path) -> None:
    for folder, web_audio in ((tmp_path / "plain", False), (tmp_path / "audio", True)):
        shown = _started(folder, {}, web_audio=web_audio)
        assert shown["constraints"] == [{"audio": ASKED_BEFORE}]
        assert shown["transceivers"] == [MICROPHONE]
        assert "/voice/dev/noise" not in _paths(shown)
        assert all(context["nodes"] == [] for context in shown["audio"])  # no graph is built
    unfiltered = _started(tmp_path / "zero", {"microphone": {"highPassHz": 0}}, web_audio=True)
    assert unfiltered["transceivers"] == [MICROPHONE]


def test_each_of_the_browsers_steps_is_asked_as_given(tmp_path: Path) -> None:
    off = {"echoCancellation": False, "noiseSuppression": False, "autoGainControl": False}
    shown = _started(tmp_path / "off", {"microphone": {**off, "voiceIsolation": True}})
    assert shown["constraints"] == [{"audio": {**off, "voiceIsolation": True, "channelCount": 1}}]
    unasked = _started(tmp_path / "unasked", {"microphone": {"voiceIsolation": False}})
    assert unasked["constraints"] == [{"audio": ASKED_BEFORE}]  # isolation never asked off


def test_a_high_pass_filter_sends_its_track_and_push_to_talk_turns_both_off(
    tmp_path: Path,
) -> None:
    options = {"microphone": {"highPassHz": 120}, "pushToTalk": True}
    shown = _started(tmp_path, options, {"do": "tracks"}, web_audio=True)
    assert shown["transceivers"] == [FILTERED]
    (context,) = shown["audio"]
    source, biquad, destination = context["nodes"]
    assert (source["kind"], source["from"], source["connected"]) == (
        "source",
        "microphone",
        ["biquad"],
    )
    assert (biquad["type"], biquad["frequency"], biquad["connected"]) == (
        "highpass",
        120,
        ["destination"],
    )
    assert math.isclose(biquad["q"], 0.7071, abs_tol=1e-4)
    assert destination["kind"] == "destination"
    (tracks,) = shown["tracks"]
    assert [(t["label"], t["enabled"]) for t in tracks] == [
        ("microphone", False),
        ("high-pass", False),
    ]


def test_the_microphone_ending_ends_the_call_and_stops_the_filter_and_its_graph(
    tmp_path: Path,
) -> None:
    options = {"microphone": {"highPassHz": 80}}
    shown = _started(tmp_path, options, {"do": "unplug"}, {"do": "tracks"}, web_audio=True)
    assert ["ended", {"reason": "hangup"}] in shown["events"]
    (tracks,) = shown["tracks"]
    assert [(t["label"], t["stopped"]) for t in tracks] == [
        ("microphone", True),
        ("high-pass", True),
    ]
    (context,) = shown["audio"]
    assert context["state"] == "closed"
    assert [n["disconnected"] for n in context["nodes"][:2]] == [True, True]


def test_a_filter_past_its_bound_is_lowered_and_none_runs_without_web_audio(
    tmp_path: Path,
) -> None:
    high = _started(tmp_path / "high", {"microphone": {"highPassHz": 5000}}, web_audio=True)
    assert high["audio"][0]["nodes"][1]["frequency"] == 1000
    connected = ({"do": "open"}, {"do": "connect"})
    bare = _started(tmp_path / "bare", {"microphone": {"highPassHz": 120}}, *connected)
    assert bare["transceivers"] == [MICROPHONE]
    (stats,) = _stats(bare)
    assert stats["high_pass_hz"] is None


def test_the_noise_choice_goes_between_the_join_and_the_offer_with_its_switches_alone(
    tmp_path: Path,
) -> None:
    choice = {"gate": True, "gate_above_room_db": 7.5, "cleaner": "all", "other": "dropped"}
    shown = _started(tmp_path / "chosen", {"noiseChoice": choice})
    paths = _paths(shown)
    assert (
        paths.index("/voice/join") < paths.index("/voice/dev/noise") < paths.index("/voice/offer")
    )
    (sent,) = [r for r in shown["requests"] if r["path"] == "/voice/dev/noise"]
    assert sent["type"] == "application/json"
    assert sent["body"] == {
        "call_id": "c-1",
        "offer_secret": "made-up-secret",
        "gate": True,
        "gate_above_room_db": 7.5,
        "cleaner": "all",
    }
    refused = {"code": "invalid_request", "message": "no", "notice": None, "reference": "r"}
    failed = browse(
        tmp_path / "refused",
        {"t2v-client.js": CLIENT / "t2v-client.js"},
        entry="t2v-client.js",
        location="http://127.0.0.1:7860/",
        steps=[{"do": "start", "options": {"noiseChoice": {"gate": True}}}],
        answers={"POST noise": [400, refused]},
    )
    assert failed["failed"] == "invalid_request"
    assert "/voice/offer" not in _paths(failed)  # refused before any offer


def test_the_clients_noise_fields_are_the_settings_own() -> None:
    source = (CLIENT / "t2v-client.js").read_text(encoding="utf-8")
    found = re.search(r"const NOISE_FIELDS = \[([^\]]*)\]", source)
    assert found
    assert re.findall(r'"([^"]*)"', found.group(1)) == list(NoiseSettings.model_fields)


def test_client_stats_says_what_the_browser_applied_and_the_server_takes_it(
    tmp_path: Path,
) -> None:
    """A browser that kept noise suppression on though asked off and knows no voice isolation
    (Chrome on Windows may): what its track says is what is reported."""
    options = {"microphone": {"noiseSuppression": False, "voiceIsolation": True, "highPassHz": 80}}
    shown = _started(
        tmp_path,
        options,
        {"do": "open"},
        {"do": "connect"},
        web_audio=True,
        applied={"noiseSuppression": True, "voiceIsolation": None},
    )
    (stats,) = _stats(shown)
    reported = {key: stats[key] for key in stats if key not in ("v", "type", "connect_ms")}
    assert reported == {
        "candidate_type": None,
        "echo_cancellation": True,
        "noise_suppression": True,
        "auto_gain_control": True,
        "voice_isolation": None,
        "high_pass_hz": 80,
        "first_audio_ms": None,
    }
    parsed = parse_client_message(stats)
    assert isinstance(parsed, ClientStats)
    client = merged(None, parsed)
    assert (client.noise_suppression, client.voice_isolation, client.high_pass_hz) == (
        True,
        None,
        80,
    )


def test_an_older_clients_stats_stay_valid_and_the_new_fields_are_strict() -> None:
    older = parse_client_message({"v": 1, "type": "client_stats", "echo_cancellation": True})
    assert isinstance(older, ClientStats)
    assert (older.noise_suppression, older.voice_isolation, older.high_pass_hz) == (
        None,
        None,
        None,
    )
    before = ClientConnection(candidate_type="host", noise_suppression=False, high_pass_hz=120)
    assert merged(before, older) == ClientConnection(
        candidate_type="host", echo_cancellation=True, noise_suppression=False, high_pass_hz=120
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"noise_suppression": 1},
        {"auto_gain_control": "true"},
        {"voice_isolation": "yes"},
        {"high_pass_hz": 0},
        {"high_pass_hz": -80},
        {"high_pass_hz": 1000.5},
        {"high_pass_hz": "80"},
        {"high_pass_hz": float("nan")},
        {"high_pass_hz": True},
    ],
)
def test_a_new_field_of_the_wrong_kind_is_refused(fields: dict[str, object]) -> None:
    with pytest.raises(InvalidRequestError):
        parse_client_message({"v": 1, "type": "client_stats", **fields})
