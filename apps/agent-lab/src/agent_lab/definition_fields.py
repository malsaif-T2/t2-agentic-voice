"""The rules a definition's fields share (D-142), with no IO: the library's language tags, its
tool-name and offer-id rules and its own tools' names, Agent Lab's own tool's name (its document
search, `DOCUMENTS_TOOL`, D-149) and a document group's id rule, every limit of a definition
(`Limits`, `LIMITS`, which definition.py's docstring lists) and, beside them, the document
groups' caps (plan 013, the owner's of 2026-11-30: documents_shapes.py's docstring), the strict
base each part of a definition is parsed on (`Strict`), and the checks of ours that refuse a
value in our words (`FieldError`), each carrying the sub-path it is at within its field, so
check.py names each by its path, never by its value.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

__all__ = [
    "ARABIC",
    "DOCUMENTS_TOOL",
    "GROUP_ID",
    "LAB_TOOLS",
    "LIMITS",
    "OFFER_ID",
    "OWN_TOOLS",
    "TAGS",
    "TOOL_NAME",
    "FieldError",
    "Limits",
    "Strict",
    "Tag",
    "not_own",
    "one_line",
    "says_something",
    "unique",
]

# The library's language presets' tags, and its Arabic ones.
Tag = Literal["ar-SA", "ar", "en"]
TAGS: Final[tuple[Tag, ...]] = ("ar-SA", "ar", "en")
ARABIC: Final[frozenset[Tag]] = frozenset({"ar-SA", "ar"})
# The library's tool-name rule, the names of its own tools, and its offer id's rule, each tied to
# the library's by tests/agent_lab/test_library_copies.py (GP-20).
TOOL_NAME: Final = r"^[A-Za-z_][A-Za-z0-9_-]{0,63}$"
OWN_TOOLS: Final = frozenset({"switch_language", "search_knowledge"})
OFFER_ID: Final = r"^[a-z0-9][a-z0-9._-]{0,39}$"
# Agent Lab's own tools, whose names no mock or MCP tool takes either: the search over an agent's
# document groups (knowledge/tool.py); and a group's id in the lab's store.
DOCUMENTS_TOOL: Final = "search_documents"
LAB_TOOLS: Final = frozenset({DOCUMENTS_TOOL})
GROUP_ID: Final = r"^grp-[a-z0-9]{8}$"
# The unicode categories no line of plain text holds: controls, and line and paragraph
# separators.
_BREAKS: Final = frozenset({"Cc", "Zl", "Zp"})


class Limits(BaseModel):
    """Every limit of a definition (definition.py's docstring), then the document groups' caps
    (documents_shapes.py's docstring), as `GET /api/defaults` serves them."""

    model_config = ConfigDict(frozen=True)

    title_characters: int = 60
    languages: int = 2
    greeting_characters: int = 200
    instructions_characters: int = 6000
    tools: int = 8
    tools_warned_past: int = 5
    tool_characters: int = 24000
    tool_description_characters: int = 400
    parameters: int = 8
    reply_characters: int = 2000
    delay_s: float = 10.0
    mcp_servers: int = 3
    server_key_characters: int = 32
    label_characters: int = 60
    address_characters: int = 2000
    address_schemes: tuple[str, ...] = ("http", "https")
    remote_name_characters: int = 128
    schema_characters: int = 8192
    schema_properties: int = 20
    token_characters: int = 4096
    document_groups: int = 10
    group_name_characters: int = 60
    group_description_characters: int = 400
    groups: int = 30
    group_documents: int = 50
    group_chunks: int = 2000
    document_name_characters: int = 120
    document_bytes: int = 10 * 1024 * 1024
    pdf_pages: int = 300
    originals_bytes: int = 1024 * 1024 * 1024


LIMITS: Final = Limits()


class FieldError(ValueError):
    """A check of ours that refused a value: its `message`, in our words and never holding the
    value, and the sub-path `at` it is at within the field checked (`.en`, `[2].name`; "" for
    the field itself). pydantic keeps it as its error's `ctx["error"]`."""

    def __init__(self, message: str, at: str = "") -> None:
        super().__init__(message)
        self.message, self.at = message, at


def says_something(value: str) -> str:
    """`value` when it holds more than spaces."""
    if not value.strip():
        raise FieldError("Says nothing: it is empty, or only spaces.")
    return value


def one_line(value: str) -> str:
    """`value` when it is one line that says something."""
    if any(unicodedata.category(character) in _BREAKS for character in value):
        raise FieldError("One line, with no line break or control character.")
    return says_something(value)


def not_own(value: str) -> str:
    """`value` when it is not the name of one of the library's own tools or of Agent Lab's."""
    if value in OWN_TOOLS:
        raise FieldError("This name is one of the library's own tools: pick another.")
    if value in LAB_TOOLS:
        raise FieldError("This name is Agent Lab's own search of documents: pick another.")
    return value


def unique(names: Sequence[str], what: str, field: str = "name") -> None:
    """Refuse the first of `names` that repeats an earlier one, at its index's `field`."""
    seen: set[str] = set()
    for index, name in enumerate(names):
        if name in seen:
            raise FieldError(f"Two {what} share this {field}.", f"[{index}].{field}")
        seen.add(name)


class Strict(BaseModel):
    """The base of each part of a definition: strict, extra fields refused, frozen, and no input
    in an error."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)
