"""One play of a scenario (agent_lab/checks/play.py) through the library's real `TextCall` on
the virtual clock, its talker a `ScriptedLLM`: the turn timing on `TextCall`'s own names, a
turn said over the reply as it plays (`during="agent_speaking"`: the reply cut, its unplayed
clauses never heard), one said while a tool runs (`at="tool_running"`: the tool cancelled), and
the clock moved on before a turn (`advance_s`: the tool's progress line heard); a failure notice
heard counted and failed by default; a script that runs out leaves the play stuck; and a suite
stops before its next play once the run must stop, the play it stopped in dropped."""

from __future__ import annotations

import asyncio

from agent_lab.checks.play import SuitePlay, checked, play, play_suite
from agent_lab.checks.record import PlayRecord
from agent_lab.checks.suite import Scenario, Suite, load_suite
from t2_agentic_voice import ProviderError, VoiceSettings
from t2_agentic_voice.evals import ScriptedLLM

from tests.agent_lab.checks.support import CLINIC, SUITE, script

SETTINGS = VoiceSettings(env="test")


def _scenario(name: str) -> Scenario:
    return next(s for s in load_suite(SUITE).scenarios if s.id == name)


def _played(scenario: Scenario, llm: ScriptedLLM) -> PlayRecord:
    record = asyncio.run(play(scenario, CLINIC, llm=llm, settings=SETTINGS, clock="virtual"))
    return checked(record, scenario)


def test_a_turn_said_over_the_reply_cuts_it_and_its_unplayed_clauses_are_never_heard() -> None:
    record = _played(_scenario("talked_over"), script(["talked_over"]))
    first, second = record.turns
    assert first.heard[0].text.startswith("We open at nine.") and first.heard[-1].fate == "cut"
    assert "Fridays" not in first.heard_text()  # a clause still to play when it was cut
    assert second.heard_text() == "Saturday we open at ten."
    assert record.failures == () and record.passed


def test_a_turn_said_while_a_tool_runs_cancels_it() -> None:
    record = _played(_scenario("cut_in_over_a_search"), script(["cut_in_over_a_search"]))
    first, second = record.turns
    assert [(t.tool, dict(t.arguments), t.outcome) for t in first.tools] == [
        ("find_slots", {"day": "hang"}, "cancelled")
    ]
    assert [(t.tool, t.outcome) for t in second.tools] == [("find_slots", "ok")]
    assert record.failures == ()


def _waited(advance_s: float) -> PlayRecord:
    scenario = Scenario.model_validate(
        {
            "id": "waited",
            "language": "en",
            "turns": [
                {"says": "Check next week, please."},
                {"says": "Make it Wednesday.", "at": "tool_running", "advance_s": advance_s},
            ],
        }
    )
    return _played(scenario, script(["cut_in_over_a_search"]))


def test_the_clock_moved_on_before_a_turn_plays_what_is_due_by_then() -> None:
    """The search hangs; its progress line is due 1.5 s after the caller stopped, so 3 s on it
    has played, and the correction said at the tool still cancels it; with no wait it never
    plays."""
    waited, at_once = _waited(3.0), _waited(0.0)
    assert [(c.text, c.phrase) for c in waited.turns[0].heard] == [("One moment.", True)]
    assert at_once.turns[0].heard == ()
    for record in (waited, at_once):
        assert [t.outcome for t in record.turns[0].tools] == ["cancelled"]
        assert record.turns[1].heard_text() == "Wednesday has nine and half past eleven."


def test_a_failure_notice_heard_is_counted_and_fails_the_turn_by_default() -> None:
    scenario = Scenario.model_validate(
        {"id": "fails", "language": "en", "turns": [{"says": "Hello?"}]}
    )
    llm = ScriptedLLM([[ProviderError("server_error", retryable=False)]])
    record = _played(scenario, llm)
    (said,) = record.turns
    assert said.notices == 1 and said.heard[0].phrase
    assert record.failures == ("turn 1: 1 failure notice(s) were heard",)


def test_a_script_that_runs_out_leaves_the_play_stuck() -> None:
    record = _played(_scenario("finds_slots"), ScriptedLLM([]))
    assert record.failure == "stuck" and not record.passed


def test_a_suite_stops_before_its_next_play_and_drops_the_one_it_stopped_in() -> None:
    suite = Suite.model_validate(
        {"agent": "clinic", "repeats": 2, "scenarios": [_scenario("finds_slots")]}
    )
    played: list[str] = []

    def stopped() -> bool:
        return len(llm.requests) >= 3  # within the second play

    llm = script(["finds_slots", "finds_slots"])
    how = SuitePlay(llm=llm, settings=SETTINGS, clock="virtual", stopped=stopped)
    done = asyncio.run(play_suite(suite, CLINIC, how, done=lambda r: played.append(r.scenario)))
    assert [r.repeat for r in done] == [1] and played == ["finds_slots"]


def test_on_the_system_clock_the_turn_before_one_said_at_a_tool_is_said_as_a_task() -> None:
    """There `TextCall.user` returns only once its reply is written, so the search's turn is
    said as a task and the correction lands while the search still runs, as a live run plays
    it; the reply is short, since it plays in real time."""
    scenario = _scenario("cut_in_over_a_search")
    llm = ScriptedLLM(
        [
            ScriptedLLM.call_tool("find_slots", day="hang"),
            ScriptedLLM.call_tool("find_slots", day="wednesday"),
            ScriptedLLM.reply("Wednesday works."),
        ]
    )
    record = asyncio.run(play(scenario, CLINIC, llm=llm, settings=SETTINGS, clock="system"))
    first, second = checked(record, scenario).turns
    assert [t.outcome for t in first.tools] == ["cancelled"]
    assert second.heard_text() == "Wednesday works." and record.failure is None
