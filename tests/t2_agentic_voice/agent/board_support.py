"""What the tests of a talker with a board share (plan 020): an agent that declares one, a talker
of it on a scripted model, and the note its request ends with."""

from __future__ import annotations

from collections.abc import Sequence

from t2_agentic_voice.actions.tools import Tool
from t2_agentic_voice.agent.events import ClauseBlocked, SpokenClause, TalkerEvent
from t2_agentic_voice.agent.talker import ChatTalker
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.board import Board
from t2_agentic_voice.domain.declaration import Language, VoiceAgent
from t2_agentic_voice.domain.ports.chat_model import ChatRequest

from tests.t2_agentic_voice.agent.chat_support import (
    ENGLISH,
    INSTRUCTIONS,
    MSA,
    SAUDI,
    FakeChat,
    talker,
)
from tests.t2_agentic_voice.fakes import FakeClock

ASKED = TalkerTurn(turn_id=1, words="How is it going?", language="en")
NEWS = TalkerTurn(turn_id=2, words="", app=True, language="en")


def board_agent(
    board: Board | None, *tools: Tool, languages: Sequence[Language] = (SAUDI, MSA, ENGLISH)
) -> VoiceAgent:
    """The tests' agent, with `tools`, in front of a worker whose note `board` gives."""
    tags = {language.tag for language in languages}
    instructions = {tag: text for tag, text in INSTRUCTIONS.items() if tag in tags}
    return VoiceAgent(
        name="helper",
        languages=list(languages),
        instructions=instructions,
        tools=tools,
        board=board,
    )


def board_talker(
    model: FakeChat,
    board: Board | None,
    *tools: Tool,
    clock: FakeClock | None = None,
    language: LanguageTag = "en",
    settings: VoiceSettings | None = None,
) -> ChatTalker:
    """A call's talker of `board_agent(board, *tools)`."""
    declared = board_agent(board, *tools)
    return talker(
        model, *tools, clock=clock, language=language, settings=settings, declared=declared
    )


def asked_now(request: ChatRequest) -> str:
    """The message of the turn a first request answers, its last."""
    last = request.messages[-1]
    assert last.role == "user"
    return last.content


def spoken(events: Sequence[TalkerEvent]) -> list[str]:
    """The clauses said, in order."""
    return [event.text for event in events if isinstance(event, SpokenClause)]


def blocked(events: Sequence[TalkerEvent]) -> list[str]:
    """The clauses the output guard blocked, in order."""
    return [event.text for event in events if isinstance(event, ClauseBlocked)]
