"""What the tests of our talker while a team's agent works share (`while_waiting="talker"`, plan
016, D-158): a fake chat model for the waiting talker, which answers by the caller's words alone
(the board note at the end of the turn's message set aside), and a text call of an agent with a
scripted brain and it.

The waiting model calls `cancel_request` for words with "never mind", `add_to_request` for words
that start with "actually", and else says `HERE`, after `pause_s` on the call's clock (its time
to its first token); once a tool's result is back, it says `CANCELLED` or `ADDED`. With
`fail`, each request fails as a provider's would (`ProviderError`)."""

from __future__ import annotations

from collections.abc import Sequence

from t2_agentic_voice import VoiceAgent
from t2_agentic_voice.agent.waiting_talker import ADD, CANCEL
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.domain.ports.chat_model import ChatRequest
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep, TextTurn

from tests.t2_agentic_voice.agent.brain_support import LANGUAGES, BrainTextCall, ScriptedBrain

HERE = "I'm here, still checking."
CANCELLED = "Okay, I've cancelled it."
ADDED = "Okay, I'll add that."


def waiting_llm(
    *, pause_s: float = 0.0, after_tool_s: float = 0.0, fail: bool = False
) -> FunctionLLM:
    """The waiting talker's fake model (the module's docstring); `after_tool_s`, its time to
    its first token once a tool's result is back."""

    def answer(request: ChatRequest) -> Sequence[ScriptStep]:
        if fail:
            return [ProviderError("server_error", True)]
        told = [m for m in request.messages if m.role != "system"]  # a language note may close
        if told[-1].role == "tool":
            (called,) = told[-2].tool_calls
            return [after_tool_s, *ScriptedLLM.reply(CANCELLED if called.name == CANCEL else ADDED)]
        words = said_of(request).lower()
        if "never mind" in words:
            return ScriptedLLM.call_tool(CANCEL)
        if words.startswith("actually"):
            return ScriptedLLM.call_tool(ADD)
        return [pause_s, *ScriptedLLM.reply(HERE)]

    return FunctionLLM(answer)


def said_of(request: ChatRequest) -> str:
    """The caller's words of `request`'s turn, its board note set aside."""
    return note_of(request)[0]


def note_of(request: ChatRequest) -> tuple[str, str]:
    """The caller's words of `request`'s turn and its board note."""
    said = [m.content for m in request.messages if m.role == "user"]
    words, _, note = said[-1].partition(" [")
    return words, note


def waiting_call(brain: ScriptedBrain, llm: FunctionLLM, language: str = "en") -> BrainTextCall:
    """A text call of an agent with `brain`, our talker answering on `llm` while it works."""
    agent = VoiceAgent(
        name="team",
        languages=LANGUAGES,
        brain=brain,
        while_waiting="talker",
    )
    return BrainTextCall(brain, agent=agent, llm=llm, language=language)


def played(turn: TextTurn) -> list[str]:
    """The clauses of the turn's reply that played to their end, its fixed phrases aside."""
    return [c.text for c in turn.clauses if not c.phrase and c.fate == "played"]
