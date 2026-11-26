"""`poe lab-check` (agent_lab/checks/run.py) with a fake git, a fake chat model, the tests'
agent source and the virtual clock, in a made-up tree: nothing is sent. Refused before anything
is sent (exit 2, no chat model built, no folder made): the main checkout, a dirty tree, a suite
that cannot be read, an agent the source cannot build (the command line's own source, Agent
Lab's agents, refuses an entry naming none: test_agents.py), and a suite that asks the judge
while no calibration verifies it, unless `--judge-anyway`, whose verdicts are then unverified;
the keys are read from `--env-file` alone, never a `.env` in the working folder; a suite past
its $10 cap stops before its next play, the play it stopped in dropped; `--judge-check`
keeps its calibration, which a later run is given to verify its judge; and the model's own
progress line on, unless `--model-progress-line off`."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from agent_lab.checks import run_args
from agent_lab.checks.calibration import CASES
from agent_lab.checks.judge import JUDGE_MODEL
from agent_lab.checks.run import RunParts, main
from t2_agentic_voice import ConfigurationError
from t2_agentic_voice.actions.language_tool import NAME as SWITCH
from t2_agentic_voice.agent.tool_line import LINE
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep
from t2_agentic_voice.ports import ChatModel, ChatRequest, Usage

from tests.agent_lab.checks.support import Tree, agents

ROOT = Path(__file__).resolve().parents[3]
SUITE = """\
agent = "clinic"
repeats = 3

[[scenarios]]
id = "hours"
language = "en"

[[scenarios.turns]]
says = "When are you open?"
expect = { contains = ["nine"] }
"""
JUDGED = SUITE.replace('contains = ["nine"]', 'contains = ["nine"], rubric = "Says the hours."')


class Chats:
    """The run's chat adapter: each request answered by its kind (the judge's by `verdict`, the
    talker's with its hours), each with the usage `read` tokens; the env files it was built
    with kept."""

    def __init__(self, *, read: int = 100, verdict: str = "pass") -> None:
        self.read, self.verdict = read, verdict
        self.built: list[tuple[Path | None, str]] = []
        self.requests: list[ChatRequest] = []

    def __call__(self, env_file: Path | None, model: str) -> ChatModel:
        self.built.append((env_file, model))
        return FunctionLLM(self._answer)

    def _answer(self, request: ChatRequest) -> tuple[ScriptStep, ...]:
        self.requests.append(request)
        judging = request.messages[0].content.startswith("You check one reply")
        text = self.verdict if judging else "We open at nine."
        return (*ScriptedLLM.reply(text)[:-1], Usage(input_tokens=self.read, output_tokens=10))


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    made = Tree(tmp_path)
    made.put(run_args.SUITES / "clinic.toml", SUITE)
    made.put(run_args.SUITES / "judged.toml", JUDGED)
    made.put(CASES, (ROOT / CASES).read_text(encoding="utf-8"))
    return made


def _parts(tree: Tree, chats: Chats, **given: Any) -> RunParts:
    """The run's parts on the tests' fakes, its pacing on a clock that a wait moves on."""
    now = [0.0]

    async def nap(seconds: float) -> None:
        now[0] += seconds

    parts = RunParts(folder=tree.top, git=tree.git, chat=chats, agents=agents, calls="virtual")
    return replace(parts, clock=lambda: now[0], sleep=nap, **given)


def _run(tree: Tree, chats: Chats, *extra: str, **given: Any) -> int:
    argv = ["--out", str(tree.out()), *extra]
    if "--judge-check" not in extra and "--suite" not in extra:
        argv += ["--suite", "clinic"]
    return main(argv, parts=_parts(tree, chats, **given))


def _card(tree: Tree) -> dict[str, Any]:
    card: dict[str, Any] = json.loads((tree.out() / "scorecard.json").read_bytes())
    return card


def test_a_suite_plays_its_repeats_and_keeps_each_play_and_its_report(tree: Tree) -> None:
    chats = Chats()
    assert _run(tree, chats) == 0
    card = _card(tree)
    assert (card["plays"], card["passed"], card["by_k_of_n"], card["by_all_n"]) == (3, 3, 1, 1)
    assert card["verified"] is None and card["stopped"] is None
    plays = (tree.out() / "plays.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["repeat"] for line in plays] == [1, 2, 3]
    assert (tree.out() / "report.txt").read_text(encoding="utf-8").startswith("clinic: clinic")


@pytest.mark.parametrize(("given", "on"), [((), True), (("--model-progress-line", "off"), False)])
def test_the_model_writes_its_own_progress_line_unless_the_run_asks_for_the_stock_ones(
    tree: Tree, given: tuple[str, ...], on: bool
) -> None:
    """As the lab runs it, every tool of the agent's the talker is offered takes the line; with
    the switch off, none does (plan 012's G22 plays both). The library's `switch_language`,
    which the lab's language mode (`stt.live_language` detected) gives an agent of two
    languages, has no progress line, so it never takes one."""
    chats = Chats()
    assert _run(tree, chats, "--repeats", "1", *given) == 0
    offered = [tool for request in chats.requests for tool in request.tools]
    own = [tool for tool in offered if tool.name != SWITCH]
    switches = [tool for tool in offered if tool.name == SWITCH]
    assert own and switches
    takes = {LINE in tool.parameters.get("properties", {}) for tool in own}  # type: ignore[operator]
    assert takes == {on}
    assert not any(LINE in tool.parameters.get("properties", {}) for tool in switches)  # type: ignore[operator]


@pytest.mark.parametrize("where", ["main", "dirty"])
def test_the_main_checkout_and_a_dirty_tree_are_refused_before_anything_is_sent(
    tmp_path: Path, where: str
) -> None:
    tree = Tree(tmp_path, dirty=where == "dirty")
    chats = Chats()
    folder = tree.main if where == "main" else tree.top
    assert _run(tree, chats, folder=folder) == 2
    assert chats.built == [] and not tree.out().exists()


def test_a_suite_or_an_agent_that_cannot_be_had_is_refused(tree: Tree) -> None:
    chats = Chats()
    tree.put(run_args.SUITES / "broken.toml", "agent = [")
    assert _run(tree, chats, "--suite", "broken") == 2
    assert _run(tree, chats, "--suite", "missing") == 2
    tree.put(run_args.SUITES / "stranger.toml", SUITE.replace('"clinic"', '"stranger"'))
    assert _run(tree, chats, "--suite", "stranger") == 2
    own = RunParts(folder=tree.top, git=tree.git, chat=chats)  # the command line's source
    assert main(["--out", str(tree.out()), "--suite", "stranger"], parts=own) == 2
    assert chats.built == [] and not tree.out().exists()


def test_the_keys_come_from_the_env_file_given_alone(
    tree: Tree, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The adapter is built with the file named, and the command line's own adapter reads no
    `.env` it is not given: one in the working folder is never read."""
    chats = Chats()
    keys = tmp_path / "keys.env"
    keys.write_text("T2V_GROQ__API_KEY=gsk_madeup_key_for_a_test_0000\n", encoding="utf-8")
    assert _run(tree, chats, "--env-file", str(keys)) == 0
    assert chats.built == [(keys, run_args.MODEL)]
    folder = tmp_path / "working"
    folder.mkdir()
    (folder / ".env").write_text(keys.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.chdir(folder)
    with pytest.raises(ConfigurationError, match="No Groq API key"):
        run_args.chat_of(None, run_args.MODEL)
    assert run_args.chat_of(keys, run_args.MODEL).name == "groq"


def test_a_suite_past_its_cap_stops_before_its_next_play(tree: Tree) -> None:
    """Each request reads a million tokens at $6 a million: two plays reach $12, past the $10
    cap, so the third request is refused, its play dropped, and the run stops."""
    chats = Chats(read=1_000_000)
    assert _run(tree, chats, "--price", f"{run_args.MODEL}=6/6") == 1
    card = _card(tree)
    assert (card["plays"], card["stopped"]) == (2, "cap")
    assert len(chats.requests) == 2  # the third refused before it was sent


def test_a_suite_that_asks_the_judge_needs_a_calibration_that_verifies_it(tree: Tree) -> None:
    chats = Chats()
    assert _run(tree, chats, "--suite", "judged") == 2
    other = ("--judge-model", "gpt-5.4-mini")  # OpenAI's, the talker Groq's: one adapter
    assert _run(tree, chats, "--suite", "judged", "--judge-anyway", *other) == 2
    assert chats.built == [] and not tree.out().exists()
    assert _run(tree, chats, "--suite", "judged", "--judge-anyway") == 0
    card = _card(tree)
    assert card["verified"] is False and card["passed"] == 3
    verdicts = [
        json.loads(line)["verdicts"]
        for line in (tree.out() / "plays.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [v[0]["verified"] for v in verdicts] == [False, False, False]


def _calibration(tree: Tree, verdict: str) -> Path:
    """A `--judge-check` whose judge says `verdict` to every case: its calibration kept."""
    out = tree.out("calibration")
    chats = Chats(verdict=verdict)
    assert main(["--judge-check", "--out", str(out)], parts=_parts(tree, chats)) == 1
    assert {model for _, model in chats.built} == {JUDGE_MODEL}
    return out / "calibration.json"


def test_a_judge_check_keeps_its_calibration_and_a_met_one_verifies_the_judge(tree: Tree) -> None:
    """A judge that says pass to every case is right on 21 of 36 (the 7 passing cases): below the
    target, so a suite given its calibration is refused; one right on all 36 verifies the suite's
    verdicts."""
    low = _calibration(tree, "pass")
    kept = json.loads(low.read_bytes())
    assert (kept["right"], kept["of"]) == (21, 36)
    assert _run(tree, Chats(), "--suite", "judged", "--calibration", str(low)) == 2
    met = low.with_name("met.json")
    met.write_text(
        json.dumps({**kept, "right": 36, "cases": [{**c, "right": 3} for c in kept["cases"]]}),
        encoding="utf-8",
    )
    assert _run(tree, Chats(), "--suite", "judged", "--calibration", str(met)) == 0
    assert _card(tree)["verified"] is True
