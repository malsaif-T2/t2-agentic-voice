"""The talker with the model's own progress line (agent/turn.py, agent/tool_calls.py,
agent/tool_line.py; `session.model_progress_line`). Off: the tools offered, the calls run and the
progress line given exactly as before. On: each tool with a progress line offered the line, but
one that says it takes none (a tool that changes things), whose stock line is given; the line
asked for in the reply's language and register (a Saudi turn's in the Saudi dialect, an MSA
turn's in MSA, a call held in MSA's in MSA, an English one's in English); the
line taken off before every kind of tool runs (a function's, a strict parameters model's, the
knowledge tool), so the tool and its start never see it, while the model's next request holds its
call as it wrote it; the line the guard passes given with the progress line, the soonest tool's
first; a refused one logged by its reason alone and the stock line kept; none written, none
given."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict
from t2_agentic_voice.actions.knowledge import knowledge_tool
from t2_agentic_voice.actions.runner import ToolRunner
from t2_agentic_voice.actions.tools import Tool, tool
from t2_agentic_voice.agent.prompt import tool_definitions
from t2_agentic_voice.agent.talker import ProgressDue, TalkerEvent, ToolBegan
from t2_agentic_voice.agent.tool_line import LINE, line_told
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.domain.ports.chat_model import ToolCallRequest
from t2_agentic_voice.domain.ports.knowledge import Passage
from t2_agentic_voice.testing.knowledge_fake import FakeKnowledgeBase

from tests.leaks import holding, shown
from tests.t2_agentic_voice.agent.chat_support import FakeChat, calls, reply, said, talker

TURN = TalkerTurn(turn_id=1, words="Do I have a note about the dentist?", language="en")
ON = VoiceSettings.model_validate({"env": "test", "session": {"model_progress_line": True}})
OFF = VoiceSettings(env="test")
OWN_LINE = "Let me look up your notes."
ran: list[dict[str, Any]] = []


@tool(description="Search the notes.", progress="searching", progress_after_s=1.5)
async def notes(query: str) -> str:
    ran.append({"query": query})
    return "a note about the dentist on Sunday"


@tool(description="Read the calendar.", progress="searching", progress_after_s=0.5)
async def calendar(day: str) -> str:
    ran.append({"day": day})
    return "free"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str


async def _add(title: str) -> str:
    ran.append({"title": title})
    return "added"


STRICT = Tool(
    name="add_note",
    description="Add a note.",
    parameters=_Strict,
    function=_add,
    progress="searching",
)
WRITE = STRICT.model_copy(update={"name": "save_note", "model_line": False})


def _call(name: str, call_id: str = "c-1", **arguments: Any) -> ToolCallRequest:
    return ToolCallRequest(id=call_id, name=name, arguments=json.dumps(arguments))


def _progress(events: list[TalkerEvent]) -> list[ProgressDue]:
    return [event for event in events if isinstance(event, ProgressDue)]


def test_off_the_tools_calls_and_progress_line_are_as_before() -> None:
    ran.clear()
    model = FakeChat(calls(_call("notes", query="dentist")), said("You have one."))
    events = reply(talker(model, notes, settings=OFF), TURN)
    assert model.requests[0].tools == tool_definitions(ToolRunner([notes]))
    began = [event for event in events if isinstance(event, ToolBegan)]
    assert [b.arguments for b in began] == ['{"query": "dentist"}']
    assert _progress(events) == [
        ProgressDue(tool="notes", key="searching", language="en", after_s=1.5)
    ]
    assert ran == [{"query": "dentist"}]


def test_off_a_line_the_model_writes_anyway_reaches_the_runner_as_written() -> None:
    model = FakeChat(calls(_call("add_note", title="x", **{LINE: OWN_LINE})), said("Sorry."))
    events = reply(talker(model, STRICT, settings=OFF), TURN)
    assert _progress(events)[0].line is None
    tool_message = [m.content for m in model.requests[1].messages if m.role == "tool"]
    assert "error" in tool_message[0]  # the strict model refused the unknown argument


def test_on_each_tool_with_a_progress_line_is_offered_the_line() -> None:
    model = FakeChat(said("Hello."))
    reply(talker(model, notes, settings=ON), TURN)
    (schema,) = model.requests[0].tools
    assert schema.parameters["required"] == ["query", LINE]


def test_on_a_tool_that_takes_no_line_is_offered_as_it_is_and_keeps_its_stock_line() -> None:
    model = FakeChat(calls(_call("save_note", title="milk")), said("Saved."))
    events = reply(talker(model, notes, WRITE, settings=ON), TURN)
    shown = {schema.name: schema for schema in model.requests[0].tools}
    assert shown["save_note"] == WRITE.tool_schema()
    assert shown["notes"].parameters["required"] == ["query", LINE]
    assert _progress(events) == [
        ProgressDue(tool="save_note", key="searching", language="en", after_s=2.6)
    ]


def test_on_a_line_written_on_a_tool_that_takes_none_is_taken_off_and_its_stock_line_kept() -> None:
    """The owner's try 5 of plan 012: the model, which sees the line on the other tools, wrote
    one on a write too (Google Docs' create), whose strict model refused it."""
    ran.clear()
    written = {"title": "milk", LINE: OWN_LINE}
    model = FakeChat(calls(_call("save_note", **written)), said("Saved."))
    events = reply(talker(model, notes, WRITE, settings=ON), TURN)
    (began,) = [event for event in events if isinstance(event, ToolBegan)]
    assert json.loads(began.arguments) == {"title": "milk"} and ran == [{"title": "milk"}]
    tool_message = [m.content for m in model.requests[1].messages if m.role == "tool"]
    assert "error" not in tool_message[0]
    assert _progress(events) == [
        ProgressDue(tool="save_note", key="searching", language="en", after_s=2.6)
    ]


@pytest.mark.parametrize(
    ("words", "language", "held", "told"),
    [
        (TURN.words, "en", None, line_told("en")),
        ("وش عندي من ملاحظات؟", "ar-SA", None, line_told("ar-SA", "saudi")),
        ("هل لدي ملاحظة عن الطبيب؟", "ar-SA", None, line_told("ar-SA", "msa")),
        ("وش عندي من ملاحظات؟", "ar-SA", "msa", line_told("ar-SA", "msa", held=True)),
    ],
)
def test_on_the_line_is_asked_for_in_the_replys_language_and_register(
    words: str, language: str, held: str | None, told: str
) -> None:
    session, register = {"model_progress_line": True}, {"fixed_register": held}
    settings = VoiceSettings.model_validate({"env": "test", "session": session, "words": register})
    turn = TalkerTurn(turn_id=1, words=words, language=language[:2])
    model = FakeChat(said("Hello."))
    reply(talker(model, notes, settings=settings, language=language), turn)  # type: ignore[arg-type]
    (schema,) = model.requests[0].tools
    properties = schema.parameters["properties"]
    assert isinstance(properties, dict) and isinstance(line := properties[LINE], dict)
    assert line["description"] == told


@pytest.mark.parametrize("kind", ["function", "strict", "knowledge"])
def test_on_the_line_is_taken_off_before_every_kind_of_tool_runs(kind: str) -> None:
    ran.clear()
    kb = FakeKnowledgeBase(
        passages=[Passage(id="made-up-1", title="Notes", text="Sunday.", score=0.9)]
    )
    knowledge = knowledge_tool(kb, description="Search the guide.", progress="searching")
    tools: dict[str, tuple[Tool, dict[str, Any]]] = {
        "function": (notes, {"query": "dentist"}),
        "strict": (STRICT, {"title": "dentist"}),
        "knowledge": (knowledge, {"query": "dentist"}),
    }
    chosen, own = tools[kind]
    written = {**own, LINE: OWN_LINE}
    model = FakeChat(calls(_call(chosen.name, **written)), said("Done."))
    events = reply(talker(model, chosen, settings=ON), TURN)
    (began,) = [event for event in events if isinstance(event, ToolBegan)]
    assert json.loads(began.arguments) == own
    tool_message = [m.content for m in model.requests[1].messages if m.role == "tool"]
    assert "error" not in tool_message[0]
    if kind != "knowledge":
        assert ran == [own]
    else:
        assert [search.query for search in kb.searches] == ["dentist"]
    (asked,) = [m for m in model.requests[1].messages if m.tool_calls]
    assert json.loads(asked.tool_calls[0].arguments) == written  # as the model wrote it
    assert _progress(events)[0].line == OWN_LINE


def test_on_the_soonest_tools_line_goes_with_the_progress_line() -> None:
    model = FakeChat(
        calls(
            _call("notes", "c-1", query="dentist", **{LINE: "Searching your notes."}),
            _call("calendar", "c-2", day="Sunday", **{LINE: "Checking your calendar."}),
        ),
        said("You are free."),
    )
    (due,) = _progress(reply(talker(model, notes, calendar, settings=ON), TURN))
    assert (due.tool, due.after_s, due.line) == ("calendar", 0.5, "Checking your calendar.")


def test_on_no_line_written_gives_the_stock_line() -> None:
    model = FakeChat(calls(_call("notes", query="dentist")), said("You have one."))
    (due,) = _progress(reply(talker(model, notes, settings=ON), TURN))
    assert due == ProgressDue(tool="notes", key="searching", language="en", after_s=1.5)


def test_on_a_refused_line_keeps_the_stock_line_logged_by_its_reason_alone(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    refused = "Yes, saving note 4417 for you."
    model = FakeChat(calls(_call("notes", query="x", **{LINE: refused})), said("Saved."))
    (due,) = _progress(reply(talker(model, notes, settings=ON), TURN))
    assert due.line is None
    [record] = [r for r in caplog.records if r.getMessage() == "talker_progress_line_refused"]
    fields = record.fields  # type: ignore[attr-defined]
    assert (fields["tool"], fields["reason"], fields["turn_id"]) == ("notes", "number", 1)
    assert holding(refused, shown(caplog=caplog)) == []
    assert holding("4417", shown(caplog=caplog)) == []


def test_on_a_line_for_a_reply_moved_to_arabic_is_read_in_arabic() -> None:
    arabic = TalkerTurn(turn_id=1, words="عندي ملاحظة عن الدكتور؟", language="ar")
    model = FakeChat(
        calls(_call("notes", query="dentist", **{LINE: "خلني أشوف ملاحظاتك"})), said("ايه.")
    )
    (due,) = _progress(reply(talker(model, notes, settings=ON, language="ar-SA"), arabic))
    assert (due.language, due.line) == ("ar-SA", "خلني أشوف ملاحظاتك")
