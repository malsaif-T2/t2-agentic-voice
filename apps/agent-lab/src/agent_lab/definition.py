"""An agent's definition (D-142): what the page drafts, a file holds and the store keeps, parsed
strictly (pydantic, strict, extra fields refused) and frozen, with no IO. Its limits (`LIMITS`,
which the page shows beside each field):

- `format`: the file format's number, a whole number of 1 or more (definition_format.py);
- `title`: 1 to 60 characters, one line;
- `languages`: 1 or 2, at most one Arabic, Saudi Najdi (`ar-SA`) or formal (`ar`, MSA), and `en`;
- `greetings`: one for each language, 1 to 200 characters, one line, no unseen character;
- `instructions`: 1 to 6,000 characters (about 1,500 tokens);
- `voice`: optional, a voice's offer id, the agent's default voice (choices.py);
- `tools`: at most 8 in all, mock and MCP tools, names unique, their descriptions and schemas
  together at most 24,000 characters (16,000 until the owner's ruling of 2026-11-25: real MCP
  servers' schemas are long);
- a mock tool: a name (the library's rule, not one of its own tools'), a description of 1 to 400
  characters, up to 8 parameters (a name, a type: string, number, integer or boolean, whether
  required, a description), a reply of up to 2,000 characters (JSON or text), a delay of 0 to
  10 s, and whether it changes things (`changes_things`, off unless it says so);
- `mcp_servers`: at most 3, each key once; an MCP tool names one of them (definition_mcp.py,
  where a server's and an MCP tool's limits are).

An agent's Arabic is held for the whole call in its register (compose.py's `register_of`), so it
has no field of its own. The id, the revision and the time saved are the server's, never the
definition's. A refusal names its field, never its value: each check of ours raises a `FieldError`,
in our words, which carries the sub-path it is at within its field (`at`, built from our names
and indices alone), and check.py names each by its path. The rules the fields share (the tags,
the name rules, the limits, `FieldError` and the strict base) are definition_fields.py's.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Annotated, Any, Final, Literal

from pydantic import AfterValidator, Field, ValidationInfo, field_validator, model_validator
from t2_agentic_voice import ConfigurationError, Language

from agent_lab.definition_fields import (
    ARABIC,
    LIMITS,
    OFFER_ID,
    OWN_TOOLS,
    TAGS,
    TOOL_NAME,
    FieldError,
    Limits,
    Strict,
    Tag,
    not_own,
    one_line,
    says_something,
    unique,
)
from agent_lab.definition_mcp import McpServer, McpTool

__all__ = [
    "ARABIC",
    "DEFAULT_GREETINGS",
    "LIMITS",
    "OFFER_ID",
    "OWN_TOOLS",
    "TAGS",
    "TOOL_KINDS",
    "TOOL_NAME",
    "Definition",
    "FieldError",
    "Limits",
    "McpServer",
    "McpTool",
    "MockParameter",
    "MockTool",
    "Tag",
    "ToolEntry",
    "characters_of",
    "schema_of",
]

# The greeting a new draft starts with in each language (the owner's "Use the drafts",
# 2026-11-23): hala, kaif agdar akhdimak?; marhaban, kaifa yumkinuni musa'adatuk?
DEFAULT_GREETINGS: Final[Mapping[Tag, str]] = {
    "ar-SA": "هلا، كيف أقدر أخدمك؟",
    "ar": "مرحبًا، كيف يمكنني مساعدتك؟",
    "en": "Hi, how can I help you today?",
}


def _greeting(value: str) -> str:
    """`value` when the library takes it as a phrase (a greeting of any of its presets)."""
    try:
        Language.english(greeting=value)
    except ConfigurationError:
        message = "One line of plain text that says something, with no unseen character."
        raise FieldError(message) from None
    return value


def _unset(value: object) -> bool:
    """Whether a field added since the first version is at its default (off, or none), so a
    dump of an agent that does not use it reads as it did before it."""
    return not value


class MockParameter(Strict):
    """One parameter of a mock tool: its name, its JSON type, whether the model must give it,
    and what it takes."""

    name: str = Field(pattern=TOOL_NAME)
    type: Literal["string", "number", "integer", "boolean"]
    required: bool = True
    description: str = ""


class MockTool(Strict):
    """A tool whose answer the user writes: its `reply` (JSON, or a text in which `{name}` is
    filled from the argument of that name), given after `delay_s` (mock_tools.py)."""

    kind: Literal["mock"]
    name: Annotated[str, Field(pattern=TOOL_NAME), AfterValidator(not_own)]
    description: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.tool_description_characters),
        AfterValidator(says_something),
    ]
    parameters: tuple[MockParameter, ...] = Field(default=(), max_length=LIMITS.parameters)
    reply: str = Field(default="", max_length=LIMITS.reply_characters)
    delay_s: float = Field(default=0.0, ge=0, le=LIMITS.delay_s, allow_inf_nan=False)
    changes_things: bool = Field(default=False, exclude_if=_unset)

    @field_validator("parameters")
    @classmethod
    def _named_once(cls, value: tuple[MockParameter, ...]) -> tuple[MockParameter, ...]:
        unique([each.name for each in value], "parameters")
        return value


# A tool of a definition, told apart by its `kind`, and the kinds there are.
ToolEntry = Annotated[MockTool | McpTool, Field(discriminator="kind")]
TOOL_KINDS: Final = frozenset({"mock", "mcp"})


class Definition(Strict):
    """An agent's definition (the module's docstring)."""

    format: int = Field(ge=1)
    title: Annotated[
        str, Field(min_length=1, max_length=LIMITS.title_characters), AfterValidator(one_line)
    ]
    languages: tuple[Tag, ...] = Field(min_length=1, max_length=LIMITS.languages)
    greetings: dict[
        Tag,
        Annotated[
            str,
            Field(min_length=1, max_length=LIMITS.greeting_characters),
            AfterValidator(_greeting),
        ],
    ]
    instructions: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.instructions_characters),
        AfterValidator(says_something),
    ]
    voice: Annotated[str, Field(pattern=OFFER_ID)] | None = None
    tools: tuple[ToolEntry, ...] = Field(default=(), max_length=LIMITS.tools)
    mcp_servers: tuple[McpServer, ...] = Field(
        default=(), max_length=LIMITS.mcp_servers, exclude_if=_unset
    )

    @field_validator("languages")
    @classmethod
    def _spoken(cls, value: tuple[Tag, ...]) -> tuple[Tag, ...]:
        if len(set(value)) != len(value):
            raise FieldError("Each language once.")
        if len(ARABIC & set(value)) > 1:
            raise FieldError("One Arabic at most: Saudi Najdi (ar-SA) or formal (ar).")
        return value

    @field_validator("greetings")
    @classmethod
    def _greeted(cls, value: dict[Tag, str], info: ValidationInfo) -> dict[Tag, str]:
        spoken: tuple[Tag, ...] = info.data.get("languages", ())
        for tag in spoken:
            if tag not in value:
                raise FieldError("Each language the agent speaks needs a greeting.", f".{tag}")
        for tag in value:
            if spoken and tag not in spoken:
                message = "The agent does not speak this language: tick it, or leave it out."
                raise FieldError(message, f".{tag}")
        return value

    @field_validator("tools")
    @classmethod
    def _tooled(cls, value: tuple[MockTool | McpTool, ...]) -> tuple[MockTool | McpTool, ...]:
        unique([each.name for each in value], "tools")
        most = LIMITS.tool_characters
        if sum(characters_of(each) for each in value) > most:
            message = f"The tools' descriptions and schemas are over {most:,} characters together."
            raise FieldError(message)
        return value

    @field_validator("mcp_servers")
    @classmethod
    def _keyed(cls, value: tuple[McpServer, ...]) -> tuple[McpServer, ...]:
        unique([each.key for each in value], "servers", "key")
        return value

    @model_validator(mode="after")
    def _served(self) -> Definition:
        keys = {each.key for each in self.mcp_servers}
        for index, tool in enumerate(self.tools):
            if isinstance(tool, McpTool) and tool.server not in keys:
                message = "No server of this agent has this key: add it, or pick one it has."
                raise FieldError(message, f"tools[{index}].server")
        return self


def schema_of(tool: MockTool | McpTool) -> dict[str, Any]:
    """The JSON schema of `tool`'s parameters, as the model is shown it: an MCP tool's as its
    server gave it."""
    if isinstance(tool, McpTool):
        return dict(tool.input_schema)
    properties: dict[str, Any] = {}
    for each in tool.parameters:
        shown: dict[str, Any] = {"type": each.type}
        if each.description:
            shown["description"] = each.description
        properties[each.name] = shown
    schema: dict[str, Any] = {"type": "object", "properties": properties}
    required = [each.name for each in tool.parameters if each.required]
    if required:
        schema["required"] = required
    schema["additionalProperties"] = False
    return schema


def characters_of(tool: MockTool | McpTool) -> int:
    """The characters `tool` adds to every request: its description and its schema as compact
    JSON."""
    schema = json.dumps(schema_of(tool), ensure_ascii=False, separators=(",", ":"))
    return len(tool.description) + len(schema)
