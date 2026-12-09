"""The scorer of `poe eot --second-look` (plan 018's registered measurement): each second look
judged, and the run's numbers.

A look ended its turn when the session asked to and the turn closed at that pause (the `evals`
facade's `LookedPause`, its `ended_ms` and `closed_ms`). Whether its pause was **mid-sentence**,
the caller going on after it: for a paused request, its stop more than `TOLERANCE_MS` before the
owner's last mark (eot_score.py's rule); for another golden variant (one request a clip), any
speech after it in the clip; for a recorded call, speech after it in the same turn, or, when the
look ended the turn, the next turn's speech within `CUT_WINDOW_MS` of that close (the live keep
rule's cut). A look that ended a mid-sentence pause is a **cut**; one that ended a finished pause
ends it **early**, by how much the silence limit would have closed it later: the run's own
measure of it, the median time from the stop to the close of the finished pauses a look left
waiting (`fallback_ms`), or `turns.smart_turn_stop_ms` when none did. A look that did not end
its pause **kept** waiting, rightly when it was mid-sentence.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from statistics import median
from typing import Final, Literal

from pydantic import Field
from t2_agentic_voice.evals import LookedClip, LookedPause, ModelAsk

from ole5_voice.evals.eot_score import TOLERANCE_MS
from ole5_voice.evals.models import Model
from ole5_voice.evals.scorecard import quantile

CUT_WINDOW_MS: Final = 2000.0  # the live keep rule's: speech again this soon is a continuation
# Where a clip came from: a paused request (its mark), another golden variant, a recorded call.
Source = Literal["paused", "secondary", "call"]
Verdict = Literal["early", "cut", "kept", "kept_mid"]
# A look's verdict by whether it ended its turn and whether its pause was mid-sentence.
_VERDICTS: Final[dict[tuple[bool, bool], Verdict]] = {
    (True, True): "cut",
    (True, False): "early",
    (False, True): "kept_mid",
    (False, False): "kept",
}


class JudgedLook(Model):
    """One look judged (the module's docstring), its times in ms from its pause's stop: its
    close when it ended the turn (`close_ms`), the next turn's speech (`gap_ms`) and that turn's
    words, when one came; the model's time when it was asked."""

    source: Source
    clip: str
    kind: str
    stop_ms: float
    way: str
    words: str | None
    mid: bool
    ended: bool
    verdict: Verdict
    close_ms: float | None = None
    gap_ms: float | None = None
    next_words: str | None = None
    model_ms: float | None = None
    model_outcome: str | None = None


def _next(clip: LookedClip, look: LookedPause) -> tuple[float | None, str | None]:
    """The first turn whose speech began after the look's stop: when, and its words."""
    later = [t for t in clip.turns if t.speech_ms is not None and t.speech_ms > look.stop_ms]
    first = min(later, key=lambda t: t.speech_ms or 0.0, default=None)
    return (None, None) if first is None else (first.speech_ms, first.words)


def judge_clip(
    clip: LookedClip, *, source: Source, name: str, kind: str, true_end_ms: float | None = None
) -> list[JudgedLook]:
    """Each look of one clip's call judged (the module's docstring); `true_end_ms`, a paused
    request's mark."""
    judged = []
    for look in clip.looks:
        turn = next((t for t in clip.turns if t.turn_id == look.turn_id), None)
        went_on = turn is not None and turn.stop_ms > look.stop_ms  # speech after it, same turn
        ended = look.ended_ms is not None and look.closed_ms is not None
        next_ms, next_words = _next(clip, look)
        close = None if look.closed_ms is None else round(look.closed_ms - look.stop_ms, 1)
        if source == "paused" and true_end_ms is not None:
            mid = look.stop_ms < true_end_ms - TOLERANCE_MS
        elif source == "secondary":
            mid = went_on or next_ms is not None
        else:
            closed = look.closed_ms if ended else None
            soon = closed is not None and next_ms is not None and next_ms - closed <= CUT_WINDOW_MS
            mid = went_on or soon
        asked = look.asked
        judged.append(
            JudgedLook(
                source=source,
                clip=name,
                kind=kind,
                stop_ms=look.stop_ms,
                way=look.way,
                words=look.words,
                mid=mid,
                ended=ended,
                verdict=_VERDICTS[(ended, mid)],
                close_ms=close,
                gap_ms=None if next_ms is None else round(next_ms - look.stop_ms, 1),
                next_words=next_words,
                model_ms=None if asked is None else asked.ms,
                model_outcome=None if asked is None else asked.outcome,
            )
        )
    return judged


class Spread(Model):
    """A list of times: how many, and their median, 90th percentile, least and most."""

    n: int = Field(ge=0)
    median_ms: float | None = None
    p90_ms: float | None = None
    min_ms: float | None = None
    max_ms: float | None = None


def spread(values: Sequence[float]) -> Spread:
    ordered = sorted(values)
    if not ordered:
        return Spread(n=0)
    return Spread(
        n=len(ordered),
        median_ms=quantile(ordered, 0.5),
        p90_ms=quantile(ordered, 0.9),
        min_ms=ordered[0],
        max_ms=ordered[-1],
    )


class LookSummary(Model):
    """A run's numbers: its clips, turns and the pauses Smart Turn called unfinished; its looks
    by source and verdict, and by way; the silence limit's close as measured (`fallback_ms`)
    and how much sooner each early end came; the model's times and outcomes; and what the
    calls' speech-to-text spent."""

    clips: dict[str, int]
    turns: int = Field(ge=0)
    unfinished: int = Field(ge=0)
    looks: dict[str, dict[str, int]]
    ways: dict[str, dict[str, int]]
    fallback: Spread
    fallback_ms: float
    sooner: Spread
    early_close: Spread
    model: Spread
    model_outcomes: dict[str, int]
    stt_requests: int = Field(ge=0)
    stt_billed_s: float = Field(ge=0)


def summary(
    judged: Sequence[JudgedLook],
    *,
    clips: dict[str, int],
    turns: int,
    unfinished: int,
    stop_ms: float,
    asks: Sequence[ModelAsk],
    stt_requests: int,
    stt_billed_s: float,
) -> LookSummary:
    """The run's numbers (the module's docstring); `stop_ms`, `turns.smart_turn_stop_ms`;
    `asks`, every request of the looks' to the model."""
    looks: dict[str, Counter[str]] = {}
    ways: dict[str, Counter[str]] = {}
    for each in judged:
        looks.setdefault(each.source, Counter())[each.verdict] += 1
        ways.setdefault(each.verdict, Counter())[each.way] += 1
    waited = [j.close_ms for j in judged if j.verdict == "kept" and j.close_ms is not None]
    fallback_ms = median(waited) if waited else stop_ms
    early = [j.close_ms for j in judged if j.verdict == "early" and j.close_ms is not None]
    return LookSummary(
        clips=clips,
        turns=turns,
        unfinished=unfinished,
        looks={source: dict(counts) for source, counts in sorted(looks.items())},
        ways={verdict: dict(counts) for verdict, counts in sorted(ways.items())},
        fallback=spread(waited),
        fallback_ms=fallback_ms,
        sooner=spread([round(fallback_ms - close, 1) for close in early]),
        early_close=spread(early),
        model=spread([ask.ms for ask in asks]),
        model_outcomes=dict(Counter(ask.outcome for ask in asks)),
        stt_requests=stt_requests,
        stt_billed_s=round(stt_billed_s, 1),
    )
