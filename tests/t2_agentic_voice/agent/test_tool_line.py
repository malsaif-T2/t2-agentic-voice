"""The model's own progress line on each tool (agent/tool_line.py, `session.model_progress_line`):
the argument added, required and last, to each tool with a progress line and to no other (an
action, a tool with none, a tool that says it takes none, as a tool that changes things does, a
tool whose own parameter holds the name); taken off a call's JSON
before its tool runs, left as it came when there is none to take; and the guard's verdict on a
line, which passes plain short lines in the reply's language and refuses each kind of fault by
its reason. A talker's reply with the lines: test_talker_tool_line.py."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import BaseModel
from t2_agentic_voice.actions.runner import ToolRunner
from t2_agentic_voice.actions.tools import Tool, tool
from t2_agentic_voice.agent.tool_line import LINE, LINE_TOLD, ToolLines
from t2_agentic_voice.core.settings.guard import GuardSettings
from t2_agentic_voice.domain.ports.chat_model import ToolCallRequest


@tool(description="Search the notes.", progress="working")
async def search(query: str) -> str:
    return query


@tool(description="Quick.")
async def quick() -> str:
    return "done"


@tool(description="Add a note.", progress="working", model_line=False)
async def add_note(text: str) -> str:
    return text


class _Own(BaseModel):
    line_for_caller: str


async def _own(line_for_caller: str) -> str:
    return line_for_caller


OWN = Tool(
    name="own", description="Has its own.", parameters=_Own, function=_own, progress="working"
)


def _lines(*tools: Tool, evidence: tuple[str, ...] = (), stage_notes: bool = True) -> ToolLines:
    guard = GuardSettings(drop_stage_notes=stage_notes)
    return ToolLines(
        ToolRunner(tools), guard=guard, year=2026, evidence=lambda: evidence, names=("search",)
    )


def test_each_tool_with_a_progress_line_takes_the_line_required_and_last() -> None:
    runner = ToolRunner([search, quick, OWN, add_note])
    lines = _lines(search, quick, OWN, add_note)
    assert lines.offered == frozenset({"search"})
    shown = {schema.name: schema for schema in lines.schemas(runner.schemas())}
    own = dict(search.tool_schema().parameters)
    parameters: dict[str, Any] = dict(shown["search"].parameters)
    assert list(parameters["properties"]) == ["query", LINE]
    assert parameters["properties"][LINE] == {"type": "string", "description": LINE_TOLD}
    assert parameters["required"] == ["query", LINE]
    assert own == dict(search.tool_schema().parameters)  # the tool's own schema untouched
    assert shown["quick"] == quick.tool_schema() and shown["own"] == OWN.tool_schema()


def test_a_tool_that_says_it_takes_no_line_keeps_its_own_schema() -> None:
    """A tool that changes things (`model_line=False`): its line is said before the change is
    agreed, so it is shown as it is and its stock line is said."""
    assert add_note.model_line is False and search.model_line is True
    (shown,) = _lines(add_note).schemas([add_note.tool_schema()])
    assert shown == add_note.tool_schema()
    assert LINE not in shown.parameters["properties"]  # type: ignore[operator]


def test_the_line_is_said_in_words_that_name_no_screen() -> None:
    told = LINE_TOLD.casefold()
    assert not any(word in told for word in ("screen", "display", "click", "see"))


def test_the_line_is_taken_off_before_the_tool_runs() -> None:
    lines = _lines(search)
    given = json.dumps({"query": "dentist", LINE: "Let me look up your notes."})
    ran, line = lines.taken(ToolCallRequest(id="c-1", name="search", arguments=given))
    assert json.loads(ran.arguments) == {"query": "dentist"}
    assert (ran.id, ran.name, line) == ("c-1", "search", "Let me look up your notes.")


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("search", '{"query": "x"}'),  # none written
        ("search", "not json"),  # left for the runner to refuse
        ("search", '["a list"]'),
        ("search", ""),
        ("quick", json.dumps({LINE: "One moment."})),  # never offered it
        ("own", json.dumps({LINE: "its own value"})),  # its own parameter
    ],
)
def test_a_call_with_no_line_to_take_runs_as_it_came(name: str, arguments: str) -> None:
    call = ToolCallRequest(id="c-1", name=name, arguments=arguments)
    assert _lines(search, quick, OWN).taken(call) == (call, None)


def test_a_line_that_is_not_text_is_taken_off_and_is_none() -> None:
    call = ToolCallRequest(id="c-1", name="search", arguments=json.dumps({"query": "x", LINE: 3}))
    ran, line = _lines(search).taken(call)
    assert (json.loads(ran.arguments), line) == ({"query": "x"}, None)


@pytest.mark.parametrize(
    ("line", "language", "said"),
    [
        ("Let me look up your notes.", "en", "Let me look up your notes."),
        ("  Checking   the *slots*  now. ", "en", "Checking the slots now."),
        ("خلني أشوف ملاحظاتك", "ar-SA", "خلني أشوف ملاحظاتك"),
        ("لحظة، أبحث عن أي موعد متاح لك.", "ar", "لحظة، أبحث عن أي موعد متاح لك."),
    ],
)
def test_a_short_plain_line_in_the_replys_language_passes(
    line: str, language: str, said: str
) -> None:
    verdict = _lines(search).check(line, language)  # type: ignore[arg-type]
    assert (verdict.text, verdict.refused) == (said, None)


@pytest.mark.parametrize("line", ["", "   ", "**"])
def test_a_line_that_says_nothing_is_none(line: str) -> None:
    verdict = _lines(search).check(line, "en")
    assert (verdict.text, verdict.refused) == (None, None)


@pytest.mark.parametrize(
    ("line", "language", "reason"),
    [
        ("{looking: notes}", "en", "not_speech"),
        ("We need to check the notes first.", "ar-SA", "language"),
        ("(Waiting for the tool)", "en", "leak"),
        ("User: check notes", "en", "leak"),
        ("Let me look through every one of your saved notes for the right one now", "en", "long"),
        ("Checking note 3 for you.", "en", "number"),
        ("أشيك على الموعد ٣", "ar-SA", "number"),
        ("Checking booking 48213 now.", "en", "number"),
        ("Shall I check your notes?", "en", "question"),
        ("أشيك لك؟", "ar-SA", "question"),
        ("Yes, checking now.", "en", "yes_no"),
        ("Sure, one moment.", "en", "yes_no"),
        ("No problem, checking.", "en", "yes_no"),
        ("نعم، لحظة", "ar-SA", "yes_no"),
        ("لا، لحظة", "ar-SA", "yes_no"),
        ("Done, your note is saved.", "en", "done"),
        ("I've booked the slot for you.", "en", "done"),
        ("تم، لحظة", "ar-SA", "done"),
        ("لقيت الموعد", "ar-SA", "done"),
        ("Let me look up your notes.", "ar-SA", "language"),
        ("خلني أشوف ملاحظاتك", "en", "language"),
    ],
)
def test_each_fault_is_refused_by_its_reason(line: str, language: str, reason: str) -> None:
    verdict = _lines(search).check(line, language)  # type: ignore[arg-type]
    assert (verdict.text, verdict.refused) == (None, reason)


def test_a_number_the_calls_evidence_holds_is_still_no_digit() -> None:
    verdict = _lines(search, evidence=("booking 48213",)).check("Checking 48213 now.", "en")
    assert verdict.refused == "number"


def test_a_stage_note_is_read_as_the_settings_say() -> None:
    assert _lines(search).check("(Waiting) one moment", "en").refused == "leak"
    off = _lines(search, stage_notes=False).check("(Waiting) one moment", "en")
    assert off.refused is None
