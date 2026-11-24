"""What the tests of Agent Lab's writes share (D-142): a call's events as the runtime gives
them, a reply of the agent's that ended (`said`), a turn of the caller's heard (`heard`), the
call's end (`ended`), each handed to a rail (`seen`), and the reply and the yes after it that
let a write through (`agreed`); and, for calls held in text, the caller's words that ask for a
note and the agent's question back (`ASKED`, `ASK`), the model's call of the notes server's
`add_note` for it (`ADD`), and a fake model that answers by the caller's last words (`talker`),
asking again whenever the rail refused its write (writes.py's line (a))."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Final

from agent_lab.rail import Rail
from agent_lab.writes import NOT_YET
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep
from t2_agentic_voice.events import AgentSpeechEnded, CallEnded, Event, UserTurnEnded
from t2_agentic_voice.ports import ChatRequest

CALL: Final = "call-1"
AT: Final = datetime(2026, 11, 24, 10, 0, tzinfo=UTC)
ASK: Final = "I'll add a note saying buy milk. Shall I add it?"
ASKED: Final = "Add a note: buy milk."
ADD: Final = ScriptedLLM.call_tool("add_note", text="buy milk")

# What the model answers each of the caller's words with, by a part of them: each round's steps
# in the turn, the first before any tool result, the next after one, and so on.
Script = Mapping[str, Sequence[Sequence[ScriptStep]]]


def talker(script: Script, *, done: str = "All right.") -> FunctionLLM:
    """A fake model that answers by the caller's last words (`script`), and with `done` once
    its rounds for them are spent; a write refused by the rail is answered by asking."""

    def answer(request: ChatRequest) -> Sequence[ScriptStep]:
        messages = list(request.messages)
        users = [n for n, m in enumerate(messages) if m.role == "user"]
        last = users[-1] if users else 0
        results = [m.content for m in messages[last:] if m.role == "tool"]
        if results and NOT_YET in results[-1]:
            return ScriptedLLM.reply(ASK)
        for words, rounds in script.items():
            if words in messages[last].content and len(results) < len(rounds):
                return rounds[len(results)]
        return ScriptedLLM.reply(done)

    return FunctionLLM(answer)


def said(turn: int | None, text: str = "Shall I add it?", played: float = 1.0) -> Event:
    """A reply that ended, answering the caller's `turn` (None: the greeting)."""
    return AgentSpeechEnded(call_id=CALL, turn_id=turn, at=AT, text=text, played_fraction=played)


def heard(turn: int, words: str = "Yes.", played: str | None = None) -> Event:
    """The caller's `turn` heard, begun over a reply of which `played` had played."""
    return UserTurnEnded(call_id=CALL, turn_id=turn, at=AT, heard=words, reply_played=played)


def ended() -> Event:
    """The call's end."""
    report = {"call_id": CALL, "agent": "lab-k3m9x2pq", "started_at": AT, "ended_at": AT}
    return CallEnded.model_validate(
        {"call_id": CALL, "at": AT, "report": report | {"ended_by": "hangup"}}
    )


async def seen(rail: Rail, *events: Event) -> None:
    """`events` handed to `rail` as the runtime hands them."""
    for event in events:
        await rail.observed(event)


def agreed() -> Sequence[Event]:
    """A reply to the caller's turn 0 that ended, and the caller's yes after it."""
    return (said(None, "Hello."), heard(0, "Add a note: milk."), said(0), heard(1))
