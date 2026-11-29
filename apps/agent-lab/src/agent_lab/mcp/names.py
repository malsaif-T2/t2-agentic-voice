"""The name the model sees for a server's tool (D-142). MCP names may be `[A-Za-z0-9._-]{1,128}`
(definition_mcp.py's `REMOTE_NAME`), the library's `^[A-Za-z_][A-Za-z0-9_-]{0,63}$`
(definition_fields.py's `TOOL_NAME`; this module's copy, `STARTS`, `HOLDS` and `MOST`, is tied
to the library's own by tests/agent_lab/mcp/test_names.py, GP-20): each other character becomes
`_`, a name that does not start with a letter or `_` gets `t_` before it, the result is cut to
`CUT_AT`, and a name that clashes within the agent (another server's tool, a mock tool, the
library's own `switch_language` and `search_knowledge`, or Agent Lab's own
`search_documents`) gets `_2`, `_3` and on. The user may rename it within the pattern; the
server is always called by its own name.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from typing import Final

from agent_lab.definition_fields import LAB_TOOLS, OWN_TOOLS

__all__ = ["CUT_AT", "HOLDS", "MOST", "STARTS", "model_name"]

# The library's tool-name rule: how a name starts, what it holds, and its most characters.
STARTS: Final = "[A-Za-z_]"
HOLDS: Final = "[A-Za-z0-9_-]"
MOST: Final = 64
# Where a name is cut, so a clash's suffix still fits within `MOST`.
CUT_AT: Final = 60
_OTHER: Final = re.compile(HOLDS.replace("[", "[^", 1))
_STARTS: Final = re.compile(STARTS)


def model_name(remote: str, taken: Collection[str]) -> str:
    """The name the model sees for the remote tool `remote`, clear of `taken` and of the
    library's and Agent Lab's own tools' names (the module's docstring)."""
    name = _OTHER.sub("_", remote)
    if not _STARTS.match(name):
        name = f"t_{name}"
    name = name[:CUT_AT]
    held = {*taken, *OWN_TOOLS, *LAB_TOOLS}
    if name not in held:
        return name
    suffix = 2
    while f"{name}_{suffix}" in held:
        suffix += 1
    return f"{name}_{suffix}"
