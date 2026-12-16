"""`poe eot --second-look` (plan 018's registered measurement; eot_look.py, eot_look_score.py):
each look judged by where its pause lay (a paused request's mark, the rest of a golden clip, or
a recorded call's next turn within the live keep rule's 2 s), the run's numbers (the silence
limit's close as the run measured it, how much sooner each early end came, the model's times);
and a run through a fake `pause_looks` and fake providers over made-up paused requests, another
golden kind and a generated recorded call (never `var/`), its lines, its summary and its
refusals."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Iterable
from pathlib import Path
from typing import Any

import pytest
from ole5_voice.evals import eot
from ole5_voice.evals.audio import write_wav
from ole5_voice.evals.eot_look import SUMMARY_FILE, LookCard, LookedLine
from ole5_voice.evals.eot_look_score import judge_clip, summary
from t2_agentic_voice.evals import FunctionLLM, LookedClip, LookedPause, LookedTurn, ModelAsk
from t2_agentic_voice.ports import AudioClip

from tests.ole5_voice.evals.eot_support import golden_set, parts_of, paused
from tests.ole5_voice.evals.run_support import World, make_world
from tests.t2_agentic_voice.fakes import FakeSpeechToText


def _turn(turn: int, speech: float, stop: float, end: float, words: str = "w") -> LookedTurn:
    return LookedTurn(turn_id=turn, speech_ms=speech, stop_ms=stop, end_ms=end, words=words)


def _look(
    stop: float, *, ended: bool, way: str = "list", turn: int = 0, went_on: bool = False
) -> LookedPause:
    """A look at `stop`: ended 1220 ms after it, or kept waiting, its turn then closed by the
    silence 3020 ms after it, or going on past it (`went_on`)."""
    return LookedPause.model_validate(
        {
            "turn_id": turn,
            "stop_ms": stop,
            "due_ms": stop + 1200,
            "words_ms": stop + 1200,
            "words": "made-up",
            "way": way,
            "ended_ms": stop + 1210 if ended else None,
            "closed_ms": stop + 1220 if ended else None if went_on else stop + 3020,
        }
    )


def test_a_paused_requests_look_is_judged_by_its_mark() -> None:
    """Before the mark (less the 300 ms tolerance) a look that ended the turn is a cut; at the
    mark it is an early end; one that kept waiting is kept, rightly when mid-sentence."""
    cut = LookedClip(
        turns=(_turn(0, 100, 800, 2020),), unfinished_ms=(800,), looks=(_look(800, ended=True),)
    )
    (judged,) = judge_clip(cut, source="paused", name="p", kind="paused_request", true_end_ms=2000)
    assert (judged.mid, judged.ended, judged.verdict, judged.close_ms) == (True, True, "cut", 1220)
    early = LookedClip(
        turns=(_turn(0, 100, 1900, 3120),), unfinished_ms=(), looks=(_look(1900, ended=True),)
    )
    (judged,) = judge_clip(
        early, source="paused", name="p", kind="paused_request", true_end_ms=2000
    )
    assert judged.verdict == "early"
    kept = LookedClip(
        turns=(_turn(0, 100, 1900, 4920),),
        unfinished_ms=(),
        looks=(_look(800, ended=False, went_on=True),),
    )
    (judged,) = judge_clip(kept, source="paused", name="p", kind="paused_request", true_end_ms=2000)
    assert (judged.verdict, judged.close_ms) == ("kept_mid", None)


def test_another_golden_clips_look_is_mid_sentence_when_any_speech_follows_it() -> None:
    went_on = LookedClip(
        turns=(_turn(0, 100, 500, 1720), _turn(1, 2500, 3000, 3700, "the rest")),
        unfinished_ms=(500,),
        looks=(_look(500, ended=True),),
    )
    (judged,) = judge_clip(went_on, source="secondary", name="s", kind="request")
    assert (judged.verdict, judged.gap_ms, judged.next_words) == ("cut", 2000, "the rest")
    alone = LookedClip(
        turns=(_turn(0, 100, 500, 1720),), unfinished_ms=(), looks=(_look(500, ended=True),)
    )
    (judged,) = judge_clip(alone, source="secondary", name="s", kind="request")
    assert (judged.verdict, judged.gap_ms) == ("early", None)


@pytest.mark.parametrize(("next_speech", "verdict"), [(3000.0, "cut"), (4000.0, "early")])
def test_a_recorded_calls_look_is_a_cut_when_the_caller_speaks_within_2_s_of_its_close(
    next_speech: float, verdict: str
) -> None:
    """The look closes the turn at 1220 ms; the next turn's speech at 3000 ms is 1780 ms later
    (a cut, the live keep rule's), at 4000 ms 2780 ms later (a new turn: the early end stands)."""
    clip = LookedClip(
        turns=(_turn(0, 0, 0, 1220), _turn(1, next_speech, next_speech + 500, next_speech + 900)),
        unfinished_ms=(0,),
        looks=(_look(0, ended=True),),
    )
    (judged,) = judge_clip(clip, source="call", name="c", kind="call")
    assert judged.verdict == verdict


def test_a_recorded_calls_look_that_kept_waiting_is_mid_sentence_when_its_turn_went_on() -> None:
    clip = LookedClip(
        turns=(_turn(0, 0, 2500, 3200),),
        unfinished_ms=(1000,),
        looks=(_look(1000, ended=False, went_on=True),),
    )
    (judged,) = judge_clip(clip, source="call", name="c", kind="call")
    assert judged.verdict == "kept_mid"


def test_the_summary_measures_the_silence_limit_and_how_much_sooner_each_early_end_came() -> None:
    clip = LookedClip(
        turns=(_turn(0, 0, 500, 1720), _turn(1, 5000, 5500, 8520)),
        unfinished_ms=(500, 5500),
        looks=(
            _look(500, ended=True, way="model"),
            _look(5500, ended=False, turn=1, way="list_open"),
        ),
    )
    judged = judge_clip(clip, source="secondary", name="s", kind="request")
    asks = [ModelAsk(words="made-up", outcome="complete", ms=300.0)]
    numbers = summary(
        judged,
        clips={"secondary": 1},
        turns=2,
        unfinished=2,
        stop_ms=3000.0,
        asks=asks,
        stt_requests=4,
        stt_billed_s=12.34,
    )
    assert numbers.looks == {"secondary": {"cut": 1, "kept": 1}}
    assert numbers.ways == {"cut": {"model": 1}, "kept": {"list_open": 1}}
    assert (numbers.fallback_ms, numbers.fallback.n) == (3020.0, 1)
    assert numbers.sooner.n == 0 and numbers.model.median_ms == 300.0
    assert (numbers.model_outcomes, numbers.stt_requests, numbers.stt_billed_s) == (
        {"complete": 1},
        4,
        12.3,
    )
    no_wait = summary(
        judge_clip(
            LookedClip(
                turns=(_turn(0, 0, 500, 1720),), unfinished_ms=(), looks=(_look(500, ended=True),)
            ),
            source="secondary",
            name="s",
            kind="request",
        ),
        clips={"secondary": 1},
        turns=1,
        unfinished=1,
        stop_ms=3000.0,
        asks=(),
        stt_requests=0,
        stt_billed_s=0.0,
    )
    assert (no_wait.fallback_ms, no_wait.sooner.median_ms) == (3000.0, 1780.0)


class FakeLooks:
    """Stands in for `evals.pause_looks`: each clip's call from a script, keeping the clips, what
    it was asked and what it spent."""

    def __init__(self, script: list[LookedClip]) -> None:
        self.script = script
        self.clips: list[tuple[AudioClip, str]] = []
        self.asked: dict[str, Any] = {}
        self.closed = False

    async def __call__(
        self, clips: Iterable[tuple[AudioClip, str]], **asked: Any
    ) -> AsyncIterator[LookedClip]:
        self.clips, self.asked = list(clips), asked
        self.loop = asyncio.get_running_loop()
        spent = asked["spent"]
        spent.requests, spent.billed_s = 3, 4.5
        spent.asks.append(ModelAsk(words="made-up", outcome="open", ms=250.0))
        try:
            for call in self.script:
                yield call
        finally:
            self.closed = True


class Built:
    """Stands in for the run's providers: a fake speech-to-text and chat model, each closed."""

    def __init__(self) -> None:
        self.stt, self.chat = FakeSpeechToText(), FunctionLLM(lambda r: ())

    def __call__(self, settings: object) -> tuple[FakeSpeechToText, FunctionLLM]:
        return self.stt, self.chat


class LoopBound(FakeSpeechToText):
    """A speech-to-text whose client, as httpx's, closes only in the loop it was used in."""

    def __init__(self, looks: FakeLooks) -> None:
        super().__init__()
        self.looks = looks

    async def aclose(self) -> None:
        assert asyncio.get_running_loop() is self.looks.loop, "closed in another loop"
        await super().aclose()


def _recorded(root: Path) -> Path:
    calls = root / "calls"
    folder = calls / "CallA"
    folder.mkdir(parents=True)
    (folder / "caller.wav").write_bytes(write_wav(b"\x01\x00" * 16_000))
    lines = [
        {"t": 0.0, "event": "start"},
        {"t": 0.5, "event": "heard", "turn_id": 0, "text": "made-up words"},
        {"t": 1.0, "event": "ended", "reason": "caller_left"},
    ]
    (folder / "timeline.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), "utf-8")
    (calls / "not-a-call").mkdir()
    return calls


def _argv(world: World, *extra: str) -> list[str]:
    out = world.main / "var" / "runs" / "l1"
    return [
        "--second-look",
        "--split",
        "dev",
        "--out",
        str(out),
        "--note",
        "L1",
        "--audio",
        f"owner={world.audio}",
        *extra,
    ]


def _world(tmp_path: Path) -> tuple[World, Any]:
    world = make_world(tmp_path)
    found = (
        paused(world, "p1", end_ms=1500),
        paused(world, "r1", kind="request", language="english", seconds=1.0),
    )
    return world, parts_of(world, golden_set(*found))


def test_a_run_feeds_each_clip_and_writes_its_looks_and_numbers(tmp_path: Path) -> None:
    world, parts = _world(tmp_path)
    calls = _recorded(tmp_path)
    one = LookedClip(
        turns=(_turn(0, 100, 1500, 2720),), unfinished_ms=(1500,), looks=(_look(1500, ended=True),)
    )
    none = LookedClip(turns=(), unfinished_ms=(), looks=())
    fake, built = FakeLooks([one, none, one]), Built()
    argv = _argv(world, "--secondary", "--calls", str(calls))
    assert eot.main(argv, parts=parts, looks=fake, built=built) == 0
    out = world.main / "var" / "runs" / "l1"
    lines = [
        LookedLine.model_validate_json(x)
        for x in (out / "looks.jsonl").read_text("utf-8").splitlines()
    ]
    assert [(x.source, x.clip, x.tag, x.true_end_ms) for x in lines] == [
        ("paused", "p1-laptop", "ar-SA", 1500.0),
        ("secondary", "r1-laptop", "en", None),
        ("call", "CallA", "en", None),
    ]
    assert [x.judged[0].verdict for x in (lines[0], lines[2])] == ["early", "early"]
    card = LookCard.model_validate_json((out / SUMMARY_FILE).read_bytes())
    assert card.run.complete and card.summary.clips == {"paused": 1, "secondary": 1, "call": 1}
    assert (
        card.run.settings["turns.second_look"] == "true" and card.run.settings["run.calls"] == "1"
    )
    assert card.summary.looks == {"call": {"early": 1}, "paused": {"early": 1}}
    assert [len(clip.pcm16) for clip, _ in fake.clips] == [64_000, 32_000, 32_000]
    assert (fake.asked["lead_s"], fake.asked["tail_s"]) == (1.0, 4.5) and fake.closed
    assert (card.summary.stt_requests, card.summary.model.median_ms) == (3, 250.0)
    assert built.stt.closed


def test_the_providers_close_in_the_loop_that_used_them_and_the_numbers_are_written(
    tmp_path: Path,
) -> None:
    """The first real run closed its providers in a second event loop, which raised after the
    last clip and lost its summary."""
    world, parts = _world(tmp_path)
    fake, built = FakeLooks([]), Built()
    built.stt = LoopBound(fake)
    assert eot.main(_argv(world), parts=parts, looks=fake, built=built) == 1
    out = world.main / "var" / "runs" / "l1"
    card = LookCard.model_validate_json((out / SUMMARY_FILE).read_bytes())
    assert not card.run.complete and built.stt.closed


def test_the_second_look_is_its_own_arm(tmp_path: Path) -> None:
    world, parts = _world(tmp_path)
    for argv in (
        [*_argv(world), "--answerer", "pipeline"],
        ["--answerer", "pipeline", "--split", "dev", "--out", "x", "--note", "n", "--calls", "c"],
    ):
        with pytest.raises(SystemExit) as exited:
            eot.main(argv, parts=parts, looks=FakeLooks([]), built=Built())
        assert exited.value.code == 2


def test_a_run_refuses_a_dirty_tree_before_any_clip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    world, parts = _world(tmp_path)
    world.git.dirty = True
    fake = FakeLooks([])
    assert eot.main(_argv(world), parts=parts, looks=fake, built=Built()) == 2
    assert "the worktree has changes" in capsys.readouterr().out and fake.clips == []
