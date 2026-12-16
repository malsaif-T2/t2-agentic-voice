"""What an agent with no board is sent, and what its talker gives the session, must not change by
accident (plan 020): the whole of each model request of two turns, one with a tool call, one said
over a reply and holding a number with no evidence, and every event of each reply. The fixture
holds them as they were before there was a board or a turn the app started. A change here is
deliberate: a rule added for a board goes only to an agent that declares one."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from t2_agentic_voice.actions.tools import Tool
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import (
    Conversation,
    PastTurn,
    SaidClause,
    SaidReply,
    TalkerTurn,
)

from tests.t2_agentic_voice.agent.action_talk_support import acting
from tests.t2_agentic_voice.agent.chat_support import FakeChat, call, calls, reply, said

FIXTURE = Path(__file__).parent / "fixtures" / "no_board_baseline.json"
HEARD = SaidClause(text="Your order ships today.", fate="played", played_fraction=1.0)
CUT = SaidClause(text="It comes tomorrow.", fate="cut", played_fraction=0.4)
BEFORE = Conversation(
    turns=(PastTurn(turn_id=1, words="Where is my order?", fate="cut", reply_id=1),),
    replies=(SaidReply(reply_id=0), SaidReply(reply_id=1, turn_id=1, clauses=(HEARD, CUT))),
)


async def _find_order(number: str) -> dict[str, str]:
    return {"order": number, "state": "shipped"}


def today() -> dict[str, Any]:
    """Everything the fixture pins, as the code gives it now."""
    tool = Tool.from_function(_find_order, name="find_order", description="Find an order.")
    model = FakeChat(
        calls(call("find_order", number="4521")),
        said("Order 4521 shipped. ", "It comes tomorrow."),
        said("Call 920012345 to change it."),
    )
    settings = VoiceSettings.model_validate({"env": "test", "llm": {"vary_first_line": False}})
    talker = acting(model, tool, settings=settings).talker
    first = reply(talker, TalkerTurn(turn_id=1, words="Where is my order?", language="en"))
    turn = TalkerTurn(
        turn_id=2,
        words="Can I change it?",
        language="en",
        over_reply=1,
        cut_reply=1,
        conversation=BEFORE,
    )
    second = reply(talker, turn)
    return {
        "requests": [request.model_dump(mode="json") for request in model.requests],
        "events": [
            [{"event": type(event).__name__, **event.model_dump(mode="json")} for event in events]
            for events in (first, second)
        ],
    }


def test_an_agent_with_no_board_is_sent_and_says_what_it_did() -> None:
    assert today() == json.loads(FIXTURE.read_text(encoding="utf-8"))
