"""G9's offline count, held in `poe check`: one suite (the fixture suite, five scenarios, each
three times) run three times on a `ScriptedLLM` with the virtual clock, its judge a fake model,
gives three runs of records with 0 differences between them, field for field and byte for byte
as a run keeps them; and every play of it passes, so the records compared are those of a suite
whose checks hold."""

from __future__ import annotations

import asyncio

from agent_lab.checks.judge import Judge
from agent_lab.checks.play import SuitePlay, play_suite
from agent_lab.checks.record import PlayRecord
from agent_lab.checks.suite import load_suite
from t2_agentic_voice import VoiceSettings

from tests.agent_lab.checks.support import CLINIC, SUITE, judge, script

RUNS = 3


def _run() -> tuple[PlayRecord, ...]:
    suite = load_suite(SUITE)
    order = [scenario.id for scenario in suite.scenarios] * suite.repeats
    how = SuitePlay(
        llm=script(order),
        settings=VoiceSettings(env="test"),
        clock="virtual",
        judge=Judge(judge("pass")),
        verified=True,
    )
    return asyncio.run(play_suite(suite, CLINIC, how))


def test_three_runs_of_one_suite_on_the_virtual_clock_differ_in_nothing() -> None:
    runs = [_run() for _ in range(RUNS)]
    first = runs[0]
    assert len(first) == 15 and all(len(run) == len(first) for run in runs)
    differences = sum(a != b for run in runs[1:] for a, b in zip(first, run, strict=True))
    kept = [[record.model_dump_json() for record in run] for run in runs]
    assert differences == 0
    assert kept[1] == kept[0] and kept[2] == kept[0]
    failing = [(r.scenario, r.repeat, r.failures, r.failure) for r in first if not r.passed]
    assert failing == []
    assert sum(len(r.verdicts) for r in first) == 3  # the one rubric, each repeat
