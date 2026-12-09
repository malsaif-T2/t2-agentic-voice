"""`uv run poe noise-replay PATH`: a recorded caller's track through the speech detector under
each server-side noise arm (plan 017; voice/noise_replay.py), offline and with no spend: Silero
on the CPU, no model provider, nothing written. It reads the owner's recordings and writes
nothing anywhere, so it may run from any checkout.

PATH is a recorded call's folder (its `caller.wav`) or any WAV of 16 kHz mono 16-bit PCM. It
prints, for each arm (`--arms`, all of them unless named), how many times the detector started
speech and the seconds of speech it heard; with `--noise-until S`, those before S seconds too,
when the owner played noise alone before speaking; with `--segments`, each stretch of speech,
from the detector's start to its stop. The gate's numbers are the settings' defaults unless
`--gate-above-room-db` or `--gate-below-caller-db` give others; the detector's are the `turns`
settings' defaults.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError
from t2_agentic_voice.core.errors import T2VoiceError
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise_replay import ARMS, RATE, ArmReplay, caller_audio, replay

PROGRAM = "poe noise-replay"
_DESCRIPTION = (
    "Replay a recorded caller's track through the speech detector under each server-side noise "
    "arm (offline, no spend, writes nothing)."
)


def main(argv: Sequence[str] | None = None) -> int:
    """Replay the track and print each arm's speech; 2 when the track or a number is refused."""
    args = _parser().parse_args(argv)
    try:
        noise = NoiseSettings(
            gate_above_room_db=args.gate_above_room_db,
            gate_below_caller_db=args.gate_below_caller_db,
        )
    except ValidationError as error:
        fields = ", ".join(sorted({str(e["loc"][0]) for e in error.errors()}))
        sys.stderr.write(f"{PROGRAM}: out of range: {fields} (see --help)\n")
        return 2
    try:
        pcm16 = caller_audio(args.path)
    except T2VoiceError as error:
        sys.stderr.write(f"{PROGRAM}: {error.message}\n")
        return 2
    found = asyncio.run(replay(pcm16, arms=args.arms, turns=TurnSettings(), noise=noise))
    sys.stdout.write(report(found, len(pcm16) / 2 / RATE, args.noise_until, args.segments))
    return 0


def _parser() -> argparse.ArgumentParser:
    defaults = NoiseSettings()
    parser = argparse.ArgumentParser(prog=PROGRAM, description=_DESCRIPTION)
    parser.add_argument(
        "path", type=Path, metavar="PATH", help="a recorded call's folder, or a 16 kHz mono WAV"
    )
    parser.add_argument(
        "--arms",
        type=_arms,
        default=ARMS,
        help=f"the arms, joined by commas (all: {','.join(ARMS)})",
    )
    parser.add_argument(
        "--noise-until",
        type=float,
        default=None,
        metavar="S",
        help="also count the starts and speech before S seconds (noise alone)",
    )
    parser.add_argument("--segments", action="store_true", help="list each stretch of speech")
    parser.add_argument(
        "--gate-above-room-db",
        type=float,
        default=defaults.gate_above_room_db,
        help=f"decibels above the room a sound must be ({defaults.gate_above_room_db})",
    )
    parser.add_argument(
        "--gate-below-caller-db",
        type=float,
        default=defaults.gate_below_caller_db,
        help=f"decibels below the caller a sound may be ({defaults.gate_below_caller_db})",
    )
    return parser


def _arms(text: str) -> tuple[str, ...]:
    arms = tuple(arm.strip() for arm in text.split(",") if arm.strip())
    unknown = [arm for arm in arms if arm not in ARMS]
    if unknown or not arms:
        raise argparse.ArgumentTypeError(f"each arm is one of {', '.join(ARMS)}")
    return arms


def report(
    found: Sequence[ArmReplay], seconds: float, noise_until: float | None, segments: bool
) -> str:
    """Each arm's row (starts, seconds of speech, and before `noise_until` when given), then,
    with `segments`, each arm's stretches of speech."""
    head = ["arm", "starts", "speech s"]
    if noise_until is not None:
        head += [f"starts < {noise_until:g} s", f"speech s < {noise_until:g} s"]
    rows = [head]
    for arm in found:
        row = [arm.arm, str(arm.starts()), f"{arm.speech_s():.1f}"]
        if noise_until is not None:
            row += [str(arm.starts(noise_until)), f"{arm.speech_s(noise_until):.1f}"]
        rows.append(row)
    widths = [max(len(row[i]) for row in rows) for i in range(len(head))]
    lines = [f"{seconds:.1f} s of the caller's track at {RATE} Hz"]
    for row in rows:
        cells = [row[0].ljust(widths[0])] + [
            c.rjust(w) for c, w in zip(row[1:], widths[1:], strict=True)
        ]
        lines.append("  ".join(cells))
    if segments:
        for arm in found:
            lines.append(f"{arm.arm}:")
            lines += [f"  {s.start_s:.2f} - {s.end_s:.2f} s" for s in arm.speech] or ["  none"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
