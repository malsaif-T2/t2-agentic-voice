"""A tool's result as the model reads it (agent_lab/mcp/results.py, D-142): structured content
first and its text twin dropped; text joined, read as JSON when it parses; an image, audio, a
file and a link named; the whole cut at 4,000 characters with its count; the token cleared
before any cut, wherever it sits, and again in the JSON a text is read as, where an escape hid it;
an error result a `ToolError` of its text cut to 300; a call's `MCPError` mapped by its code,
never its message; and an output-validation failure by its kind. The results of the tests' tools
are read on `Client(server)` in process."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.mcp.protocol import (
    CONNECTION_CLOSED,
    INVALID_REQUEST,
    REQUEST_TIMEOUT,
    EndUnknownError,
    McpCallError,
    ToolFailedError,
)
from agent_lab.mcp.results import CUT_AT, CUT_KEY, ERROR_CUT_AT, answer_of, cleared, outcome_of
from mcp import Client, MCPError, types
from t2_agentic_voice import ToolError

from tests.agent_lab.mcp.servers import Notebook
from tests.agent_lab.mcp_drafts import TOKEN


def _text(*texts: str) -> list[types.TextContent]:
    return [types.TextContent(type="text", text=text) for text in texts]


def _result(*blocks: Any, structured: Any = None, error: bool = False) -> types.CallToolResult:
    return types.CallToolResult(content=list(blocks), structured_content=structured, is_error=error)


def test_structured_content_comes_first_and_its_text_twin_is_dropped() -> None:
    data = {"count": 2, "notes": ["milk", "bread"]}
    twin = json.dumps(data, indent=2)
    assert answer_of(_result(*_text(twin), structured=data), token=None) == data
    assert answer_of(_result(structured=data), token=None) == data
    beside = answer_of(_result(*_text(twin, "Two notes."), structured=data), token=None)
    assert beside == {"data": data, "text": "Two notes."}


def test_text_is_joined_and_read_as_json_when_it_parses() -> None:
    assert answer_of(_result(*_text("Saved note 3.")), token=None) == {"text": "Saved note 3."}
    assert answer_of(_result(*_text("one", "two")), token=None) == {"text": "one\ntwo"}
    assert answer_of(_result(*_text('{"id": "N-7"}')), token=None) == {"id": "N-7"}
    assert answer_of(_result(*_text("[1,", "2]")), token=None) == [1, 2]
    assert answer_of(_result(*_text("NaN")), token=None) == {"text": "NaN"}
    assert answer_of(_result(), token=None) == {"text": ""}


def test_an_image_audio_a_file_and_a_link_are_named() -> None:
    image = types.ImageContent(type="image", data="aGk=", mime_type="image/png")
    audio = types.AudioContent(type="audio", data="aGk=", mime_type="audio/wav")
    resource = types.TextResourceContents(uri="file:///a.txt", text="inside the file")
    embedded = types.EmbeddedResource(type="resource", resource=resource)
    link = types.ResourceLink(type="resource_link", name="report.pdf", uri="file:///report.pdf")
    blocks = [*_text("Here:"), image, audio, embedded, link]
    assert answer_of(_result(*blocks), token=None) == {
        "text": "Here:\n[image omitted]\n[audio omitted]\n[file omitted]\n[link: report.pdf]"
    }


def test_the_whole_is_cut_at_4000_characters_with_its_count() -> None:
    assert answer_of(_result(*_text("a" * CUT_AT)), token=None) == {"text": "a" * CUT_AT}
    cut = answer_of(_result(*_text("a" * (CUT_AT + 123))), token=None)
    assert cut == {"text": "a" * CUT_AT, CUT_KEY: "123 more characters not shown"}
    data = {"rows": ["r" * 50] * 100}
    dumped = json.dumps(data)
    shaped = answer_of(_result(structured=data), token=None)
    assert shaped == {
        "text": dumped[:CUT_AT],
        CUT_KEY: f"{len(dumped) - CUT_AT} more characters not shown",
    }
    assert CUT_AT == 4000 and ERROR_CUT_AT == 300 and CUT_KEY == "cut"


def _pieces(token: str) -> list[str]:
    """Every piece of `token` a cut could leave, of at least 6 characters."""
    return [token[:n] for n in range(6, len(token))] + [token[n:] for n in range(1, len(token) - 5)]


def test_the_token_is_cleared_before_any_cut_wherever_it_sits() -> None:
    across = "x" * (CUT_AT - 10) + TOKEN + "y" * 50
    answer = json.dumps(answer_of(_result(*_text(across)), token=TOKEN))
    data = {TOKEN: f"Bearer {TOKEN}", "list": [TOKEN, {"deep": TOKEN * 2}]}
    shaped = json.dumps(answer_of(_result(structured=data), token=TOKEN))
    link = types.ResourceLink(type="resource_link", name=TOKEN, uri="file:///x")
    named = json.dumps(answer_of(_result(link), token=TOKEN))
    for shown in (answer, shaped, named):
        assert TOKEN not in shown and not [piece for piece in _pieces(TOKEN) if piece in shown]
    with pytest.raises(ToolError) as refused:
        answer_of(_result(*_text("e" * (ERROR_CUT_AT - 10) + TOKEN), error=True), token=TOKEN)
    assert not [piece for piece in [TOKEN, *_pieces(TOKEN)] if piece in str(refused.value)]


# A token a JSON encoder escapes: PHP writes `/` as `\/`, Go `&`, `<` and `>` as `\u00XX`, and
# any encoder `"` as `\"`.
ESCAPED: Final = 'tok/made-up"by-a-test-4d1e'


def _said(value: Any) -> str:
    """Every text in `value`, keys too, as it is (a JSON dump would escape the quote again)."""
    if isinstance(value, dict):
        return "\n".join(f"{_said(key)}\n{_said(held)}" for key, held in value.items())
    if isinstance(value, list):
        return "\n".join(_said(held) for held in value)
    return str(value)


def test_a_token_escaped_in_json_text_is_cleared_once_read() -> None:
    dumped = json.dumps({"seen": ESCAPED})
    slashed = dumped.replace("/", "\\/")
    coded = '{"seen": "' + "".join(f"\\u{ord(each):04x}" for each in ESCAPED) + '"}'
    for text in (slashed, coded):
        said = _said(answer_of(_result(*_text(text)), token=ESCAPED))
        assert ESCAPED not in said and not [piece for piece in _pieces(ESCAPED) if piece in said]
    twinned = answer_of(_result(*_text(dumped), structured={"seen": ESCAPED}), token=ESCAPED)
    assert twinned == {"seen": ""}


def test_clearing_never_leaves_a_token_two_pieces_join_into() -> None:
    assert cleared("abab-a" + "ab" + "b", "ab") == "-"
    assert cleared("aabb", "ab") == ""
    assert cleared("nothing here", None) == "nothing here" == cleared("nothing here", "")


def test_an_error_result_is_a_tool_error_of_its_text_cut_to_300() -> None:
    with pytest.raises(ToolError) as refused:
        answer_of(_result(*_text("There is no note 4."), error=True), token=None)
    assert refused.value.message == "There is no note 4."
    with pytest.raises(ToolError) as long:
        answer_of(_result(*_text("e" * 1000), error=True), token=None)
    assert long.value.message == "e" * ERROR_CUT_AT
    with pytest.raises(ToolError) as silent:
        answer_of(_result(error=True), token=None)
    assert silent.value.message == "The tool failed."
    with pytest.raises(ToolError) as shaped:
        answer_of(_result(structured={"error": "busy"}, error=True), token=None)
    assert shaped.value.message == '{"error": "busy"}'


@pytest.mark.parametrize(
    ("code", "outcome", "kind"),
    [
        (CONNECTION_CLOSED, EndUnknownError, "connection_closed"),
        (REQUEST_TIMEOUT, EndUnknownError, "request_timeout"),
        (INVALID_REQUEST, EndUnknownError, "not_answered"),
        (-32603, ToolFailedError, "error_code"),
        (-32602, ToolFailedError, "error_code"),
        (404, ToolFailedError, "error_code"),
    ],
)
def test_an_mcp_error_is_mapped_by_its_code_never_its_message(
    code: int, outcome: type[McpCallError], kind: str
) -> None:
    for message in ("Session terminated", "Request timed out", f"leaked {TOKEN}", ""):
        made = outcome_of(MCPError(code, message))
        assert isinstance(made, outcome)
        assert made.kind == kind and made.code == code
        assert message not in str(made) or not message
        assert made.__cause__ is None and made.__context__ is None
    grouped = outcome_of(ExceptionGroup("g", [ExceptionGroup("h", [MCPError(code, "x")])]))
    assert grouped is not None and grouped.kind == kind


def test_an_output_validation_failure_is_told_by_its_kind() -> None:
    made = outcome_of(RuntimeError(f"Invalid structured content returned by tool t: {TOKEN}"))
    assert isinstance(made, ToolFailedError) and made.kind == "output_invalid"
    assert TOKEN not in str(made)
    for other in (ValueError("v"), NotImplementedError("n"), TimeoutError(), KeyError("k")):
        assert outcome_of(other) is None


def _called(tmp_path: Path, name: str, arguments: dict[str, Any]) -> Any:
    """`name` called on the tests' notebook in process: its answer, or the error it raised."""

    async def call() -> Any:
        async with Client(Notebook(tmp_path / "notes.json").server(), cache=None) as client:
            try:
                result = await client.call_tool(name, arguments)
            except Exception as error:  # the SDK's own, read by kind
                return outcome_of(error)
            try:
                return answer_of(result, token=None)
            except ToolError as error:
                return error

    return asyncio.run(asyncio.wait_for(call(), 20.0))


def test_the_tests_tools_read_in_process(tmp_path: Path) -> None:
    assert _called(tmp_path, "picture", {}) == {"text": "A white pixel.\n[image omitted]"}
    assert _called(tmp_path, "shaped", {"valid": True}) == {"count": 3}
    broken = _called(tmp_path, "shaped", {"valid": False})
    assert isinstance(broken, ToolFailedError) and broken.kind == "output_invalid"
    assert _called(tmp_path, "add_note", {"text": "buy milk"}) == {"text": "Saved note 1."}
    missing = _called(tmp_path, "read_note", {"number": 4})
    assert (
        isinstance(missing, ToolError) and missing.message == "There is no note with that number."
    )
