"""The demo MCP server's notes and its five tools (D-142; demo_mcp.py serves them), ported from the
friend's repository (`examples/mcp_notes_server.py`: `add_note`, `list_notes`, `read_note` and
their annotations), with `slow_lookup` and `delete_note` of ours.

- **The notes** (`Notes`) are kept in a small JSON file, read when made and written whole with
  `os.replace`, so a note added before a restart is still there after it (theirs kept a list in
  memory).
- **The tools** (`TOOLS`, `notes_tools`), each `Offered` with its annotations: `list_notes` and
  `read_note` read; `slow_lookup` reads and answers after `SLOW_S`, so a try hears the silence
  after the working line; `add_note` and `delete_note` change things. Each answers a short text
  (`said`), and a note that is not there, or arguments it cannot read, as an error result.

`mcp` is imported when the tools are made, never at the module's top (GP-17).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

if TYPE_CHECKING:
    from mcp.types import CallToolResult, ToolAnnotations
    from mcp.types import Tool as RemoteTool

__all__ = ["SLOW_S", "TOOLS", "Notes", "Offered", "Run", "notes_tools", "said"]

TOOLS: Final = ("list_notes", "read_note", "slow_lookup", "add_note", "delete_note")
SLOW_S: Final = 8.0
# A note's most characters, and a lookup's.
_NOTE_CHARACTERS: Final = 2000
_WORDS_CHARACTERS: Final = 200
_NO_NOTE: Final = "There is no note with that number."

# What answers a tool's calls, given its arguments.
Run = Callable[[Mapping[str, Any]], Awaitable["CallToolResult"]]


class _Kept(BaseModel):
    """The notes file's content."""

    model_config = ConfigDict(extra="forbid")

    notes: list[str]


class Notes:
    """The notes (`texts`, numbered from 1), kept in the JSON file `path`: read when made (none
    when the file is not there yet; a ValidationError when it is not one this server wrote),
    written whole on `save`."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.texts = _Kept.model_validate_json(path.read_bytes()).notes if path.exists() else []

    def save(self) -> None:
        """Write every note at once, through a file beside it and `os.replace` (`Path.replace`)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        written = self.path.with_name(f"{self.path.name}.tmp")
        written.write_text(_Kept(notes=self.texts).model_dump_json(), encoding="utf-8")
        written.replace(self.path)


@dataclass(frozen=True)
class Offered:
    """A tool a server lists (`tool`) and what answers its calls (`run`)."""

    tool: RemoteTool
    run: Run


def said(text: str, *, error: bool = False) -> CallToolResult:
    """A tool's answer of one text, marked an error when `error`."""
    from mcp import types

    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=error)


class _Text(BaseModel):
    text: str = Field(min_length=1, max_length=_NOTE_CHARACTERS)


class _Number(BaseModel):
    number: int


class _Words(BaseModel):
    words: str = Field(min_length=1, max_length=_WORDS_CHARACTERS)


def _parsed[M: BaseModel](model: type[M], arguments: Mapping[str, Any]) -> M | None:
    """`arguments` read as `model`, None when they are not."""
    try:
        return model.model_validate(dict(arguments))
    except ValidationError:
        return None


def _tool(name: str, description: str, marks: ToolAnnotations, **takes: str) -> RemoteTool:
    """A tool's listing: each parameter given as `<JSON type>: <its description>`, all required."""
    from mcp import types

    properties = {
        key: {"type": kind, "description": text}
        for key, (kind, text) in ((key, given.split(": ", 1)) for key, given in takes.items())
    }
    schema = {"type": "object", "properties": properties, "required": sorted(takes)}
    return types.Tool(name=name, description=description, input_schema=schema, annotations=marks)


def notes_tools(notes: Notes) -> tuple[Offered, ...]:
    """The five tools (`TOOLS`) over `notes` (the module's docstring)."""
    from mcp import types

    reads = types.ToolAnnotations(read_only_hint=True)
    adds = types.ToolAnnotations(read_only_hint=False, destructive_hint=False)
    deletes = types.ToolAnnotations(read_only_hint=False, destructive_hint=True)
    number = "integer: The note's number, as list_notes gives it, such as 2."

    def numbered(held: list[tuple[int, str]]) -> str:
        return "\n".join(f"{at}. {text}" for at, text in held)

    async def list_notes(arguments: Mapping[str, Any]) -> CallToolResult:
        return said(numbered(list(enumerate(notes.texts, 1))) or "There are no notes yet.")

    async def read_note(arguments: Mapping[str, Any]) -> CallToolResult:
        at = _parsed(_Number, arguments)
        if at is None or not 1 <= at.number <= len(notes.texts):
            return said(_NO_NOTE, error=True)
        return said(f"Note {at.number}: {notes.texts[at.number - 1]}")

    async def slow_lookup(arguments: Mapping[str, Any]) -> CallToolResult:
        await asyncio.sleep(SLOW_S)
        asked = _parsed(_Words, arguments)
        if asked is None:
            return said("slow_lookup takes the words to look for.", error=True)
        word = asked.words.casefold()
        held = [(at, text) for at, text in enumerate(notes.texts, 1) if word in text.casefold()]
        return said(numbered(held) or "No note mentions that.")

    async def add_note(arguments: Mapping[str, Any]) -> CallToolResult:
        given = _parsed(_Text, arguments)
        if given is None or not given.text.strip():
            return said("add_note takes the note's text, up to 2,000 characters.", error=True)
        notes.texts.append(given.text.strip())
        notes.save()
        return said(f"Saved note {len(notes.texts)}.")

    async def delete_note(arguments: Mapping[str, Any]) -> CallToolResult:
        at = _parsed(_Number, arguments)
        if at is None or not 1 <= at.number <= len(notes.texts):
            return said(_NO_NOTE, error=True)
        del notes.texts[at.number - 1]
        notes.save()
        return said(f"Deleted note {at.number}.")

    lookup = "Find the notes that mention some words; slow on purpose, it answers after 8 seconds."
    listed = [
        _tool("list_notes", "List every note kept so far, each with its number.", reads),
        _tool(
            "read_note", "Read one note, by the number list_notes gives it.", reads, number=number
        ),
        _tool("slow_lookup", lookup, reads, words="string: The words to look for, such as milk."),
        _tool(
            "add_note",
            "Save a new note with the text the caller gives.",
            adds,
            text="string: The note's text, such as buy milk.",
        ),
        _tool("delete_note", "Delete one note for good, by its number.", deletes, number=number),
    ]
    runs = (list_notes, read_note, slow_lookup, add_note, delete_note)
    return tuple(Offered(tool, run) for tool, run in zip(listed, runs, strict=True))
