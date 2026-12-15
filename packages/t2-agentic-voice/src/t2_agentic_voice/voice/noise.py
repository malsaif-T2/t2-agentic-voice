"""A call's noisy-room steps (plan 017; core/settings/noise.py), as voice/pipeline.py builds them
from the call's `noise` group:

- `near_tap`: under `nearfield`, the call's Nearfield (voice/noise_near.py's `NearTap`, D-161),
  shared by its step and its speech detector; none otherwise.
- `noise_detector`: the call's speech detector wrapped (voice/noise_vad.py's `RoomDetector`) by
  the level gate, the cleaner on its audio alone, the call's Nearfield and the strict detector's
  values, as the switches say; the detector itself, the same object, with all four off.
- `noise_steps`: the steps after the caller's tap, in order: under `cleaner = "all"`,
  `CleanerStep`, which cleans all the audio the call hears (the detector, Smart Turn and
  speech-to-text); then, with a Nearfield, `NearfieldStep`, through which they all hear
  Nearfield's output. The tap stays before them, so a recorded call keeps the browser's audio and
  can be replayed through every arm (voice/noise_replay.py).
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Final, NamedTuple

from pipecat.audio.vad.vad_analyzer import VADAnalyzer
from pipecat.frames.frames import Frame, InputAudioRawFrame, SystemFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from t2_agentic_voice.core.events import NearfieldStopReason
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.turns import TurnSettings
from t2_agentic_voice.voice.noise_clean import SteadyNoiseCleaner
from t2_agentic_voice.voice.noise_near import NEARFIELD_RATE, NearTap
from t2_agentic_voice.voice.noise_vad import RoomDetector

log = get_logger(__name__)

# What the call is told when its Nearfield stops: why, how long the piece waited (ms), and after
# how much more of the caller's audio it tries again (s; None: never, for the rest of the call).
NearfieldStops = Callable[[NearfieldStopReason, int | None, int | None], None]
# What the call is told when its Nearfield is back after a pause: the pause's audio (ms).
NearfieldResumes = Callable[[int], None]

# Nearfield falling behind (D-161, amended 2026-12-15). The audio waiting for Nearfield's thread is
# filtered all at once when its turn comes: the model takes a backlog about five times as fast as
# it is spoken, so a pause of the server costs a moment's lateness, no word and no restart. Only
# a piece that has waited more than `NEARFIELD_BEHIND_S` passes as it came (as late as the model's
# output), and so does every piece after it until one has waited less than `NEARFIELD_ON_TIME_S`,
# where Nearfield starts again, afresh: a catch-up, which costs speech-to-text words, so the call
# is never more than about `NEARFIELD_BEHIND_S` late for it. When more than
# `NEARFIELD_GIVE_UP_S` of the last `NEARFIELD_GIVE_UP_WINDOW_S` of the caller's audio had to pass
# so, the server cannot keep up for now: Nearfield pauses, the audio passing as it came (as late,
# the model not run), and tries again afresh after `NEARFIELD_PAUSE_S` of the caller's audio, each
# later pause of the call twice as long as the one before, at most `NEARFIELD_PAUSE_MAX_S`. Every
# number is in seconds of the caller's audio, so the rule holds on any server.
NEARFIELD_BEHIND_S: Final = 0.5
NEARFIELD_ON_TIME_S: Final = 0.1
NEARFIELD_GIVE_UP_S: Final = 2.0
NEARFIELD_GIVE_UP_WINDOW_S: Final = 10.0
NEARFIELD_PAUSE_S: Final = 10.0
NEARFIELD_PAUSE_MAX_S: Final = 160.0


def near_tap(noise: NoiseSettings, *, call_id: str | None = None) -> NearTap | None:
    """The call's Nearfield under `noise.nearfield` (its log naming `call_id`); else none."""
    return NearTap(call_id=call_id) if noise.nearfield else None


def noise_detector(
    detector: VADAnalyzer,
    noise: NoiseSettings,
    turns: TurnSettings,
    *,
    call_id: str | None = None,
    near: NearTap | None = None,
) -> VADAnalyzer:
    """The call's speech detector for its `noise` switches and `turns` settings, hearing the
    call's Nearfield `near` under `nearfield`; its summary at the call's end names `call_id`
    when given."""
    wrapped = noise.gate or noise.cleaner == "detector" or noise.nearfield or noise.strict_detector
    if not wrapped:
        return detector
    return RoomDetector(detector, noise, turns, call_id=call_id, near=near)


def noise_steps(
    noise: NoiseSettings,
    near: NearTap | None = None,
    *,
    stopped: NearfieldStops | None = None,
    resumed: NearfieldResumes | None = None,
) -> list[FrameProcessor]:
    """The steps after the caller's tap, in order: the cleaner's when `noise.cleaner` is `all`,
    then Nearfield's when the call has one (`near`), telling `stopped` should it stop or pause
    and `resumed` once it is back."""
    steps: list[FrameProcessor] = [CleanerStep()] if noise.cleaner == "all" else []
    if near is not None:
        steps.append(NearfieldStep(near, stopped=stopped, resumed=resumed))
    return steps


class CleanerStep(FrameProcessor):
    """After the caller's tap: each piece of the caller's audio cleaned in place, as Pipecat's
    own input filters do it, its rate, channels, length and every other field kept; every other
    frame passed on as it came. Audio of more than one channel passes as it is, logged once."""

    def __init__(self) -> None:
        super().__init__(name="t2v-noise-cleaner")
        self._cleaner: SteadyNoiseCleaner | None = None
        self._told = False

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, InputAudioRawFrame) and direction == FrameDirection.DOWNSTREAM:
            self._clean(frame)
        await self.push_frame(frame, direction)

    def _clean(self, frame: InputAudioRawFrame) -> None:
        if frame.num_channels != 1:
            if not self._told:
                self._told = True
                log.warning("noise_cleaner_passed", channels=frame.num_channels)
            return
        if self._cleaner is None or self._cleaner.sample_rate != frame.sample_rate:
            self._cleaner = SteadyNoiseCleaner(frame.sample_rate)
        frame.audio = self._cleaner.clean(frame.audio)


class _Piece(NamedTuple):
    """Nearfield's work on one piece of the caller's audio: what the call hears, the audio the
    detector pairs with it, how long the piece waited for the thread (s), whether the model
    filtered it (else it passed as it came, as late: a catch-up or a pause), and where it ends in
    the caller's audio the thread took (s)."""

    audio: bytes
    original: bytes
    waited: float
    filtered: bool
    at: float


@dataclass
class _Leaving:
    """A frame on its way out of `NearfieldStep`, in its turn: Nearfield's work on it (`job`,
    for the caller's audio it takes), when it came (`time.perf_counter`, finer than the loop's
    clock on Windows), and whether the audio it goes with is kept for the detector (`kept`)."""

    frame: Frame
    job: asyncio.Future[_Piece] | None = None
    came: float = 0.0
    kept: bool = False


class NearfieldStep(FrameProcessor):
    """After the caller's tap (and the cleaner's step): each piece of the caller's audio filtered
    by the call's Nearfield (`tap`, D-161) on a thread of the step's own, and its audio replaced
    in place by Nearfield's output (as long, and 48 ms late), every other field kept.

    The call never waits on the model: a piece is handed to the thread as it comes and the next
    one taken at once, and the frames leave in the order they came, a frame other than audio
    after the audio before it (a system frame at once, as Pipecat has them). The pieces waiting
    when the thread is free are filtered at once, in one run of the model. When Nearfield falls
    too far behind, it catches up (`NEARFIELD_BEHIND_S`, the rule's numbers beside it): the pieces
    waiting pass as they came, as late, and Nearfield starts again afresh, logged once the
    catch-up ends as `noise_nearfield_caught_up` (how long its first piece waited, how much audio
    passed). More than `NEARFIELD_GIVE_UP_S` of the caller's audio passed so within the last
    `NEARFIELD_GIVE_UP_WINDOW_S` of it pauses Nearfield (`NEARFIELD_PAUSE_S`): the pieces pass as
    they came, as late, the model not run, and it starts again afresh after the pause; logged as
    `noise_nearfield_stopped` with `back_in_s`, then `noise_nearfield_resumed`, and told to
    `stopped` and `resumed` (the call's `NearfieldStopped` and `NearfieldResumed` events, which
    the test console and Agent Lab flag). A model that cannot be made stops it for the rest of
    the call (`stopped`), and every piece goes on as it came; so do the pieces that come while
    the model is being made, at the call's first audio. At the call's end the step logs
    `noise_nearfield_waited`: the pieces Nearfield filtered, the longest any waited for the
    thread and to be let go, its catch-ups and the audio they passed, its pauses and their audio,
    and whether it stopped.

    The tap decides at the first piece whether Nearfield can run (16 kHz, one channel, the extra
    installed); when it cannot, every frame passes as it came. When it can, the tap keeps, for
    each piece let go, the audio the detector is to pair with it: the audio as it came, as late
    as Nearfield's output for a filtered piece, the piece itself for one let go as it came (a
    piece of another rate or more channels is let go so too)."""

    def __init__(
        self,
        tap: NearTap,
        *,
        stopped: NearfieldStops | None = None,
        resumed: NearfieldResumes | None = None,
    ) -> None:
        super().__init__(name="t2v-nearfield")
        self.tap = tap
        self._stopped, self._resumed = stopped, resumed
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="t2v-nearfield")
        self._making: asyncio.Future[object] | None = None
        self._leaving: asyncio.Queue[_Leaving] = asyncio.Queue()
        self._waiting = 0  # frames handed to the sender, not let go yet
        self._sender: asyncio.Task[None] | None = None
        # Whether Nearfield stopped for the call (its model was not made); its pauses so far.
        self.stopped, self.pauses = False, 0
        # The pieces handed to the thread and not taken yet (its audio, when it came); on the
        # thread, those it took and did not give back yet.
        self._handed: deque[tuple[bytes, float]] = deque()
        self._done: deque[_Piece] = deque()
        self._catching_up = False  # on the thread: the pieces pass as they came
        # On the thread: the caller's audio it took (s), and up to where a pause runs (s of it).
        self._taken, self._pause_ends = 0.0, 0.0
        self._paused: float | None = None  # on the loop: the audio passed in the pause (s)
        self._paused_all = 0.0
        self._heard = 0.0  # the caller's audio let go through Nearfield's thread (s)
        # The pieces passed as they came within the window: where each ended (s of audio), how long.
        self._passed_lately: deque[tuple[float, float]] = deque()
        self._lately = 0.0  # their sum (s)
        self._passing: float | None = None  # on the loop: the wait that began the catch-up
        self._passed = 0.0  # the audio passed in that catch-up (s)
        self._pieces, self._catch_ups, self._passed_all = 0, 0, 0.0
        self._longest, self._queued = 0.0, 0.0  # the longest waits: to be let go, for the thread

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        audio = isinstance(frame, InputAudioRawFrame)
        if direction != FrameDirection.DOWNSTREAM or (isinstance(frame, SystemFrame) and not audio):
            await self.push_frame(frame, direction)
            return
        leaving = self._filtered(frame) if isinstance(frame, InputAudioRawFrame) else None
        leaving = leaving or _Leaving(frame)
        if leaving.job is None and self._waiting == 0:
            await self._let_go(leaving)
            return
        if self._sender is None:
            self._sender = self.create_task(self._send(), name="t2v-nearfield-sender")
        self._waiting += 1
        self._leaving.put_nowait(leaving)

    def _filtered(self, frame: InputAudioRawFrame) -> _Leaving | None:
        """The piece on its way out: handed to the thread when Nearfield runs and its model is
        made (the making begun at the first piece); None when Nearfield does not run."""
        if not self.tap.start(frame.sample_rate, frame.num_channels):
            return None
        if frame.sample_rate != NEARFIELD_RATE or frame.num_channels != 1:
            return _Leaving(frame, kept=True)
        loop = asyncio.get_running_loop()
        if self._making is None:
            self._making = loop.run_in_executor(self._thread, self.tap.make)
        making = self._making
        if making.done() and not making.cancelled() and making.exception() is not None:
            self._stop("model", None)
        if self.stopped or not self.tap.made:
            return _Leaving(frame, kept=True)
        came = time.perf_counter()
        self._handed.append((frame.audio, came))
        job = loop.run_in_executor(self._thread, self._take)
        return _Leaving(frame, job, came, kept=True)

    def _take(self) -> _Piece:
        """On the thread, once for each piece handed to it: the next piece, of those taken."""
        if not self._done:
            self._done.extend(self._took())
        return self._done.popleft()

    def _took(self) -> list[_Piece]:
        """On the thread: every piece waiting filtered at once; or the next one passed as it came,
        when Nearfield catches up (`NEARFIELD_BEHIND_S`) or pauses (`NEARFIELD_PAUSE_S`)."""
        pcm16, came = self._handed.popleft()
        now = time.perf_counter()
        waited = now - came
        self._taken += len(pcm16) / (2 * NEARFIELD_RATE)
        paused = self._taken <= self._pause_ends
        if not paused:
            late = NEARFIELD_ON_TIME_S if self._catching_up else NEARFIELD_BEHIND_S
            self._catching_up = waited > late
        if paused or self._catching_up:
            return [_Piece(*self.tap.pass_on(pcm16), waited, filtered=False, at=self._taken)]
        taken = [(pcm16, waited, self._taken)]
        while self._handed:
            pcm16, came = self._handed.popleft()
            self._taken += len(pcm16) / (2 * NEARFIELD_RATE)
            taken.append((pcm16, now - came, self._taken))
        audio, original = self.tap.filter(b"".join(piece for piece, _, _ in taken))
        done, start = [], 0
        for piece, waited, at in taken:
            end = start + len(piece)
            done.append(_Piece(audio[start:end], original[start:end], waited, filtered=True, at=at))
            start = end
        return done

    async def _send(self) -> None:
        """Lets the frames handed to it go, in their turn, each piece once Nearfield is done."""
        while True:
            leaving = await self._leaving.get()
            await self._let_go(leaving)
            self._waiting -= 1

    async def _let_go(self, leaving: _Leaving) -> None:
        frame, job = leaving.frame, leaving.job
        if job is not None and not self.stopped and isinstance(frame, InputAudioRawFrame):
            piece = await job
            self._longest = max(self._longest, time.perf_counter() - leaving.came)
            self._queued = max(self._queued, piece.waited)
            self._counted(piece, len(frame.audio) / (2 * NEARFIELD_RATE))
            frame.audio = piece.audio
            self.tap.keep(piece.original)
        elif leaving.kept and isinstance(frame, InputAudioRawFrame):
            if job is not None:
                job.cancel()  # Nearfield stopped: one not begun is never run
            self.tap.keep(frame.audio)
        await self.push_frame(frame, FrameDirection.DOWNSTREAM)

    def _counted(self, piece: _Piece, seconds: float) -> None:
        """A piece let go, counted: a catch-up begun or ended, a pause's piece, Nearfield back
        after a pause, or paused when too much of the caller's audio passed as it came lately
        (`NEARFIELD_GIVE_UP_S`)."""
        self._heard += seconds
        while self._passed_lately and self._passed_lately[0][0] <= (
            self._heard - NEARFIELD_GIVE_UP_WINDOW_S
        ):
            self._lately -= self._passed_lately.popleft()[1]
        if self._paused is not None and piece.at <= self._pause_ends:  # taken before it ended
            if piece.filtered:
                self._pieces += 1  # taken before the pause began
            else:
                self._paused += seconds
                self._paused_all += seconds
            return
        if piece.filtered:
            self._pieces += 1
            if self._paused is not None:
                paused_ms = round(self._paused * 1000)
                log.info("noise_nearfield_resumed", call_id=self.tap.call_id, paused_ms=paused_ms)
                self._paused = None
                if self._resumed is not None:
                    self._resumed(paused_ms)
            if self._passing is not None:
                log.info(
                    "noise_nearfield_caught_up",
                    call_id=self.tap.call_id,
                    waited_ms=round(self._passing * 1000),
                    passed_ms=round(self._passed * 1000),
                )
                self._passing = None
            return
        if self._passing is None:
            self._passing, self._passed, self._catch_ups = piece.waited, 0.0, self._catch_ups + 1
        self._passed += seconds
        self._passed_all += seconds
        self._passed_lately.append((self._heard, seconds))
        self._lately += seconds
        if self._lately > NEARFIELD_GIVE_UP_S + 1e-9:
            self._pause(piece.waited)

    def _pause(self, late: float) -> None:
        """Nearfield paused for the next `NEARFIELD_PAUSE_S` (twice as long each time) of the
        caller's audio the thread takes, the window's count begun again."""
        pause = min(NEARFIELD_PAUSE_S * 2**self.pauses, NEARFIELD_PAUSE_MAX_S)
        self.pauses += 1
        self._pause_ends = self._taken + pause  # the thread's count: the pieces taken are in it
        self._paused, self._passing = 0.0, None
        self._passed_lately.clear()
        self._lately = 0.0
        self._told("behind", late, round(pause))

    def _stop(self, reason: NearfieldStopReason, late: float | None) -> None:
        if not self.stopped:
            self.stopped = True
            self._told(reason, late, None)

    def _told(self, reason: NearfieldStopReason, late: float | None, back_in_s: int | None) -> None:
        late_ms = None if late is None else round(late * 1000)
        log.warning(
            "noise_nearfield_stopped",
            call_id=self.tap.call_id,
            reason=reason,
            late_ms=late_ms,
            back_in_s=back_in_s,
        )
        if self._stopped is not None:
            self._stopped(reason, late_ms, back_in_s)

    async def cleanup(self) -> None:
        """Pipecat's cleanup, then the step's sender stopped and its thread let go (a piece in
        hand finishes), and what Nearfield's pieces waited logged."""
        await super().cleanup()  # type: ignore[no-untyped-call]  # Pipecat 1.15.0's, unannotated
        if self._sender is not None:
            await self.cancel_task(self._sender)
        self._thread.shutdown(wait=False, cancel_futures=True)
        if self.tap.running:
            log.info(
                "noise_nearfield_waited",
                call_id=self.tap.call_id,
                pieces=self._pieces,
                longest_ms=round(self._longest * 1000),
                queued_ms=round(self._queued * 1000),
                catch_ups=self._catch_ups,
                passed_ms=round(self._passed_all * 1000),
                pauses=self.pauses,
                paused_ms=round(self._paused_all * 1000),
                stopped=self.stopped,
            )
