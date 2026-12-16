"""The waiting talker (plan 016, D-158; agent/waiting_talker.py): the setting
`VoiceAgent.while_waiting`, "lines" by default and "talker" only beside a brain; the talker built
for an agent with a brain under "talker", on the call's chat model, of a declaration derived from
the team's, its two tools alone; the board note at the end of the turn's own message, after the
switch note; and a reply that calls a tool, with or without the arguments it never takes.
Every sentence is written for the test."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from t2_agentic_voice import ConfigurationError, TeamTurn, VoiceAgent
from t2_agentic_voice.agent.prompt import compose_prompt
from t2_agentic_voice.agent.talker import (
    ChatTalker,
    TalkerCall,
    ToolBegan,
    ToolEnded,
    brain_talkers,
)
from t2_agentic_voice.agent.team_talker import TeamTalker
from t2_agentic_voice.agent.waiting_talker import (
    ADD,
    ADDED,
    CANCEL,
    CANCELLED,
    MOST_QUOTED,
    PROMPT,
    board_note,
    waiting_agent,
)
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import (
    Conversation,
    PastTurn,
    SaidClause,
    SaidReply,
    TalkerTurn,
)
from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.core.settings.llm import LlmSettings
from t2_agentic_voice.core.settings.stt import SttSettings

from tests.t2_agentic_voice.agent.chat_support import (
    ENGLISH,
    SAUDI,
    FakeChat,
    call,
    calls,
    reply,
    said,
)
from tests.t2_agentic_voice.fakes import FakeClock

CALLER = Caller(subject="made-up-subject")
CALL = TalkerCall(call_id="call-1", caller=CALLER, language="en")
DETECTED = VoiceSettings(env="test", stt=SttSettings(live_language="detected"))
NOTE = board_note("Book me a flight to Jeddah.", asked_s=14.2, status="Checking the flights.")


async def their_agent(turn: TeamTurn) -> AsyncIterator[str]:
    yield f"Done: {turn.text}."


def _agent(**fields: object) -> VoiceAgent:
    return VoiceAgent(
        name="team",
        languages=[SAUDI, ENGLISH],
        brain=their_agent,
        **fields,  # type: ignore[arg-type]
    )


def _waiting(settings: VoiceSettings, chat: FakeChat, clock: FakeClock) -> ChatTalker:
    """The waiting talker of one call of `_agent(while_waiting="talker")`."""
    talker = brain_talkers(_agent(while_waiting="talker"), settings, chat)(CALL, clock)
    assert isinstance(talker, TeamTalker) and isinstance(talker.waiting, ChatTalker)
    return talker.waiting


def test_lines_is_the_default_and_talker_needs_a_brain() -> None:
    assert _agent().while_waiting == "lines"
    assert _agent(while_waiting="talker").while_waiting == "talker"
    with pytest.raises(ConfigurationError, match="while_waiting") as refused:
        VoiceAgent(name="team", languages=[ENGLISH], instructions="Help.", while_waiting="talker")
    assert "needs a brain" in str(refused.value) and "FIX:" in str(refused.value)
    with pytest.raises(ConfigurationError, match="while_waiting"):
        _agent(while_waiting="chat")


def test_lines_builds_no_waiting_talker_and_needs_no_chat_model() -> None:
    talker = brain_talkers(_agent(), DETECTED, None)(CALL, FakeClock())
    assert isinstance(talker, TeamTalker) and talker.waiting is None


def test_talker_with_no_chat_model_is_refused_naming_the_field() -> None:
    with pytest.raises(ConfigurationError, match="while_waiting") as refused:
        brain_talkers(_agent(while_waiting="talker"), DETECTED, None)
    assert refused.value.details == {"field": "while_waiting"}


def test_the_waiting_talker_runs_a_derived_declaration_with_its_two_tools_alone() -> None:
    team = _agent(while_waiting="talker", framing="general", time_zone=timedelta(hours=3))
    derived = waiting_agent(team)
    assert derived.brain is None and derived.instructions == PROMPT
    assert (derived.name, derived.framing, derived.time_zone) == ("team", "general", team.time_zone)
    assert [each.tag for each in derived.languages] == ["ar-SA", "en"]
    assert [tool.name for tool in derived.tools] == [CANCEL, ADD]
    # Under `detected`, the library's talker gets `switch_language` too; the waiting talker never.
    waiting = _waiting(DETECTED, FakeChat(), FakeClock())
    assert [tool.name for tool in waiting.runner.tools] == [CANCEL, ADD]
    assert PROMPT in compose_prompt(derived, language="en", today=FakeClock().wall().date())


def test_the_board_says_what_is_pending_or_that_the_answer_is_ready() -> None:
    assert NOTE == (
        '[The agent is still working on the caller\'s request: "Book me a flight to Jeddah.", '
        'asked 14 s ago. Its last status: "Checking the flights.". You do not know the answer '
        "yet.]"
    )
    assert "Its last status" not in board_note("Book it.", asked_s=3)
    ready = board_note("Book it.", asked_s=30, ready=True)
    assert ready.startswith("[The agent's answer to the caller's request \"Book it.\" is ready")
    assert "not even whether it worked" in ready and ready.endswith("]")


def test_the_board_quotes_the_words_on_one_line_with_no_bracket_and_cut_when_long() -> None:
    note = board_note('Say "hi" [now]\nplease', asked_s=1)
    assert "\"Say 'hi' (now) please\"" in note and note.count("[") == note.count("]") == 1
    long = board_note("word " * 200, asked_s=1)
    quoted = long.split('"')[1]
    assert len(quoted) == MOST_QUOTED and quoted.endswith("…")


def _turn(note: str | None = None) -> TalkerTurn:
    """ "Hello?" said while their agent works, after an English request and its working line."""
    asked = PastTurn(turn_id=0, words="Book me a flight to Jeddah.", fate="answered", reply_id=1)
    line = SaidClause(text="One moment.", fate="played", played_fraction=1.0)
    history = Conversation(
        turns=(asked,), replies=(SaidReply(reply_id=1, turn_id=0, clauses=(line,)),)
    )
    return TalkerTurn(turn_id=1, words="Hello?", conversation=history, note=note)


def test_the_turn_s_message_ends_with_the_board_after_the_switch_note() -> None:
    chat = FakeChat(said("Yes, I'm here."))
    settings = VoiceSettings(env="test", llm=LlmSettings(switch_note=True))
    clock = FakeClock()
    arabic = SaidClause(text="لحظة من فضلك.", fate="played", played_fraction=1.0)
    asked = PastTurn(turn_id=0, words="ابي رحلة لجدة", fate="answered", reply_id=1)
    history = Conversation(
        turns=(asked,), replies=(SaidReply(reply_id=1, turn_id=0, clauses=(arabic,)),)
    )
    turn = TalkerTurn(turn_id=1, words="Hello?", conversation=history, note=NOTE)
    events = reply(_waiting(settings, chat, clock), turn, clock=clock)
    last = chat.requests[0].messages[-1].content
    assert last == f"Hello? [The caller speaks English: reply in English.] {NOTE}"
    assert [e.text for e in events if hasattr(e, "text")] == ["Yes, I'm here."]


def test_a_turn_with_no_note_reads_as_it_did() -> None:
    chat = FakeChat(said("Yes, I'm here."))
    clock = FakeClock()
    reply(_waiting(VoiceSettings(env="test"), chat, clock), _turn(), clock=clock)
    assert chat.requests[0].messages[-1].content == "Hello?"


@pytest.mark.parametrize(("name", "given"), [(CANCEL, CANCELLED), (ADD, ADDED)])
def test_a_tool_call_is_begun_and_done_even_with_arguments_it_never_takes(
    name: str, given: str
) -> None:
    chat = FakeChat(calls(call(name, request="all of it")), said("Okay."))
    clock = FakeClock()
    events = reply(_waiting(VoiceSettings(env="test"), chat, clock), _turn(NOTE), clock=clock)
    began = [e for e in events if isinstance(e, ToolBegan)]
    ended = [e for e in events if isinstance(e, ToolEnded)]
    assert [e.tool for e in began] == [name] and [e.ok for e in ended] == [True]
    assert given in ended[0].result
    offered = [tool.name for tool in chat.requests[0].tools]
    assert offered == [CANCEL, ADD]


def test_the_waiting_talker_runs_at_medium_effort_on_a_model_that_takes_it() -> None:
    high = VoiceSettings(env="test", llm=LlmSettings(reasoning_effort="high"))
    assert _waiting(high, FakeChat(), FakeClock()).settings.llm.reasoning_effort == "medium"
    other = LlmSettings(provider="openai", model="gpt-5.5", reasoning_effort="none")
    kept = VoiceSettings(env="test", llm=other)
    assert _waiting(kept, FakeChat(), FakeClock()).settings.llm.reasoning_effort == "none"
