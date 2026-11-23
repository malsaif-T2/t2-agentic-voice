"""What a call on Agent Lab's page may choose (`CALL_OPTIONS`, given to the library's runtime as
`VoiceRuntime(call_options=...)`, served at `/voice/choices` with `server.call_choices` on, which
voice_profile.py turns on): D-140's menus used as they are, the agent a call talks to being a
fourth choice of the library's (D-141).

- **Speech-to-text** and **model**: the flight line's offers of 2026-11-22, copied (TD-167):
  Groq's Whisper or ElevenLabs' Scribe; `openai/gpt-oss-120b` on Groq at effort medium, or
  OpenAI's gpt-5.5, gpt-6-luna and gpt-5.4-mini at effort none (OpenAI's Chat Completions take
  the talker's function tools with no other effort). OpenAI's are listed although their credit
  was spent on 2026-11-22, by the owner's answer of 2026-11-23 ("Flight's, OpenAI listed").
- **Voice**: the flight line's Orpheus, ElevenLabs v4 Turbo and v4 and Telnyx's Bayan, and beside
  them the friend's documented speakers, ported from their `src/voice_agent/providers/voices.py`,
  so an agent can sound like its persona: Orpheus in a woman's voice, Bayan's Reem, and Bayan's
  Modern Standard Arabic Amir, the natural voice of an agent held to MSA. Each is measured for its
  first audio and its words heard back, and picked by the owner's ear, before a try lists it
  (plan 012's G20).

The library's menu lists only the offers whose provider's key the server holds, and each group's
default is the offer the settings run on: on Agent Lab's profile `DEFAULT`, the flight line's
(Scribe, gpt-oss-120b at medium, Orpheus).
"""

from __future__ import annotations

from typing import Final

from t2_agentic_voice import TtsSettings, TtsVoice
from t2_agentic_voice.server import CallChoice, CallOptions, ModelOffer, SttOffer, VoiceOffer

from agent_lab.definition import Tag

__all__ = ["BAYAN", "CALL_OPTIONS", "DEFAULT", "VOICE_IDS"]

# Telnyx's voice family the Bayan voices belong to.
BAYAN: Final = "Telnyx.Bayan"
# The owner's ElevenLabs voice in v4 Turbo, the library's ElevenLabs default (D-114).
_ELEVENLABS: Final = TtsSettings(provider="elevenlabs").languages
_ORPHEUS_ARABIC: Final = "canopylabs/orpheus-arabic-saudi"
_ORPHEUS_ENGLISH: Final = "canopylabs/orpheus-v1-english"


def _bayan(arabic: str, english: str) -> dict[Tag, TtsVoice]:
    """Bayan's `arabic` voice for both Arabic presets, and its `english` one for English."""
    voice = TtsVoice(model=BAYAN, voice=arabic)
    return {"ar-SA": voice, "ar": voice, "en": TtsVoice(model=BAYAN, voice=english)}


CALL_OPTIONS: Final = CallOptions(
    stt=(
        SttOffer(id="whisper", provider="groq", model="whisper-large-v3"),
        SttOffer(id="scribe", provider="elevenlabs", model="scribe_v3"),
    ),
    models=(  # OpenAI's take function tools only with effort none (the module's docstring)
        ModelOffer(id="gpt-oss-120b", model="openai/gpt-oss-120b", reasoning_effort="medium"),
        ModelOffer(id="gpt-5.5", model="gpt-5.5", reasoning_effort="none"),
        ModelOffer(id="gpt-6-luna", model="gpt-6-luna", reasoning_effort="none"),
        ModelOffer(id="gpt-5.4-mini", model="gpt-5.4-mini", reasoning_effort="none"),
    ),
    voices=(
        VoiceOffer(id="orpheus", provider="groq", languages=TtsSettings(provider="groq").languages),
        VoiceOffer(
            id="orpheus-f",
            provider="groq",
            languages={
                "ar-SA": TtsVoice(model=_ORPHEUS_ARABIC, voice="noura"),
                "ar": TtsVoice(model=_ORPHEUS_ARABIC, voice="noura"),
                "en": TtsVoice(model=_ORPHEUS_ENGLISH, voice="hannah"),
            },
        ),
        VoiceOffer(id="eleven-v4-turbo", provider="elevenlabs", languages=_ELEVENLABS),
        VoiceOffer(
            id="eleven-v4",
            provider="elevenlabs",
            languages={
                tag: TtsVoice(model="eleven_v4", voice=voice.voice)
                for tag, voice in _ELEVENLABS.items()
            },
        ),
        VoiceOffer(id="telnyx-bayan", provider="telnyx", languages=_bayan("Jasem", "Michael")),
        VoiceOffer(id="telnyx-bayan-f", provider="telnyx", languages=_bayan("Reem", "Michael")),
        VoiceOffer(id="telnyx-bayan-msa", provider="telnyx", languages=_bayan("Amir", "Michael")),
    ),
)
# Each group's default on Agent Lab's profile: the offer its settings run on.
DEFAULT: Final = CallChoice(stt="scribe", model="gpt-oss-120b", voice="orpheus")
# The voices an agent may name as its default voice (definition.py's `voice`).
VOICE_IDS: Final = frozenset(offer.id for offer in CALL_OPTIONS.voices)
