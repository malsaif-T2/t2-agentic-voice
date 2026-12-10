"""The replay of a recorded caller's track through each server-side noise arm
(voice/noise_replay.py, scripts/noise_replay.py, `uv run poe noise-replay`; plan 017): the
track read from a recorded call's folder or a WAV and refused unless 16 kHz mono 16-bit, each
arm's switches, its stretches of speech and their counts before the noise ends, and the
command's table, on Silero itself (which may hear no speech in synthetic audio: the plumbing is
what is checked)."""

from __future__ import annotations

import asyncio
import wave
from pathlib import Path

import pytest
from t2_agentic_voice.core.errors import InvalidRequestError
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise_replay import (
    ARMS,
    ArmReplay,
    Speech,
    arm_switches,
    caller_audio,
    replay,
)
from t2_agentic_voice.voice.turns import vad_params

from scripts.noise_replay import main, report
from tests.t2_agentic_voice.voice.noise_support import LoudVAD, noise_at, silence

TURNS = TurnSettings(vad_min_volume=0.0)


def _wav(path: Path, pcm16: bytes, *, rate: int = 16_000, channels: int = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm16)
    return path


def test_each_arm_turns_its_switches_on_and_the_others_off() -> None:
    base = NoiseSettings(gate=True, cleaner="all", strict_detector=True, gate_above_room_db=8.0)
    switches = {arm: arm_switches(arm, base) for arm in ARMS}
    shown = {
        arm: (s.gate, s.cleaner, s.strict_detector, s.nearfield) for arm, s in switches.items()
    }
    assert shown == {
        "off": (False, "off", False, False),
        "gate": (True, "off", False, False),
        "cleaner": (False, "detector", False, False),
        "strict": (False, "off", True, False),
        "gate+cleaner": (True, "detector", False, False),
        "gate+strict": (True, "off", True, False),
        "gate+cleaner+strict": (True, "detector", True, False),
        "nearfield": (False, "off", False, True),
        "gate+nearfield": (True, "off", False, True),
    }
    assert {s.gate_above_room_db for s in switches.values()} == {8.0}


def test_the_track_is_read_from_a_recorded_calls_folder_or_a_wav(tmp_path: Path) -> None:
    audio = noise_at(-30.0, 0.5)
    _wav(tmp_path / "call" / "caller.wav", audio)
    assert caller_audio(tmp_path / "call") == audio
    assert caller_audio(_wav(tmp_path / "any.wav", audio)) == audio


@pytest.mark.parametrize(
    "kind", ["stereo", "8 kHz", "missing", "not a wav", "an empty folder"], ids=str
)
def test_a_track_that_is_not_16_khz_mono_pcm_is_refused(tmp_path: Path, kind: str) -> None:
    audio = noise_at(-30.0, 0.2)
    paths = {
        "stereo": lambda: _wav(tmp_path / "s.wav", audio, channels=2),
        "8 kHz": lambda: _wav(tmp_path / "e.wav", audio, rate=8_000),
        "missing": lambda: tmp_path / "none.wav",
        "not a wav": lambda: _text(tmp_path / "t.wav"),
        "an empty folder": lambda: tmp_path,
    }
    with pytest.raises(InvalidRequestError) as refused:
        caller_audio(paths[kind]())
    assert str(tmp_path) not in refused.value.message


def _text(path: Path) -> Path:
    path.write_text("not audio", encoding="utf-8")
    return path


def test_each_arm_hears_its_own_stretches_of_speech_from_a_fresh_detector() -> None:
    built: list[LoudVAD] = []

    def detector() -> LoudVAD:
        built.append(LoudVAD(vad_params(TURNS)))
        return built[-1]

    noise, caller = noise_at(-40.0, 2.0), noise_at(-15.0, 1.0, seed=1)
    audio = noise + caller + silence(0.5) + noise_at(-15.0, 0.5, seed=2)
    found = asyncio.run(
        replay(audio, arms=("off", "gate"), turns=TURNS, noise=NoiseSettings(), detector=detector)
    )
    off, gate = found
    assert (off.arm, gate.arm) == ("off", "gate")
    assert (off.starts(), off.starts(2.0), gate.starts(), gate.starts(2.0)) == (2, 1, 2, 0)
    assert off.speech_s(2.0) == pytest.approx(1.8, abs=0.1)  # the noise alone, after its start
    assert gate.speech_s(2.0) == 0.0
    assert gate.speech[0].start_s == pytest.approx(2.2, abs=0.1)
    assert gate.speech[-1].end_s == pytest.approx(4.0)  # still speech at the track's end
    assert len(built) == 2 and all(each.cleaned_up for each in built)


def test_the_counts_before_a_second_cut_the_stretch_that_spans_it() -> None:
    arm = ArmReplay(
        arm="off", speech=(Speech(start_s=1.0, end_s=3.0), Speech(start_s=4.0, end_s=5.0))
    )
    assert (arm.starts(), arm.starts(2.0), arm.starts(4.0), arm.starts(4.5)) == (2, 1, 1, 2)
    assert (arm.speech_s(), arm.speech_s(2.0), arm.speech_s(0.5)) == (3.0, 1.0, 0.0)


def test_the_report_is_a_table_of_the_arms_then_their_stretches() -> None:
    found = [
        ArmReplay(arm="off", speech=(Speech(start_s=0.5, end_s=1.25), Speech(start_s=3, end_s=4))),
        ArmReplay(arm="gate+cleaner+strict", speech=()),
    ]
    assert report(found, 5.0, 2.0, True).splitlines() == [
        "5.0 s of the caller's track at 16000 Hz",
        "arm                  starts  speech s  starts < 2 s  speech s < 2 s",
        "off                       2       1.8             1             0.8",
        "gate+cleaner+strict       0       0.0             0             0.0",
        "off:",
        "  0.50 - 1.25 s",
        "  3.00 - 4.00 s",
        "gate+cleaner+strict:",
        "  none",
    ]
    assert report(found, 5.0, None, False).splitlines()[1:] == [
        "arm                  starts  speech s",
        "off                       2       1.8",
        "gate+cleaner+strict       0       0.0",
    ]


def test_the_command_replays_a_wav_on_silero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    track = _wav(tmp_path / "caller.wav", noise_at(-40.0, 1.0) + noise_at(-15.0, 1.0, seed=1))
    code = main([str(track), "--arms", "off,gate", "--noise-until", "1", "--segments"])
    printed = capsys.readouterr().out.splitlines()  # the tests' own log lines come first
    head = "2.0 s of the caller's track at 16000 Hz"
    assert code == 0 and head in printed
    out = printed[printed.index(head) :]
    assert " ".join(out[1].split()) == "arm starts speech s starts < 1 s speech s < 1 s"
    assert [line.split()[0] for line in out[2:4]] == ["off", "gate"]
    assert "off:" in out and "gate:" in out


def test_the_command_refuses_a_bad_track_or_number_naming_no_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stereo = _wav(tmp_path / "stereo.wav", noise_at(-30.0, 0.2), channels=2)
    assert main([str(stereo)]) == 2
    assert capsys.readouterr().err == "poe noise-replay: The track is not 16 kHz mono 16-bit PCM.\n"
    assert main([str(stereo), "--gate-above-room-db", "-3"]) == 2
    err = capsys.readouterr().err
    assert err == "poe noise-replay: out of range: gate_above_room_db (see --help)\n"
    with pytest.raises(SystemExit) as stopped:
        main([str(stereo), "--arms", "off,loud"])
    assert stopped.value.code == 2
    assert "loud" not in capsys.readouterr().err
