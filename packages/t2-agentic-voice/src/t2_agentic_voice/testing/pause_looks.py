"""The second look measured on the file-fed pipeline (plan 018's registered measurement, Fix 2,
D-159): `pause_looks`, which `poe eot --second-look` runs over the golden set's dev variants and
the owner's recorded calls; provisional, re-exported by the `evals` facade, since an app imports
only public modules.

Shaped as testing/turns.py's `turn_ends`: each clip a fresh call of one `VoiceCalls`, started
once, fed at real-time pace with `lead_s` of silence before it and `tail_s` after it, its
text-to-speech and phrase audio saying every text as silence of no length. Unlike it, each call
runs the talker, since the request sent at the detector's stop (`turns.early_at_stop`) and the
second look (`turns.second_look`) are a talker call's: both are turned on whatever `settings`
say, the rest of them as given. The speech-to-text is the one given (a real provider: each stop's
request spends), counted (`LookCalls.requests`, `billed_s`), over requests, never a stream. The
chat model answers the talker with one fixed line (`REPLY`) and sends nothing, and sends each of
the look's requests (domain/pause_check.py's, told by their instruction) to the model given,
timed (`ModelAsk`), so the look's are the only model requests.

What each call did (`LookedClip`: its turns, the pauses Smart Turn called unfinished and each
look, its way, its end and its close) is read from its events by testing/pause_reads.py's
`looked`.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Final

from t2_agentic_voice.agent.talker import chat_talkers
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.events import Event
from t2_agentic_voice.core.identity import Caller, Consent
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.core.tracing import Tracing
from t2_agentic_voice.domain.declaration import Language, VoiceAgent
from t2_agentic_voice.domain.pause_check import is_pause_check, pause_check_answer
from t2_agentic_voice.domain.ports.chat_model import (
    ChatEvent,
    ChatModel,
    ChatRequest,
    TextDelta,
    closing,
)
from t2_agentic_voice.domain.ports.speech_to_text import AudioClip, SpeechToText, Transcript
from t2_agentic_voice.testing.llm_fakes import FunctionLLM
from t2_agentic_voice.testing.pause_reads import LookedClip, ModelAsk, Outcome, looked
from t2_agentic_voice.testing.turns import CLIP_RATE, SaysSilence
from t2_agentic_voice.voice.calls import VoiceCalls

# The talker's one line, whatever it is asked: nothing it says is heard (silence of no length).
REPLY: Final = "OK."
_AGENT = VoiceAgent(
    name="pause-looks",
    languages=[
        Language.saudi_arabic(greeting="هلا."),
        Language.arabic(greeting="مرحبا."),
        Language.english(greeting="Hello."),
    ],
    instructions="Answer briefly.",
)
_CALLER = Caller(subject="pause-looks")
_CONSENT = Consent(version=None, record_audio=False)


@dataclass
class LookCalls:
    """What `pause_looks`' calls spent, counted as they go: the speech-to-text's requests and
    billed seconds, and every request of the look's to the model (`asks`), in order."""

    requests: int = 0
    billed_s: float = 0.0
    asks: list[ModelAsk] = field(default_factory=list)


class _Counted:
    """The speech-to-text given, its requests and billed seconds counted in `spent`; never
    closed here."""

    def __init__(self, stt: SpeechToText, spent: LookCalls) -> None:
        self.stt, self.name, self.data_flow, self.spent = stt, stt.name, stt.data_flow, spent

    async def transcribe(
        self, clip: AudioClip, *, language: str | None, prompt: str | None
    ) -> Transcript:
        self.spent.requests += 1
        heard = await self.stt.transcribe(clip, language=language, prompt=prompt)
        self.spent.billed_s += heard.billed_seconds or 0.0
        return heard

    async def aclose(self) -> None:
        """The provider is its owner's to close."""


class _LookModel:
    """The calls' chat model (the module's docstring): the talker answered with `REPLY`, each
    look's request sent to `chat` and kept with its time in `spent.asks`; `chat` is never
    closed here."""

    name = "pause-looks"

    def __init__(self, chat: ChatModel, spent: LookCalls) -> None:
        self.chat, self.data_flow, self.asks = chat, chat.data_flow, spent.asks
        self._talker = FunctionLLM(lambda request: (TextDelta(text=REPLY),))

    def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        if is_pause_check(request):
            return self._asked(request)
        return self._talker.stream(request)

    async def _asked(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        words = str(json.loads(request.messages[-1].content).get("caller", ""))
        began, said = perf_counter(), []
        outcome: Outcome = "cancelled"
        try:
            async with closing(self.chat.stream(request)) as events:
                async for event in events:
                    if isinstance(event, TextDelta):
                        said.append(event.text)
                    yield event
            outcome = pause_check_answer("".join(said))
        except ProviderError:
            outcome = "failed"
            raise
        finally:
            ms = round((perf_counter() - began) * 1000, 1)
            self.asks.append(ModelAsk(words=words, outcome=outcome, ms=ms))

    async def aclose(self) -> None:
        """The model is its owner's to close."""


def looking(settings: VoiceSettings) -> VoiceSettings:
    """`settings` with the request at the detector's stop and the second look on, the rest as
    given."""
    on = {**settings.turns.model_dump(), "early_at_stop": True, "second_look": True}
    return settings.model_copy(update={"turns": TurnSettings.model_validate(on)})


def _ignored(event: Event) -> None:
    """Where a looked call's public events go: nowhere."""


async def pause_looks(
    clips: Iterable[tuple[AudioClip, LanguageTag]],
    *,
    settings: VoiceSettings,
    stt: SpeechToText,
    chat: ChatModel,
    lead_s: float,
    tail_s: float,
    spent: LookCalls | None = None,
) -> AsyncIterator[LookedClip]:
    """Each clip's call, clip by clip (the module's docstring): each clip (mono PCM16 at 16 kHz)
    fed as a fresh call held in its language (`ar-SA`, `ar` or `en`), with `settings` and the
    request at the stop and the second look on (`looking`), its words heard through `stt` and
    the look's model requests sent to `chat`, neither closed here; what they spent counted in
    `spent` when given. The calls are one `VoiceCalls`, started before the
    first clip and closed after the last, or when the caller stops iterating. ValueError, before
    any call, for a clip at another rate."""
    from t2_agentic_voice.voice.file_transport import feed_file  # Pipecat's side, at first use

    clips = list(clips)
    if any(clip.sample_rate != CLIP_RATE for clip, _ in clips):
        raise ValueError(f"a file-fed call's caller is mono PCM16 at {CLIP_RATE} Hz")
    settings = looking(settings)
    spent = LookCalls() if spent is None else spent
    counted, model, silence = _Counted(stt, spent), _LookModel(chat, spent), SaysSilence()
    calls = VoiceCalls(
        agent=_AGENT,
        settings=settings,
        stt=counted,
        tts=silence,
        phrases=silence,
        tracing=Tracing(),
        emit=_ignored,
        talker=chat_talkers(_AGENT, settings, model),
        chat=model,
    )
    await calls.start()
    try:
        for number, (clip, tag) in enumerate(clips):
            asked = len(model.asks)
            fed = await feed_file(
                calls,
                clip,
                call_id=f"pause-looks-{number}",
                caller=_CALLER,
                consent=_CONSENT,
                language=_AGENT.call_language(tag, locale=None),
                lead_s=lead_s,
                tail_s=tail_s,
            )
            asks = model.asks[asked:]
            yield looked(fed.events, fed.commands, asks, start=fed.started_at, settings=settings)
    finally:
        await calls.aclose()
