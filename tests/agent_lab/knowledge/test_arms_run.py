"""`poe lab-knowledge` (agent_lab/knowledge/arms.py, plan 013's K1) on the made-up set, with a
fake git, fakes for both embedders and a clock a wait moves: nothing is sent and no var/ is
read; K1's own checks run on the arms' part alone (`--only arms`; the other parts are
test_arms_timing.py's, the recording test_arms_record.py's). A dev run indexes the set, runs the
five arms interleaved by question on each variant, and writes its report (each arm's metrics,
its times and the keep rule's every step) and its searches; held-out runs one arm and shows
aggregates alone, no question's id or text. Refused before anything is embedded (exit 2, the
local model never loaded, no folder made): the main checkout, a dirty tree, `--held-out` and
`--arm` apart, a `--queries` that cannot be read, misses a question or names none of the set, a
set that cannot be read, an estimate past the cap, T2's base unset while a T2 arm runs, a far
reference vector and a span mapped to no chunk; then a chunk without a vector of an embedder. A
query's failing embedding is asked again after each wait, one still failing left out of every
arm and listed; an indexing one still failing ends the run (exit 1). T2's base is read by the
lab's own settings from `--env-file`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from agent_lab.knowledge import arms_args, arms_run
from agent_lab.knowledge.arms import base_url
from agent_lab.knowledge.arms_args import SET_PATH
from agent_lab.knowledge.arms_pass import ARMS, WAITS

from tests.agent_lab.knowledge.arms_fakes import Failing
from tests.agent_lab.knowledge.arms_support import BASE, DEV_IDS, QUESTIONS, Rig

TEXTS = {name: text for name, _, text, *_ in QUESTIONS}
HELD_OUT = [name for name, side, *_ in QUESTIONS if side == "held-out"]


def _lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_bytes().decode("utf-8").splitlines()]


def _refused(caplog: pytest.LogCaptureFixture) -> str:
    """The refusal's message, as its log line holds it."""
    (found,) = [r for r in caplog.records if r.getMessage() == "lab_knowledge_refused"]
    return str(getattr(found, "fields", {}).get("message"))


def _queries(rig: Rig, given: dict[str, list[str]]) -> Path:
    path = rig.root / "queries.json"
    path.write_bytes(json.dumps({"model": "made-up", "queries": given}).encode("utf-8"))
    return path


def test_a_dev_run_indexes_the_set_runs_every_arm_and_reports_the_keep_rule(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rig = Rig(tmp_path)
    assert rig.run("--only", "arms") == 0
    report = rig.report()
    assert report in capsys.readouterr().out
    for arm in ARMS:
        assert f"| {arm.name} | " in report
    assert "## The keep rule, on the questions as asked" in report
    assert "- Kept: " in report and "0 unmapped" in report
    assert "each embedder's vectors on the same chunk ids (local 0 missing, t2 0 missing)" in report
    searches = _lines(rig.tree.out() / "searches.jsonl")
    assert len(searches) == len(DEV_IDS) * len(ARMS)
    assert [s["question"] for s in searches[:: len(ARMS)]] == list(DEV_IDS)  # by question
    assert {s["variant"] for s in searches} == {"asked"}
    assert (rig.tree.out() / "index" / "knowledge.sqlite3").is_file()
    asked = [text for role, text in rig.t2.asked if role == "query"]
    assert asked == [TEXTS[name] for name in DEV_IDS]  # one query vector a question an embedder


def test_the_models_queries_are_searched_beside_the_asked_and_rule_the_keep(tmp_path: Path) -> None:
    rig = Rig(tmp_path)
    given = {"english-01": ["cabin bag weight"], "english-02": [], "english-03": ["cafe opens"]}
    given |= {"english-04": ["gift cards"], "english-05": ["tenth coffee"]}
    assert rig.run("--only", "arms", "--queries", str(_queries(rig, given))) == 0
    report = rig.report()
    assert "## On the model's queries" in report
    assert "## The keep rule, on the model's queries" in report
    assert "No-search questions (the model's queries, a miss there): 1 (english-02)." in report
    searches = _lines(rig.tree.out() / "searches.jsonl")
    assert len([s for s in searches if s["variant"] == "model"]) == 3 * len(ARMS)


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ({"english-01": ["q"]}, "lacks english-02"),
        ({name: ["q"] for name in DEV_IDS} | {"made-up-99": ["q"]}, "names made-up-99"),
    ],
)
def test_queries_that_do_not_fit_the_set_are_refused(
    tmp_path: Path, given: dict[str, list[str]], said: str, caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(tmp_path)
    assert rig.run("--queries", str(_queries(rig, given))) == 2
    assert said in _refused(caplog) and not rig.tree.out().exists()


def test_held_out_runs_the_kept_arm_alone_and_shows_aggregates_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(tmp_path)
    base_read: list[Path | None] = []

    def unread(env_file: Path | None) -> str:
        base_read.append(env_file)
        return BASE

    assert rig.run("--held-out", "--arm", "H-local", base_url=unread) == 0
    report = rig.report()
    assert "# K1 on held-out, once, arm H-local" in report and "Target: hit@5" in report
    assert not (rig.tree.out() / "searches.jsonl").exists()
    assert base_read == [] and rig.t2.asked == []  # no T2 arm: its base is never read
    fields = [repr(getattr(r, "fields", {})) for r in caplog.records]
    shown = report + "".join(capsys.readouterr()) + "".join(fields)
    for name in HELD_OUT:
        assert name not in shown and TEXTS[name] not in shown


@pytest.mark.parametrize("where", ["main", "dirty"])
def test_the_main_checkout_and_a_dirty_tree_are_refused_before_anything_is_embedded(
    tmp_path: Path, where: str
) -> None:
    rig = Rig(tmp_path)
    if where == "dirty":
        rig.tree.dirty = True
    loaded: list[Path] = []

    async def local(folder: Path, live: Any) -> Any:
        loaded.append(folder)
        raise AssertionError("loaded")

    folder = rig.tree.main if where == "main" else rig.tree.top
    assert rig.run(folder=folder, local=local) == 2
    assert loaded == [] and not rig.tree.out().exists()


@pytest.mark.parametrize(
    ("extra", "given", "said"),
    [
        (("--held-out",), {}, "--held-out runs on one arm"),
        (("--arm", "L"), {}, "--held-out runs on one arm"),
        ((), {"base_url": lambda env_file: None}, "EMBEDDING_BASE_URL is not set"),
    ],
)
def test_a_run_that_cannot_be_made_is_refused(
    tmp_path: Path,
    extra: tuple[str, ...],
    given: dict[str, Any],
    said: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = Rig(tmp_path)
    assert rig.run(*extra, **given) == 2
    assert said in _refused(caplog) and not rig.tree.out().exists()


def test_a_far_reference_vector_refuses_the_run_before_any_arm(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(tmp_path, far=True)
    assert rig.run() == 2
    assert "from torch's vectors" in _refused(caplog) and not rig.tree.out().exists()
    assert rig.t2.asked == []


def test_a_span_mapped_to_no_chunk_refuses_the_run_naming_it(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(tmp_path)
    questions = rig.tree.top / SET_PATH / "questions.toml"
    text = questions.read_bytes().decode("utf-8")
    questions.write_bytes(text.replace("closes at 11 at night", "closes at noon").encode("utf-8"))
    assert rig.run() == 2
    assert "1 answerable questions map to no chunk (english-06)" in _refused(caplog)
    assert not rig.tree.out().exists()


def test_a_failing_query_embedding_is_asked_again_then_left_out_and_listed(tmp_path: Path) -> None:
    rig = Rig(tmp_path, t2=Failing([TEXTS["english-03"]]))
    assert rig.run("--only", "arms") == 0
    assert rig.waited == list(WAITS)
    report = rig.report()
    assert "Left out of every arm by a provider failure: 1 (english-03)." in report
    searches = _lines(rig.tree.out() / "searches.jsonl")
    assert "english-03" not in {s["question"] for s in searches}
    again = Rig(tmp_path / "again", t2=Failing([TEXTS["english-03"]], times=2))
    assert again.run("--only", "arms") == 0
    assert again.waited == list(WAITS[:2]) and "provider failure: none" in again.report()


def test_an_indexing_embedding_still_failing_ends_the_run(tmp_path: Path) -> None:
    rig = Rig(tmp_path, t2=Failing(index_failures=len(WAITS) + 1))
    assert rig.run() == 1
    assert rig.waited == list(WAITS) and not (rig.tree.out() / "report.md").exists()


def test_t2s_base_is_read_by_the_labs_settings_from_the_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = "a-made-up-join-key-of-forty-bytes-0123456"
    env = tmp_path / "made-up.env"
    lines = [
        "T2V_ENV=dev",
        f'T2V_JOIN__KEYS={{"k1": "{key}"}}',
        "T2V_JOIN__CURRENT_KID=k1",
        "AGENT_LAB_FLIGHT_AGENT=false",
        f"EMBEDDING_BASE_URL={BASE}",
    ]
    env.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    assert base_url(env) == BASE
    env.write_bytes(("\n".join(lines[:-1]) + "\n").encode("utf-8"))
    assert base_url(env) is None


@pytest.mark.parametrize("fault", ["queries", "set", "cap"])
def test_unreadable_queries_a_broken_set_and_an_estimate_past_the_cap_are_refused(
    tmp_path: Path, fault: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(tmp_path)
    extra: tuple[str, ...] = ()
    if fault == "queries":
        (rig.root / "queries.json").write_bytes(b'{"queries": {"english-01": "not a list"}}')
        extra = ("--queries", str(rig.root / "queries.json"))
    elif fault == "set":
        (rig.tree.top / SET_PATH / "split.json").unlink()
    else:
        monkeypatch.setattr(arms_args, "ESTIMATE_USD", 10.5)
    said = {"queries": "--queries cannot be read", "set": "the set cannot be read"}
    assert rig.run(*extra) == 2
    assert said.get(fault, "the estimate is past --cap-usd") in _refused(caplog)
    assert not rig.tree.out().exists()


def test_a_chunk_without_a_vector_of_an_embedder_refuses_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def lacking(index: object, names: list[str]) -> dict[str, int]:
        return dict.fromkeys(names, 1)

    monkeypatch.setattr(arms_run, "unvectored", lacking)
    rig = Rig(tmp_path)
    assert rig.run() == 2
    assert "an embedder has no vector for some chunks" in _refused(caplog)
    assert not (rig.tree.out() / "report.md").exists()
