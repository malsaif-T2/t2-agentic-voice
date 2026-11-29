"""The knowledge tool (actions/knowledge.py; the design's 6.3): one search per call, in the
reply's language and as the call's caller, at most `limit` passages (the k); each passage's
whole text to the talker, cut at a line (else a word) near `passage_chars`; every step of the
top passage to the talker, and no card (D-075); every passage's text as the guard's evidence;
its name and its times as before unless an app gives its own (D-148). With `FakeKnowledgeBase`;
every passage is written for the test."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from t2_agentic_voice.actions.knowledge import MORE, NAME, PASSAGE_CHARS, knowledge_tool
from t2_agentic_voice.actions.runner import FAILED, ToolRunner
from t2_agentic_voice.actions.tools import PROGRESS_AFTER_S, TIMEOUT_S, CallContext, ToolResult
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.domain.ports.chat_model import ToolCallRequest
from t2_agentic_voice.domain.ports.knowledge import Passage
from t2_agentic_voice.testing.knowledge_fake import FakeKnowledgeBase, KnowledgeSearch

from tests.t2_agentic_voice.fakes import FakeClock

CALLER = Caller(subject="made-up-subject")
CTX = CallContext(caller=CALLER, call_id="call-1", language="ar-SA")
RESET = Passage(
    id="made-up-001",
    title="Reset a password",
    text="Open the portal.\nChoose Forgot password.\nThe code 8841 expires in 10 minutes.\nMore.",
    steps=("Open the portal", " ", "Choose Forgot password", "Enter code 8841"),
    score=0.71,
    source="Made-up guide",
)
ARCHIVE = Passage(
    id="made-up-002", title="Archive a letter", text="Use the Archive menu.", score=0.5
)


def _data(result: ToolResult) -> Any:
    """A result's data, as the JSON it is, for a test to index."""
    return json.loads(json.dumps(result.data))


def _search(
    kb: FakeKnowledgeBase, query: str = "نسيت كلمة السر", *, limit: int = 5, **given: Any
) -> ToolResult:
    made = knowledge_tool(kb, description="Search the help articles.", limit=limit, **given)
    request = ToolCallRequest(id="c-1", name=NAME, arguments=json.dumps({"query": query}))
    return asyncio.run(ToolRunner([made]).run(request, CTX, clock=FakeClock()))


def _text(text: str, **given: Any) -> str:
    """What the talker reads of a passage of `text`."""
    found = ARCHIVE.model_copy(update={"text": text})
    return str(_data(_search(FakeKnowledgeBase([found]), **given))["passages"][0]["text"])


def test_one_search_in_the_reply_language_as_the_caller_at_most_the_limit() -> None:
    kb = FakeKnowledgeBase([RESET, ARCHIVE])
    result = _search(kb, limit=1)
    assert kb.searches == [
        KnowledgeSearch(query="نسيت كلمة السر", language="ar-SA", caller=CALLER, limit=1)
    ]
    assert [p["id"] for p in _data(result)["passages"]] == ["made-up-001"]


def test_the_talker_gets_each_passage_whole_and_the_best_ones_steps() -> None:
    result = _search(FakeKnowledgeBase([RESET, ARCHIVE]))
    assert result.data == {
        "passages": [
            {"id": "made-up-001", "title": "Reset a password", "text": RESET.text},
            {"id": "made-up-002", "title": "Archive a letter", "text": "Use the Archive menu."},
        ],
        "best_passage_steps": ["Open the portal", "Choose Forgot password", "Enter code 8841"],
    }
    assert result.ok


def test_a_passage_keeps_its_lines_each_with_its_spaces_collapsed() -> None:
    assert _text("  Open   the portal. \n\n\t Choose Forgot password.\r\n") == (
        "Open the portal.\nChoose Forgot password."
    )


def test_a_long_passage_is_cut_at_the_last_line_that_fits_near_passage_chars() -> None:
    lines = [f"Line {n:02d} of the made-up passage." for n in range(1, 41)]  # 31 characters
    text = _text("\n".join(lines), passage_chars=100)
    assert text == "\n".join(lines[:3]) + MORE  # 95 characters: a fourth line passes 100


def test_a_line_far_from_passage_chars_gives_way_to_the_last_word_that_fits() -> None:
    first, second = "A short line.", " ".join(["word"] * 60)
    text = _text(f"{first}\n{second}", passage_chars=100)
    kept = text.removesuffix(MORE)
    assert text.endswith(MORE) and 90 < len(kept) <= 100
    assert kept.splitlines() == [first, " ".join(["word"] * len(kept.split()[3:]))]


def test_a_passage_with_no_space_near_passage_chars_is_cut_at_it() -> None:
    assert _text("x" * 300, passage_chars=100) == "x" * 100 + MORE


def test_passage_chars_is_1500_by_default() -> None:
    assert PASSAGE_CHARS == 1500
    whole = "\n".join(["w" * 99] * 15)  # 1,499 characters
    assert _text(whole) == whole
    assert _text(whole + "\nOne line more.") == whole + MORE


def test_no_card_is_shown_and_every_passage_is_evidence() -> None:
    result = _search(FakeKnowledgeBase([RESET, ARCHIVE]))
    assert result.card is None  # the caller may have no screen (D-075)
    assert RESET.text in result.evidence and ARCHIVE.text in result.evidence
    assert "Enter code 8841" in result.evidence


def test_a_cut_passage_is_still_whole_in_the_evidence() -> None:
    long = ARCHIVE.model_copy(update={"text": "Open the menu. " * 20 + "The code 4417 ends it."})
    result = _search(FakeKnowledgeBase([long]), passage_chars=50)
    assert "4417" not in _data(result)["passages"][0]["text"]
    assert long.text in result.evidence


def test_a_top_passage_with_no_steps_gives_no_steps() -> None:
    assert "best_passage_steps" not in _data(_search(FakeKnowledgeBase([ARCHIVE, RESET])))


def test_every_step_of_a_long_procedure_reaches_the_talker() -> None:
    many = RESET.model_copy(update={"steps": (*(f"Step {n}" for n in range(1, 61)), "   ")})
    steps = _data(_search(FakeKnowledgeBase([many])))["best_passage_steps"]
    assert len(steps) == 60 and steps[-1] == "Step 60"  # a step that says nothing is left out


def test_nothing_found_is_an_empty_list() -> None:
    result = _search(FakeKnowledgeBase())
    assert result == ToolResult(data={"passages": []})


def test_what_is_no_passage_is_the_tools_failure() -> None:
    class Broken(FakeKnowledgeBase):
        async def search(self, query: str, **_: Any) -> list[Passage]:
            return [{"id": "x"}]  # type: ignore[list-item]

    assert _search(Broken()) == ToolResult(
        data={"error": FAILED}, ok=False, failure="ValidationError"
    )


def test_the_query_is_the_only_parameter_the_talker_sees() -> None:
    made = knowledge_tool(FakeKnowledgeBase(), description="Search.", progress="searching")
    assert (made.name, made.progress) == (NAME, "searching")
    schema: Any = made.tool_schema().parameters
    assert list(schema["properties"]) == ["query"]
    assert schema["required"] == ["query"]


@pytest.mark.parametrize("field", ["limit", "passage_chars"])
@pytest.mark.parametrize("value", [0, -1, True, 1.5])
def test_a_limit_or_passage_chars_under_one_is_a_configuration_error(
    field: str, value: Any
) -> None:
    with pytest.raises(ConfigurationError, match="FIX: ") as raised:
        knowledge_tool(FakeKnowledgeBase(), description="Search.", **{field: value})
    assert raised.value.details == {"field": field}
    assert f"{field}=" in raised.value.message


def test_with_no_name_or_times_the_tool_reads_as_it_always_did() -> None:
    """D-148's options off: the name, the library's 5.0 s and 2.6 s, and the schema the talker
    is shown, byte for byte as before (K6)."""
    made = knowledge_tool(FakeKnowledgeBase(), description="Search.")
    assert (made.name, made.timeout_s, made.progress_after_s) == (NAME, 5.0, 2.6)
    assert (TIMEOUT_S, PROGRESS_AFTER_S) == (5.0, 2.6)
    assert (made.model_line, made.on_interrupt) == (True, "cancel")
    shown = json.dumps(made.tool_schema().model_dump(mode="json"), ensure_ascii=False)
    assert shown == (
        '{"name": "search_knowledge", "description": "Search.", "parameters": '
        '{"additionalProperties": false, "properties": {"query": {"description": '
        '"The caller\'s question, in their own words and language.", "maxLength": 500, '
        '"minLength": 1, "type": "string"}}, "required": ["query"], "type": "object"}}'
    )


def test_an_app_names_its_search_and_times_it() -> None:
    kb = FakeKnowledgeBase([ARCHIVE])
    made = knowledge_tool(
        kb,
        description="Search the documents.",
        progress="working",
        name="search_documents",
        timeout_s=3.0,
        progress_after_s=1.5,
    )
    assert (made.name, made.timeout_s, made.progress, made.progress_after_s) == (
        "search_documents",
        3.0,
        "working",
        1.5,
    )
    plain = knowledge_tool(kb, description="Search the documents.")
    assert made.tool_schema().parameters == plain.tool_schema().parameters
    request = ToolCallRequest(id="c-1", name="search_documents", arguments='{"query": "archive"}')
    result = asyncio.run(ToolRunner([made]).run(request, CTX, clock=FakeClock()))
    assert [p["id"] for p in _data(result)["passages"]] == ["made-up-002"]
    assert [search.query for search in kb.searches] == ["archive"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "search documents"),
        ("name", ""),
        ("timeout_s", 0),
        ("timeout_s", float("inf")),
        ("progress_after_s", -1.0),
    ],
)
def test_a_name_or_a_time_a_tool_refuses_is_a_configuration_error(field: str, value: Any) -> None:
    with pytest.raises(ConfigurationError, match="FIX: ") as raised:
        knowledge_tool(FakeKnowledgeBase(), description="Search.", **{field: value})
    assert raised.value.details == {"field": field}
