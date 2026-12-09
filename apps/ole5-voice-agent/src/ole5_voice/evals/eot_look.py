"""`poe eot --second-look`: the second look at a pause Smart Turn called unfinished (plan 018's
registered measurement, Fix 2, D-159), on the golden set's dev paused requests (and, with
`--secondary`, its other dev variants with speech) and the owner's recorded calls (`--calls`,
each a folder of calls), into a new folder `--out`.

Each clip is a call of the file-fed pipeline through the `evals` facade's `pause_looks`: the
request at the detector's stop and the second look on whatever the settings say, the rest of
them as loaded (`--env-file`), the speech-to-text the settings name, whose request at each stop
spends, and the look's model requests on the settings' chat model (the talker answers with a
fixed line and sends nothing). A golden variant is fed as `poe eot` feeds it (`LEAD_S`,
`TAIL_S`), in its language's call (`TAGS`); a recorded call, its caller's track whole, once its
alignment is checked (call_timeline.py; a call refused is skipped and logged), in the language
most of its heard words are written in. Each look is judged (eot_look_score.py) and written with
its clip as it comes (`looks.jsonl`, the words with it: a dev split and the owner's own calls),
and the run's numbers at the end (`summary.json`). It appends no history line: its numbers go to
plan 018's log. As `poe eot`, it refuses the main checkout, a dirty tree, an `--out` that exists
or that git would track, and audio that is not its manifest's, all before any clip is fed.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from t2_agentic_voice import Providers, VoiceSettings, get_logger
from t2_agentic_voice.evals import LookCalls, LookedClip, check_out, run_checkout, run_refused
from t2_agentic_voice.ports import AudioClip, ChatModel, SpeechToText

from ole5_voice.evals import run_settings
from ole5_voice.evals.call_timeline import check_alignment, timeline
from ole5_voice.evals.eot import LEAD_S, SECONDARY_KINDS, TAIL_S
from ole5_voice.evals.eot_look_score import JudgedLook, LookSummary, Source, judge_clip, summary
from ole5_voice.evals.files import write_json
from ole5_voice.evals.items import GoldenSetError
from ole5_voice.evals.models import Commit, Model, Name, is_name
from ole5_voice.evals.run_parts import DATA, Choice, Parts, audio_roots, clip_of, load_plan
from ole5_voice.evals.runs import Note, Shown
from ole5_voice.evals.timing_run import TAGS

LOOKS_FILE: Final = "looks.jsonl"
SUMMARY_FILE: Final = "summary.json"
log = get_logger(__name__)
# `evals.pause_looks`, or a test's.
Looks = Callable[..., AsyncIterator[LookedClip]]
# The run's speech-to-text and chat model, built from its settings.
Built = Callable[[VoiceSettings], tuple[SpeechToText, ChatModel]]


def providers(settings: VoiceSettings) -> tuple[SpeechToText, ChatModel]:
    """The speech-to-text and the chat model the settings name, built by the library."""
    return Providers.speech_to_text(settings), Providers.chat_model(settings)


@dataclass(frozen=True)
class _Clip:
    """One clip to feed: where it came from, its name and kind, its call's language, and a
    paused request's mark."""

    source: Source
    name: str
    kind: str
    tag: str
    audio: AudioClip
    true_end_ms: float | None = None


class LookedLine(Model):
    """One clip's line of `looks.jsonl`: where it came from, its call and its looks judged."""

    source: Source
    clip: str
    kind: str
    tag: str
    true_end_ms: float | None
    call: LookedClip
    judged: tuple[JudgedLook, ...]


class LookRun(Model):
    """What the run was: its name, when, at which commit, with which settings, why, and
    whether it fed every clip."""

    name: Name
    started_at: datetime
    commit: Commit
    settings: Shown
    note: Note
    complete: bool
    skipped_calls: int


class LookCard(Model):
    """`summary.json`: the run, and its numbers."""

    run: LookRun
    summary: LookSummary


def _tag(lines: Sequence[str]) -> str:
    """A recorded call's language: Saudi Arabic when most letters of its heard words are
    Arabic, else English."""
    arabic = sum(1 for text in lines for char in text if "؀" <= char <= "ۿ")
    latin = sum(1 for text in lines for char in text if char.isascii() and char.isalpha())
    return "ar-SA" if arabic >= latin else "en"


def recorded(folders: Sequence[Path]) -> tuple[list[_Clip], int]:
    """Each recorded call below `folders`, in name order, and how many were refused."""
    found, skipped = [], 0
    for folder in folders:
        for call in sorted(p for p in folder.iterdir() if (p / "timeline.jsonl").is_file()):
            try:
                lines = timeline(call)
                pcm = check_alignment(call, lines)
            except GoldenSetError as error:
                log.warning("call_skipped", call=call.name, reason=str(error))
                skipped += 1
                continue
            heard = [line.text or "" for line in lines if line.event == "heard"]
            audio = AudioClip(pcm16=pcm)
            found.append(_Clip("call", call.name, "call", _tag(heard), audio))
    return found, skipped


def shown(settings: VoiceSettings, args: argparse.Namespace) -> dict[str, str]:
    """What the looks depend on, by dotted name: every `turns` setting (the two the arm turns
    on as on), the providers, and the run's padding and sets."""
    turns = {**settings.turns.model_dump(), "early_at_stop": True, "second_look": True}
    return {
        **{
            f"turns.{k}": str(v).lower() if isinstance(v, bool) else str(v)
            for k, v in turns.items()
        },
        "stt.provider": settings.stt.provider,
        "stt.live_language": settings.stt.live_language,
        "llm.provider": settings.llm.provider,
        "run.lead_s": str(LEAD_S),
        "run.tail_s": str(TAIL_S),
        "run.secondary": str(args.secondary).lower(),
        "run.calls": str(len(args.calls)),
    }


def run(args: argparse.Namespace, parts: Parts, looks: Looks, built: Built) -> int:
    """The arm's run (the module's docstring): 0 when every clip was fed, 1 when interrupted."""
    settings = run_settings.env_settings(args)
    checkout = run_checkout(parts.folder, parts.git)
    out = check_out(args.out, checkout, parts.git)
    if not is_name(out.name):
        raise run_refused("the --out folder's name, the run's, is not a name", "name it l1-dev")
    choice = Choice(split=args.split, roots=audio_roots(args.audio), needs_audio=True)
    plan = load_plan(checkout.top / DATA, choice, parts)
    kinds = {"paused_request"} | (SECONDARY_KINDS if args.secondary else frozenset())
    clips = [
        _Clip(
            "paused" if t.item.kind == "paused_request" else "secondary",
            t.variant.id,
            t.item.kind,
            TAGS[t.item.language],
            clip_of(t),
            float(t.variant.turn_ends_ms[-1]) if t.variant.turn_ends_ms else None,
        )
        for t in plan.todo
        if t.item.kind in kinds
    ]
    calls, skipped = recorded(args.calls)
    clips += calls
    if not clips:
        raise run_refused("the run holds no clip", "check --split, --secondary and --calls")
    stt, chat = built(settings)
    started = parts.now()
    out.mkdir(parents=True)
    log.info("run_started", run=out.name, clips=len(clips), calls=len(calls))
    judged: list[JudgedLook] = []
    fed: list[LookedClip] = []
    spent = LookCalls()
    try:
        asyncio.run(_fed(clips, looks, settings, stt, chat, out, judged, fed, spent))
    except KeyboardInterrupt:
        log.warning("run_interrupted", done=len(fed), of=len(clips))
    finally:
        asyncio.run(_closed(stt, chat))
    numbers = summary(
        judged,
        clips=_count(clips[: len(fed)]),
        turns=sum(len(each.turns) for each in fed),
        unfinished=sum(len(each.unfinished_ms) for each in fed),
        stop_ms=float(settings.turns.smart_turn_stop_ms),
        asks=spent.asks,
        stt_requests=spent.requests,
        stt_billed_s=spent.billed_s,
    )
    info = LookRun(
        name=out.name,
        started_at=started,
        commit=checkout.commit,
        settings=shown(settings, args),
        note=args.note,
        complete=len(fed) == len(clips),
        skipped_calls=skipped,
    )
    write_json(out, SUMMARY_FILE, LookCard(run=info, summary=numbers))
    log.info("run_finished", complete=info.complete, looks=numbers.looks, ways=numbers.ways)
    return 0 if info.complete else 1


def _count(clips: Sequence[_Clip]) -> dict[str, int]:
    counted: dict[str, int] = {}
    for clip in clips:
        counted[clip.source] = counted.get(clip.source, 0) + 1
    return counted


async def _fed(
    clips: Sequence[_Clip],
    looks: Looks,
    settings: VoiceSettings,
    stt: SpeechToText,
    chat: ChatModel,
    out: Path,
    judged: list[JudgedLook],
    fed: list[LookedClip],
    spent: LookCalls,
) -> None:
    """Each clip's call, its looks judged and written as it comes."""
    pairs = [(clip.audio, clip.tag) for clip in clips]
    found = looks(
        pairs, settings=settings, stt=stt, chat=chat, lead_s=LEAD_S, tail_s=TAIL_S, spent=spent
    )
    try:
        async for call in found:
            clip = clips[len(fed)]
            fed.append(call)
            these = judge_clip(
                call,
                source=clip.source,
                name=clip.name,
                kind=clip.kind,
                true_end_ms=clip.true_end_ms,
            )
            judged.extend(these)
            line = LookedLine(
                source=clip.source,
                clip=clip.name,
                kind=clip.kind,
                tag=clip.tag,
                true_end_ms=clip.true_end_ms,
                call=call,
                judged=tuple(these),
            )
            with (out / LOOKS_FILE).open("a", encoding="utf-8", newline="\n") as file:
                file.write(line.model_dump_json() + "\n")
            verdicts = [each.verdict for each in these]
            log.info("clip_done", done=len(fed), of=len(clips), clip=clip.name, looks=verdicts)
    finally:
        close = getattr(found, "aclose", None)
        if close is not None:
            await close()


async def _closed(stt: SpeechToText, chat: ChatModel) -> None:
    await stt.aclose()
    await chat.aclose()
