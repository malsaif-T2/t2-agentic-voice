"""What one call of `pause_looks` (testing/pause_looks.py; plan 018's registered measurement)
did, read from its events and commands (voice/file_transport.py's `FedCall`): `looked`, each
time in ms from the clip's first frame (the silence fed before it left out). Each turn
(`LookedTurn`: when its speech began and stopped, its end, its words); each pause Smart Turn
called unfinished (`LookedClip.unfinished_ms`: a request sent at the detector's stop, its
`Transcribing`, with no `TurnHeld` after it before the turn's next stop or its close); and each
second look (`LookedPause`): its stop, when it came due and when its words were in hand, its
words, what the session's own rules make of them (`way`, read again as
voice/session/pause_ask.py reads them: text from silence, the lists' `pause_verdict`, then the
model's word, `ModelAsk`), when the session asked to end the turn (`EndPause`), and when the
turn closed at that pause. Re-exported by the `evals` facade with `pause_looks`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.domain.pause_words import pause_verdict
from t2_agentic_voice.domain.ports.speech_to_text import Transcript
from t2_agentic_voice.domain.silence import CAPTIONS, from_silence
from t2_agentic_voice.voice.session.commands import EndPause
from t2_agentic_voice.voice.session.session_events import (
    HoldResumed,
    PauseWords,
    SessionEvent,
    Transcribed,
    Transcribing,
    TurnClosed,
    TurnHeld,
    TurnOpened,
)

# Two `Transcribing` of one stop this close are its twins (a request named no language too).
_TWIN_S: Final = 0.05
# What the session's rules make of a look's words: heard as nothing (`empty`), complete by the
# lists (`list`) or the model (`model`), which end the turn; open by the lists (`list_open`) or
# the model (`model_open`), its request failed or out of time (`model_failed`), left to the
# model but none asked (`not_asked`: the look was excluded, pause_ask.py's), or no words
# (`failed`), which keep waiting.
Way = Literal[
    "empty", "list", "model", "list_open", "model_open", "model_failed", "not_asked", "failed"
]
Outcome = Literal["complete", "open", "failed", "cancelled"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ModelAsk(_Frozen):
    """One of the look's requests to the model: the caller's words it held, what came of it
    (`complete`, `open`, `failed`, or `cancelled` by the session's timeout or the turn's close)
    and its time in ms."""

    words: str
    outcome: Outcome
    ms: float


class LookedTurn(_Frozen):
    """One turn of a looked call, in ms from the clip's first frame: when its speech began
    (None for one open when the clip began), when the detector last heard it stop, when it
    ended, and its words (None when its request failed or none went)."""

    turn_id: int
    speech_ms: float | None
    stop_ms: float
    end_ms: float
    words: str | None


class LookedPause(_Frozen):
    """One second look, in ms from the clip's first frame: the detector's stop of its pause,
    when it came due and when its words were in hand; its words (None when the request failed);
    what the session's rules make of them (`way`) and the model's request, when one went; when
    the session asked to end the turn (`ended_ms`, None when it kept waiting) and when the turn
    closed at that pause (`closed_ms`, None when it went on past it)."""

    turn_id: int
    stop_ms: float
    due_ms: float
    words_ms: float
    words: str | None
    way: Way
    asked: ModelAsk | None = None
    ended_ms: float | None = None
    closed_ms: float | None = None


class LookedClip(_Frozen):
    """One clip's call (the module's docstring)."""

    turns: tuple[LookedTurn, ...]
    unfinished_ms: tuple[float, ...]
    looks: tuple[LookedPause, ...]


def listed(transcript: Transcript | None, settings: VoiceSettings) -> Way | None:
    """What the session's rules make of a look's words before the model
    (voice/session/pause_ask.py): no words, text from silence, or the lists' verdict; None when
    they leave the words to the model."""
    if transcript is None:
        return "failed"
    text, stt = transcript.text.strip(), settings.stt
    captions = CAPTIONS if stt.caption_filter else ()
    prob = transcript.no_speech_prob
    if from_silence(text, prob, no_speech_max=stt.no_speech_max, captions=captions):
        return "empty"
    verdict = pause_verdict(text)
    if verdict is None:
        return None
    return "list" if verdict == "complete" else "list_open"


def way_of(asked: ModelAsk | None) -> Way:
    """The way of a look the lists left to the model, from its request (None: none went)."""
    if asked is None:
        return "not_asked"
    ways: dict[Outcome, Way] = {"complete": "model", "open": "model_open"}
    return ways.get(asked.outcome, "model_failed")


def _unfinished(events: Sequence[SessionEvent]) -> list[float]:
    """Each stop whose request went with no `TurnHeld` after it (the module's docstring)."""
    found: list[float] = []
    pending: dict[int, float] = {}
    holding: set[int] = set()
    for event in events:
        if isinstance(event, Transcribing) and event.part == "held":
            turn, at = event.turn_id, event.at
            last = pending.get(turn)
            if turn in holding or (last is not None and at - last < _TWIN_S):
                continue
            if last is not None:
                found.append(last)
            pending[turn] = at
        elif isinstance(event, TurnHeld):
            pending.pop(event.turn_id, None)
            holding.add(event.turn_id)
        elif isinstance(event, HoldResumed):
            holding.discard(event.turn_id)
        elif isinstance(event, TurnClosed) and event.turn_id in pending:
            found.append(pending.pop(event.turn_id))
    return sorted(found)


def looked(
    events: Sequence[SessionEvent],
    commands: Sequence[tuple[float, object]],
    asks: Sequence[ModelAsk],
    *,
    start: float,
    settings: VoiceSettings,
) -> LookedClip:
    """One call's turns, unfinished pauses and looks (the module's docstring), from its events
    and commands, with the look's model requests `asks` of that call, in order."""

    def ms(at: float) -> float:
        return round((at - start) * 1000, 1)

    opened = {e.turn_id: e.speech_at for e in events if isinstance(e, TurnOpened)}
    closed = {e.turn_id: e for e in events if isinstance(e, TurnClosed)}
    words = {
        e.turn_id: None if e.transcript is None else e.transcript.text
        for e in events
        if isinstance(e, Transcribed) and e.part == "turn"
    }
    ends = {(c.turn_id, c.stopped_at): at for at, c in commands if isinstance(c, EndPause)}
    left = list(asks)
    looks = []
    for look in (e for e in events if isinstance(e, PauseWords)):
        heard = look.words.transcript
        text = None if heard is None else heard.text.strip()
        way, asked = listed(heard, settings), None
        if way is None:
            asked = left.pop(0) if left and left[0].words == text else None
            way = way_of(asked)
        close = closed.get(look.turn_id)
        at_pause = close is not None and close.speech_ended_at == look.stopped_at
        ended = ends.get((look.turn_id, look.stopped_at))
        looks.append(
            LookedPause(
                turn_id=look.turn_id,
                stop_ms=ms(look.stopped_at),
                due_ms=ms(look.due_at),
                words_ms=ms(look.at),
                words=text,
                way=way,
                asked=asked,
                ended_ms=None if ended is None else ms(ended),
                closed_ms=ms(close.at) if close is not None and at_pause else None,
            )
        )
    turns = tuple(
        LookedTurn(
            turn_id=turn_id,
            speech_ms=None if turn_id not in opened else ms(opened[turn_id]),
            stop_ms=ms(close.speech_ended_at),
            end_ms=ms(close.at),
            words=words.get(turn_id),
        )
        for turn_id, close in sorted(closed.items())
    )
    unfinished = tuple(ms(at) for at in _unfinished(events))
    return LookedClip(turns=turns, unfinished_ms=unfinished, looks=tuple(looks))
