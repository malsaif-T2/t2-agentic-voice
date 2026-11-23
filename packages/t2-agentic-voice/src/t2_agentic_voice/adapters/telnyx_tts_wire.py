"""What Telnyx's text-to-speech sends back, as far as `TelnyxTTS` reads it (adapters/telnyx_tts.py):
a frame of its WebSocket (`Frame`; an error frame raises `FrameError`, its text never read) and
its voices list (`Voices`), each parsed at the boundary.
"""

from __future__ import annotations

import base64
import binascii

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from t2_agentic_voice.adapters.provider_http import AnswerError
from t2_agentic_voice.adapters.provider_socket import Message


class FrameError(Exception):
    """Telnyx answered the take with an error frame (its text is never read)."""


class Frame(BaseModel):
    """One frame of Telnyx's, as far as the adapter reads it; other fields are ignored."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    audio: str | None = None
    isFinal: bool = False  # noqa: N815 - Telnyx's own name
    error: JsonValue = None

    @classmethod
    def read(cls, raw: Message) -> Frame:
        try:
            return cls.model_validate_json(raw)
        except ValidationError:
            raise AnswerError("unreadable_frame") from None

    def pcm(self) -> bytes:
        """The frame's audio, decoded; none for a frame with no audio."""
        try:
            return base64.b64decode(self.audio or "", validate=True)
        except (binascii.Error, ValueError):
            raise AnswerError("unreadable_audio") from None


class _Voice(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    id: str


class Voices(BaseModel):
    """Telnyx's voices list, as far as the adapter reads it: each voice's ID."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    voices: list[_Voice]

    def ids(self) -> set[str]:
        return {voice.id for voice in self.voices}
