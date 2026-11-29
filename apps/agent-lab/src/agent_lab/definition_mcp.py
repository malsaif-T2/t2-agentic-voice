"""An agent's MCP servers and the tools it attaches from them, as its definition holds them
(D-142), with no IO. Each field is new and optional, so a definition saved before them reads as it
did and the format number stays 1 (definition_format.py).

- **A server** (`McpServer`), at most 3 an agent (`LIMITS.mcp_servers`): its `key`, the agent's
  own name for it (lowercase letters, digits, `_` and `-`, at most 32, unique within the agent),
  by which its tools name it and its saved token is kept; its `label`, one line of at most 60
  characters, shown on the page; and its `address` (`address_problem`): `http` or `https` alone
  (the owner's ruling 3: no local command), at most 2,000 characters, naming a host, with no user
  name or password in it (a key goes in the token field) and no space or control character. A
  saved token is never in a definition: `has_token` is the server's own and refused in a draft or
  a file (check.py's `SERVER_FIELDS`); a save changes it through the server's `token` alone
  (`TokenChange`: `{"set": "..."}` saves or replaces it, `{"clear": true}` clears it, none keeps
  it), which no dump holds, so no stored row, answer or exported file carries it.
- **A token** sent: trimmed of the spaces around it, then visible ASCII alone (no space or
  control character), 1 to 4,096 characters, else refused at its field, so a pasted line break
  never reaches a header.
- **An MCP tool** (`McpTool`, `kind` "mcp"): the `server` it is on (one of the agent's keys); its
  `remote_name`, the server's own (`[A-Za-z0-9._-]`, 1 to 128 characters), by which it is always
  called; the `name` the model sees (the library's rule, not one of its own tools'); its
  `description` as the model reads it (1 to 400 characters); whether it changes things
  (`changes_things`; a tool that does not say so does, as an MCP tool with no `readOnlyHint`
  does: a tool left Off on the page is not saved at all); and its `input_schema` as discovered,
  a snapshot (`schema_problem`): an object, of at most 20 properties and 8,192 characters as
  compact JSON, whose references stay within it (`#/$defs/` or `#/definitions/`, which the
  library inlines), so an agent builds at start with no network; and whose references, inlined
  as the library inlines them (a definition copied in at each reference that does not loop back),
  make at most 100 copies (`_MOST_COPIES`). A chain of definitions that each refer twice to the
  next doubles at every level: under 4,000 characters, 40 levels never finish inlining, and the
  first call of such an agent froze the whole server (plan 012's whole-plan review, 2026-11-29).
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Iterator, Mapping
from typing import Annotated, Any, Final, Literal, Self
from urllib.parse import urlsplit

from pydantic import AfterValidator, Field, JsonValue, SecretStr, field_validator, model_validator

from agent_lab.definition_fields import (
    LIMITS,
    TOOL_NAME,
    FieldError,
    Strict,
    not_own,
    one_line,
    says_something,
)

__all__ = [
    "REMOTE_NAME",
    "SERVER_KEY",
    "McpServer",
    "McpTool",
    "TokenChange",
    "address_problem",
    "schema_problem",
]

# A server's key within its agent, and the names an MCP server may give its tools.
SERVER_KEY: Final = rf"^[a-z0-9][a-z0-9_-]{{0,{LIMITS.server_key_characters - 1}}}$"
REMOTE_NAME: Final = rf"^[A-Za-z0-9._-]{{1,{LIMITS.remote_name_characters}}}$"
# Where a schema's reference may point: within the schema itself.
_OWN_REFERENCES: Final = ("#/$defs/", "#/definitions/")
# The keys a schema keeps its definitions under, as the library reads them.
_DEFINITIONS: Final = ("$defs", "definitions")
# The most copies of its definitions a schema's references may make once inlined (the module's
# docstring): a real server's nested objects make a few; 100 copies inline in milliseconds.
_MOST_COPIES: Final = 100
# The visible ASCII characters a token is made of.
_VISIBLE: Final = frozenset(chr(code) for code in range(0x21, 0x7F))


def address_problem(address: str) -> str | None:
    """Our words for why `address` is not an MCP server's address (the module's docstring), None
    when it is one; never holding any part of it."""
    if any(c.isspace() or unicodedata.category(c).startswith("C") for c in address):
        return "No spaces or control characters in an address."
    parts = urlsplit(address)
    if parts.scheme.lower() not in LIMITS.address_schemes:
        return "An address starts with http:// or https://, as in https://example.com/mcp."
    if "@" in parts.netloc:
        return "No user name or password in an address: put a key in the token field."
    try:
        parts.port  # noqa: B018 - read for the refusal of a port that is not one
    except ValueError:
        return "A port is a number from 1 to 65535."
    if not parts.hostname:
        return "An address names a host, as in https://example.com/mcp."
    return None


def schema_problem(schema: Mapping[str, Any]) -> str | None:
    """Our words for why a tool of input `schema` cannot be attached (the module's docstring),
    None when it can; discovery says the same of a tool it lists."""
    size = len(json.dumps(schema, ensure_ascii=False, separators=(",", ":")))
    if size > LIMITS.schema_characters:
        return f"Its schema is over {LIMITS.schema_characters:,} characters."
    if schema.get("type") != "object":
        return "Its parameters are not an object, so it cannot be attached."
    properties = schema.get("properties", {})
    if not isinstance(properties, Mapping):
        return "Its schema's properties are not an object."
    if len(properties) > LIMITS.schema_properties:
        return f"It takes over {LIMITS.schema_properties} parameters."
    if any(not reference.startswith(_OWN_REFERENCES) for reference in _references(schema)):
        return "Its schema refers outside itself: only #/$defs/ and #/definitions/ are read."
    if _copies(schema) > _MOST_COPIES:
        return f"Its schema's references repeat its definitions over {_MOST_COPIES} times."
    return None


def _copies(schema: Mapping[str, Any]) -> int:
    """How many copies of its definitions inlining `schema` makes, as the library's tool schema
    inlines it (a definition copied in at each reference not already being inlined), counted
    only until past `_MOST_COPIES`, so a schema that never finishes inlining is counted at once."""
    defs: dict[str, Any] = {}
    for key in _DEFINITIONS:
        held = schema.get(key)
        if isinstance(held, Mapping):
            defs |= held
    count = 0

    def walk(node: object, path: tuple[str, ...]) -> None:
        nonlocal count
        if count > _MOST_COPIES:
            return
        if isinstance(node, list):
            for item in node:
                walk(item, path)
            return
        if not isinstance(node, Mapping):
            return
        reference = node.get("$ref")
        name = _defined(reference, defs) if isinstance(reference, str) else None
        if name is not None and name not in path:
            count += 1
            path = (*path, name)
            walk(defs[name], path)
        for key, held in node.items():
            if key != "$ref" and key not in _DEFINITIONS:
                walk(held, path)

    walk(schema, ())
    return count


def _defined(reference: str, defs: Mapping[str, Any]) -> str | None:
    """The name of the definition `reference` points to within its schema, None for none."""
    for prefix in _OWN_REFERENCES:
        if reference.startswith(prefix) and (name := reference.removeprefix(prefix)) in defs:
            return name
    return None


def _references(value: object) -> Iterator[str]:
    """Every `$ref` text within `value`, at any depth (a property named `$ref` is no reference)."""
    if isinstance(value, Mapping):
        for key, held in value.items():
            if key == "$ref" and isinstance(held, str):
                yield held
            else:
                yield from _references(held)
    elif isinstance(value, list):
        for held in value:
            yield from _references(held)


def _reachable(address: str) -> str:
    problem = address_problem(address)
    if problem is not None:
        raise FieldError(problem)
    return address


def _attachable(schema: dict[str, JsonValue]) -> dict[str, JsonValue]:
    problem = schema_problem(schema)
    if problem is not None:
        raise FieldError(problem)
    return schema


class TokenChange(Strict):
    """What a save does to a server's saved token: `set` saves or replaces it (`value`), `clear`
    clears it; exactly one of them (the module's docstring)."""

    value: SecretStr | None = Field(default=None, alias="set")
    clear: bool = False

    @field_validator("value")
    @classmethod
    def _visible(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        token = value.get_secret_value().strip(" ")
        if not 1 <= len(token) <= LIMITS.token_characters or not _VISIBLE.issuperset(token):
            most = LIMITS.token_characters
            message = f"A token is 1 to {most:,} visible ASCII characters, with no space in it."
            raise FieldError(message)
        return SecretStr(token)

    @model_validator(mode="after")
    def _one(self) -> Self:
        if (self.value is None) == (not self.clear):
            raise FieldError('Give the token to save ("set"), or "clear": true; one of them.')
        return self


class McpServer(Strict):
    """One MCP server of an agent (the module's docstring)."""

    key: Annotated[str, Field(pattern=SERVER_KEY)]
    label: Annotated[
        str, Field(min_length=1, max_length=LIMITS.label_characters), AfterValidator(one_line)
    ]
    address: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.address_characters),
        AfterValidator(_reachable),
    ]
    token: TokenChange | None = Field(default=None, exclude=True, repr=False)


class McpTool(Strict):
    """A tool of an agent on one of its MCP servers (the module's docstring)."""

    kind: Literal["mcp"]
    server: Annotated[str, Field(pattern=SERVER_KEY)]
    remote_name: Annotated[str, Field(pattern=REMOTE_NAME)]
    name: Annotated[str, Field(pattern=TOOL_NAME), AfterValidator(not_own)]
    description: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.tool_description_characters),
        AfterValidator(says_something),
    ]
    changes_things: bool = True
    input_schema: Annotated[dict[str, JsonValue], AfterValidator(_attachable)]
