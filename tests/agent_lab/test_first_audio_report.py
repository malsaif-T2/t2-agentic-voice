"""The first-audio report (tests/agent_lab/first_audio_report.py): over exports built as the test
console builds them (api/dev_feed.py's records of the library's own events, api/dev_console.py's
setup), each call's mean and worst time to first audio, split by tool and by voice, its step
medians, its fast-tool turns that got the working line, and each call's mean while another was
live, against the same agent's call alone; and the command prints them, never what was heard."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from t2_agentic_voice import Language, VoiceAgent, VoiceSettings
from t2_agentic_voice.api.dev_console import setup_of
from t2_agentic_voice.api.dev_feed import DevFeed
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.events import (
    CallEnded,
    CallReport,
    CallStarted,
    ToolFinished,
    ToolStarted,
    TurnMetrics,
    TurnRecord,
    UserTurnEnded,
)

from tests.agent_lab.first_audio_report import Call, Split, figures, load, main

AT = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)
AGENT = VoiceAgent(
    name="clinic",
    languages=[Language.english(greeting="Hello."), Language.saudi_arabic(greeting="هلا.")],
)
SETTINGS = VoiceSettings(env="test")
HEARD = "my name is Sara and my number is 0501234567"  # what a caller said: call content


@dataclass(frozen=True)
class Turn:
    """One turn as the test says it: heard `at_s` into the test's clock."""

    turn_id: int
    at_s: float
    ttfa_ms: float | None
    language: LanguageTag = "en"
    tool_ms: float | None = None
    progress_ms: float | None = None
    end_of_turn_ms: float = 500.0


def _at(seconds: float) -> datetime:
    return AT + timedelta(seconds=seconds)


def _export(
    tmp_path: Path,
    call_id: str,
    turns: list[Turn],
    *,
    start_s: float = 0.0,
    end_s: float | None = 100.0,
    agent: str = "clinic",
) -> Path:
    """The call's Export JSON, saved as the console's button saves it."""
    feed = DevFeed()
    feed.add(CallStarted(call_id=call_id, at=_at(start_s)))
    for turn in turns:
        n, at_s = turn.turn_id, turn.at_s
        feed.add(UserTurnEnded(call_id=call_id, turn_id=n, at=_at(at_s), heard=HEARD))
        if turn.tool_ms is not None:
            started = ToolStarted(
                call_id=call_id,
                turn_id=n,
                at=_at(at_s + 1),
                tool="lookup",
                tool_call_id=f"t-{n}",
                arguments='{"q": "Sara"}',
            )
            ended = {"at": _at(at_s + 2), "ok": True, "ms": turn.tool_ms, "result": "{}"}
            feed.add(started)
            feed.add(ToolFinished.model_validate(started.model_dump() | ended))
        times = TurnMetrics(
            call_id=call_id,
            turn_id=n,
            at=_at(at_s + 5),
            ttfa_ms=turn.ttfa_ms,
            end_of_turn_ms=turn.end_of_turn_ms,
            stt_ms=300.0,
            llm_first_token_ms=900.0,
            tts_first_audio_ms=None if turn.ttfa_ms is None else 200.0,
            progress_ms=turn.progress_ms,
        )
        feed.add(times)
    if end_s is not None:
        records = tuple(
            TurnRecord(
                turn_id=turn.turn_id,
                heard=HEARD,
                said="Booked for Sara.",
                spoken_languages=() if turn.ttfa_ms is None else (turn.language,),
            )
            for turn in turns
        )
        report = CallReport(
            call_id=call_id,
            agent=agent,
            started_at=_at(start_s),
            ended_at=_at(end_s),
            ended_by="hangup",
            turns=records,
        )
        feed.add(CallEnded(call_id=call_id, at=_at(end_s), report=report))
    kept = [record for record in feed.after(0) if record["call_id"] == call_id]
    body = {"setup": setup_of(AGENT, SETTINGS), "call_id": call_id, "records": kept}
    path = tmp_path / f"t2v-call-{call_id}.json"
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


ONE_CALL = [
    Turn(0, 10, 2000.0, end_of_turn_ms=400.0),
    Turn(1, 20, 2400.0, end_of_turn_ms=450.0),
    Turn(2, 30, 2800.0, "ar-SA", tool_ms=3.0, progress_ms=1600.0, end_of_turn_ms=500.0),
    Turn(3, 40, 3200.0, "ar-SA", tool_ms=2000.0, progress_ms=1500.0, end_of_turn_ms=550.0),
    Turn(4, 50, None, end_of_turn_ms=600.0),  # dropped: timed, with no first audio
    Turn(5, 60, 2600.0, "ar-SA", tool_ms=40.0, end_of_turn_ms=650.0),
]


def test_a_calls_mean_and_worst_are_split_by_tool_turns_and_by_voice(tmp_path: Path) -> None:
    found = figures(load(_export(tmp_path, "call-1", ONE_CALL), voice="bayan"))
    assert found.agent == "clinic" and found.ended_by == "hangup"
    assert found.first_audio == Split(turns=5, mean_ms=2600.0, worst_ms=3200.0)
    assert found.no_audio == 1
    assert found.no_tool == Split(turns=2, mean_ms=2200.0, worst_ms=2400.0)
    assert found.tool.turns == 3 and found.tool.worst_ms == 3200.0
    assert found.tool.mean_ms == pytest.approx(8600.0 / 3)
    assert found.by_voice == {"bayan (ar-SA)": found.tool, "bayan (en)": found.no_tool}
    unnamed = figures(load(_export(tmp_path, "call-1", ONE_CALL)))
    assert set(unnamed.by_voice) == {"unnamed voice (ar-SA)", "unnamed voice (en)"}


def test_each_step_has_its_median_over_the_turns_that_timed_it(tmp_path: Path) -> None:
    found = figures(load(_export(tmp_path, "call-1", ONE_CALL)))
    assert found.steps == {
        "end_of_turn_ms": 525.0,  # six turns, the dropped one among them
        "stt_ms": 300.0,
        "llm_first_token_ms": 900.0,
        "tts_first_audio_ms": 200.0,
        "progress_ms": 1550.0,
    }
    assert found.step_turns["progress_ms"] == 2 and found.step_turns["tts_first_audio_ms"] == 5


def test_the_fast_tool_turns_that_got_the_working_line_are_counted(tmp_path: Path) -> None:
    call = load(_export(tmp_path, "call-1", ONE_CALL))
    found = figures(call)
    assert (found.fast_tool_turns, found.fast_with_line) == ((2, 5), (2,))
    wider = figures(call, fast_ms=2500.0)
    assert (wider.fast_tool_turns, wider.fast_with_line) == ((2, 3, 5), (2, 3))


def _three_calls(tmp_path: Path) -> list[Call]:
    """The clinic's call alone, then the clinic's and a quiz's calls at once."""
    alone = [Turn(0, 10, 2000.0), Turn(1, 20, 2200.0)]
    first = [Turn(0, 210, 2000.0), Turn(1, 270, 2600.0), Turn(2, 290, 2800.0), Turn(3, 350, 2100.0)]
    second = [Turn(0, 265, 2500.0), Turn(1, 300, 2700.0)]
    return [
        load(_export(tmp_path, "solo", alone, start_s=0, end_s=100)),
        load(_export(tmp_path, "both-a", first, start_s=200, end_s=400)),
        load(_export(tmp_path, "both-b", second, start_s=260, end_s=320, agent="quiz")),
    ]


def test_each_calls_mean_while_the_other_was_live_is_set_beside_its_agents_call_alone(
    tmp_path: Path,
) -> None:
    calls = _three_calls(tmp_path)
    solo, first, second = (figures(call, calls) for call in calls)
    assert solo.while_live == ()
    (live,) = first.while_live
    assert (live.other, live.turn_ids) == ("both-b", (1, 2))
    assert live.with_other == Split(turns=2, mean_ms=2700.0, worst_ms=2800.0)
    assert live.rest == Split(turns=2, mean_ms=2050.0, worst_ms=2100.0)
    assert live.alone == ("solo",) and live.alone_split.mean_ms == 2100.0
    (live,) = second.while_live
    assert (live.other, live.turn_ids, live.rest.turns) == ("both-a", (0, 1), 0)
    assert live.with_other.mean_ms == 2600.0 and live.alone == ()


def test_a_call_exported_while_live_is_windowed_by_its_records(tmp_path: Path) -> None:
    turns = [Turn(0, 10, 2000.0), Turn(1, 20, 2600.0)]
    live = load(_export(tmp_path, "live", turns, end_s=None), voice="bayan")
    other = load(_export(tmp_path, "later", [Turn(0, 30, 2100.0)], start_s=24, end_s=60))
    found = figures(live, [live, other])
    assert (found.ended_by, found.agent) == (None, None)  # its report comes as it ends
    assert found.first_audio.mean_ms == 2300.0
    assert set(found.by_voice) == {"bayan (language unknown)"}
    assert [(each.other, each.turn_ids) for each in found.while_live] == [("later", ())]


def test_the_command_prints_each_call_and_never_what_was_heard(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _export(tmp_path, "call-1", ONE_CALL)
    assert main([f"{path}=bayan"]) == 0
    out = capsys.readouterr().out
    assert "first audio: mean 2600 ms, worst 3200 ms over 5 turns; 1 timed with none" in out
    assert "voice bayan (ar-SA): mean 2867 ms, worst 3200 ms over 3 turns" in out
    assert "(slowest tool under 500 ms): 2, 1 got the working line (turns [2])" in out
    assert out.isascii()
    assert "Sara" not in out and "0501234567" not in out
    assert main([str(path), "--json"]) == 0
    (dumped,) = json.loads(capsys.readouterr().out)
    assert dumped["first_audio"] == {"turns": 5, "mean_ms": 2600.0, "worst_ms": 3200.0}


def test_the_command_refuses_a_file_that_is_not_an_export(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    wrong = tmp_path / "notes.json"
    wrong.write_text('{"records": "Sara"}', encoding="utf-8")
    assert main([str(wrong)]) == 2
    err = capsys.readouterr().err
    assert "notes.json: not an Export JSON (ValidationError)" in err and "Sara" not in err
