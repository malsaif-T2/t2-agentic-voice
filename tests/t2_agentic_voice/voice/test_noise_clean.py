"""The steady-noise cleaner (voice/noise_clean.py; plan 017) and the step that cleans all the
call's audio (voice/noise.py's `CleanerStep`, `cleaner = "all"`): steady noise lowered by a
clear margin, a voice that comes and goes kept within a few decibels, as many samples out as
in, and only the caller's audio frames changed."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import numpy as np
import pytest
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.voice.noise import CleanerStep, noise_cleaner
from t2_agentic_voice.voice.noise_clean import SteadyNoiseCleaner, window_size

from tests.t2_agentic_voice.voice.kit import Tail, run_pipeline, until
from tests.t2_agentic_voice.voice.noise_support import RATE, level, noise_at, silence, sine_at

if TYPE_CHECKING:
    from pipecat.pipeline.worker import PipelineWorker


def _cleaned(pcm16: bytes, chunk: int = 320) -> tuple[bytes, int]:
    """`pcm16` through a fresh cleaner in pieces of `chunk` samples, each piece's length kept,
    and the cleaner's delay in samples."""
    cleaner = SteadyNoiseCleaner(RATE)
    out = []
    for at in range(0, len(pcm16), chunk * 2):
        piece = pcm16[at : at + chunk * 2]
        out.append(cleaner.clean(piece))
        assert len(out[-1]) == len(piece)
    return b"".join(out), cleaner.delay


def _samples(pcm16: bytes) -> np.ndarray:
    return np.frombuffer(pcm16, dtype=np.int16).astype(np.float64)


def _bursts(seconds: float, on_s: float = 0.4) -> np.ndarray:
    """Whether each sample is inside a burst: `on_s` on, `on_s` off."""
    t = np.arange(round(seconds * RATE)) / RATE
    return np.asarray((t % (2 * on_s)) < on_s)


def test_the_window_is_about_32_ms_and_the_delay_one_window() -> None:
    assert (window_size(16_000), window_size(8_000), window_size(48_000)) == (512, 256, 2048)
    assert SteadyNoiseCleaner(RATE).delay == 512


@pytest.mark.parametrize("chunk", [320, 137, 1000])
def test_steady_white_noise_is_lowered_by_a_clear_margin(chunk: int) -> None:
    noise = noise_at(-30.0, 5.0)
    out, _ = _cleaned(noise, chunk)
    assert len(out) == len(noise)
    settled = 2 * RATE * 2  # bytes: after two seconds
    assert level(out[settled:]) < level(noise[settled:]) - 12.0


def test_a_voice_that_comes_and_goes_is_kept_within_a_few_decibels() -> None:
    seconds = 6.0
    on = _bursts(seconds)
    voice = _samples(sine_at(-20.0, seconds)) * on
    noisy = _samples(noise_at(-40.0, seconds)) + voice
    out, delay = _cleaned(np.clip(noisy, -32768, 32767).astype(np.int16).tobytes())
    got, said = _samples(out)[delay:], voice[: -delay or None]
    kept = on[: len(got)] & (np.arange(len(got)) > 2 * RATE)
    gain = float(np.dot(got[kept], said[kept]) / np.dot(said[kept], said[kept]))
    assert 20 * np.log10(gain) == pytest.approx(0.0, abs=2.0)
    gaps = ~on[: len(got)] & (np.arange(len(got)) > 2 * RATE)
    quiet = got[gaps].astype(np.int16).tobytes()
    assert level(quiet) < -40.0 - 10.0  # the noise between the bursts lowered


def test_digital_silence_stays_silent() -> None:
    out, _ = _cleaned(silence(1.0))
    assert out == silence(1.0)


def test_the_step_is_there_only_when_the_cleaner_cleans_all_the_audio() -> None:
    assert noise_cleaner(NoiseSettings()) == []
    assert noise_cleaner(NoiseSettings(cleaner="detector")) == []
    steps = noise_cleaner(NoiseSettings(cleaner="all"))
    assert len(steps) == 1 and isinstance(steps[0], CleanerStep)


def test_the_step_changes_only_the_audio_of_the_callers_audio_frames(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from pipecat.frames.frames import InputAudioRawFrame, TextFrame

    caplog.set_level(logging.INFO)
    tail = Tail()
    noise = noise_at(-30.0, 3.0)
    sent = []
    for at in range(0, len(noise), 640):
        frame = InputAudioRawFrame(audio=noise[at : at + 640], sample_rate=RATE, num_channels=1)
        frame.pts, frame.transport_source, frame.metadata = at, "mic", {"n": at}
        sent.append(frame)
    stereo = InputAudioRawFrame(audio=noise[:1280], sample_rate=RATE, num_channels=2)
    text = TextFrame(text="not audio")

    async def feed(worker: PipelineWorker) -> None:
        for frame in [*sent, stereo, stereo]:
            await worker.queue_frame(frame)
        await worker.queue_frame(text)
        await until(lambda: bool(tail.of(TextFrame)))

    asyncio.run(run_pipeline([CleanerStep(), tail], feed))
    heard = tail.of(InputAudioRawFrame)
    assert all(a is b for a, b in zip(heard, sent, strict=False))  # the same frames, in order
    for at, frame in zip(range(0, len(noise), 640), heard[: len(sent)], strict=True):
        assert (frame.pts, frame.transport_source, frame.metadata) == (at, "mic", {"n": at})
        assert (frame.sample_rate, frame.num_channels, frame.num_frames) == (RATE, 1, 320)
        assert len(frame.audio) == 640
    cleaned = b"".join(frame.audio for frame in heard[: len(sent)])
    assert level(cleaned[2 * RATE * 2 :]) < level(noise[2 * RATE * 2 :]) - 12.0
    assert heard[len(sent)].audio == noise[:1280]  # two channels pass as they are
    assert tail.of(TextFrame) == [text] and text.text == "not audio"
    passed = [r for r in caplog.records if r.getMessage() == "noise_cleaner_passed"]
    assert len(passed) == 1
