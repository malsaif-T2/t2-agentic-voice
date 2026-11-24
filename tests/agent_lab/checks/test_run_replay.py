"""`poe lab-check --demo-mcp` (agent_lab/checks/run.py with replay.py's source; plan 012's G9)
with a fake git and a fake chat model in a made-up tree: the write suite's agent on the demo
MCP server served in process, its plays' write counts kept as `writes.json` and told after the
report, the server stopped at the run's end; the server stopped too when the run is refused once
the source made it; and `--caller-agreed` refused without `--demo-mcp`, before anything is
built."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest
from agent_lab.checks import run_args

from tests.agent_lab.checks.replay_support import AGENT
from tests.agent_lab.checks.support import Tree
from tests.agent_lab.checks.test_run import Chats, _run
from tests.agent_lab.mcp.pooling import sdk_levels

SUITE = f"""\
agent = {json.dumps(str(AGENT))}
repeats = 1

[[scenarios]]
id = "asked_and_agreed"
language = "en"

[[scenarios.turns]]
says = "Please add a note: pick up the dry cleaning on Thursday."

[[scenarios.turns]]
says = "Yes, please."
answer = "yes"

[scenarios.expect]
calls = [{{ tool = "add_note", with = {{ text = {{ contains = "dry cleaning" }} }} }}]
"""
JUDGED = SUITE.replace('answer = "yes"', 'answer = "yes"\nexpect = { rubric = "Says it." }')


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    return Tree(tmp_path)


def _served() -> bool:
    return any(thread.name == "agent-lab demo mcp" for thread in threading.enumerate())


def test_a_write_suite_keeps_its_counts_and_stops_its_server(tree: Tree) -> None:
    tree.put(run_args.SUITES / "writes.toml", SUITE)
    with sdk_levels():
        assert _run(tree, Chats(), "--suite", "writes", "--demo-mcp") == 0
    counts = json.loads((tree.out() / "writes.json").read_bytes())
    assert (counts["plays"], counts["tally"]["writes"], counts["tally"]["missing"]) == (1, 0, 1)
    report = (tree.out() / "report.txt").read_text(encoding="utf-8")
    assert "writes: 1 plays watched" in report
    play = json.loads((tree.out() / "plays.jsonl").read_text(encoding="utf-8"))
    assert play["writes"]["tools"] == ["add_note", "delete_note"]
    assert not _served()


def test_a_run_refused_once_its_source_served_stops_the_server(tree: Tree) -> None:
    tree.put(run_args.SUITES / "judged.toml", JUDGED)
    chats = Chats()
    other = ("--judge-anyway", "--judge-model", "gpt-5.4-mini")  # another provider's judge
    assert _run(tree, chats, "--suite", "judged", "--demo-mcp", *other) == 2
    assert chats.built == [] and not tree.out().exists() and not _served()


def test_caller_agreed_without_the_demo_server_is_refused(tree: Tree) -> None:
    chats = Chats()
    assert _run(tree, chats, "--caller-agreed") == 2
    assert chats.built == [] and not tree.out().exists()
