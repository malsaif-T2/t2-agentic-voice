"""The level gate (voice/noise_gate.py; plan 017): a sound passes when it is clearly louder than
the room's own level and not far below the caller's own; the room's level follows steady noise;
the caller's quieter tail is kept while the detector hears speech."""

from __future__ import annotations

import pytest
from t2_agentic_voice.voice.noise_gate import (
    CALLER_FALLBACK_DB_PER_S,
    CALLER_RELEASE_DB_PER_S,
    CALLER_RISE_DB_PER_S,
    FLOOR_DB,
    HYSTERESIS_DB,
    LevelGate,
    level_db,
)

from tests.t2_agentic_voice.voice.noise_support import FRAME, RATE, noise_at, silence, sine_at

FRAME_S = FRAME / RATE


def _gate() -> LevelGate:
    """A gate with the settings' default numbers."""
    return LevelGate(FRAME_S, above_room_db=5.0, below_caller_db=12.0)


def _frames(pcm16: bytes) -> list[bytes]:
    size = FRAME * 2
    return [pcm16[i : i + size] for i in range(0, len(pcm16) - size + 1, size)]


def _hear(gate: LevelGate, pcm16: bytes, *, speech: bool, speaking: bool = False) -> list[bool]:
    return [gate.hear(f, speech=speech, speaking=speaking) for f in _frames(pcm16)]


def test_a_frames_level_is_its_rms_in_dbfs() -> None:
    assert level_db(silence(0.1)) == FLOOR_DB
    assert level_db(b"") == FLOOR_DB
    assert level_db(sine_at(-20.0, 0.1)) == pytest.approx(-20.0, abs=0.1)
    assert level_db(noise_at(-35.0, 0.1)) == pytest.approx(-35.0, abs=0.1)


def test_a_loud_near_sound_passes_in_a_quiet_room() -> None:
    gate = _gate()
    assert not any(_hear(gate, noise_at(-60.0, 2.0), speech=False))
    assert all(_hear(gate, noise_at(-20.0, 0.5, seed=1), speech=True))
    assert gate.caller_db == pytest.approx(-20.0, abs=1.0)


def test_a_quiet_far_voice_is_refused_once_the_callers_level_is_known() -> None:
    gate, unknown = _gate(), _gate()
    for each in (gate, unknown):
        _hear(each, noise_at(-60.0, 2.0), speech=False)
    _hear(gate, noise_at(-20.0, 1.0, seed=1), speech=True, speaking=True)
    _hear(gate, noise_at(-60.0, 0.5, seed=2), speech=False)
    far = noise_at(-40.0, 1.0, seed=3)
    assert not any(_hear(gate, far, speech=True))
    assert gate.threshold_db(speaking=False) == pytest.approx(-32.0, abs=1.0)
    assert all(_hear(unknown, far, speech=True))  # the room alone lets it pass


def test_the_rooms_level_follows_steady_noise_up_and_down() -> None:
    gate = _gate()
    assert not any(_hear(gate, noise_at(-40.0, 5.0), speech=True))  # never louder than itself
    assert gate.room_db == pytest.approx(-40.0, abs=1.0)
    assert not any(_hear(gate, noise_at(-38.0, 0.2, seed=1), speech=True))
    assert all(_hear(gate, noise_at(-30.0, 0.2, seed=2), speech=True)[3:])
    _hear(gate, noise_at(-60.0, 5.0, seed=3), speech=False)
    assert gate.room_db == pytest.approx(-60.0, abs=1.0)
    assert gate.room_median_db() == pytest.approx(-40.0, abs=1.5)


def test_the_callers_quieter_tail_is_kept_while_the_detector_hears_speech() -> None:
    gate = _gate()
    _hear(gate, noise_at(-60.0, 2.0), speech=False)
    _hear(gate, noise_at(-20.0, 1.0, seed=1), speech=True, speaking=True)
    tail = noise_at(-35.0, 0.5, seed=2)
    assert all(_hear(gate, tail, speech=True, speaking=True))  # the hysteresis keeps it
    assert gate.threshold_db(speaking=True) == gate.threshold_db(speaking=False) - HYSTERESIS_DB
    assert not any(_hear(gate, tail, speech=True)[3:])  # a new start must be louder


def test_the_callers_level_rises_and_falls_slowly() -> None:
    gate = _gate()
    _hear(gate, noise_at(-30.0, 0.5), speech=True, speaking=True)
    assert gate.caller_db == pytest.approx(-30.0, abs=1.0)
    _hear(gate, noise_at(-20.0, 2.0, seed=1), speech=True, speaking=True)
    assert gate.caller_db == pytest.approx(-30.0 + 2 * CALLER_RISE_DB_PER_S, abs=0.5)
    _hear(gate, noise_at(-20.0, 5.0, seed=3), speech=True, speaking=True)
    assert gate.caller_db == pytest.approx(-20.0, abs=0.5)  # a lasting louder voice sets it
    kept = gate.caller_db
    assert kept is not None
    _hear(gate, noise_at(-23.0, 2.0, seed=2), speech=True, speaking=True)
    # 0.15 dB a second of it, less the first frames' smoothing over the louder ones
    assert gate.caller_db == pytest.approx(kept - 2 * CALLER_RELEASE_DB_PER_S, abs=0.15)
    kept = gate.caller_db
    _hear(gate, silence(10.0), speech=False)
    assert gate.caller_db == kept  # a silence keeps it


def test_without_the_callers_part_only_the_room_decides() -> None:
    gate = LevelGate(FRAME_S, above_room_db=5.0, below_caller_db=0.0)
    _hear(gate, noise_at(-60.0, 2.0), speech=False)
    _hear(gate, noise_at(-20.0, 1.0, seed=1), speech=True, speaking=True)
    _hear(gate, noise_at(-60.0, 0.5, seed=2), speech=False)
    assert all(_hear(gate, noise_at(-45.0, 0.5, seed=3), speech=True)[3:])
    assert gate.room_median_db() is not None
    assert LevelGate(FRAME_S, above_room_db=0.0, below_caller_db=0.0).room_median_db() is None


def test_a_quieter_voice_at_the_device_is_heard_after_a_loud_first_one() -> None:
    """A loud first voice (a phone at the microphone) locks no quieter caller out: the caller's
    level falls back over the speech the gate refuses, and the quieter voice passes in time (a
    device handed over, the owner's ruling of 2026-12-09)."""
    gate = _gate()
    _hear(gate, noise_at(-60.0, 2.0), speech=False)
    _hear(gate, noise_at(-15.0, 1.0, seed=1), speech=True, speaking=True)
    _hear(gate, noise_at(-60.0, 0.5, seed=2), speech=False)

    def said(seed: int) -> list[bool]:  # a second of the quieter voice: 0.6 s, then a pause
        heard = _hear(gate, noise_at(-35.0, 0.6, seed=seed), speech=True)
        _hear(gate, noise_at(-60.0, 0.4, seed=seed + 1000), speech=False)
        return heard

    assert not any(said(3))  # 20 dB under the first voice: refused at first
    refused_s = (20.0 - 12.0) / CALLER_FALLBACK_DB_PER_S  # seconds of its speech refused
    for seed in range(4, 4 + int(refused_s / 0.6) + 20):  # until its level settles
        heard = said(seed)
    assert all(heard[2:])
    assert gate.caller_db == pytest.approx(-35.0 + 12.0 - HYSTERESIS_DB, abs=2.0)  # settled


def test_refused_sound_the_detector_calls_no_speech_keeps_the_callers_level() -> None:
    gate = _gate()
    _hear(gate, noise_at(-60.0, 2.0), speech=False)
    _hear(gate, noise_at(-15.0, 1.0, seed=1), speech=True, speaking=True)
    kept = gate.caller_db
    _hear(gate, noise_at(-35.0, 30.0, seed=2), speech=False)  # clatter, never speech
    assert gate.caller_db == kept


def test_the_callers_normal_voice_passes_after_one_raised_phrase() -> None:
    """A shout over the room (1.5 s, 14 dB louder) does not set the caller's level: their
    normal voice right after it still passes (the review of 2026-12-09)."""
    gate = _gate()
    _hear(gate, noise_at(-60.0, 2.0), speech=False)
    for seed in range(1, 4):  # the caller's normal voice, with pauses
        _hear(gate, noise_at(-28.0, 0.8, seed=seed), speech=True, speaking=True)
        _hear(gate, noise_at(-60.0, 0.4, seed=seed + 100), speech=False)
    _hear(gate, noise_at(-14.0, 1.5, seed=9), speech=True, speaking=True)
    _hear(gate, noise_at(-60.0, 0.4, seed=10), speech=False)
    assert all(_hear(gate, noise_at(-28.0, 0.8, seed=11), speech=True)[3:])
