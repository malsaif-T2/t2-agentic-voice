"""What a call on Agent Lab's page may choose (agent_lab/choices.py, D-140's menus as they are):
the flight line's speech-to-text and models, OpenAI's three listed by the owner's answer of
2026-11-23, the voices the plan lists as candidates; each offer held by the library's own checks
on Agent Lab's profile; listed by the keys the server holds, the Groq ones always; each group's
default the server's own (Scribe, gpt-oss-120b at medium, Orpheus)."""

from __future__ import annotations

import pytest
from agent_lab import server
from agent_lab.choices import BAYAN, CALL_OPTIONS, DEFAULT, VOICE_IDS
from agent_lab.settings import load
from agent_lab.voice_profile import for_the_lab
from fastapi.testclient import TestClient
from flight_voice.choices import CALL_OPTIONS as FLIGHT
from t2_agentic_voice import TtsVoice, VoiceSettings
from t2_agentic_voice.api.choice_menu import check_options, menu_of

KEY = "a-made-up-join-key-of-forty-bytes-0123456"


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """`env` dev, a made-up join key and Groq key; the session's var dir is tests/conftest.py's."""
    monkeypatch.setenv("T2V_ENV", "dev")
    monkeypatch.setenv("T2V_JOIN__KEYS", f'{{"k1": "{KEY}"}}')
    monkeypatch.setenv("T2V_JOIN__CURRENT_KID", "k1")
    monkeypatch.setenv("T2V_GROQ__API_KEY", "made-up-groq-key")
    return monkeypatch


def test_the_speech_to_text_and_models_are_the_flight_lines() -> None:
    assert CALL_OPTIONS.stt == FLIGHT.stt
    assert CALL_OPTIONS.models == FLIGHT.models
    models = [(o.id, o.provider, o.reasoning_effort) for o in CALL_OPTIONS.models]
    assert models == [
        ("gpt-oss-120b", "groq", "medium"),
        ("gpt-5.5", "openai", "none"),
        ("gpt-6-luna", "openai", "none"),
        ("gpt-5.4-mini", "openai", "none"),
    ]


def test_the_voices_are_the_flight_lines_and_the_candidates() -> None:
    voices = {o.id: o for o in CALL_OPTIONS.voices}
    assert list(voices) == [
        "orpheus",
        "orpheus-f",
        "eleven-v4-turbo",
        "eleven-v4",
        "telnyx-bayan",
        "telnyx-bayan-f",
        "telnyx-bayan-msa",
    ]
    assert len(voices) <= 8 and set(voices) == VOICE_IDS
    for flight in FLIGHT.voices:
        assert voices[flight.id] == flight
    noura = TtsVoice(model="canopylabs/orpheus-arabic-saudi", voice="noura")
    hannah = TtsVoice(model="canopylabs/orpheus-v1-english", voice="hannah")
    assert dict(voices["orpheus-f"].languages) == {"ar-SA": noura, "ar": noura, "en": hannah}
    for offer, arabic in (("telnyx-bayan-f", "Reem"), ("telnyx-bayan-msa", "Amir")):
        voice, michael = TtsVoice(model=BAYAN, voice=arabic), TtsVoice(model=BAYAN, voice="Michael")
        assert dict(voices[offer].languages) == {"ar-SA": voice, "ar": voice, "en": michael}


def test_the_librarys_checks_hold_each_offer_on_the_profile() -> None:
    check_options(for_the_lab(VoiceSettings(env="test")), CALL_OPTIONS)  # raises on a misfit


def test_the_menu_lists_by_the_keys_held_the_servers_own_its_default(
    environment: pytest.MonkeyPatch,
) -> None:
    bare = menu_of(load().voice, CALL_OPTIONS)
    assert [o.id for o in bare.stt] == ["whisper", "scribe"]  # Scribe is the settings' own
    assert [o.id for o in bare.models] == ["gpt-oss-120b"]
    assert [o.id for o in bare.voices] == ["orpheus", "orpheus-f"]
    assert bare.default == DEFAULT
    for name in ("ELEVENLABS", "OPENAI", "TELNYX"):
        environment.setenv(f"T2V_{name}__API_KEY", f"made-up-{name.lower()}-key")
    keyed = menu_of(load().voice, CALL_OPTIONS)
    assert [o.id for o in keyed.models] == [o.id for o in CALL_OPTIONS.models]
    assert [o.id for o in keyed.voices] == [o.id for o in CALL_OPTIONS.voices]
    assert keyed.default == DEFAULT
    shown = keyed.model_dump_json()
    for secret in ("made-up", "Jasem", "Reem", "Amir", "noura"):
        assert secret not in shown


def test_the_apps_server_builds_its_router_with_the_options(
    environment: pytest.MonkeyPatch,
) -> None:
    served = TestClient(server.make_app(load())).get("/voice/choices")
    assert served.status_code == 503  # served, its menu built as the runtime starts
    environment.setenv("T2V_SERVER__CALL_CHOICES", "false")
    assert TestClient(server.make_app(load())).get("/voice/choices").status_code == 404
