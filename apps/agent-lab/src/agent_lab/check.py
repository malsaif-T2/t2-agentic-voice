"""A draft checked as it is typed, with no IO and nothing saved (D-142), ported from the friend's
repository (their draft check: `src/voice_agent/core/config.py`'s `_problems` and `check`,
`src/voice_agent/server/store.py`'s check route), and the same check a save runs, so the two
always agree.

- **`read_draft`** reads a decoded draft as a save does: the format number and the strict parse
  (definition_format.py's `upgraded`), the voice among those offered (choices.py), and the agent
  built (compose.py's `compose`). Each fault is a `FieldProblem`: the field's path (`title`,
  `greetings.en`, `tools[1].parameters[0].name`; "" for the whole draft) and our own words.
- **`problems`** turns pydantic's error into problems by path, with five changes from theirs: our
  own message for each error type, filled from the field's limit, never pydantic's text (its
  `union_tag_invalid` quotes the client's tag); an unknown field names its parent alone, and only
  the server's own fields (`id`, `revision`, `saved_at`, `has_token`) by name; a greetings key is
  named only when it is `ar-SA`, `ar` or `en`; the tool's kind after a list index is dropped; and
  a refusal of compose's is at `tools[i]` or at the whole draft.
- **`check`** answers the check route: whether the draft is ready, its problems, its hints
  (hints.py, beside each tool, with its mark; they never block a save; the agent's count of
  tools with its search of documents among them when it ticks a group), its counts (the
  instructions' characters and about how many tokens they make, the tools and their schemas'
  characters), and `told`, the system prompt the agent's talker is given in each of its
  languages, held in the agent's Arabic register as its calls are (compose.py's `register_of`,
  D-141), the library's own text (`render_prompt`) but for the first line each request opens
  with (`llm.vary_first_line`), absent while a problem remains.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError
from t2_agentic_voice import VoiceAgent, render_prompt

from agent_lab.choices import VOICE_IDS
from agent_lab.compose import ComposeError, compose, register_of
from agent_lab.definition import (
    TAGS,
    TOOL_KINDS,
    Definition,
    FieldError,
    McpTool,
    MockTool,
    Tag,
    ToolEntry,
    characters_of,
)
from agent_lab.definition_format import FormatError, upgraded
from agent_lab.hints import ToolText, agent_hints, hints

__all__ = [
    "DRAFT_ID",
    "SERVER_FIELDS",
    "Checked",
    "Counts",
    "Draft",
    "FieldProblem",
    "ToolHint",
    "check",
    "problems",
    "read_draft",
    "tool_text",
]

# The fields a draft or a file never holds: the server's own.
SERVER_FIELDS: Final = ("id", "revision", "saved_at", "has_token")
# The id a draft is built under before it is saved: an agent name, as a saved one's is.
DRAFT_ID: Final = "lab-draft000"
# Our words for each kind of pydantic error; one filled from its field's limit is below.
_SAID: Final[Mapping[str, str]] = {
    "missing": "Required.",
    "string_type": "Should be a text.",
    "int_type": "Should be a whole number.",
    "int_from_float": "Should be a whole number.",
    "float_type": "Should be a number.",
    "finite_number": "Should be a number.",
    "bool_type": "Should be true or false.",
    "list_type": "Should be a list.",
    "tuple_type": "Should be a list.",
    "dict_type": "Should be an object.",
    "model_type": "Should be an object.",
    "model_attributes_type": "Should be an object.",
    "union_tag_invalid": "A kind of tool Agent Lab does not know.",
    "union_tag_not_found": 'It says no kind: give "kind": "mock" or "mcp".',
    "json_invalid": "Not JSON.",
}
# A pattern's words, by the field it holds.
_PATTERNS: Final[Mapping[str, str]] = {
    "name": "Letters, digits, _ and -, starting with a letter or _, at most 64 characters.",
    "voice": "A voice's id: lowercase letters, digits, dots, _ and -.",
    "key": "Lowercase letters, digits, _ and -, starting with a letter or digit, at most 32.",
    "server": "A key of one of this agent's servers.",
    "remote_name": "Letters, digits, dots, _ and -, at most 128 characters.",
    "id": "A document group's id: grp- and 8 lowercase letters or digits.",
}
_ANY: Final = "Not valid here."
_NOT_OFFERED: Final = "Not one of the voices Agent Lab offers: pick another, or none."
_TOOL: Final[TypeAdapter[MockTool | McpTool]] = TypeAdapter(ToolEntry)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FieldProblem(_Frozen):
    """A fault of a draft: the `path` of its field ("" for the whole draft) and our words."""

    path: str
    message: str


class ToolHint(_Frozen):
    """A hint beside a tool (`tools[i]`) or the tools (`tools`), which never blocks a save."""

    path: str
    message: str


class Counts(_Frozen):
    """What a draft costs each request: its instructions' characters and about how many tokens
    they make, its tools (the search of documents among them when it ticks a group, as it takes
    a slot) and their descriptions' and schemas' characters."""

    instructions_characters: int
    instructions_tokens: int
    tools: int
    tool_characters: int


class Checked(_Frozen):
    """The check route's answer (the module's docstring)."""

    ok: bool
    problems: tuple[FieldProblem, ...]
    hints: tuple[ToolHint, ...]
    counts: Counts
    told: dict[Tag, str] | None = None


@dataclass(frozen=True)
class Draft:
    """A draft as a save reads it: its definition and the agent built from it when it has no
    problem, else its problems."""

    definition: Definition | None
    agent: VoiceAgent | None
    problems: tuple[FieldProblem, ...]


def read_draft(raw: object) -> Draft:
    """`raw`, a decoded draft, read as a save reads it (the module's docstring)."""
    try:
        definition = upgraded(raw)
    except FormatError as error:
        return _refused(FieldProblem(path=error.field, message=error.message))
    except ValidationError as error:
        return _refused(*problems(error))
    if definition.voice is not None and definition.voice not in VOICE_IDS:
        return _refused(FieldProblem(path="voice", message=_NOT_OFFERED))
    try:
        agent = compose(definition, agent_id=DRAFT_ID, revision=1)
    except ComposeError as error:
        return _refused(FieldProblem(path=error.field, message=error.message))
    return Draft(definition=definition, agent=agent, problems=())


def check(raw: object) -> Checked:
    """The check route's answer for `raw`, a decoded draft (the module's docstring)."""
    draft = read_draft(raw)
    parsed = _tools_of(raw)
    found = [
        ToolHint(path=f"tools[{i}]", message=m) for i, t in parsed for m in hints(tool_text(t))
    ]
    listed = _listed(raw)
    searched = 1 if _ticked(raw) else 0  # the search of documents is a tool the model picks too
    found += [
        ToolHint(path="tools", message=message) for message in agent_hints(len(listed) + searched)
    ]
    instructions = raw.get("instructions") if isinstance(raw, dict) else None
    characters = len(instructions) if isinstance(instructions, str) else 0
    counts = Counts(
        instructions_characters=characters,
        instructions_tokens=math.ceil(characters / 4),
        tools=len(listed) + searched,
        tool_characters=sum(characters_of(tool) for _, tool in parsed),
    )
    told = None
    if draft.definition is not None and draft.agent is not None:
        register = register_of(draft.definition)
        told = {
            tag: render_prompt(draft.agent, tag, register=register)
            for tag in draft.definition.languages
        }
    return Checked(
        ok=not draft.problems, problems=draft.problems, hints=tuple(found), counts=counts, told=told
    )


def tool_text(tool: MockTool | McpTool) -> ToolText:
    """What a model reads of a tool, for its hints: its name, its description, each parameter's
    name and description (an MCP tool's from its schema's properties), and its mark."""
    if isinstance(tool, MockTool):
        described = [(each.name, each.description) for each in tool.parameters]
    else:
        held, described = tool.input_schema.get("properties"), []
        for name, shown in (held if isinstance(held, dict) else {}).items():
            text = shown.get("description") if isinstance(shown, dict) else None
            described.append((name, text if isinstance(text, str) else ""))
    reads = not tool.changes_things
    return ToolText(tool.name, tool.description, parameters=tuple(described), reads=reads)


def problems(error: ValidationError) -> list[FieldProblem]:
    """`error`'s faults as problems by path, in our words (the module's docstring)."""
    found: list[FieldProblem] = []
    for detail in error.errors(include_input=False, include_url=False):
        loc = tuple(detail["loc"])
        if detail["type"] == "extra_forbidden":
            key = loc[-1] if loc else ""
            message = (
                f"`{key}` is the server's own: a draft or a file never holds it."
                if key in SERVER_FIELDS
                else "It holds a field Agent Lab does not know."
            )
            found.append(FieldProblem(path=_path(loc[:-1]), message=message))
            continue
        refused = (detail.get("ctx") or {}).get("error")
        at = refused.at if isinstance(refused, FieldError) else ""
        found.append(FieldProblem(path=_path(loc) + at, message=_said(detail, refused)))
    return found


def _refused(*found: FieldProblem) -> Draft:
    return Draft(definition=None, agent=None, problems=found)


def _said(detail: Mapping[str, Any], refused: object) -> str:
    """Our words for one of pydantic's errors."""
    kind, ctx = detail["type"], detail.get("ctx") or {}
    if isinstance(refused, FieldError):
        return refused.message
    if kind in _SAID:
        return _SAID[kind]
    if kind == "string_too_short":
        least = ctx.get("min_length", 1)
        return "Empty." if least == 1 else f"At least {least:,} characters."
    if kind == "string_too_long":
        return f"At most {ctx.get('max_length', 0):,} characters."
    if kind == "too_short":
        return f"It holds at least {ctx.get('min_length', 1)}."
    if kind == "too_long":
        return f"It holds at most {ctx.get('max_length', 0)}."
    if kind == "greater_than_equal":
        return f"At least {ctx.get('ge', 0):g}."
    if kind == "less_than_equal":
        return f"At most {ctx.get('le', 0):g}."
    if kind == "literal_error":
        if detail["loc"] and detail["loc"][-1] == "[key]":
            return "A greeting is given only for ar-SA, ar or en."
        return f"One of {ctx.get('expected', '')}."
    if kind == "string_pattern_mismatch":
        field = next((str(p) for p in reversed(detail["loc"]) if isinstance(p, str)), "")
        return _PATTERNS.get(field, _ANY)
    return _ANY


def _path(loc: Sequence[str | int]) -> str:
    """A field's path from pydantic's `loc` (the module's docstring)."""
    path, previous = "", None
    for index, part in enumerate(loc):
        if isinstance(part, int):
            path += f"[{part}]"
        elif part == "[key]" or (isinstance(previous, int) and part in TOOL_KINDS):
            pass  # a key's own marker; the tool's kind
        elif index == 1 and loc[0] == "greetings" and part not in TAGS:
            pass  # a key that is not a language: the client's
        else:
            path += f".{part}" if path else part
        previous = part
    return path


def _listed(raw: object) -> list[object]:
    """The tools a decoded draft lists, whatever they hold."""
    tools = raw.get("tools") if isinstance(raw, dict) else None
    return tools if isinstance(tools, list) else []


def _ticked(raw: object) -> bool:
    """Whether a decoded draft ticks a document group, so its agent has the search."""
    groups = raw.get("document_groups") if isinstance(raw, dict) else None
    return isinstance(groups, list) and bool(groups)


def _tools_of(raw: object) -> list[tuple[int, MockTool | McpTool]]:
    """Each tool of a decoded draft that parses on its own, with its index."""
    found: list[tuple[int, MockTool | McpTool]] = []
    for index, each in enumerate(_listed(raw)):
        try:
            found.append((index, _TOOL.validate_json(json.dumps(each))))
        except (ValidationError, TypeError, ValueError):
            continue
    return found
