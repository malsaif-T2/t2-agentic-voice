"""An agent's definition (D-142): what the page drafts, a file holds and the store keeps, parsed
strictly (pydantic, strict, extra fields refused) and frozen, with no IO. Its limits (`LIMITS`,
which the page shows beside each field):

- `format`: the file format's number, a whole number of 1 or more (definition_format.py);
- `title`: 1 to 60 characters, one line;
- `languages`: 1 or 2, at most one Arabic, Saudi Najdi (`ar-SA`) or formal (`ar`, MSA), and `en`;
- `greetings`: one for each language, 1 to 200 characters, one line, no unseen character;
- `instructions`: 1 to 6,000 characters (about 1,500 tokens);
- `voice`: optional, a voice's offer id, the agent's default voice (choices.py);
- `tools`: at most 8, names unique, their descriptions and schemas together at most 16,000
  characters;
- a mock tool: a name (the library's rule, not one of its own tools'), a description of 1 to 400
  characters, up to 8 parameters (a name, a type: string, number, integer or boolean, whether
  required, a description), a reply of up to 2,000 characters (JSON or text), a delay of 0 to
  10 s.

An agent's Arabic is held for the whole call in its register (compose.py's `register_of`), so it
has no field of its own. The id, the revision and the time saved are the server's, never the
definition's. A refusal names its field, never its value: each check of ours raises a `FieldError`,
in our words, which carries the sub-path it is at within its field (`at`, built from our names
and indices alone), and check.py names each by its path.
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Annotated, Any, Final, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from t2_agentic_voice import ConfigurationError, Language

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
    "MockParameter",
    "MockTool",
    "Tag",
    "ToolEntry",
    "characters_of",
    "schema_of",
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
# The greeting a new draft starts with in each language (the owner's "Use the drafts",
# 2026-11-23): hala, kaif agdar akhdimak?; marhaban, kaifa yumkinuni musa'adatuk?
DEFAULT_GREETINGS: Final[Mapping[Tag, str]] = {
    "ar-SA": "هلا، كيف أقدر أخدمك؟",
    "ar": "مرحبًا، كيف يمكنني مساعدتك؟",
    "en": "Hi, how can I help you today?",
}
# The unicode categories no line of plain text holds: controls, and line and paragraph
# separators.
_BREAKS: Final = frozenset({"Cc", "Zl", "Zp"})


class Limits(BaseModel):
    """Every limit of a definition (the module's docstring), as `GET /api/defaults` serves them."""

    model_config = ConfigDict(frozen=True)

    title_characters: int = 60
    languages: int = 2
    greeting_characters: int = 200
    instructions_characters: int = 6000
    tools: int = 8
    tools_warned_past: int = 5
    tool_characters: int = 16000
    tool_description_characters: int = 400
    parameters: int = 8
    reply_characters: int = 2000
    delay_s: float = 10.0


LIMITS: Final = Limits()


class FieldError(ValueError):
    """A check of ours that refused a value: its `message`, in our words and never holding the
    value, and the sub-path `at` it is at within the field checked (`.en`, `[2].name`; "" for
    the field itself). pydantic keeps it as its error's `ctx["error"]`."""

    def __init__(self, message: str, at: str = "") -> None:
        super().__init__(message)
        self.message, self.at = message, at


def _says_something(value: str) -> str:
    if not value.strip():
        raise FieldError("Says nothing: it is empty, or only spaces.")
    return value


def _one_line(value: str) -> str:
    if any(unicodedata.category(character) in _BREAKS for character in value):
        raise FieldError("One line, with no line break or control character.")
    return _says_something(value)


def _greeting(value: str) -> str:
    """`value` when the library takes it as a phrase (a greeting of any of its presets)."""
    try:
        Language.english(greeting=value)
    except ConfigurationError:
        message = "One line of plain text that says something, with no unseen character."
        raise FieldError(message) from None
    return value


def _not_own(value: str) -> str:
    if value in OWN_TOOLS:
        raise FieldError("This name is one of the library's own tools: pick another.")
    return value


def _unique(names: Sequence[str], what: str) -> None:
    """Refuse the first of `names` that repeats an earlier one, at its index."""
    seen: set[str] = set()
    for index, name in enumerate(names):
        if name in seen:
            raise FieldError(f"Two {what} share this name.", f"[{index}].name")
        seen.add(name)


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


class MockParameter(_Strict):
    """One parameter of a mock tool: its name, its JSON type, whether the model must give it,
    and what it takes."""

    name: str = Field(pattern=TOOL_NAME)
    type: Literal["string", "number", "integer", "boolean"]
    required: bool = True
    description: str = ""


class MockTool(_Strict):
    """A tool whose answer the user writes: its `reply` (JSON, or a text in which `{name}` is
    filled from the argument of that name), given after `delay_s` (mock_tools.py)."""

    kind: Literal["mock"]
    name: Annotated[str, Field(pattern=TOOL_NAME), AfterValidator(_not_own)]
    description: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.tool_description_characters),
        AfterValidator(_says_something),
    ]
    parameters: tuple[MockParameter, ...] = Field(default=(), max_length=LIMITS.parameters)
    reply: str = Field(default="", max_length=LIMITS.reply_characters)
    delay_s: float = Field(default=0.0, ge=0, le=LIMITS.delay_s, allow_inf_nan=False)

    @field_validator("parameters")
    @classmethod
    def _named_once(cls, value: tuple[MockParameter, ...]) -> tuple[MockParameter, ...]:
        _unique([each.name for each in value], "parameters")
        return value


# A tool of a definition, told apart by its `kind`, and the kinds there are.
ToolEntry = Annotated[MockTool, Field(discriminator="kind")]
TOOL_KINDS: Final = frozenset({"mock"})


class Definition(_Strict):
    """An agent's definition (the module's docstring)."""

    format: int = Field(ge=1)
    title: Annotated[
        str, Field(min_length=1, max_length=LIMITS.title_characters), AfterValidator(_one_line)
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
        AfterValidator(_says_something),
    ]
    voice: Annotated[str, Field(pattern=OFFER_ID)] | None = None
    tools: tuple[ToolEntry, ...] = Field(default=(), max_length=LIMITS.tools)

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
    def _tooled(cls, value: tuple[MockTool, ...]) -> tuple[MockTool, ...]:
        _unique([each.name for each in value], "tools")
        most = LIMITS.tool_characters
        if sum(characters_of(each) for each in value) > most:
            message = f"The tools' descriptions and schemas are over {most:,} characters together."
            raise FieldError(message)
        return value


def schema_of(tool: MockTool) -> dict[str, Any]:
    """The JSON schema of `tool`'s parameters, as the model is shown it."""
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


def characters_of(tool: MockTool) -> int:
    """The characters `tool` adds to every request: its description and its schema as compact
    JSON."""
    schema = json.dumps(schema_of(tool), ensure_ascii=False, separators=(",", ":"))
    return len(tool.description) + len(schema)
