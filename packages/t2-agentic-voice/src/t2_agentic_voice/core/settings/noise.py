"""The `noise` group: what a call does about a noisy room (plan 017).

Nearfield is on by default (the owner, 2026-12-14: the optimized settings the default on every
page; D-161); every other switch is off by default, the gate too since the owner's ruling of
2026-12-14 ("level gate shouldn't be a default anymore"; on by default from their ruling of
2026-12-10, plan 017's progress log). The dev console may set them for one call (`POST dev/noise`,
api/dev_noise.py); `T2V_NOISE__*` sets them for every call of a server. Every default number here
is PROPOSED by the agent (plan 017), not measured.

- `gate`: the level gate on the speech detector (voice/noise.py): a sound starts or keeps speech
  only when it is `gate_above_room_db` louder than the room's own level and, once the caller's
  own speaking level is known, no more than `gate_below_caller_db` below it. Aimed at voices
  farther from the microphone than the caller (a TV, a phone, people nearby) and at clatter.
- `cleaner`: a steady-noise cleaner (spectral, numpy): on the speech detector's audio alone
  (`detector`), or on all the audio the call hears after the caller's tap (`all`: speech-to-text
  and Smart Turn too). Aimed at fans, hum and traffic.
- `strict_detector`: the speech detector's confidence and floor raised (`STRICT_CONFIDENCE`,
  `STRICT_MIN_VOLUME`), for a loud room.
- `nearfield`: Nearfield, a small model (the library's `nearfield` extra, D-160), on all the
  audio the call hears after the caller's tap, the speech detector, speech-to-text and Smart
  Turn alike (D-161): it keeps the voice nearest the microphone and turns down noise and voices
  farther away (voice/noise_near.py), and while it runs the gate does not decide; the call never
  waits on it: should it fall behind, the audio waiting passes as it came and it starts again,
  and should it fall behind again and again, it pauses and tries again later. Aimed at a colleague's
  voice as loud as the caller's, which the gate lets through.
- `room_rules`: the overlap judge (D-069) is told other voices may be audible, and an overlap the
  rule would stop on its words alone is the judge's to confirm first; a stop word said
  near-alone still stops at once. A call with no chat model to judge is unchanged.
"""

from __future__ import annotations

from typing import Final, Literal

from pydantic import Field

from t2_agentic_voice.core.settings.base import Group

# The strict detector's values (PROPOSED, plan 017): the floor about 10 dB louder than the
# default 0.6 (the study of 2026-12-08), and Silero's confidence raised from 0.7.
STRICT_CONFIDENCE: Final = 0.8
STRICT_MIN_VOLUME: Final = 0.7

Cleaner = Literal["off", "detector", "all"]


class NoiseSettings(Group):
    """A noisy room: the gate, the cleaner, the strict detector, Nearfield and the room rules
    (plan 017)."""

    gate: bool = Field(
        default=False,
        description=(
            "Whether the level gate decides, before the speech detector, which sounds may be the "
            "caller's: louder than the room's own level and not far below the caller's own. Off "
            "by default."
        ),
    )
    gate_above_room_db: float = Field(
        default=5.0,
        ge=0,
        le=30,
        description=(
            "How many decibels louder than the room's own level a sound must be for the gate to "
            "pass it (5 dB is about 1.8 times the room's amplitude)."
        ),
    )
    gate_below_caller_db: float = Field(
        default=12.0,
        ge=0,
        le=40,
        description=(
            "How many decibels below the caller's own speaking level a sound may be and still "
            "pass the gate, once that level is known; 0 turns this part of the gate off."
        ),
    )
    cleaner: Cleaner = Field(
        default="off",
        description=(
            "Where the steady-noise cleaner runs: off; on the speech detector's audio alone "
            "(detector); or on all the audio the call hears, speech-to-text included (all)."
        ),
    )
    strict_detector: bool = Field(
        default=False,
        description=(
            "Whether the speech detector asks more of a sound before it counts as speech: a "
            "higher confidence and a louder floor."
        ),
    )
    nearfield: bool = Field(
        default=True,
        description=(
            "Whether Nearfield, a small model, keeps the voice nearest the microphone in all the "
            "audio the call hears (the speech detector, speech-to-text and Smart Turn) and turns "
            "down noise and voices farther away, 48 ms later; the recording keeps the audio as "
            "it came, and the level gate does not decide while it runs; should the server fall "
            "behind, the audio waiting is filtered at once, or, waiting more than 0.5 s, passes "
            "as it came and "
            "Nearfield starts again, and should too much pass so (2 s of 10), it pauses and tries "
            "again 10 s later, logged. Needs "
            "the library's `nearfield` extra: without it a call logs that and runs without."
        ),
    )
    room_rules: bool = Field(
        default=False,
        description=(
            "Whether the overlap judge is told other voices may be audible near the caller, and "
            "confirms an overlap the rule would stop on its words alone before the agent stops. "
            "With no chat model to judge (an agent without our talker), nothing changes."
        ),
    )

    def any_on(self) -> bool:
        """Whether any switch is on: with none (Nearfield turned off too), a call is as it was
        before plan 017."""
        return (
            self.gate
            or self.cleaner != "off"
            or self.strict_detector
            or self.nearfield
            or self.room_rules
        )
