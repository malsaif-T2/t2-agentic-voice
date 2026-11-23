"""TelnyxTTS with a Telnyx Ultra voice (D-143) against a fake Telnyx on httpx's MockTransport
(nothing leaves the machine): the take goes over REST, streamed, its raw PCM read in whole
samples at 24 kHz, the first chunk before the answer ends; each failure a ProviderError showing
no key or text; a cancel stops the stream and closes the answer; a Bayan voice of the same map
stays on its socket; and the language check finds an Ultra voice in Telnyx's voices list."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import cast

import httpx
import pytest
from pydantic import SecretStr
from t2_agentic_voice.adapters.provider_socket import Opener
from t2_agentic_voice.adapters.telnyx_tts import TelnyxTTS
from t2_agentic_voice.api.providers import tts_kinds
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.settings.tts import LanguageTag, TtsVoice
from t2_agentic_voice.domain.ports.text_to_speech import AudioChunk

from tests.leaks import holding, shown
from tests.t2_agentic_voice.adapters.provider_support import (
    KEY,
    FakeProvider,
    FakeSocket,
    Handler,
    raising,
)
from tests.t2_agentic_voice.adapters.tts_support import silence, tone

TEXT = "هذه كلمات مختلقة للاختبار ٤٤٧١ تقولها هدى."
HUDA = "002622d8-19d0-4567-a16a-f99c7397c062"  # Telnyx Ultra's Huda, by its ID
VOICES: dict[LanguageTag, TtsVoice] = {
    "ar": TtsVoice(model="Telnyx.Ultra", voice=HUDA),
    "en": TtsVoice(model="Telnyx.Bayan", voice="Michael"),
}
SPEECH = silence(0.1) + tone(2.0)  # 24 kHz: a tenth of silence, then two seconds of speech


def streaming(pcm: bytes, *, pieces: int = 5) -> Handler:
    """A handler that streams `pcm` in `pieces`, split anywhere (inside a sample too)."""

    async def body() -> AsyncIterator[bytes]:
        size = len(pcm) // pieces + 1
        for at in range(0, len(pcm), size):
            yield pcm[at : at + size]

    return lambda request: httpx.Response(200, content=body())


def _tts(fake: FakeProvider, socket: FakeSocket | None = None) -> TelnyxTTS:
    socket = socket or FakeSocket(lambda message: [])
    return TelnyxTTS(
        api_key=SecretStr(KEY),
        languages=VOICES,
        timeout_s=6.0,
        opener=cast(Opener, socket.opener),
        transport=fake.transport(),
    )


def _take(fake: FakeProvider, socket: FakeSocket | None = None) -> list[AudioChunk]:
    async def go() -> list[AudioChunk]:
        tts = _tts(fake, socket)
        try:
            return [chunk async for chunk in tts.synthesize(TEXT, language="ar")]
        finally:
            await tts.aclose()

    return asyncio.run(go())


def test_an_ultra_voice_is_asked_over_rest_for_pcm_at_24_khz_and_opens_no_socket() -> None:
    fake, socket = FakeProvider(streaming(SPEECH)), FakeSocket(lambda message: [])
    _take(fake, socket)
    (request,) = fake.requests
    assert (request.method, str(request.url)) == (
        "POST",
        "https://api.telnyx.com/v2/text-to-speech/speech",
    )
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content) == {
        "text": TEXT,
        "voice": f"Telnyx.Ultra.{HUDA}",
        "voice_settings": {"response_format": "pcm", "sampling_rate": 24_000},
    }
    # tts.timeout_s bounds each step, the connection and each read, not the whole take.
    steps = ("connect", "read", "write", "pool")
    assert request.extensions["timeout"] == dict.fromkeys(steps, 6.0)
    assert socket.opened == []


def test_the_answer_comes_in_whole_samples_at_24_khz() -> None:
    chunks = _take(FakeProvider(streaming(SPEECH, pieces=7)))
    assert b"".join(chunk.pcm16 for chunk in chunks) == SPEECH
    assert all(len(chunk.pcm16) % 2 == 0 and chunk.sample_rate == 24_000 for chunk in chunks)
    assert len(chunks) > 1 and not any(chunk.cut_short for chunk in chunks)


def test_the_first_chunk_comes_before_the_answer_ends() -> None:
    async def go() -> list[AudioChunk]:
        heard = asyncio.Event()

        async def body() -> AsyncIterator[bytes]:
            yield SPEECH[:4801]  # 2400 samples and half of one
            await heard.wait()  # the rest only once the first chunk has come out
            yield SPEECH[4801:]

        tts = _tts(FakeProvider(lambda request: httpx.Response(200, content=body())))
        chunks: list[AudioChunk] = []
        try:
            async for chunk in tts.synthesize(TEXT, language="ar"):
                chunks.append(chunk)
                heard.set()
        finally:
            await tts.aclose()
        return chunks

    chunks = asyncio.run(asyncio.wait_for(go(), 5))
    assert len(chunks[0].pcm16) == 4800 and b"".join(c.pcm16 for c in chunks) == SPEECH


def test_an_answer_with_no_audio_ends_with_one_empty_chunk_flagged_cut_short() -> None:
    (chunk,) = _take(FakeProvider(streaming(b"")))
    assert (chunk.pcm16, chunk.cut_short, chunk.sample_rate) == (b"", True, 24_000)


def _failing_after(audio: bytes, error: Exception) -> Handler:
    async def body() -> AsyncIterator[bytes]:
        yield audio
        raise error

    return lambda request: httpx.Response(200, content=body())


ECHO = {"errors": [{"detail": TEXT, "key": KEY}]}
FAILURES: list[tuple[Handler, str, bool, int | None]] = [
    (lambda r: httpx.Response(401, json=ECHO), "rejected", False, 401),
    (
        lambda r: httpx.Response(429, json=ECHO, headers={"retry-after": "3"}),
        "rate_limited",
        True,
        429,
    ),
    (lambda r: httpx.Response(503, text=TEXT), "server_error", True, 503),
    (
        lambda r: httpx.Response(307, headers={"location": "https://x.example/"}),
        "rejected",
        False,
        307,
    ),
    (raising(httpx.ConnectError(f"{KEY} {TEXT}")), "connection_lost", True, None),
    (raising(httpx.ConnectTimeout(f"{KEY} {TEXT}")), "timeout", True, None),
    (_failing_after(SPEECH[:4800], httpx.ReadTimeout(f"{KEY} {TEXT}")), "timeout", True, None),
    (
        _failing_after(SPEECH[:4800], httpx.ReadError(f"{KEY} {TEXT}")),
        "connection_lost",
        True,
        None,
    ),
]


@pytest.mark.parametrize(("handler", "kind", "retryable", "status"), FAILURES)
def test_each_failure_is_a_provider_error_showing_no_key_or_text(
    handler: Handler,
    kind: str,
    retryable: bool,
    status: int | None,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """GP-19: the error holds the provider, the failure's class and the status, nothing else;
    a redirect is never followed, since it would carry the key to another host."""
    caplog.set_level(logging.DEBUG)
    fake = FakeProvider(handler)
    with pytest.raises(ProviderError) as raised:
        _take(fake)
    error = raised.value
    assert (error.kind, error.retryable) == (kind, retryable)
    assert error.details["provider"] == "telnyx" and error.details.get("status") == status
    assert (error.__cause__, error.__context__) == (None, None) and len(fake.requests) == 1
    surfaces = shown(error, caplog=caplog, capsys=capsys)
    for value in (KEY, TEXT):
        assert holding(value, surfaces) == []


class _Hanging(httpx.AsyncByteStream):
    """An answer that sends one piece of audio, then nothing, and says when it is closed."""

    def __init__(self, started: asyncio.Event) -> None:
        self.started, self.closed = started, False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield SPEECH[:4800]
        self.started.set()
        await asyncio.sleep(30)

    async def aclose(self) -> None:
        self.closed = True


def test_a_cancel_stops_the_stream_at_once_and_closes_the_answer() -> None:
    async def go() -> _Hanging:
        answer = _Hanging(asyncio.Event())
        tts = _tts(FakeProvider(lambda request: httpx.Response(200, stream=answer)))

        async def play() -> None:
            async for _ in tts.synthesize(TEXT, language="ar"):
                pass

        task = asyncio.create_task(play())
        await answer.started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await tts.aclose()
        return answer

    assert asyncio.run(asyncio.wait_for(go(), 5)).closed


def test_a_bayan_voice_beside_it_still_speaks_on_its_socket() -> None:
    def final(message: str | bytes) -> list[str | bytes | Exception]:
        return [json.dumps({"isFinal": True})] if json.loads(message) == {"text": ""} else []

    fake, socket = FakeProvider(streaming(SPEECH)), FakeSocket(final)

    async def go() -> None:
        tts = _tts(fake, socket)
        try:
            async for _ in tts.synthesize("Made-up words.", language="en"):
                pass
        finally:
            await tts.aclose()

    asyncio.run(go())
    ((url, _, _),) = socket.opened
    assert url.startswith(
        "wss://api.telnyx.com/v2/text-to-speech/speech?voice=Telnyx.Bayan.Michael"
    )
    assert fake.requests == []


def test_the_language_check_finds_an_ultra_voice_in_telnyx_voices_list() -> None:
    listed = {"voices": [{"id": "Telnyx.Bayan.Michael"}, {"id": f"Telnyx.Ultra.{HUDA}"}]}

    async def check(listing: object) -> object:
        date = {"date": "Mon, 23 Nov 2026 15:55:59 GMT"}
        fake = FakeProvider(lambda request: httpx.Response(200, json=listing, headers=date))
        tts = _tts(fake)
        try:
            return await tts.check_language("ar"), str(fake.requests[-1].url)
        finally:
            await tts.aclose()

    when, url = cast(tuple[object, str], asyncio.run(check(listed)))
    assert str(when) == "2026-11-23 15:55:59+00:00"
    assert url == "https://api.telnyx.com/v2/text-to-speech/voices?provider=telnyx"
    with pytest.raises(ProviderError) as raised:
        asyncio.run(check({"voices": listed["voices"][:1]}))
    assert raised.value.details == {"error": "voice_not_listed", "model": "Telnyx.Ultra"}


def test_tts_provider_telnyx_builds_it_from_settings_naming_an_ultra_voice() -> None:
    ultra = {"model": "Telnyx.Ultra", "voice": HUDA}
    tts = {"provider": "telnyx", "languages": {"ar-SA": ultra, "ar": ultra}}
    settings = VoiceSettings.model_validate({"env": "test", "tts": tts, "telnyx": {"api_key": KEY}})
    adapter = tts_kinds()[settings.tts.provider](settings)
    assert isinstance(adapter, TelnyxTTS)
    assert repr(adapter) == (
        f"TelnyxTTS(languages={{'ar-SA': 'Telnyx.Ultra.{HUDA}', 'ar': 'Telnyx.Ultra.{HUDA}'}}, "
        "timeout_s=6.0)"
    )
