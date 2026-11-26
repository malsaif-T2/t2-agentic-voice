"""A progress line's take made ahead of its time over the call's text-to-speech
(voice/session/own_line.py's `TakesOf`): the clause cache's take first, with no request; else
one request, its chunks joined at the provider's rate; none for a request that failed (by its
kind), an adapter's bug (by its type) or one that gave no audio, each logged without the text.
A call's setup makes its takes so (voice/call_setup_of.py)."""

from __future__ import annotations

import asyncio
import logging

import pytest
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.domain.ports.text_to_speech import AudioChunk
from t2_agentic_voice.voice.session.io import SpeechTake
from t2_agentic_voice.voice.session.own_line import TakesOf

from tests.leaks import holding, shown
from tests.t2_agentic_voice.fakes import FakeTextToSpeech, tone

LINE = "Let me check your notes."


class _Holding(FakeTextToSpeech):
    """The fake text-to-speech, keeping takes as the clause cache does: `kept`, by text."""

    def __init__(self, kept: dict[str, AudioChunk]) -> None:
        super().__init__()
        self.kept = kept
        self.looked_up: list[str] = []

    async def held(self, text: str, *, language: str) -> AudioChunk | None:
        self.looked_up.append(text)
        return self.kept.get(text)


class _Broken(FakeTextToSpeech):
    def synthesize(self, text: str, *, language: str):  # type: ignore[no-untyped-def]
        raise KeyError(text)


class _Silent(FakeTextToSpeech):
    async def synthesize(self, text: str, *, language: str):  # type: ignore[no-untyped-def]
        yield AudioChunk(pcm16=b"", sample_rate=self.sample_rate)


def _take(takes: TakesOf, text: str = LINE) -> SpeechTake | None:
    return asyncio.run(takes.take(text, language="en"))


def test_a_take_the_cache_holds_is_served_with_no_request() -> None:
    kept = AudioChunk(pcm16=tone(0.2, 16_000), sample_rate=16_000)
    tts = _Holding({LINE: kept})
    assert _take(TakesOf(tts)) == SpeechTake(audio=kept, held=True)
    assert (tts.looked_up, tts.calls) == ([LINE], [])


def test_a_miss_is_one_request_its_chunks_joined_at_its_rate() -> None:
    tts = _Holding({})
    made = _take(TakesOf(tts))
    assert made is not None and not made.held
    assert made.audio.sample_rate == tts.sample_rate
    assert made.audio.pcm16 == tone(len(LINE) * tts.seconds_per_char, tts.sample_rate)
    assert tts.calls == [(LINE, "en")]


def test_a_take_of_no_audio_held_is_requested_again() -> None:
    tts = _Holding({LINE: AudioChunk(pcm16=b"", sample_rate=24_000)})
    made = _take(TakesOf(tts))
    assert made is not None and not made.held and tts.calls == [(LINE, "en")]


@pytest.mark.parametrize(
    ("tts", "field", "value"),
    [
        (FakeTextToSpeech(failures={LINE: ProviderError("timeout", True)}), "kind", "timeout"),
        (_Broken(), "error", "KeyError"),
        (_Silent(), "kind", "no_audio"),
    ],
)
def test_no_take_is_none_logged_without_its_text(
    tts: FakeTextToSpeech, field: str, value: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    assert _take(TakesOf(tts)) is None
    [record] = [r for r in caplog.records if r.getMessage() == "progress_take_failed"]
    assert record.fields[field] == value  # type: ignore[attr-defined]
    assert holding(LINE, shown(caplog=caplog)) == []
