"""The model's own progress line on each tool (agent/tool_line.py, `session.model_progress_line`):
the argument added, required and last, to each tool with a progress line and to no other (an
action, a tool with none, a tool that says it takes none, as a tool that changes things does, a
tool whose own parameter holds the name), described as one natural sentence in the reply's
language and register, named as the reply-language line names them; taken off a call's JSON
before its tool runs, and so is a stray line on a call never offered one (a tool with no progress
line, one that says it takes none, an action), never said; left as it came when there is none
to take or the tool's or action's own parameter holds the name; and the guard's verdict on a
line, which passes plain short sentences in the reply's language (the description's own examples
and one of 12 words among them) and refuses each kind of fault by its reason. A talker's reply
with the lines: test_talker_tool_line.py."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import BaseModel
from t2_agentic_voice.actions.runner import ToolRunner
from t2_agentic_voice.actions.tools import Tool, tool
from t2_agentic_voice.agent.prompt import reply_in
from t2_agentic_voice.agent.tool_line import EXAMPLES, LINE, LINE_TOLD, ToolLines, line_told
from t2_agentic_voice.core.settings.guard import GuardSettings
from t2_agentic_voice.domain.ports.chat_model import ToolCallRequest, ToolSchema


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


# A natural sentence of 12 words, the most a line may have.
TWELVE = "One moment, I am just pulling up the notes you asked for."


def _lines(*tools: Tool, evidence: tuple[str, ...] = (), stage_notes: bool = True) -> ToolLines:
    guard = GuardSettings(drop_stage_notes=stage_notes)
    return ToolLines(
        ToolRunner(tools), guard=guard, year=2026, evidence=lambda: evidence, names=("search",)
    )


def test_each_tool_with_a_progress_line_takes_the_line_required_and_last() -> None:
    runner = ToolRunner([search, quick, OWN, add_note])
    lines = _lines(search, quick, OWN, add_note)
    assert lines.offered == frozenset({"search"})
    shown = {schema.name: schema for schema in lines.schemas(runner.schemas(), "en")}
    own = dict(search.tool_schema().parameters)
    parameters: dict[str, Any] = dict(shown["search"].parameters)
    assert list(parameters["properties"]) == ["query", LINE]
    assert parameters["properties"][LINE] == {"type": "string", "description": line_told("en")}
    assert parameters["required"] == ["query", LINE]
    assert own == dict(search.tool_schema().parameters)  # the tool's own schema untouched
    assert shown["quick"] == quick.tool_schema() and shown["own"] == OWN.tool_schema()


def test_a_tool_that_says_it_takes_no_line_keeps_its_own_schema() -> None:
    """A tool that changes things (`model_line=False`): its line is said before the change is
    agreed, so it is shown as it is and its stock line is said."""
    assert add_note.model_line is False and search.model_line is True
    (shown,) = _lines(add_note).schemas([add_note.tool_schema()], "en")
    assert shown == add_note.tool_schema()
    assert LINE not in shown.parameters["properties"]  # type: ignore[operator]


@pytest.mark.parametrize(
    ("language", "register", "held", "said"),
    [
        ("en", "saudi", False, "in English"),
        ("ar-SA", "saudi", False, "in Arabic, in the Saudi dialect"),
        ("ar-SA", "msa", False, "in Modern Standard Arabic"),
        ("ar", "saudi", False, "in Arabic"),
        ("ar", "saudi", True, "in Arabic, in the Saudi dialect"),
        ("ar", "msa", True, "in Modern Standard Arabic"),
    ],
)
def test_the_line_is_asked_for_in_the_replys_language_and_register(
    language: str, register: str, held: bool, said: str
) -> None:
    told = line_told(language, register, held=held)  # type: ignore[arg-type]
    assert reply_in(language, register, held=held) == said  # type: ignore[arg-type]
    assert f"Say it {said}, as your reply is." in told


def test_the_line_is_asked_for_as_one_natural_sentence_never_a_label() -> None:
    told = line_told("en")
    assert "one short, natural sentence a person would say" in told
    assert "never a clipped label" in told
    assert all(f'"{example}"' in told for example in EXAMPLES)
    assert "{" not in told and "}" not in told


def test_the_line_is_said_in_words_that_name_no_screen() -> None:
    told = (LINE_TOLD + line_told("ar-SA")).casefold()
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
        ("own", json.dumps({LINE: "its own value"})),  # its own parameter
    ],
)
def test_a_call_with_no_line_to_take_runs_as_it_came(name: str, arguments: str) -> None:
    call = ToolCallRequest(id="c-1", name=name, arguments=arguments)
    assert _lines(search, quick, OWN).taken(call) == (call, None)


@pytest.mark.parametrize("name", ["quick", "add_note", "book"])
def test_a_stray_line_on_a_call_never_offered_one_is_taken_off_and_never_said(
    name: str,
) -> None:
    """The owner's try 5: a write (Google Docs' create) refused the argument it was never
    offered; a tool with no progress line and an action (`book`) are never offered it either."""
    book = ToolSchema(name="book", description="Book.", parameters={"type": "object"})
    lines = ToolLines(
        ToolRunner([search, quick, add_note]),
        guard=GuardSettings(),
        year=2026,
        evidence=lambda: (),
        actions=(book,),
    )
    given = json.dumps({"text": "milk", LINE: "One moment, saving it."})
    ran, line = lines.taken(ToolCallRequest(id="c-1", name=name, arguments=given))
    assert (json.loads(ran.arguments), line) == ({"text": "milk"}, None)


def test_an_action_whose_own_parameter_holds_the_name_keeps_it() -> None:
    own = ToolSchema(
        name="note",
        description="Note.",
        parameters={"type": "object", "properties": {LINE: {"type": "string"}}},
    )
    lines = ToolLines(
        ToolRunner([search]), guard=GuardSettings(), year=2026, evidence=lambda: (), actions=(own,)
    )
    call = ToolCallRequest(id="c-1", name="note", arguments=json.dumps({LINE: "its own"}))
    assert lines.taken(call) == (call, None)


def test_a_line_that_is_not_text_is_taken_off_and_is_none() -> None:
    call = ToolCallRequest(id="c-1", name="search", arguments=json.dumps({"query": "x", LINE: 3}))
    ran, line = _lines(search).taken(call)
    assert (json.loads(ran.arguments), line) == ({"query": "x"}, None)


@pytest.mark.parametrize(
    ("line", "language", "said"),
    [
        ("Let me look up your notes.", "en", "Let me look up your notes."),
        *((example, "en", example) for example in EXAMPLES),
        ("Let me check that.", "en", "Let me check that."),
        (TWELVE, "en", TWELVE),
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
        (TWELVE.replace("the notes", "all the notes"), "en", "long"),  # 13 words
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
