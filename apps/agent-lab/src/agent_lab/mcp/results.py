"""A tool's result as the model reads it (D-142), to be ported from the friend's repository
(`src/voice_agent/tools/mcp.py`'s `tool_result` and its placeholders,
`src/voice_agent/pipeline/conversation.py`'s cut note).

- **The answer** (`answer_of`): `structured_content` first, as the result's data, since 2.3
  validates it against the tool's output schema, and a text block that parses to the same JSON
  dropped; other text blocks joined, read as JSON when they parse, else `{"text": ...}`; an
  image, audio or file named only (`[image omitted]`), a link by its name. The whole is cut at
  `CUT_AT` characters, the cut marked under `CUT_KEY` ("N more characters not shown"). The
  result is the guard's evidence, so an ID the tool gave may be said.
- **An error**: a result marked `is_error` is a `ToolError` of its text cut to `ERROR_CUT_AT`;
  an `MCPError` is read by its code alone, never its message (`outcome_of`, into protocol.py's
  outcomes); the SDK's output-validation `RuntimeError`, whose text quotes the server's content,
  is a `ToolFailedError` of kind `output_invalid`.
- **The token** (`cleared`): every string a server sends (names, descriptions, schemas, results,
  error texts) is cleared of the link's own token before any cut, so a server that echoes the
  header cannot put it, whole or in part, in front of the model, the events or the traces.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from pydantic import JsonValue

from agent_lab.mcp.protocol import McpCallError

if TYPE_CHECKING:
    from mcp.types import CallToolResult

__all__ = ["CUT_AT", "CUT_KEY", "ERROR_CUT_AT", "answer_of", "cleared", "outcome_of"]

CUT_AT: Final = 4000
ERROR_CUT_AT: Final = 300
CUT_KEY: Final = "cut"
_UNBUILT: Final = "Not built yet, with Agent Lab's MCP tools (D-142): "


def cleared(text: str, token: str | None) -> str:
    """`text` with every occurrence of `token` taken out (the module's docstring)."""
    raise NotImplementedError(_UNBUILT + "cleared")


def answer_of(result: CallToolResult, *, token: str | None) -> JsonValue:
    """`result` as the model reads it, cleared of `token` and cut; a `ToolError` for a result
    marked an error (the module's docstring)."""
    raise NotImplementedError(_UNBUILT + "answer_of")


def outcome_of(error: BaseException) -> McpCallError | None:
    """The outcome a call's `error` is, once the pool has read its lost-session mark: an
    `MCPError` by its code (`CONNECTION_CLOSED`, `REQUEST_TIMEOUT` and -32600 an `EndUnknownError`,
    any other a `ToolFailedError`), the SDK's output validation by its kind; None for any other."""
    raise NotImplementedError(_UNBUILT + "outcome_of")
