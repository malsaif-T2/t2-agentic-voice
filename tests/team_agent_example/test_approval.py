"""The team-agent example's `on_pause` (approval.py, D-150): the pending ticket said in plain
words, in the summary's language; the caller's answer read by the team's own model, a fake judge
here, offline: an agreeing answer approves every ticket asked, and anything else, or a judge that
fails, rejects each with the caller's words; a pause it does not know gets None."""

from __future__ import annotations

from typing import Any

import pytest
from t2_agentic_voice import PauseVoice
from team_agent_example.approval import JUDGE, ticket_approval

from tests.t2_agentic_voice.team_agent.fake_agent import FakeAgent, FakeReply, fake_chat_model


def _asked(*summaries: str, name: str = "create_ticket") -> dict[str, Any]:
    """A HITL request, as LangChain's `HumanInTheLoopMiddleware` makes one."""
    return {
        "action_requests": [
            {"name": name, "args": {"summary": each}, "description": "Tool execution..."}
            for each in summaries
        ],
        "review_configs": [
            {"action_name": name, "allowed_decisions": ["approve", "edit", "reject", "respond"]}
            for _ in summaries
        ],
    }


def _voice(judged: str | FakeReply, value: object) -> tuple[FakeAgent, PauseVoice]:
    judge = FakeAgent([judged], streaming=False)
    voice = ticket_approval(fake_chat_model(judge))(value)
    assert voice is not None
    return judge, voice


@pytest.mark.parametrize(
    ("judged", "words", "decision"),
    [
        ("yes", "yeah go ahead", {"type": "approve"}),
        ("Yes.", "تمام افتحها", {"type": "approve"}),
        ("no", "no wait", {"type": "reject", "message": "no wait"}),
        ("No, they asked a question.", "how long?", {"type": "reject", "message": "how long?"}),
        ("", "hmm", {"type": "reject", "message": "hmm"}),
    ],
)
def test_the_judge_decides_whether_the_caller_agreed(
    judged: str, words: str, decision: dict[str, str]
) -> None:
    judge, voice = _voice(judged, _asked("The printer jams"))
    assert voice.line == "I'll open a ticket about: The printer jams. Shall I go ahead?"
    assert voice.answer(words) == {"decisions": [decision]}
    [asked] = judge.inputs
    assert asked == (f"system:{JUDGE.format(question=voice.line)}", f"human:{words}")


def test_two_tickets_asked_at_once_get_one_decision_each() -> None:
    _, voice = _voice("yes", _asked("The printer jams.", "The VPN drops"))
    assert voice.line == (
        "I'll open a ticket about: The printer jams and The VPN drops. Shall I go ahead?"
    )
    assert voice.answer("yes") == {"decisions": [{"type": "approve"}, {"type": "approve"}]}


def test_an_arabic_summary_is_asked_in_arabic() -> None:
    _, voice = _voice("yes", _asked("الطابعة ما تطبع"))
    assert voice.line == "بفتح لك تذكرة بخصوص: الطابعة ما تطبع. أفتحها؟"


def test_a_judge_that_fails_counts_as_no_and_logs_no_words(
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, voice = _voice(FakeReply(fails=True), _asked("The printer jams"))
    assert voice.answer("yes do it") == {"decisions": [{"type": "reject", "message": "yes do it"}]}
    assert "ticket_judge_failed" in caplog.text and "yes do it" not in caplog.text


@pytest.mark.parametrize(
    "value",
    [
        "Which city?",
        {"question": "Which city?"},
        {"action_requests": []},
        _asked("Refund my order", name="refund_order"),
        {"action_requests": [{"name": "create_ticket", "args": {}}]},
        {"action_requests": ["create_ticket"]},
    ],
)
def test_a_pause_it_does_not_know_is_left_to_the_library(value: object) -> None:
    judge = FakeAgent(["yes"], streaming=False)
    assert ticket_approval(fake_chat_model(judge))(value) is None
