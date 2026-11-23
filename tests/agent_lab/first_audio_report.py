"""Each call's time to first audio, from the test console's Export JSON (D-083), the call's feed
records (api/dev_feed.py): plan 012's G18, and the oracle of the call panel's report.

    uv run python tests/agent_lab/first_audio_report.py EXPORT[=VOICE] ... [--json]

For each call: the mean and worst `ttfa_ms` (a turn's last `TurnMetrics`, as on the console's
turn card) over its turns, its no-tool and its tool turns (with a `ToolStarted` or a
`ToolFinished`), and by voice (the one named after the path, with the language of the turn's
first clause in the call's report); each step's median over the turns that timed it (`STEPS`);
the fast-tool turns that got the working line (`progress_ms`, TD-168); and, for calls that
overlapped, its mean over its turns heard while the other was live (from its first record to its
last), beside its other turns and the same agent's calls alone. Nothing heard or said is printed.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError
from t2_agentic_voice.events import (
    CallEnded,
    CallStarted,
    Event,
    ToolFinished,
    ToolStarted,
    TurnMetrics,
    TurnRecord,
    UserTurnEnded,
)

# The steps whose medians are given, as `TurnTimes` names them.
STEPS = ("end_of_turn_ms", "stt_ms", "llm_first_token_ms", "tts_first_audio_ms", "progress_ms")
# A tool turn is fast when its slowest tool call answered in under this many milliseconds, a
# third of the working line's 1.5 s: a line said then was due to the requests around the tool.
FAST_TOOL_MS: Final = 500.0
# The events read, by the type the feed names; the others are passed over.
_KINDS: Final[dict[str, type[Event]]] = {
    kind.__name__: kind
    for kind in (CallStarted, CallEnded, UserTurnEnded, TurnMetrics, ToolStarted, ToolFinished)
}
# The window of an export with no event read.
_NEVER: Final = datetime.min.replace(tzinfo=UTC)


class _Read(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")


class ConsoleRecord(_Read):
    """One feed record as the console keeps it: its event's type and the event."""

    type: str
    event: dict[str, JsonValue]


class ConsoleExport(_Read):
    """The console's Export JSON, read for the call's ID and its records."""

    call_id: str
    records: list[ConsoleRecord]


class Split(BaseModel):
    """The time to first audio over some turns: how many, their mean and their worst."""

    model_config = ConfigDict(frozen=True)

    turns: int = 0
    mean_ms: float | None = None
    worst_ms: float | None = None

    @classmethod
    def of(cls, values: Sequence[float]) -> Split:
        if not values:
            return cls()
        return cls(turns=len(values), mean_ms=statistics.fmean(values), worst_ms=max(values))


class WhileLive(BaseModel):
    """A call's turns heard while `other` was live, its other turns, and the same agent's calls
    that overlapped none of those given (`alone`), their turns together."""

    other: str
    turn_ids: tuple[int, ...]
    with_other: Split
    rest: Split
    alone: tuple[str, ...]
    alone_split: Split


class CallFigures(BaseModel):
    """One call's figures (the module's docstring); its agent and end are None until it ends."""

    call_id: str
    agent: str | None
    ended_by: str | None
    first_audio: Split
    no_audio: int
    no_tool: Split
    tool: Split
    by_voice: dict[str, Split]
    steps: dict[str, float | None]
    step_turns: dict[str, int]
    fast_tool_ms: float
    fast_tool_turns: tuple[int, ...]
    fast_with_line: tuple[int, ...]
    while_live: tuple[WhileLive, ...]


@dataclass
class _Turn:
    times: TurnMetrics | None = None
    heard_at: datetime | None = None
    tools: dict[str, float | None] = field(default_factory=dict)  # each call's ms, once ended


@dataclass(kw_only=True)
class Call:
    """One call's events, read from its export; `voice`, the voice named for it."""

    call_id: str
    voice: str | None
    agent: str | None = None
    ended_by: str | None = None
    start: datetime = _NEVER
    end: datetime = _NEVER
    turns: dict[int, _Turn] = field(default_factory=dict)
    report: dict[int, TurnRecord] = field(default_factory=dict)

    def first_audio(self) -> dict[int, float]:
        """Each turn's time to first audio, by its number, for the turns that had one."""
        found = {n: t.times.ttfa_ms for n, t in sorted(self.turns.items()) if t.times is not None}
        return {n: ms for n, ms in found.items() if ms is not None}

    def heard_at(self, turn_id: int) -> datetime:
        """When the turn was heard; when its times came, for a turn heard before the export."""
        turn = self.turns[turn_id]
        return turn.heard_at or (turn.times.at if turn.times is not None else self.start)

    def overlaps(self, other: Call) -> bool:
        return self is not other and self.start <= other.end and other.start <= self.end

    def voice_of(self, turn_id: int) -> str:
        """The voice named for the call, with the language the turn's first clause was said in."""
        record = self.report.get(turn_id)
        spoken = () if record is None else record.spoken_languages
        tag = spoken[0] if spoken else None if record is None else record.reply_language
        return f"{self.voice or 'unnamed voice'} ({tag or 'language unknown'})"


def read_call(export: ConsoleExport, voice: str | None = None) -> Call:
    """The call `export` holds, its voice named `voice` when given."""
    call, seen = Call(call_id=export.call_id, voice=voice), list[datetime]()
    for record in export.records:
        kind = _KINDS.get(record.type)
        if kind is None:
            continue
        event = kind.model_validate(record.event)
        seen.append(event.at)
        turn = None if event.turn_id is None else call.turns.setdefault(event.turn_id, _Turn())
        match event:
            case CallEnded(report=report):
                call.agent, call.ended_by = report.agent, report.ended_by
                call.report = {each.turn_id: each for each in report.turns}
            case UserTurnEnded() if turn is not None:
                turn.heard_at = event.at
            case TurnMetrics() if turn is not None:
                turn.times = event
            case ToolFinished() if turn is not None:
                turn.tools[event.tool_call_id] = event.ms
            case ToolStarted() if turn is not None:
                turn.tools.setdefault(event.tool_call_id, None)
    call.start, call.end = min(seen, default=_NEVER), max(seen, default=_NEVER)
    return call


def load(path: Path, voice: str | None = None) -> Call:
    """The call of the export saved at `path` (a ValidationError when it is not one)."""
    return read_call(ConsoleExport.model_validate_json(path.read_text(encoding="utf-8")), voice)


def figures(call: Call, calls: Sequence[Call] = (), fast_ms: float = FAST_TOOL_MS) -> CallFigures:
    """The call's figures, with its turns while each other call in `calls` was live."""
    audio = call.first_audio()
    tools = {n: t.tools for n, t in sorted(call.turns.items()) if t.tools}
    by_voice: dict[str, list[float]] = {}
    for n, ms in audio.items():
        by_voice.setdefault(call.voice_of(n), []).append(ms)
    timed = [t.times for _, t in sorted(call.turns.items()) if t.times is not None]
    steps = {name: [v for t in timed if (v := getattr(t, name)) is not None] for name in STEPS}
    fast = tuple(
        n for n, ms in tools.items() if all(m is not None and m < fast_ms for m in ms.values())
    )
    lined = tuple(n for n in fast if (t := call.turns[n].times) and t.progress_ms is not None)
    alone = [c for c in calls if not any(c.overlaps(o) for o in calls)]
    live = []
    for other in (other for other in calls if call.overlaps(other)):
        inside = [n for n in audio if other.start <= call.heard_at(n) <= other.end]
        same = [c for c in alone if c.agent == call.agent and c is not call]
        live.append(
            WhileLive(
                other=other.call_id,
                turn_ids=tuple(inside),
                with_other=Split.of([audio[n] for n in inside]),
                rest=Split.of([ms for n, ms in audio.items() if n not in inside]),
                alone=tuple(c.call_id for c in same),
                alone_split=Split.of([ms for c in same for ms in c.first_audio().values()]),
            )
        )
    return CallFigures(
        call_id=call.call_id,
        agent=call.agent,
        ended_by=call.ended_by,
        first_audio=Split.of(list(audio.values())),
        no_audio=len(timed) - len(audio),
        no_tool=Split.of([ms for n, ms in audio.items() if n not in tools]),
        tool=Split.of([ms for n, ms in audio.items() if n in tools]),
        by_voice={voice: Split.of(values) for voice, values in sorted(by_voice.items())},
        steps={name: statistics.median(v) if v else None for name, v in steps.items()},
        step_turns={name: len(v) for name, v in steps.items()},
        fast_tool_ms=fast_ms,
        fast_tool_turns=fast,
        fast_with_line=lined,
        while_live=tuple(live),
    )


def _ms(value: float | None) -> str:
    return "-" if value is None else f"{value:.0f} ms"


def _split(label: str, split: Split) -> str:
    turns = f"{split.turns} turn{'' if split.turns == 1 else 's'}"
    return f"{label}: mean {_ms(split.mean_ms)}, worst {_ms(split.worst_ms)} over {turns}"


def lines_of(found: CallFigures) -> list[str]:
    """The call's figures as the command prints them, to the millisecond, its own words ASCII so
    any console's code page prints them."""
    lines = [
        f"call {found.call_id} | agent {found.agent or '(exported live)'}"
        f" | ended {found.ended_by or 'not yet'}",
        f"  {_split('first audio', found.first_audio)}; {found.no_audio} timed with none",
        f"    {_split('no-tool turns', found.no_tool)}",
        f"    {_split('tool turns', found.tool)}",
        *(f"    {_split(f'voice {name}', each)}" for name, each in found.by_voice.items()),
        "  step medians: "
        + " | ".join(f"{s} {_ms(found.steps[s])} ({found.step_turns[s]})" for s in STEPS),
        f"  fast-tool turns (slowest tool under {found.fast_tool_ms:.0f} ms): "
        f"{len(found.fast_tool_turns)}, {len(found.fast_with_line)} got the working line"
        f" (turns {list(found.fast_with_line)})",
    ]
    for live in found.while_live:
        alone, ms = live.alone_split.mean_ms, live.with_other.mean_ms
        gap = "" if alone is None or ms is None else f", so {ms - alone:+.0f} ms"
        lines += [
            f"  while call {live.other} was live (turns {list(live.turn_ids)}): "
            f"{_split('first audio', live.with_other)}; its other turns' mean "
            f"{_ms(live.rest.mean_ms)}",
            f"    the same agent alone (calls {list(live.alone)}): mean {_ms(alone)}{gap}",
        ]
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Each call's time to first audio.")
    parser.add_argument("exports", nargs="+", metavar="EXPORT[=VOICE]")
    parser.add_argument("--fast-tool-ms", type=float, default=FAST_TOOL_MS)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    calls: list[Call] = []
    for argument in args.exports:
        path, _, voice = argument.rpartition("=")  # the voice named after the path
        if not path or Path(argument).is_file():
            path, voice = argument, ""
        try:
            calls.append(load(Path(path), voice.strip() or None))
        except (OSError, UnicodeDecodeError, ValidationError) as error:
            print(f"{path}: not an Export JSON ({type(error).__name__})", file=sys.stderr)
            return 2
    found = [figures(call, calls, args.fast_tool_ms) for call in calls]
    if args.json:
        print(json.dumps([each.model_dump(mode="json") for each in found], indent=2))
    else:
        print("\n".join(line for each in found for line in lines_of(each)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
