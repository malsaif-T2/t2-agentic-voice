"""How the model's own progress line is said (`session.model_progress_line`; agent/tool_line.py
writes and checks it): its take made ahead of its time, over the call's text-to-speech
(`TakesOf`), and the line with its take (`MadeLine`), which the reply says as a progress line
(open_reply.py's `add_take`) when talker_progress.py finds it ready in time.

- **The take** (`TakesOf.take`): the clause cache's take of the text first, when the
  text-to-speech keeps takes (`HeldSpeech`, read with no request: a line said before in this
  voice), else one request, its chunks joined into one, which the clause cache keeps for the
  next time as it keeps any clause. A request that fails, or gives no audio, is no take, logged
  by its kind alone (`progress_take_failed`; an adapter's own bug by its type, as the
  text-to-speech bridge logs one), never the text, and the stock line is said instead. Its
  characters are counted in the call's usage by the session, as a clause's are, once it came.
"""

from __future__ import annotations

from dataclasses import dataclass

from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.ports.text_to_speech import AudioChunk, HeldSpeech, TextToSpeech
from t2_agentic_voice.voice.session.io import SpeechTake

_log = get_logger(__name__)


@dataclass(frozen=True)
class MadeLine:
    """The model's own progress line with its take made: the text its request sent (`sent`,
    as the speaking rules and the pronunciation map said it), its caption, and its take."""

    sent: str
    caption: str
    take: SpeechTake


class TakesOf:
    """A line's take ahead of its time (io.py's `LineSpeech`) through `tts`, the call's
    text-to-speech (the module's docstring)."""

    def __init__(self, tts: TextToSpeech) -> None:
        self._tts = tts
        self._holder = tts if isinstance(tts, HeldSpeech) else None

    async def take(self, text: str, *, language: LanguageTag) -> SpeechTake | None:
        if self._holder is not None:
            held = await self._holder.held(text, language=language)
            if held is not None and held.pcm16:
                return SpeechTake(audio=held, held=True)
        chunks: list[AudioChunk] = []
        try:
            async for chunk in self._tts.synthesize(text, language=language):
                chunks.append(chunk)
        except ProviderError as error:
            _log.warning("progress_take_failed", language=language, kind=error.kind)
            return None
        except Exception as error:  # an adapter's bug: no take, the stock line is said
            _log.error("progress_take_failed", language=language, error=type(error).__name__)
            return None
        sounded = [chunk for chunk in chunks if chunk.pcm16]
        if not sounded:
            _log.warning("progress_take_failed", language=language, kind="no_audio")
            return None
        audio = b"".join(chunk.pcm16 for chunk in sounded)
        return SpeechTake(audio=AudioChunk(pcm16=audio, sample_rate=sounded[0].sample_rate))
