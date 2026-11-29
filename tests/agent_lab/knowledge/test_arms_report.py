"""The arms' report (agent_lab/knowledge/arms_report.py, plan 013's K1), on fixed results: on
held-out, each group shown as a row of aggregates, or a line saying none covers 5 items; on dev,
K2's exception told as a miss."""

from __future__ import annotations

from agent_lab.knowledge.arms_held_out import Shown
from agent_lab.knowledge.arms_metrics import ArmMetrics
from agent_lab.knowledge.arms_report import Head, SetFacts, dev_lines, held_out_lines
from agent_lab.knowledge.arms_rule import Kept, Timing

HEAD = Head("a" * 40, "held-out", 10, 9, 0.0, 10.0)
METRICS = ArmMetrics(
    "H-local", "asked", 9, (6, 7, 8, 8, 9), (1.0,) * 5, (10.0, 20.0), None, None, 0
)


def test_held_out_shows_each_group_as_a_row_of_aggregates_or_says_none_is_shown() -> None:
    shown = [Shown("language", "saudi", 5, 6, (("asked", 5),))]
    lines = held_out_lines(HEAD, "H-local", {"asked": METRICS}, shown, (0, 0))
    assert "| language | saudi | 5 | 6 | 0.833 (5/6) |" in lines
    assert "Target: hit@5 at least 0.90 on the questions as asked: 1.000, met." in lines
    none = held_out_lines(HEAD, "H-local", {"asked": METRICS}, [], (1, 2))
    assert "No group covers 5 items or more." in none
    assert "Left out by a provider failure: 1. No-search questions: 2." in none


def test_on_dev_k2s_exception_is_told_as_a_miss() -> None:
    facts = SetFacts(2, 4, {"local": 0}, 0, None, None)
    kept = Kept("D-local", ("Kept: D-local.",), exception=True)
    lines = dev_lines(
        HEAD, facts, {"asked": [METRICS]}, {"H-local": Timing(1.0, 2.0, 0.0)}, kept, ((), ())
    )
    assert "- A miss to tell: no arm with an embedder is within 400 ms." in lines
    assert not any("512 tokens" in line or "reference texts" in line for line in lines)
