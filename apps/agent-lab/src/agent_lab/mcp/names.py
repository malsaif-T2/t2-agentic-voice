"""The name the model sees for a server's tool (D-142). MCP names may be `[A-Za-z0-9._-]{1,128}`
(definition_mcp.py's `REMOTE_NAME`), the library's `^[A-Za-z_][A-Za-z0-9_-]{0,63}$`
(definition_fields.py's `TOOL_NAME`, tied to the library's own by
tests/agent_lab/mcp/test_names.py, GP-20): each other character becomes `_`, a name that does not
start with a letter or `_` gets `t_` before it, the result is cut to `CUT_AT`, and a name that
clashes within the agent (another server's tool, a mock tool, or the library's own
`switch_language` and `search_knowledge`) gets `_2`, `_3` and on. The user may rename it within
the pattern; the server is always called by its own name.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Final

__all__ = ["CUT_AT", "model_name"]

CUT_AT: Final = 60
_UNBUILT: Final = "Not built yet, with Agent Lab's MCP tools (D-142): "


def model_name(remote: str, taken: Collection[str]) -> str:
    """The name the model sees for the remote tool `remote`, clear of `taken` and of the
    library's own tools' names (the module's docstring)."""
    raise NotImplementedError(_UNBUILT + "model_name")
