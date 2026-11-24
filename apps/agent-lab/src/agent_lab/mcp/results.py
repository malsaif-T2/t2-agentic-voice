"""A tool's result as the model reads it (D-142), ported from the friend's repository
(`src/voice_agent/tools/mcp.py`'s `tool_result` and its placeholders,
`src/voice_agent/pipeline/conversation.py`'s `capped` and its cut note).

- **The answer** (`answer_of`): `structured_content` first, as the result's data, since 2.3
  validates it against the tool's output schema, and a text block that parses to the same JSON
  dropped; other text blocks joined, read as JSON when they parse, else `{"text": ...}`; an
  image, audio or file named only (`[image omitted]`), a link by its name. Data beside other
  blocks is `{"data": ..., "text": ...}`. The whole is cut at `CUT_AT` characters (a text alone,
  or else the answer as JSON), the cut marked under `CUT_KEY` ("N more characters not shown").
  The result is the guard's evidence, so an ID the tool gave may be said.
- **An error**: a result marked `is_error` is a `ToolError` of its text cut to `ERROR_CUT_AT`;
  an `MCPError` is read by its code alone, never its message (`outcome_of`, into protocol.py's
  outcomes); the SDK's output-validation `RuntimeError`, whose text quotes the server's content,
  is a `ToolFailedError` of kind `output_invalid`.
- **The token** (`cleared`): every string a server sends (names, descriptions, schemas, results,
  error texts) is cleared of the link's own token before any cut, and the JSON a text is read as
  is cleared again (a server's encoder may escape a slash, a quote or any character, which hides
  the token from the text alone), so a server that echoes the header cannot put it, whole or in
  part, in front of the model, the events or the traces.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final

from pydantic import JsonValue
from t2_agentic_voice import ToolError

from agent_lab.mcp.protocol import (
    CONNECTION_CLOSED,
    INVALID_REQUEST,
    REQUEST_TIMEOUT,
    EndUnknownError,
    McpCallError,
    ToolFailedError,
)

if TYPE_CHECKING:
    from mcp.types import CallToolResult

__all__ = [
    "CUT_AT",
    "CUT_KEY",
    "ERROR_CUT_AT",
    "answer_of",
    "cleared",
    "cleared_json",
    "code_of",
    "outcome_of",
]

CUT_AT: Final = 4000
ERROR_CUT_AT: Final = 300
CUT_KEY: Final = "cut"
# What an error result that says nothing is told as.
_SILENT_ERROR: Final = "The tool failed."
# Each content block that is not text, named only.
_NAMED: Final = {"image": "[image omitted]", "audio": "[audio omitted]"}
_FILE: Final = "[file omitted]"


def cleared(text: str, token: str | None) -> str:
    """`text` with every occurrence of `token` taken out, until none is left (taking one out
    may join two pieces into another)."""
    if not token:
        return text
    while token in text:
        text = text.replace(token, "")
    return text


def cleared_json(value: Any, token: str | None) -> JsonValue:
    """`value`, JSON a server sent, with every text in it, keys too, cleared of `token`."""
    if isinstance(value, str):
        return cleared(value, token)
    if isinstance(value, Mapping):
        return {cleared(str(key), token): cleared_json(held, token) for key, held in value.items()}
    if isinstance(value, list | tuple):
        return [cleared_json(held, token) for held in value]
    held: JsonValue = value
    return held


def answer_of(result: CallToolResult, *, token: str | None) -> JsonValue:
    """`result` as the model reads it, cleared of `token` and cut; a `ToolError` for a result
    marked an error (the module's docstring)."""
    from mcp import types

    structured = (
        None
        if result.structured_content is None
        else cleared_json(result.structured_content, token)
    )
    pieces: list[str] = []
    for block in result.content:
        if isinstance(block, types.TextContent):
            text = cleared(block.text, token)
            if structured is None or not _twin(text, structured, token):
                pieces.append(text)
        elif isinstance(block, types.ResourceLink):
            pieces.append(f"[link: {cleared(block.name, token)}]")
        else:
            pieces.append(_NAMED.get(block.type, _FILE))
    body = "\n".join(pieces)
    if result.is_error:
        said = body or ("" if structured is None else json.dumps(structured, ensure_ascii=False))
        raise ToolError(said.strip()[:ERROR_CUT_AT] or _SILENT_ERROR)
    if structured is None:
        return _cut(cleared_json(_read(body), token))
    return _cut(structured if not body else {"data": structured, "text": body})


def _read(text: str) -> JsonValue:
    """`text` as JSON when it parses (NaN and Infinity are no JSON), else `{"text": ...}`."""
    try:
        data: JsonValue = json.loads(text, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        return {"text": text}
    return data


def _no_constant(name: str) -> None:
    raise ValueError(name)


def _twin(text: str, structured: JsonValue, token: str | None) -> bool:
    """Whether `text` parses to `structured`, the same JSON once cleared of `token`."""
    try:
        return bool(
            cleared_json(json.loads(text, parse_constant=_no_constant), token) == structured
        )
    except (ValueError, RecursionError):
        return False


def _cut(answer: JsonValue) -> JsonValue:
    """`answer`, or, past `CUT_AT` characters, its first `CUT_AT` as text and the count left."""
    if isinstance(answer, dict) and set(answer) == {"text"} and isinstance(answer["text"], str):
        text = answer["text"]
    else:
        text = json.dumps(answer, ensure_ascii=False)
    if len(text) <= CUT_AT:
        return answer
    return {"text": text[:CUT_AT], CUT_KEY: f"{len(text) - CUT_AT} more characters not shown"}


def outcome_of(error: BaseException) -> McpCallError | None:
    """The outcome a call's `error` is, once the pool has read its lost-session mark: an
    `MCPError` by its code (`CONNECTION_CLOSED`, `REQUEST_TIMEOUT` and -32600 an `EndUnknownError`,
    any other a `ToolFailedError`), the SDK's output validation by its kind; None for any other.
    The one error within the SDK's exception groups is read."""
    from mcp import MCPError

    error = _one(error)
    if isinstance(error, MCPError):
        code = error.code
        if code == CONNECTION_CLOSED:
            return EndUnknownError("connection_closed", code)
        if code == REQUEST_TIMEOUT:
            return EndUnknownError("request_timeout", code)
        if code == INVALID_REQUEST:
            return EndUnknownError("not_answered", code)
        return ToolFailedError("error_code", code)
    if type(error) is RuntimeError:
        return ToolFailedError("output_invalid")
    return None


def code_of(error: BaseException | None) -> int | None:
    """The code of the one `MCPError` within `error`'s groups; None for any other."""
    from mcp import MCPError

    error = None if error is None else _one(error)
    return error.code if isinstance(error, MCPError) else None


def _one(error: BaseException) -> BaseException:
    """The one error within the SDK's exception groups, or `error` itself."""
    while isinstance(error, BaseExceptionGroup) and len(error.exceptions) == 1:
        error = error.exceptions[0]
    return error
