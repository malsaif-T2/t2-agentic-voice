"""An agent's definition (agent_lab/definition.py) and its format number
(agent_lab/definition_format.py): the limits table exactly as the plan has it, the default
greetings in the owner's kept wordings, one Arabic at most, a mock tool's delay from 0 to 10 s,
its schema as the model is shown it; the format number refused in our words when it is missing,
a bool, zero or newer, a list parsed where the model holds a tuple, a copy upgraded and the
input left alone, and a pretend step applied."""

from __future__ import annotations

import json
from typing import Any

import pytest
from agent_lab import definition_format
from agent_lab.definition import (
    DEFAULT_GREETINGS,
    LIMITS,
    Definition,
    MockTool,
    characters_of,
    schema_of,
)
from agent_lab.definition_format import FORMAT, FormatError, upgraded, upgraded_text
from pydantic import ValidationError

from tests.agent_lab.drafts import base, mock


def test_the_limits_are_the_plans() -> None:
    assert LIMITS.model_dump() == {
        "title_characters": 60,
        "languages": 2,
        "greeting_characters": 200,
        "instructions_characters": 6000,
        "tools": 8,
        "tools_warned_past": 5,
        "tool_characters": 24000,
        "tool_description_characters": 400,
        "parameters": 8,
        "reply_characters": 2000,
        "delay_s": 10.0,
        "mcp_servers": 3,
        "server_key_characters": 32,
        "label_characters": 60,
        "address_characters": 2000,
        "address_schemes": ("http", "https"),
        "remote_name_characters": 128,
        "schema_characters": 8192,
        "schema_properties": 20,
        "token_characters": 4096,
        "document_groups": 10,
        "group_name_characters": 60,
        # The document groups' caps: the plan's, and the owner's of 2026-11-30.
        "group_description_characters": 400,
        "groups": 30,
        "group_documents": 50,
        "group_chunks": 2000,
        "document_name_characters": 120,
        "document_bytes": 10 * 1024 * 1024,
        "pdf_pages": 300,
        "originals_bytes": 1024 * 1024 * 1024,
    }


def test_the_default_greetings_are_the_owners_kept_wordings() -> None:
    assert DEFAULT_GREETINGS == {
        "ar-SA": "هلا، كيف أقدر أخدمك؟",
        "ar": "مرحبًا، كيف يمكنني مساعدتك؟",
        "en": "Hi, how can I help you today?",
    }
    for tag, greeting in DEFAULT_GREETINGS.items():
        upgraded(base(languages=[tag], greetings={tag: greeting}))


@pytest.mark.parametrize(
    "languages", [["ar-SA"], ["ar"], ["en"], ["ar-SA", "en"], ["ar", "en"], ["en", "ar"]]
)
def test_one_arabic_and_english_are_taken(languages: list[str]) -> None:
    greetings = dict.fromkeys(languages, "Hello there.")
    assert upgraded(base(languages=languages, greetings=greetings)).languages == tuple(languages)


def test_both_arabics_are_refused_at_the_field() -> None:
    greetings = {"ar-SA": "هلا", "ar": "مرحبًا"}
    with pytest.raises(ValidationError) as refused:
        upgraded(base(languages=["ar-SA", "ar"], greetings=greetings))
    (detail,) = refused.value.errors()
    assert detail["loc"] == ("languages",)


@pytest.mark.parametrize("delay", [0, 0.5, 10])
def test_a_mock_tools_delay_is_0_to_10_s(delay: float) -> None:
    (tool,) = upgraded(base(tools=[mock(delay_s=delay)])).tools
    assert isinstance(tool, MockTool) and tool.delay_s == delay


def test_a_mock_tools_schema_is_its_rows() -> None:
    tool = MockTool.model_validate_json(
        json.dumps(
            mock(
                parameters=[
                    {"name": "day", "type": "string", "description": "The day."},
                    {"name": "count", "type": "integer", "required": False},
                ]
            )
        )
    )
    assert schema_of(tool) == {
        "type": "object",
        "properties": {
            "day": {"type": "string", "description": "The day."},
            "count": {"type": "integer"},
        },
        "required": ["day"],
        "additionalProperties": False,
    }
    compact = '{"type":"object","properties":{"day":{"type":"string","description":"The day."},'
    compact += '"count":{"type":"integer"}},"required":["day"],"additionalProperties":false}'
    assert characters_of(tool) == len(tool.description) + len(compact)
    bare = MockTool.model_validate_json(json.dumps(mock(parameters=[])))
    assert "required" not in schema_of(bare)


@pytest.mark.parametrize(
    ("raw", "fault"),
    [
        ({"title": "No format"}, "missing"),
        (base(format=True), "not_whole"),
        (base(format=False), "not_whole"),
        (base(format=0), "not_whole"),
        (base(format=-1), "not_whole"),
        (base(format=1.0), "not_whole"),
        (base(format="1"), "not_whole"),
        (base(format=FORMAT + 1), "newer"),
        ([base()], "not_object"),
        ("a text", "not_object"),
    ],
)
def test_the_format_is_refused_in_our_words(raw: Any, fault: str) -> None:
    with pytest.raises(FormatError) as refused:
        upgraded(raw)
    assert refused.value.fault == fault
    assert refused.value.field == ("" if fault == "not_object" else "format")
    assert refused.value.message == str(refused.value)
    assert "1.0" not in refused.value.message and "True" not in refused.value.message


def test_a_text_that_is_not_json_is_refused() -> None:
    with pytest.raises(FormatError) as refused:
        upgraded_text(b"{not json")
    assert (refused.value.fault, refused.value.field) == ("not_json", "")
    assert upgraded_text(json.dumps(base())).title == "Clinic desk"


def test_a_list_parses_where_the_model_holds_a_tuple_and_the_input_is_left_alone() -> None:
    raw = base()
    kept = json.dumps(raw)
    made = upgraded(raw)
    assert isinstance(made, Definition)
    assert made.languages == ("ar-SA", "en") and isinstance(made.tools, tuple)
    assert isinstance(made.tools[0], MockTool) and isinstance(made.tools[0].parameters, tuple)
    assert json.dumps(raw) == kept


def test_a_pretend_step_upgrades_a_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    def step(data: dict[str, Any]) -> dict[str, Any]:
        data["title"] += " (upgraded)"
        return data

    monkeypatch.setattr(definition_format, "FORMAT", 2)
    monkeypatch.setattr(definition_format, "UPGRADES", {1: step})
    raw = base()
    made = upgraded(raw)
    assert (made.format, made.title) == (2, "Clinic desk (upgraded)")
    assert (raw["format"], raw["title"]) == (1, "Clinic desk")
    assert upgraded(base(format=2)).title == "Clinic desk"


def test_a_greeting_for_a_language_not_spoken_and_a_blank_title() -> None:
    with pytest.raises(ValidationError) as refused:
        upgraded(base(greetings={"ar-SA": "هلا", "en": "Hi", "ar": "مرحبًا"}))
    ((detail),) = refused.value.errors()
    assert detail["loc"] == ("greetings",) and detail["ctx"]["error"].at == ".ar"
    with pytest.raises(ValidationError) as blank:
        upgraded(base(title="   "))
    assert blank.value.errors()[0]["loc"] == ("title",)
