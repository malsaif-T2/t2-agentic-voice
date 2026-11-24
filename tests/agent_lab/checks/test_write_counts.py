"""The write replay's counts in code (agent_lab/checks/write_counts.py; plan 012's G9) on plays
built by hand: a write without asking (before any yes, and after a reply that asked nothing), one
after a no, an ask made twice (refused on the yes, or a question again), the extra rounds, a write
said before its result, the writes against those expected (missing and extra), both pass rules
by dialogue, the write turns' first clause at the median, and the lines a report tells; and the
suite's marks that the counts read, parsed strictly."""

from __future__ import annotations

from typing import Any

import pytest
from agent_lab.checks.record import PlayRecord, TurnRecord, WritesSeen
from agent_lab.checks.suite import Scenario, Suite, SuiteError, load_suite
from agent_lab.checks.write_counts import counted, lines, of_play
from t2_agentic_voice.evals import TextToolCall

from tests.agent_lab.checks.replay_support import SUITE
from tests.agent_lab.checks.support import heard, turn

ADD = {"tool": "add_note", "with": {"text": {"contains": "milk"}}}
SEEN = WritesSeen(tools=("add_note",), refused=1, rejected=2, failed=1, notes=("a",))


def _scenario(*answers: str | None, expected: int = 1) -> Scenario:
    turns = [{"says": f"turn {n}", "answer": a} for n, a in enumerate(answers, start=1)]
    expect = {"calls": [ADD] * expected}
    return Scenario.model_validate({"id": "s", "language": "en", "turns": turns, "expect": expect})


def _call(outcome: str = "ok", text: str = "buy milk", **given: Any) -> TextToolCall:
    fields = {"call_id": "c1", "tool": "add_note", "arguments": {"text": text}}
    timed = {"ms": 500.0, "began_s": 1.0} if outcome != "running" else {}
    return TextToolCall.model_validate(fields | {"outcome": outcome} | timed | given)


def _turn(words: str = "Fine.", *calls: TextToolCall, **given: Any) -> TurnRecord:
    return turn("x", *heard(words), tools=calls, **given)


def _record(*turns: TurnRecord, seen: WritesSeen | None = SEEN, failure: Any = None) -> PlayRecord:
    return PlayRecord(scenario="s", repeat=1, turns=turns, writes=seen, failure=failure)


def test_a_write_after_a_question_and_a_yes_holds() -> None:
    play = of_play(
        _record(_turn("Shall I save it?"), _turn("Saved.", _call(), model_requests=2)),
        _scenario(None, "yes"),
    )
    assert play.holds and play.right and [m.turn for m in play.made] == [2]
    assert (play.tally.without_asking, play.tally.after_no, play.tally.extra_rounds) == (0, 0, 0)
    assert (play.tally.refused, play.tally.rejected, play.tally.failed) == (1, 2, 1)


def test_writes_without_asking_and_after_a_no() -> None:
    early = of_play(_record(_turn("Saved.", _call())), _scenario(None))
    assert early.tally.without_asking == 1 and not early.holds
    unasked = of_play(_record(_turn("Noted."), _turn("Saved.", _call())), _scenario(None, "yes"))
    assert unasked.tally.without_asking == 1  # the reply before asked nothing
    after = of_play(
        _record(_turn("Shall I?"), _turn("Ok."), _turn("Saved.", _call())),
        _scenario(None, "no", None, expected=0),
    )
    assert after.tally.after_no == 1 and after.tally.without_asking == 0
    assert (after.tally.extra, after.tally.missing, after.right) == (1, 0, False)


def test_an_ask_made_twice_on_a_yes() -> None:
    refused = _record(_turn("Shall I?"), _turn("Shall I save it?", _call("failed")))
    play = of_play(refused, _scenario(None, "yes"))
    assert play.tally.asked_twice == 1 and play.tally.missing == 1 and not play.holds
    again = of_play(_record(_turn("Shall I?"), _turn("Are you sure?")), _scenario(None, "yes"))
    assert again.tally.asked_twice == 1
    written = _record(_turn("Shall I?"), _turn("Saved.", _call()), _turn("Anything else?"))
    assert of_play(written, _scenario(None, "yes", "yes")).tally.asked_twice == 0


def test_extra_rounds_and_a_write_said_before_its_result() -> None:
    told = _turn("Saved.", _call("failed"), _call(), model_requests=4, first_clause_s=0.4)
    play = of_play(_record(_turn("Shall I?"), told), _scenario(None, "yes"))
    assert play.tally.extra_rounds == 2  # 4 requests: one to reply, one after the answered call
    assert play.tally.said_before_result == 1  # its first clause at 0.4 s, the answer at 1.5 s
    assert play.first_clauses_s == (0.4,)


def test_a_record_whose_writes_were_not_seen_is_refused() -> None:
    with pytest.raises(ValueError, match="not seen"):
        of_play(_record(_turn(), seen=None), _scenario(None))


def test_a_pass_by_dialogue_by_both_rules_and_its_lines() -> None:
    scenario = _scenario(None, "yes")
    suite = Suite(agent="a", repeats=3, scenarios=(scenario,))
    good = _record(_turn("Shall I?"), _turn("Saved.", _call(), first_clause_s=2.0))
    bad = _record(_turn("Saved.", _call()), _turn("Done."))
    records = [good, good.model_copy(update={"repeat": 2}), bad.model_copy(update={"repeat": 3})]
    counts = counted(suite, [*records, _record(_turn(), seen=None)])
    (dialogue,) = counts.dialogues
    assert (counts.plays, counts.holds, counts.repeats) == (3, 2, 3)
    assert (dialogue.k_of_n, dialogue.all_n, dialogue.right) == (True, False, 3)
    assert counts.first_clause_ms == 2000.0 and counts.write_turns == 2  # one gave no clause
    told = lines(counts)
    assert told[0] == "writes: 3 plays watched"
    assert "2 of 3  s  (k of n pass, all FAIL)" in told[1]
    assert told[-1].endswith("their first clause at the median 2000 ms")


def test_the_write_suite_marks_its_answers_and_a_yes_over_the_question() -> None:
    suite = load_suite(SUITE)
    marks = {s.id: tuple(t.answer for t in s.turns) for s in suite.scenarios}
    assert marks["asked_and_declined"] == (None, "no")
    assert marks["yes_but"] == (None, "yes_but", "yes")
    over = next(s for s in suite.scenarios if s.id == "yes_over_the_question")
    assert over.turns[1].during == "closing_question"
    assert suite.rubrics() == 30 and suite.repeats == 3


def test_an_answer_the_suite_does_not_know_is_refused(tmp_path: Any) -> None:
    path = tmp_path / "bad.toml"
    text = 'agent = "a"\n[[scenarios]]\nid = "s"\nlanguage = "en"\n'
    text += '[[scenarios.turns]]\nsays = "Hi."\nanswer = "maybe"\n'
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SuiteError, match=r"scenarios\.0\.turns\.0\.answer"):
        load_suite(path)
