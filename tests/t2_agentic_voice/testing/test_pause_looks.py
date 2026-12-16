"""The second look measured on the file-fed pipeline (testing/pause_looks.py and
pause_reads.py), against a fake
`VoiceCalls` and a fake `feed_file` (feed_support.py), so no model loads and no time passes:
what each call is built with (the talker on a chat model that answers it with one line and sends
the look's requests on, the request at the stop and the second look on, the speech-to-text
counted), each clip a call in its language, and what a call's events and commands are read as:
its turns, the pauses Smart Turn called unfinished, and each look's way, end and close."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.pause_check import pause_check_request
from t2_agentic_voice.domain.ports.chat_model import ChatMessage, ChatRequest, TextDelta
from t2_agentic_voice.domain.ports.speech_to_text import AudioClip, Transcript
from t2_agentic_voice.testing import pause_looks as module
from t2_agentic_voice.testing.llm_fakes import FunctionLLM
from t2_agentic_voice.testing.pause_looks import REPLY, LookCalls, pause_looks
from t2_agentic_voice.testing.pause_reads import LookedClip, ModelAsk, looked
from t2_agentic_voice.voice import file_transport
from t2_agentic_voice.voice.file_transport import FedCall
from t2_agentic_voice.voice.session.commands import EndPause
from t2_agentic_voice.voice.session.session_events import (
    HoldResumed,
    PauseWords,
    SessionEvent,
    Transcribed,
    Transcribing,
    TranscriptPart,
    TurnClosed,
    TurnHeld,
    TurnOpened,
)

from tests.t2_agentic_voice.fakes import FakeSpeechToText
from tests.t2_agentic_voice.testing.feed_support import FakeFeed

SECOND = AudioClip(pcm16=b"\x00\x00" * 16_000)


@pytest.fixture
def feed(monkeypatch: pytest.MonkeyPatch) -> FakeFeed:
    faked = FakeFeed([])
    monkeypatch.setattr(module, "VoiceCalls", faked.voice_calls)
    monkeypatch.setattr(file_transport, "feed_file", faked)
    return faked


def _heard(turn: int, at: float, text: str | None, *, part: TranscriptPart = "turn") -> Transcribed:
    said = None if text is None else Transcript(text=text, language="en")
    return Transcribed(turn_id=turn, at=at, audio_s=1.0, sent_at=at, transcript=said, part=part)


def _look(turn: int, stopped: float, text: str | None) -> PauseWords:
    return PauseWords(
        turn_id=turn,
        at=stopped + 1.25,
        stopped_at=stopped,
        due_at=stopped + 1.2,
        words=_heard(turn, stopped + 1.25, text, part="held"),
    )


def _stop(turn: int, at: float) -> Transcribing:
    return Transcribing(turn_id=turn, at=at, audio_s=1.0, part="held")


def test_a_call_read_gives_its_turns_its_unfinished_pauses_and_each_look(
    settings: VoiceSettings,
) -> None:
    """Turn 0: a pause called unfinished, its look's words left to the model, which said
    complete; the session's `EndPause` ended the turn there. Turn 1: a pause called complete
    (its `TurnHeld`; the hold's own request and a twin ignored), then an unfinished one whose
    words the lists call open, the caller going on, and a last one the silence closed."""
    events: list[SessionEvent] = [
        TurnOpened(turn_id=0, at=10.3, speech_at=10.2),
        _stop(0, 11.0),
        _look(0, 11.0, "I want to check my booking"),
        TurnClosed(turn_id=0, at=12.3, speech_ended_at=11.0),
        _heard(0, 12.3, "I want to check my booking"),
        TurnOpened(turn_id=1, at=15.2, speech_at=15.0),
        _stop(1, 16.0),
        _stop(1, 16.01),
        TurnHeld(turn_id=1, at=16.15),
        _stop(1, 16.2),
        HoldResumed(turn_id=1, at=16.3),
        _stop(1, 17.0),
        _look(1, 17.0, "and"),
        _stop(1, 19.0),
        TurnClosed(turn_id=1, at=22.0, speech_ended_at=19.0),
        _heard(1, 22.0, None),
    ]
    asks = [ModelAsk(words="I want to check my booking", outcome="complete", ms=310.0)]
    found = looked(
        events, [(12.29, EndPause(turn_id=0, stopped_at=11.0))], asks, start=10.0, settings=settings
    )
    assert [(t.speech_ms, t.stop_ms, t.end_ms, t.words) for t in found.turns] == [
        (200.0, 1000.0, 2300.0, "I want to check my booking"),
        (5000.0, 9000.0, 12000.0, None),
    ]
    assert found.unfinished_ms == (1000.0, 7000.0, 9000.0)
    first, second = found.looks
    assert (first.way, first.asked, first.ended_ms, first.closed_ms) == (
        "model",
        asks[0],
        2290.0,
        2300.0,
    )
    assert (first.stop_ms, first.due_ms, first.words_ms) == (1000.0, 2200.0, 2250.0)
    assert (second.way, second.asked, second.ended_ms, second.closed_ms) == (
        "list_open",
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    ("text", "asks", "way"),
    [
        ("", [], "empty"),
        ("Where is my ticket?", [], "list"),
        ("so the thing", [ModelAsk(words="so the thing", outcome="open", ms=200.0)], "model_open"),
        (
            "so the thing",
            [ModelAsk(words="so the thing", outcome="cancelled", ms=1000.0)],
            "model_failed",
        ),
        ("so the thing", [], "not_asked"),
        (None, [], "failed"),
    ],
)
def test_each_way_is_the_sessions_reading_of_the_words(
    text: str | None, asks: list[ModelAsk], way: str, settings: VoiceSettings
) -> None:
    events: list[SessionEvent] = [_stop(0, 11.0), _look(0, 11.0, text)]
    (look,) = looked(events, [], asks, start=10.0, settings=settings).looks
    assert look.way == way and look.asked == (asks[0] if asks else None)


def _check(words: str) -> ChatRequest:
    return pause_check_request("How can I help?", words)


def test_the_calls_chat_model_answers_the_talker_and_sends_on_the_looks_requests() -> None:
    """The talker's every request gets `REPLY`, never sent on; each look's request goes to the
    model given, its words, outcome and time kept; a failure is kept as such and raised."""
    sent: list[ChatRequest] = []

    def judge(request: ChatRequest) -> tuple[TextDelta | ProviderError, ...]:
        sent.append(request)
        words = request.messages[-1].content
        if "fail" in words:
            return (ProviderError("server_error", True),)
        return (TextDelta(text="Complete."),)

    model = module._LookModel(FunctionLLM(judge), LookCalls())
    talker = ChatRequest(messages=(ChatMessage.user("hi"),), model="m")

    async def read(request: ChatRequest) -> str:
        said = [e.text async for e in model.stream(request) if isinstance(e, TextDelta)]
        return "".join(said)

    assert asyncio.run(read(talker)) == REPLY and sent == []
    assert asyncio.run(read(_check("I want to book"))) == "Complete."
    with pytest.raises(ProviderError):
        asyncio.run(read(_check("please fail")))
    assert [(a.words, a.outcome) for a in model.asks] == [
        ("I want to book", "complete"),
        ("please fail", "failed"),
    ]
    assert all(a.ms >= 0 for a in model.asks) and len(sent) == 2


def test_a_request_the_session_gives_up_is_kept_as_cancelled() -> None:
    model = module._LookModel(
        FunctionLLM(lambda request: (5.0, TextDelta(text="open"))), LookCalls()
    )

    async def give_up() -> None:
        stream = model.stream(_check("so the"))
        reading = asyncio.ensure_future(anext(aiter(stream)))
        await asyncio.sleep(0.01)
        reading.cancel()
        with pytest.raises(asyncio.CancelledError):
            await reading
        await stream.aclose()  # type: ignore[attr-defined]

    asyncio.run(give_up())
    assert [(a.words, a.outcome) for a in model.asks] == [("so the", "cancelled")]


def _fed(start: float, *events: SessionEvent) -> FedCall:
    return FedCall(started_at=start, events=events, commands=())


async def _all(found: AsyncIterator[LookedClip]) -> list[LookedClip]:
    return [each async for each in found]


def test_each_clip_is_a_talker_call_in_its_language_with_the_look_on(
    feed: FakeFeed, settings: VoiceSettings
) -> None:
    feed.calls = [
        _fed(11.0, TurnOpened(turn_id=0, at=11.6, speech_at=11.3)),
        _fed(50.0),
    ]
    stt = FakeSpeechToText(["heard"])
    chat = FunctionLLM(lambda request: (TextDelta(text="open"),))
    spent = LookCalls()
    clips: list[tuple[AudioClip, LanguageTag]] = [(SECOND, "ar-SA"), (SECOND, "en")]
    found = asyncio.run(
        _all(
            pause_looks(
                clips, settings=settings, stt=stt, chat=chat, lead_s=1.0, tail_s=4.5, spent=spent
            )
        )
    )
    assert [each.turns for each in found] == [(), ()]
    (calls,) = feed.built
    built = calls.built
    assert (calls.started, calls.closed) == (1, 1)
    assert built["settings"].turns.early_at_stop and built["settings"].turns.second_look
    assert built["talker"] is not None and built["chat"] is not chat
    assert [asked["language"].tag for asked in feed.asked] == ["ar-SA", "en"]
    assert [asked["call_id"] for asked in feed.asked] == ["pause-looks-0", "pause-looks-1"]
    assert all((a["lead_s"], a["tail_s"]) == (1.0, 4.5) for a in feed.asked)
    assert not feed.asked[0]["consent"].record_audio

    async def heard() -> str:
        said = await built["stt"].transcribe(SECOND, language="ar", prompt=None)
        await built["stt"].aclose()
        return str(said.text)

    assert asyncio.run(heard()) == "heard" and not stt.closed
    assert (spent.requests, spent.billed_s, spent.asks) == (1, 10.0, [])


def test_a_clip_at_another_rate_is_refused_before_any_call(
    feed: FakeFeed, settings: VoiceSettings
) -> None:
    clips = [(AudioClip(pcm16=b"\x00\x00" * 8_000, sample_rate=8_000), "en")]
    chat = FunctionLLM(lambda request: ())
    with pytest.raises(ValueError, match="16000 Hz"):
        asyncio.run(
            _all(
                pause_looks(
                    clips,  # type: ignore[arg-type]
                    settings=settings,
                    stt=FakeSpeechToText(),
                    chat=chat,
                    lead_s=1.0,
                    tail_s=4.5,
                )
            )
        )
    assert feed.built == []
