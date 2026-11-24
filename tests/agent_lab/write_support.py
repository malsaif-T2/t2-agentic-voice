"""What the tests of Agent Lab's writes in calls held in text share (D-142): the caller's words
that ask for a note and the agent's question back (`ASKED`, `ASK`), the model's call of the
notes server's `add_note` for it (`ADD`), and a fake model that answers by the caller's last
words (`talker`), asking again whenever the rail refused its write (writes.py's line (a))."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from agent_lab.writes import NOT_YET
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep
from t2_agentic_voice.ports import ChatRequest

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
