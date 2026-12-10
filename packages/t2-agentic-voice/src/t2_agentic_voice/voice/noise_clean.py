"""The steady-noise cleaner (plan 017; core/settings/noise.py's `cleaner`): a streaming spectral
cleaner in numpy alone, for noise that changes slowly (fans, hum, traffic), with no model and
no download.

The audio is cut into windows of about `WINDOW_S` (512 samples at 16 kHz), each half a window
after the last, shaped by the square root of a Hann window on the way in and again on the way
out, so the windows add back to the audio itself (overlap-add). In each window and at each
frequency:

- the noise's power is found by minimum statistics: the power smoothed over time, heavily
  (`POWER_SMOOTHING`) where it is near the noise's and lightly where it is far from it (down to
  `MIN_SMOOTHING`), so it falls into a short pause between words; its lowest over the last
  `NOISE_SPAN_S` (looked for in `NOISE_SUBSPANS` parts, so an old minimum leaves in steps),
  times `NOISE_BIAS`, since the lowest of a smoothed power lies under its mean. Speech comes
  and goes within that span and steady noise does not, so the minimum is the noise's;
- the gain is Wiener's, from a signal-to-noise ratio decided by the last window's cleaned power
  and this one's (`SNR_MEMORY`), which keeps the residual noise from warbling (musical noise),
  smoothed over neighbouring frequencies and never below `GAIN_FLOOR_DB`.

`SteadyNoiseCleaner.clean` gives back as many samples as it is given, `delay` samples late
(one window, 32 ms at 16 kHz): it starts with that many zeros. Every number here is PROPOSED by
the agent (plan 017), not measured.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Final

import numpy as np
from numpy.typing import NDArray

# The window's length in seconds, rounded to a power of two of samples; the hop is half of it.
WINDOW_S: Final = 0.032
# The weight of the last smoothed power against each window's own where it is near the noise's;
# it shrinks as the square of their ratio's distance from 1 grows, to no less than the least.
POWER_SMOOTHING: Final = 0.9
MIN_SMOOTHING: Final = 0.3
# The span the noise's minimum is looked for over, in seconds, in this many parts.
NOISE_SPAN_S: Final = 1.5
NOISE_SUBSPANS: Final = 8
# The lowest smoothed power times this is the noise's estimated mean power.
NOISE_BIAS: Final = 1.5
# The weight of the last window's cleaned power in the signal-to-noise ratio (decision-directed).
SNR_MEMORY: Final = 0.98
# The lowest gain, in decibels: noise is lowered this much and no more.
GAIN_FLOOR_DB: Final = -18.0
# Each gain is averaged with its neighbours' at these weights.
_GAIN_TAPS: Final = (0.25, 0.5, 0.25)
# The least noise power assumed, so digital silence divides by no zero.
_TINY: Final = 1e-12

type Floats = NDArray[np.float64]


def window_size(sample_rate: int) -> int:
    """The analysis window in samples at `sample_rate`: about `WINDOW_S`, a power of two."""
    return 1 << max(2, round(math.log2(WINDOW_S * sample_rate)))


class SteadyNoiseCleaner:
    """One stream's cleaner, of mono PCM16 at `sample_rate`."""

    def __init__(self, sample_rate: int) -> None:
        self.sample_rate = sample_rate
        self.size = size = window_size(sample_rate)
        self.hop = hop = size // 2
        self.delay = size  # samples: the window's own latency and one hop of buffering
        self._window: Floats = np.sqrt(np.hanning(size + 1)[:-1])
        bins = size // 2 + 1
        self._floor = 10.0 ** (GAIN_FLOOR_DB / 20.0)
        self._input: Floats = np.zeros(size)
        self._overlap: Floats = np.zeros(size)
        self._pending: Floats = np.zeros(0)
        self._output: Floats = np.zeros(hop)
        self._smoothed: Floats | None = None
        self._running: Floats = np.full(bins, np.inf)
        self._minima: deque[Floats] = deque(maxlen=NOISE_SUBSPANS)
        self._lowest: Floats | None = None
        self._steps = 0  # hops into the current part of the span
        self._part = max(1, round(NOISE_SPAN_S / NOISE_SUBSPANS * sample_rate / hop))
        self._cleaned: Floats = np.zeros(bins)
        self._noise_power: Floats = np.full(bins, _TINY)

    def clean(self, pcm16: bytes) -> bytes:
        """`pcm16` cleaned: as many samples as it holds, `delay` samples late."""
        samples = np.frombuffer(pcm16, dtype=np.int16).astype(np.float64) / 32768.0
        self._pending = np.concatenate([self._pending, samples])
        hops = len(self._pending) // self.hop
        made = [self._step(self._pending[i * self.hop : (i + 1) * self.hop]) for i in range(hops)]
        self._pending = self._pending[hops * self.hop :]
        self._output = np.concatenate([self._output, *made])
        out, self._output = self._output[: samples.size], self._output[samples.size :]
        return np.clip(np.round(out * 32768.0), -32768, 32767).astype(np.int16).tobytes()

    def _step(self, hop: Floats) -> Floats:
        """One hop of new audio in, one hop of cleaned audio out."""
        self._input = np.concatenate([self._input[self.hop :], hop])
        spectrum = np.fft.rfft(self._input * self._window)
        power = spectrum.real**2 + spectrum.imag**2
        noise = self._noise(power)
        posterior = power / noise
        prior = SNR_MEMORY * self._cleaned / noise + (1 - SNR_MEMORY) * np.maximum(posterior - 1, 0)
        gain = np.maximum(_smoothed_over_bins(prior / (1 + prior)), self._floor)
        self._cleaned = gain * gain * power
        frame = np.fft.irfft(gain * spectrum, n=self.size) * self._window
        self._overlap += frame
        out = self._overlap[: self.hop].copy()
        self._overlap = np.concatenate([self._overlap[self.hop :], np.zeros(self.hop)])
        return out

    def _noise(self, power: Floats) -> Floats:
        """The noise's power at each frequency, by minimum statistics, with `power` heard."""
        if self._smoothed is None:
            self._smoothed = power.copy()
        else:
            ratio = self._smoothed / self._noise_power
            weight = np.maximum(POWER_SMOOTHING / (1 + (ratio - 1) ** 2), MIN_SMOOTHING)
            self._smoothed = weight * self._smoothed + (1 - weight) * power
        self._running = np.minimum(self._running, self._smoothed)
        lowest = self._running if self._lowest is None else np.minimum(self._lowest, self._running)
        self._steps += 1
        if self._steps >= self._part:
            self._minima.append(self._running)
            self._lowest = np.min(np.stack(list(self._minima)), axis=0)
            self._running = np.full_like(self._running, np.inf)
            self._steps = 0
        self._noise_power = np.maximum(NOISE_BIAS * lowest, _TINY)
        return self._noise_power


def _smoothed_over_bins(gain: Floats) -> Floats:
    """`gain` averaged with its neighbours' (`_GAIN_TAPS`), the edges with themselves."""
    padded = np.concatenate([gain[:1], gain, gain[-1:]])
    left, middle, right = _GAIN_TAPS
    return left * padded[:-2] + middle * padded[1:-1] + right * padded[2:]
