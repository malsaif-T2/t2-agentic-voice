"""What a call on Agent Lab's page may choose (`CALL_OPTIONS`, given to the library's runtime as
`VoiceRuntime(call_options=...)`, served at `/voice/choices` with `server.call_choices` on, which
voice_profile.py turns on): D-140's menus used as they are, the agent a call talks to being a
fourth choice of the library's (D-141).

- **Speech-to-text** and **model**: the flight line's offers of 2026-11-22, copied (TD-167):
  Groq's Whisper or ElevenLabs' Scribe; `openai/gpt-oss-120b` on Groq, at effort high where the
  flight line has medium (D-145, voice_profile.py's `EFFORT`), and beside it at the flight line's
  medium as an offer of its own (`GPT_OSS_MEDIUM`), which the built-in flight agent's calls use
  (D-146, flight_agent.py); or OpenAI's gpt-5.5, gpt-6-luna and gpt-5.4-mini at effort none
  (OpenAI's Chat Completions take the talker's function tools with no other effort). OpenAI's
  are listed although their credit was spent on 2026-11-22, by the owner's answer of 2026-11-23
  ("Flight's, OpenAI listed").
- **Voice**: the flight line's Orpheus, ElevenLabs v4 Turbo and v4 and Telnyx's Bayan, and beside
  them the friend's documented speakers, ported from their `src/voice_agent/providers/voices.py`,
  so an agent can sound like its persona: Orpheus in a woman's voice, Bayan's Reem, and Bayan's
  Modern Standard Arabic Amir and Salwa, the natural voices of an agent held to MSA; and Telnyx
  Ultra's Huda, over REST (D-143), whose English is Bayan's Michael. Every candidate measured for
  its first audio and its words heard back (plan 012's G20) is offered, by the owner's ruling
  ("Keep every candidate, with a quick note about their estimated latency for users when
  picking").
- **`VOICE_NOTES`**: that note, one for each voice, from its first audio at the median on this
  laptop, rounded to 0.1 s; the page shows it beside the voice when picking (served with the
  defaults, views.py). It is Agent Lab's own, never in the library's offer (D-140) or its menu,
  and nothing a call says.

The library's menu lists only the offers whose provider's key the server holds, and each group's
default is the offer the settings run on: on Agent Lab's profile `DEFAULT`, the flight line's
(Scribe, gpt-oss-120b, Orpheus), gpt-oss-120b at high.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from t2_agentic_voice import TtsSettings, TtsVoice
from t2_agentic_voice.server import CallChoice, CallOptions, ModelOffer, SttOffer, VoiceOffer

from agent_lab.definition import Tag
from agent_lab.voice_profile import EFFORT, GPT_OSS

__all__ = [
    "BAYAN",
    "CALL_OPTIONS",
    "DEFAULT",
    "GPT_OSS_MEDIUM",
    "ULTRA",
    "VOICE_IDS",
    "VOICE_NOTES",
]

# gpt-oss-120b at the flight line's effort, medium: the built-in flight agent's offer (D-146).
GPT_OSS_MEDIUM: Final = "gpt-oss-120b-medium"
# Telnyx's voice family the Bayan voices belong to.
BAYAN: Final = "Telnyx.Bayan"
# Telnyx's voice family spoken over REST (D-143), and its Huda, named by Telnyx's ID.
ULTRA: Final = "Telnyx.Ultra"
_HUDA: Final = TtsVoice(model=ULTRA, voice="002622d8-19d0-4567-a16a-f99c7397c062")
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
        ModelOffer(id="gpt-oss-120b", model=GPT_OSS, reasoning_effort=EFFORT),  # D-145
        ModelOffer(id=GPT_OSS_MEDIUM, model=GPT_OSS, reasoning_effort="medium"),  # D-146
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
        VoiceOffer(
            id="telnyx-bayan-msa-f", provider="telnyx", languages=_bayan("Salwa", "Michael")
        ),
        VoiceOffer(
            id="telnyx-huda",
            provider="telnyx",
            languages={"ar-SA": _HUDA, "ar": _HUDA, "en": TtsVoice(model=BAYAN, voice="Michael")},
        ),
    ),
)
# Each group's default on Agent Lab's profile: the offer its settings run on.
DEFAULT: Final = CallChoice(stt="scribe", model="gpt-oss-120b", voice="orpheus")
# The voices an agent may name as its default voice (definition.py's `voice`).
VOICE_IDS: Final = frozenset(offer.id for offer in CALL_OPTIONS.voices)
# Each voice's note when picking, by its offer's id (the module's docstring; plan 012's G20).
VOICE_NOTES: Final[Mapping[str, str]] = MappingProxyType(
    {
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
)
