"""What a team's LangGraph agent says while it works (D-150), in whole calls on the virtual clock
(a `TextCall` of `TeamAgent` over `create_agent`):

- **Their sentence before a tool call** is said as their model call ends, before the tool runs,
  with a model that streams as ChatGroq's gpt-oss-120b did in the owner's example (fake_agent.py's
  `groq_shaped`), a sentence with no full stop included; inside one model call nothing changes.
- **A tool's own line** (LangGraph's stream writer, `{"say": ...}`) is said at once, worded in the
  caller's language read from the run's config (`TeamAgent.LANGUAGE_KEY`), in that language's
  voice; the key is the language of the caller's words, so an English question in a call joined
  in Arabic gets the English line; the team's own `configurable` keys are kept, and the tag never
  reaches their thread.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from langchain.agents import create_agent
from langchain_core.tools import tool
from langgraph.config import get_config, get_stream_writer
from t2_agentic_voice import Language, TeamAgent, VoiceAgent
from t2_agentic_voice.agent.talker import Talker, TalkerCall
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.brain_lines import WAITING_LINES
from t2_agentic_voice.evals import TextCall, TextTurn

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    FakeTool,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import collect, opened, texts_of, turn

ASKED = "How do I reset my password?"
ANSWER = "Open the staff portal and choose Forgot password."
SEARCH = FakeCall(name="search_guides", args={"question": "password"})
GUIDE = "Open the staff portal, choose Forgot password."
# The help desk's own line while it searches, in each language it words it in.
SEARCHING = {"en": "Searching the guides.", "ar-SA": "أبحث في الأدلة."}


class _Call(TextCall):
    """A text call of an agent whose brain is `TeamAgent(graph)`, `fake`'s model and tools (and
    `waits`, each a tool's sleep) waiting on the call's clock."""

    def __init__(
        self,
        graph: Any,
        fake: FakeAgent,
        *,
        language: LanguageTag = "en",
        waits: list[Callable[[float], Awaitable[None]]] | None = None,
    ) -> None:
        languages = [Language.english(greeting="Hello."), Language.saudi_arabic(greeting="هلا.")]
        voice = VoiceAgent(name="team", languages=languages, brain=TeamAgent(graph))
        super().__init__(voice, language=language)
        self.fake, self.waits = fake, waits

    def _talker(self, call: TalkerCall, settings: VoiceSettings, clock: Clock) -> Talker:
        self.fake.sleep = clock.sleep
        if self.waits is not None:
            self.waits.append(clock.sleep)
        return super()._talker(call, settings, clock)


def _said(turn: TextTurn) -> list[tuple[str, str]]:
    return [(clause.text, clause.language) for clause in turn.clauses]


def test_their_sentence_before_a_tool_call_is_said_before_the_tool_runs() -> None:
    fake = FakeAgent(
        [FakeReply(text="Let me look that up", calls=(SEARCH,)), ANSWER],
        tools={"search_guides": FakeTool(text=GUIDE, after_s=6.0)},
        groq_shaped=True,
    )

    async def scene() -> None:
        async with _Call(fake_graph(fake), fake) as call:
            asked = await call.user(ASKED)
            await call.advance(3.0)  # the search runs until 6 s
            assert _said(asked) == [("Let me look that up", "en")]
            await call.advance(10.0)
            assert _said(asked) == [("Let me look that up", "en"), (ANSWER, "en")]

    asyncio.run(scene())
    assert fake.seen == (SEARCH,)


def test_inside_one_model_call_an_english_sentence_is_still_said_whole() -> None:
    fake = FakeAgent(
        ["Open the staff portal, choose Forgot password, then follow the link."],
        groq_shaped=True,
        words_per_s=2.0,
    )

    async def scene() -> None:
        async with _Call(fake_graph(fake), fake) as call:
            asked = await call.user(ASKED)
            await call.advance(4.0)  # half the sentence came, with two commas
            assert _said(asked) == []
            await call.advance(10.0)
            assert [text for text, _ in _said(asked)] == [
                "Open the staff portal, choose Forgot password, then follow the link."
            ]

    asyncio.run(scene())


def _helpdesk(fake: FakeAgent, waits: list[Callable[[float], Awaitable[None]]]) -> Any:
    """A help desk whose search says a line of its own in the caller's language, then searches
    for 6 s on the call's clock."""

    @tool
    async def search_guides(question: str) -> str:
        """Search the help desk's guides."""
        language = get_config()["configurable"].get(TeamAgent.LANGUAGE_KEY, "en")
        get_stream_writer()({"say": SEARCHING.get(language, SEARCHING["en"])})
        await waits[-1](6.0)
        return GUIDE

    return create_agent(fake_chat_model(fake), tools=[search_guides])


def test_a_tools_own_line_is_said_at_once_in_the_callers_language() -> None:
    fake = FakeAgent([FakeReply(calls=(SEARCH,)), "افتح بوابة الموظفين."], groq_shaped=True)
    waits: list[Callable[[float], Awaitable[None]]] = []
    working = set(WAITING_LINES["working"]["ar-SA"])

    async def scene() -> None:
        async with _Call(_helpdesk(fake, waits), fake, language="ar-SA", waits=waits) as call:
            asked = await call.user("كيف أغير كلمة المرور؟")
            await call.advance(3.0)  # past the working line's time, the search still running
            assert _said(asked) == [(SEARCHING["ar-SA"], "ar-SA")]
            await call.advance(10.0)
            assert _said(asked) == [
                (SEARCHING["ar-SA"], "ar-SA"),
                ("افتح بوابة الموظفين.", "ar-SA"),
            ]
            assert not working & {text for text, _ in _said(asked)}

    asyncio.run(scene())


def test_an_english_question_in_a_call_joined_in_arabic_gets_the_tools_english_line() -> None:
    # the call holds its join language for speech-to-text, so the turn is heard as ar-SA
    fake = FakeAgent([FakeReply(calls=(SEARCH,)), ANSWER], groq_shaped=True)
    waits: list[Callable[[float], Awaitable[None]]] = []

    async def scene() -> None:
        async with _Call(_helpdesk(fake, waits), fake, language="ar-SA", waits=waits) as call:
            asked = await call.user("How do I reset my password for the staff portal?")
            await call.advance(3.0)
            assert _said(asked) == [(SEARCHING["en"], "en")]
            await call.advance(10.0)
            assert _said(asked) == [(SEARCHING["en"], "en"), (ANSWER, "en")]

    asyncio.run(scene())


def test_the_runs_config_carries_the_turns_language_and_keeps_the_teams_keys() -> None:
    seen: list[dict[str, Any]] = []

    @tool
    async def search_guides(question: str) -> str:
        """Search the help desk's guides."""
        seen.append(dict(get_config()["configurable"]))
        return GUIDE

    fake = FakeAgent([FakeReply(calls=(SEARCH,)), ANSWER], words_per_s=1000)
    graph = create_agent(fake_chat_model(fake), tools=[search_guides])
    call = opened(graph, config={"configurable": {"desk": "riyadh"}})
    asyncio.run(collect(call, turn(ASKED)))
    (configurable,) = seen
    assert configurable[TeamAgent.LANGUAGE_KEY] == "en" and configurable["desk"] == "riyadh"
    assert TeamAgent.LANGUAGE_KEY == "t2v_language"
    assert not any("t2v_language" in text for text in asyncio.run(texts_of(call)))
