"""G9's rule in code (agent_lab/checks/write_rule.py; plan 012's write replay) on passes made up
by hand: `caller_agreed` kept on only when all four conditions hold; off when any fails, a tie
(the rail alone wrote nothing unasked in one of its passes) among them; the plays sent to the
owner when the arm kept asked twice or no arm reached 0 writes after a no; the noise between the
two passes of the rail alone; and its command line, which writes the verdict into a new folder
and refuses a pass it cannot read."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_lab.checks.write_counts import DialogueCounts, Tally, WriteCounts
from agent_lab.checks.write_rule import lines, main, rule


def _pass(ms: float | None = 900.0, plays: int = 3, holds: int = 3, **counts: int) -> WriteCounts:
    tally = Tally(**counts)
    dialogue = DialogueCounts(
        scenario="d",
        plays=plays,
        holds=holds,
        k_of_n=3 * holds >= 2 * plays,
        all_n=holds == plays,
        right=holds,
        tally=tally,
    )
    return WriteCounts(
        repeats=3,
        plays=plays,
        holds=holds,
        by_k_of_n=int(dialogue.k_of_n),
        by_all_n=int(dialogue.all_n),
        tally=tally,
        write_turns=plays,
        first_clause_ms=ms,
        dialogues=(dialogue,),
        played=(),
    )


def test_kept_on_only_when_all_four_hold() -> None:
    a1, a2 = _pass(after_no=1, rejected=1), _pass(1000.0, without_asking=2)
    verdict = rule(a1, _pass(1090.0, rejected=1), a2)
    assert verdict.kept_on and all(c.held for c in verdict.conditions)
    assert verdict.to_owner == ()


def test_off_when_any_fails_and_on_a_tie() -> None:
    a1, a2 = _pass(after_no=1), _pass(1000.0, after_no=1)
    cases: list[tuple[Any, Any, Any]] = [
        (a1, _pass(after_no=1), a2),  # B wrote after a no
        (a1, _pass(plays=2, holds=2), a2),  # B did not play every repeat
        (a1, _pass(), _pass(1000.0)),  # a tie: the rail alone wrote nothing unasked in A2
        (a1, _pass(rejected=1), a2),  # more rejected calls than the worse pass
        (a1, _pass(1101.0), a2),  # its first clause past the worse pass plus 100 ms
        (a1, _pass(None), a2),  # no write turn timed
    ]
    for before, b, after in cases:
        assert not rule(before, b, after).kept_on


def test_the_plays_go_to_the_owner() -> None:
    twice = rule(_pass(after_no=1, asked_twice=1), _pass(after_no=1), _pass(after_no=1))
    assert not twice.kept_on
    assert twice.to_owner == (
        "the arm kept (the rail alone) asked twice 1 time(s)",
        "neither arm reached 0 writes after a no (A1 1, B 1, A2 1)",
    )
    kept = rule(_pass(after_no=1), _pass(asked_twice=2), _pass(without_asking=1))
    assert kept.kept_on and kept.to_owner == ("the arm kept (B) asked twice 2 time(s)",)


def test_the_noise_between_the_rail_alones_passes() -> None:
    verdict = rule(_pass(after_no=1), _pass(), _pass(holds=1, after_no=3, refused=2))
    dialogue, whole = verdict.noise
    assert dialogue.k_of_n == (True, False) and dialogue.all_n == (True, False)
    assert dialogue.moved["after_no"] == 2 and dialogue.moved["refused"] == 2
    assert whole.scenario == "all" and whole.moved["writes"] == 0
    told = lines(verdict)
    assert told[0] == "caller_agreed: kept on"
    assert "    d: flips by k of n and all; after no +2, refused +2" in told


def test_its_command_line_writes_the_verdict_and_refuses_a_pass_it_cannot_read(
    tmp_path: Path,
) -> None:
    folders = []
    for name, made in (("a1", _pass(after_no=1)), ("b", _pass()), ("a2", _pass(after_no=1))):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "writes.json").write_text(made.model_dump_json(), encoding="utf-8")
        folders.append(str(folder))
    out = tmp_path / "rule"
    assert main([*folders, "--out", str(out)]) == 0
    assert (out / "rule.txt").read_text(encoding="utf-8").startswith("caller_agreed: kept on")
    assert main([*folders, "--out", str(out)]) == 2  # the folder is there already
    assert main([folders[0], folders[1], str(tmp_path), "--out", str(tmp_path / "x")]) == 2
