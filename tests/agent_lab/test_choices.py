"""What a call on Agent Lab's page may choose (agent_lab/choices.py, D-140's menus as they are):
the flight line's speech-to-text and models, gpt-oss-120b at effort high where the flight line
has medium (D-145), and beside it the flight line's own offer at medium under an id of its own,
which the built-in flight agent's calls use (D-146), OpenAI's three listed by the owner's answer
of 2026-11-23, every candidate
voice, nine (the owner's ruling on plan 012's G20 sheet), Huda's over Telnyx Ultra (D-143); each
offer held by the library's own checks on Agent Lab's profile; listed by the keys the server
holds, the Groq ones always; each group's default the server's own (Scribe, gpt-oss-120b at high,
Orpheus); and each voice's note, the table's words, served with the defaults and never in anything
a call says."""

from __future__ import annotations

import pytest
from agent_lab import server
from agent_lab.choices import (
    BAYAN,
    CALL_OPTIONS,
    DEFAULT,
    GPT_OSS_MEDIUM,
    ULTRA,
    VOICE_IDS,
    VOICE_NOTES,
)
from agent_lab.compose import Register, compose, register_of
from agent_lab.examples import SLUGS, example
from agent_lab.settings import load
from agent_lab.starter import STARTER
from agent_lab.views import defaults
from agent_lab.voice_profile import for_the_lab
from fastapi.testclient import TestClient
from flight_voice.choices import CALL_OPTIONS as FLIGHT
from t2_agentic_voice import TtsVoice, VoiceAgent, VoiceSettings, render_prompt
from t2_agentic_voice.api.choice_menu import check_options, menu_of

KEY = "a-made-up-join-key-of-forty-bytes-0123456"
HUDA = "002622d8-19d0-4567-a16a-f99c7397c062"  # Telnyx Ultra's Huda, by its ID (D-143)
# Each voice's note, open question 1's table.
NOTES = {
    "orpheus": "Fast: starts speaking in about 0.3 s",
    "orpheus-f": "Fast: about 0.3 s",
    "eleven-v4-turbo": "Fast: about 0.2 s",
    "eleven-v4": "Medium: about 0.8 s",
    "telnyx-bayan": "Slow: about 1.6 s",
    "telnyx-bayan-f": "Slow: about 1.7 s",
    "telnyx-bayan-msa": "Slow: about 1.7 s",
    "telnyx-bayan-msa-f": "Slow: about 1.7 s",
    "telnyx-huda": "Arabic fast, about 0.3 s; English (Michael) slow, about 1.7 s",
}


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """`env` dev, a made-up join key and Groq key; the session's var dir is tests/conftest.py's."""
    monkeypatch.setenv("T2V_ENV", "dev")
    monkeypatch.setenv("T2V_JOIN__KEYS", f'{{"k1": "{KEY}"}}')
    monkeypatch.setenv("T2V_JOIN__CURRENT_KID", "k1")
    monkeypatch.setenv("T2V_GROQ__API_KEY", "made-up-groq-key")
    return monkeypatch


def test_the_speech_to_text_and_models_are_the_flight_lines_gpt_oss_at_high() -> None:
    assert CALL_OPTIONS.stt == FLIGHT.stt
    flights = [o.model_copy(update={"reasoning_effort": "high"}) for o in FLIGHT.models[:1]]
    medium = FLIGHT.models[0].model_copy(update={"id": GPT_OSS_MEDIUM})  # D-146: its own id
    assert CALL_OPTIONS.models == (*flights, medium, *FLIGHT.models[1:])  # D-145
    assert FLIGHT.models[0].reasoning_effort == "medium"
    models = [(o.id, o.provider, o.reasoning_effort) for o in CALL_OPTIONS.models]
    assert models == [
        ("gpt-oss-120b", "groq", "high"),
        ("gpt-oss-120b-medium", "groq", "medium"),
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
        "telnyx-bayan-msa-f",
        "telnyx-huda",
    ]
    assert len(voices) == 9 and set(voices) == VOICE_IDS
    for flight in FLIGHT.voices:
        assert voices[flight.id] == flight
    noura = TtsVoice(model="canopylabs/orpheus-arabic-saudi", voice="noura")
    hannah = TtsVoice(model="canopylabs/orpheus-v1-english", voice="hannah")
    assert dict(voices["orpheus-f"].languages) == {"ar-SA": noura, "ar": noura, "en": hannah}
    michael = TtsVoice(model=BAYAN, voice="Michael")
    bayan = (
        ("telnyx-bayan-f", "Reem"),
        ("telnyx-bayan-msa", "Amir"),
        ("telnyx-bayan-msa-f", "Salwa"),
    )
    for offer, arabic in bayan:
        voice = TtsVoice(model=BAYAN, voice=arabic)
        assert dict(voices[offer].languages) == {"ar-SA": voice, "ar": voice, "en": michael}
    huda = TtsVoice(model=ULTRA, voice=HUDA)
    assert dict(voices["telnyx-huda"].languages) == {"ar-SA": huda, "ar": huda, "en": michael}


def test_the_librarys_checks_hold_each_offer_on_the_profile() -> None:
    check_options(for_the_lab(VoiceSettings(env="test")), CALL_OPTIONS)  # raises on a misfit


def test_the_menu_lists_by_the_keys_held_the_servers_own_its_default(
    environment: pytest.MonkeyPatch,
) -> None:
    bare = menu_of(load().voice, CALL_OPTIONS)
    assert [o.id for o in bare.stt] == ["whisper", "scribe"]  # Scribe is the settings' own
    assert [o.id for o in bare.models] == ["gpt-oss-120b", "gpt-oss-120b-medium"]  # both Groq's
    assert [o.id for o in bare.voices] == ["orpheus", "orpheus-f"]
    assert bare.default == DEFAULT
    for name in ("ELEVENLABS", "OPENAI", "TELNYX"):
        environment.setenv(f"T2V_{name}__API_KEY", f"made-up-{name.lower()}-key")
    keyed = menu_of(load().voice, CALL_OPTIONS)
    assert [o.id for o in keyed.models] == [o.id for o in CALL_OPTIONS.models]
    assert [o.id for o in keyed.voices] == [o.id for o in CALL_OPTIONS.voices]
    assert len(keyed.voices) == 9 and keyed.default == DEFAULT
    shown = keyed.model_dump_json()
    for secret in ("made-up", "Jasem", "Reem", "Amir", "Salwa", HUDA, "noura"):
        assert secret not in shown


def test_the_apps_server_builds_its_router_with_the_options(
    environment: pytest.MonkeyPatch,
) -> None:
    served = TestClient(server.make_app(load())).get("/voice/choices")
    assert served.status_code == 503  # served, its menu built as the runtime starts
    environment.setenv("T2V_SERVER__CALL_CHOICES", "false")
    assert TestClient(server.make_app(load())).get("/voice/choices").status_code == 404


def test_each_voice_has_the_tables_note_served_with_the_defaults() -> None:
    assert dict(VOICE_NOTES) == NOTES
    assert list(VOICE_NOTES) == [offer.id for offer in CALL_OPTIONS.voices]
    assert defaults()["voice_notes"] == NOTES


def _heard(agent: VoiceAgent, register: Register | None) -> list[str]:
    """What `agent` is told and greets with in each of its languages: what its calls say comes
    from these and its model's replies."""
    heard = []
    for language in agent.languages:
        heard.append(render_prompt(agent, language.tag, register=register))
        heard.append(agent.call_language(language.tag, locale=None).greeting)
    return heard


def test_a_voices_note_is_never_in_anything_a_call_says(environment: pytest.MonkeyPatch) -> None:
    heard = _heard(STARTER, None)
    for slug in SLUGS:
        found = example(slug)
        assert found is not None
        agent = compose(found.definition, agent_id="lab-example0", revision=1)
        heard += _heard(agent, register_of(found.definition))
    for name in ("ELEVENLABS", "OPENAI", "TELNYX"):
        environment.setenv(f"T2V_{name}__API_KEY", f"made-up-{name.lower()}-key")
    served = [menu_of(load().voice, CALL_OPTIONS).model_dump_json(), CALL_OPTIONS.model_dump_json()]
    for note in VOICE_NOTES.values():
        assert not any(note in said for said in heard), note
        assert not any(note in menu for menu in served), note  # the library's menu holds none
