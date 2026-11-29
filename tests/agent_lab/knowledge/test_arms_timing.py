"""K2's timing modes and K3's rates (agent_lab/knowledge/arms_timing.py, arms_times.py and
arms_load.py, plan 013's K2 and K3), on the made-up set with fake embedders, a clock that a wait
moves and fake starts of the local model: nothing is sent, no var/ is read, no model is loaded.

A dev run with no part named makes every part in order: the set indexed (K3's table), the arms'
pass, the keep rule on the warm runs' times, the idle waits (70 s ten times, then 6 minutes five
times), the pass while the load document indexes (a call live for the local embedder, the
indexing stopped at the pass's end) and five fresh starts of the local model; a part runs alone
(`--only`). Each part on its own: the warm runs leave each run's first search on each arm out;
each idle wait is followed by one search on each embedder's hybrid arm, the local one first; a
pass while indexing says which searches overlapped it and where the indexing stood; the kept
arm's p95 past 400 ms there is told as a miss; a start that fails is counted; a start's steps
are timed apart, and one that fails writes nothing; K3's rates by type and embedder."""

from __future__ import annotations

import asyncio
import json
import sys
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import pytest
from agent_lab.knowledge import arms_load
from agent_lab.knowledge.arms_args import SET_PATH
from agent_lab.knowledge.arms_pass import ARMS
from agent_lab.knowledge.arms_set import chunked, indexed
from agent_lab.knowledge.arms_times import indexing_lines, rate_lines
from agent_lab.knowledge.arms_timing import (
    IDLE,
    LOAD_FILE,
    RUNS,
    Searching,
    Timed,
    WhileIndexing,
    after_idle,
    spawned,
    started,
    warm_runs,
    while_indexing,
)
from agent_lab.knowledge.embed import Embedder, FakeEmbedder
from agent_lab.knowledge.eval_set import EvalSet, load_set
from agent_lab.knowledge.index import KnowledgeIndex
from agent_lab.knowledge.normalize import for_keywords
from agent_lab.knowledge.parse import parse

from tests.agent_lab.knowledge.arms_fakes import STARTED, Failing, Local
from tests.agent_lab.knowledge.arms_support import Rig

IDLE_WAITS: Final = [idle_s for idle_s, times in IDLE for _ in range(times)]
SECTIONS: Final = (
    "## K2: the warm runs",
    "## K2: the first search after an idle wait",
    "## K2: a pass while the 100-page document indexes",
    "## K2: the local model's load, in fresh processes",
    "## K3: the indexing rate, by type and embedder",
)


def test_a_dev_run_makes_every_part_in_order_and_the_keep_rule_reads_the_warm_runs(
    tmp_path: Path,
) -> None:
    rig = Rig(tmp_path)
    assert rig.run() == 0
    report = rig.report()
    at = [report.index(section) for section in ("## The keep rule", *SECTIONS)]
    assert at == sorted(at)
    assert "K2's warm runs (below): each arm's p50 and p95 over its three runs" in report
    assert [w for w in rig.waited if w in (70.0, 360.0)] == IDLE_WAITS
    argv = [sys.executable, "-m", "agent_lab.knowledge.arms_load", "--models", str(rig.models)]
    assert rig.spawned == [argv] * 5
    assert "| Median | 0.500 | 1.250 | 0.750 | 0.125 | 1.500 | 22.000 | 2.397 |" in report
    assert "- `local`'s indexing at its pass's end: still under way." in report
    (local,) = rig.locals
    assert local.lives[-1] is True and set(local.lives[:-1]) == {False}  # live while it indexed
    assert "| all | local | 2 | " in report and "| all | t2 | 2 | " in report


@pytest.mark.parametrize(
    ("part", "shown"),
    [("load", SECTIONS[3]), ("rate", SECTIONS[4]), ("idle", SECTIONS[1])],
)
def test_a_part_runs_alone(tmp_path: Path, part: str, shown: str) -> None:
    rig = Rig(tmp_path)
    base: list[Path | None] = []

    def read(env_file: Path | None) -> str:
        base.append(env_file)
        return "https://made-up.example/text_embed/v1"

    assert rig.run("--only", part, base_url=read) == 0
    report = rig.report()
    assert "# K2 and K3, the documents' search's times" in report and shown in report
    assert "## The keep rule" not in report
    assert [s for s in SECTIONS if s in report] == [shown] + ([SECTIONS[4]] * (part == "idle"))
    if part == "load":  # nothing indexed: no model in the run's own process, no T2
        assert rig.locals == [] and base == [] and len(rig.spawned) == 5
    else:
        assert rig.spawned == []


def _searching(tmp_path: Path, embedders: dict[str, Embedder]) -> tuple[Searching, EvalSet]:
    """The made-up set indexed on `embedders`, searched by every arm whose embedder is there,
    on a clock that moves 1 ms each time it is read."""
    rig = Rig(tmp_path)
    eval_set = load_set(rig.tree.top / SET_PATH)
    ticks = [0.0]

    def clock() -> float:
        ticks[0] += 0.001
        return ticks[0]

    async def made() -> KnowledgeIndex:
        index = await KnowledgeIndex.open(tmp_path / "index", normalizer=for_keywords)
        await indexed(index, eval_set, chunked(eval_set), embedders)
        return index

    index = asyncio.run(made())
    arms = tuple(arm for arm in ARMS if arm.embedder is None or arm.embedder in embedders)
    groups = tuple(group.id for group in eval_set.groups)
    return Searching(index, arms, embedders, groups, clock), eval_set


def test_the_warm_runs_leave_each_runs_first_search_on_each_arm_out(tmp_path: Path) -> None:
    t2 = FakeEmbedder(name="t2", dimension=16)
    searching, _ = _searching(tmp_path, {"t2": t2})
    texts = ["cabin bag", "cafe hours"]
    t2.asked.clear()
    runs = asyncio.run(warm_runs(searching, texts))
    assert len(runs) == RUNS and all(len(run) == len(texts) * 3 for run in runs)
    assert [t.arm for t in runs[0][:3]] == ["L", "D-T2", "H-T2"]  # interleaved by query
    assert len(t2.asked) == RUNS * 2 * (1 + len(texts))  # each arm embeds its own query
    assert all(t.ms == pytest.approx(1.0) for run in runs for t in run)
    assert {t.embedding_ms is None for run in runs for t in run if t.arm == "L"} == {True}


def test_each_idle_wait_is_followed_by_one_search_on_each_embedder_local_first(
    tmp_path: Path,
) -> None:
    failing = Failing(["cafe hours"])  # T2's query fails: the search falls back
    searching, _ = _searching(tmp_path, {"local": FakeEmbedder(name="local"), "t2": failing})
    waited: list[float] = []

    async def nap(seconds: float) -> None:
        waited.append(seconds)

    found = asyncio.run(after_idle(searching, ["cabin bag", "cafe hours"], nap))
    assert waited == IDLE_WAITS
    assert [e.embedder for e in found] == ["local", "t2"] * len(IDLE_WAITS)
    assert [e.idle_s for e in found[::2]] == IDLE_WAITS
    assert {e.timed.arm for e in found} == {"H-local", "H-T2"}
    assert {e.timed.fallback for e in found[3::4]} == {"embedding_failed"}


def test_a_pass_while_indexing_says_what_overlapped_it_and_where_it_stood(tmp_path: Path) -> None:
    lives: list[bool] = []
    local = Local(lambda: lives[-1] if lives else False)
    t2 = Failing()
    searching, eval_set = _searching(tmp_path, {"local": local, "t2": t2})
    t2.left = 1  # the load document's indexing on it fails at once
    load = parse((eval_set.folder / LOAD_FILE).read_bytes(), name=LOAD_FILE.name)
    found = asyncio.run(while_indexing(searching, ["cabin bag", "cafe hours"], load, lives.append))
    assert lives == [True, False]
    by = {each.embedder: each for each in found}
    assert by["local"].indexing == "under_way" and all(t.indexing for t in by["local"].searched)
    assert [t.arm for t in by["local"].searched] == ["D-local", "H-local"] * 2
    assert by["t2"].indexing == "failed" and not any(t.indexing for t in by["t2"].searched)
    assert local.lives[-1] is True  # the load's batches read a call as live


def test_the_kept_arms_p95_past_the_gate_while_indexing_is_told_as_a_miss() -> None:
    slow = WhileIndexing(
        "t2", tuple(Timed("H-T2", 500.0, 450.0, None, True) for _ in range(4)), "ended"
    )
    lines = indexing_lines([slow], "H-T2")
    assert "| H-T2 | 4 | 4 | 500.0 | 500.0 | 450.0 | 0 | past |" in lines
    assert any("p95 500.0 ms while indexing, past 400 ms: a miss to tell" in line for line in lines)
    assert not any("The kept arm" in line for line in indexing_lines([slow], "L"))


def test_a_start_that_fails_or_writes_no_line_is_counted(tmp_path: Path) -> None:
    given = [None, b"not json\n", (json.dumps(STARTED) + "\n").encode("utf-8")]

    async def spawn(argv: Sequence[str]) -> bytes | None:
        return given.pop(0) if len(given) > 1 else given[0]

    found, failed = asyncio.run(started(tmp_path, spawn))
    assert failed == 2 and len(found) == 3 and found[0].load_s == pytest.approx(2.397)


def test_a_start_times_each_step_apart_and_one_that_fails_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    done: list[str] = []
    ticks = iter([0.0, 1.0, 1.5, 3.0, 3.025])

    async def first_query(session: object, tokenizer: object) -> object:
        done.append(f"query {session} {tokenizer}")
        return None

    steps = arms_load.LoadSteps(
        check=lambda folder: done.append("hash"),
        tokenizer=lambda folder: "tokenizer",
        session=lambda folder: "session",
        first_query=first_query,
    )
    found = arms_load.timed_load(tmp_path, steps, clock=lambda: next(ticks))
    assert found == pytest.approx(
        {"hash_s": 1.0, "tokenizer_s": 0.5, "session_s": 1.5, "first_query_ms": 25.0}
    )
    assert done == ["hash", "query session tokenizer"]
    monkeypatch.setitem(sys.modules, "onnxruntime", types.ModuleType("onnxruntime"))  # as imported
    assert arms_load.main(["--models", str(tmp_path)]) == 1  # no model's files there
    assert capsys.readouterr().out == ""


def test_k3_gives_chunks_a_second_and_seconds_a_page_by_type_and_embedder(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    eval_set = load_set(rig.tree.top / SET_PATH)
    chunks = chunked(eval_set)
    seconds = {"bags": {"local": 1.0, "t2": 4.0}, "cafe": {"local": 3.0, "t2": 4.0}}
    lines = rate_lines(eval_set, chunks, seconds)
    n = sum(len(held) for held in chunks.values())
    assert f"| markdown | local | 2 | {n} | 2 | 4.0 | {n / 4:.2f} | 2.00 |" in lines
    assert f"| all | t2 | 2 | {n} | 2 | 8.0 | {n / 8:.2f} | 4.00 |" in lines


@pytest.mark.parametrize(
    ("extra", "said"),
    [
        (("--held-out", "--arm", "L", "--only", "arms"), "--held-out runs the arm's pass alone"),
        (("--only", "indexing"), "the set has no load/load-100-pages.pdf"),
    ],
)
def test_a_part_that_cannot_run_is_refused_before_anything_is_embedded(
    tmp_path: Path, extra: tuple[str, ...], said: str, caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(tmp_path)
    (rig.tree.top / SET_PATH / LOAD_FILE).unlink()
    assert rig.run(*extra) == 2
    (found,) = [r for r in caplog.records if r.getMessage() == "lab_knowledge_refused"]
    assert said in str(getattr(found, "fields", {}).get("message"))
    assert rig.locals == [] and not rig.tree.out().exists()


def test_a_start_is_a_process_of_its_own_and_one_that_fails_gives_nothing() -> None:
    wrote = asyncio.run(spawned([sys.executable, "-c", "import sys; sys.stdout.write('a line')"]))
    assert wrote == b"a line"
    assert asyncio.run(spawned([sys.executable, "-c", "raise SystemExit(3)"])) is None
