"""The library's `VoiceAgent` built from a saved agent's definition (D-142), with no IO, so every
saved agent is rebuilt at start whatever its tools' servers are doing.

- **Named** by its id, an agent name and an offer id at once (`lab-` and 8 lowercase letters and
  digits), its `version` `r<revision>`, stamped on its traces.
- **Opened as a general agent** (`framing` "general", D-141), not as a support call; its own
  instructions asked to be evidence for the output guard's rule on numbers
  (`instructions_as_evidence`), since the user wrote them, which the library reads as they are
  written for the call's day (agent/speech_guard.py), so a number the user wrote is said, and
  the calendar's dates are evidence too, being true; a short overlap is judged by a model
  (`ask_on_uncertain_overlaps`, D-069); "Today is" in Riyadh (`TIME_ZONE`, +03:00), the day its
  instructions' calendar is written for.
- **Each language** from its preset, with its greeting and Agent Lab's own progress line
  (mock_tools.py's `WORKING`), three wordings said in turn (`WORKING_WORDINGS`, the owner's "Use
  the drafts" of 2026-11-23).
- **Its instructions** written for the day (the library's `Dated` kind, D-135; dated.py): the
  calendar of the prompt's day in the reply's language, written once a day and kept, so a request
  pays a lookup; then the instructions as the user wrote them, then, for a Saudi Arabic reply,
  the flight app's Najdi line (`NAJDI`, copied from its alpha's instructions, TD-167), then one
  line of Agent Lab's (`tools_line`): the tools it has, by name, and that it has no others, since
  a model told of a tool it lacks writes a call the provider refuses; with any tool that changes
  things, the write line naming them (writes.py's `write_line`); for an agent of one
  language, last, its one-language line (`ONE_LANGUAGE`): it answers in that language whatever
  the caller speaks, as the page's note says ("Pick one language for an agent that always
  answers in it."). G12's replay of 2026-11-23 had an English-only agent write Arabic to an
  Arabic caller on 3 of 15 turns (one-ar-SA: 0 of 15), so the rule added this line (plan 012's
  G12).
- **Its tools**, in the definition's order, each wired as `Wiring` says: a mock tool that reads
  made a library `Tool` (mock_tools.py); an MCP tool that reads, from its snapshot, calling its
  server through the pool (mcp/tools.py's `read_tool`); and a tool of either kind that changes
  things, a write tool behind the rail (writes.py); then, for an agent that ticks a document
  group, its search of them, `search_documents` (knowledge/tool.py), over the lab's documents
  `Wiring` holds; an agent that ticks none has no such tool. Building one does no IO: an MCP
  tool's server is called only when the model calls the tool, so a server that is down stops no
  build, and the documents give their groups from memory. An agent built with no pool given (the
  check route's preview, the scenario checks) is wired to `UNLINKED`, whose every call says its
  server is not reachable, nothing sent, and with no documents given to `NO_DOCUMENTS`, whose
  every search says the documents are not reachable.

`register_of` gives the Arabic its calls are held in, whatever the caller speaks (the owner's
answer of 2026-11-23: one Arabic an agent): Saudi Najdi for `ar-SA`, MSA for `ar`. A definition
the library still refuses is a `ComposeError` naming the tool at fault (`tools[i]`) or the whole
definition (""), never a value.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Final, Literal, Protocol

from pydantic import JsonValue, ValidationError
from t2_agentic_voice import ConfigurationError, Language, Tool, VoiceAgent

from agent_lab.dated import dated
from agent_lab.definition import Definition, McpTool, MockTool, Tag, ToolEntry
from agent_lab.knowledge.tool import NO_DOCUMENTS, Documents, documents_tool
from agent_lab.mcp.discover import Discovered, DiscoveryError
from agent_lab.mcp.protocol import LinkDownError, LinkState, Pool, ServerRef
from agent_lab.mcp.tools import read_tool, server_refs
from agent_lab.mock_tools import WORKING, Sleep, mock_tool
from agent_lab.writes import Writes, mcp_write, mock_write, write_line

__all__ = [
    "NAJDI",
    "ONE_LANGUAGE",
    "TIME_ZONE",
    "UNLINKED",
    "WORKING_WORDINGS",
    "ComposeError",
    "ReadTools",
    "Register",
    "Unlinked",
    "Wiring",
    "compose",
    "register_of",
    "tools_line",
]

# The Arabic register a call is held in.
Register = Literal["saudi", "msa"]
REGISTERS: Final[Mapping[Tag, Register]] = {"ar-SA": "saudi", "ar": "msa"}
TIME_ZONE: Final = timedelta(hours=3)
# The progress line's wordings in each language, said in turn: lahza min fadlak, khallni ashoof,
# thawani bas; lahza min fadlak, da'ni atahaqqaq, thawanin faqat.
WORKING_WORDINGS: Final[Mapping[Tag, tuple[str, ...]]] = {
    "ar-SA": ("لحظة من فضلك.", "خلني أشوف.", "ثواني بس."),
    "ar": ("لحظة من فضلك.", "دعني أتحقق.", "ثوانٍ فقط."),
    "en": ("One moment.", "Let me check.", "Just a second."),
}
NAJDI: Final = (
    "In Saudi Arabic, talk as a friendly person from Riyadh does on the phone: Najdi, in the "
    "everyday words and natural phrasing a Najdi speaker uses, never formal Arabic, and never "
    "English carried word for word into Arabic or spelled in Arabic letters."
)
# The last line of an agent of one language (the module's docstring), by that language; its
# Arabic register is left to the Najdi line and the library's held section.
_ONE: Final = (
    "You speak only {name}: answer in {name} in every reply of the call, whatever language the "
    "caller speaks."
)
ONE_LANGUAGE: Final[Mapping[Tag, str]] = {
    "ar-SA": _ONE.format(name="Arabic"),
    "ar": _ONE.format(name="Arabic"),
    "en": _ONE.format(name="English"),
}
_PRESETS: Final[Mapping[Tag, Callable[..., Language]]] = {
    "ar-SA": Language.saudi_arabic,
    "ar": Language.arabic,
    "en": Language.english,
}
_NOT_BUILT: Final = "The library cannot build an agent from this: change it and check again."


class ReadTools(Protocol):
    """How an MCP tool that reads is made a library `Tool` (mcp/tools.py's `read_tool`)."""

    def __call__(self, entry: McpTool, *, server: ServerRef, pool: Pool) -> Tool: ...


class Unlinked:
    """The pool of an agent built to be shown, never called (the module's docstring): no link
    is ever open, so every call is a `LinkDownError` and every discovery a `DiscoveryError`,
    nothing sent."""

    async def keep(self, servers: Collection[ServerRef]) -> None:
        """Nothing to close."""

    async def connect(self, server: ServerRef) -> LinkState:
        """Never reached."""
        return "not_reachable"

    async def call(
        self, server: ServerRef, name: str, arguments: Mapping[str, JsonValue], *, bound_s: float
    ) -> JsonValue:
        """Nothing sent."""
        raise LinkDownError("not_reachable")

    async def discover(
        self,
        address: str,
        *,
        token: str | None = None,
        saved: tuple[str, str] | None = None,
        taken: Collection[str] = (),
    ) -> Discovered:
        """Nothing asked."""
        raise DiscoveryError("not_reachable")

    async def aclose(self) -> None:
        """Nothing to close."""


UNLINKED: Final = Unlinked()


@dataclass(frozen=True)
class Wiring:
    """What an agent's MCP tools, write tools and search of documents are wired to (the
    module's docstring): the `pool` its MCP tools call, the `writes` its write tools run behind
    (one for every agent of a server, its rail observing the calls), how an MCP tool that reads
    is made (`reads`: mcp/tools.py's `read_tool`, looked up as this module names it, when None),
    and the lab's `documents` its search names and searches (knowledge/tool.py's `Documents`)."""

    pool: Pool = UNLINKED
    writes: Writes = field(default_factory=Writes)
    reads: ReadTools | None = None
    documents: Documents = NO_DOCUMENTS


class ComposeError(Exception):
    """A definition the library refuses: the `field` at fault (`tools[i]`, or "" for the whole
    definition), and our words for it (`message`), which never hold a value."""

    def __init__(self, field: str) -> None:
        super().__init__(_NOT_BUILT)
        self.field, self.message = field, _NOT_BUILT


def register_of(definition: Definition) -> Register | None:
    """The Arabic register `definition`'s calls are held in; None for an agent with no Arabic."""
    found = [REGISTERS[tag] for tag in definition.languages if tag in REGISTERS]
    return found[0] if found else None


def tools_line(names: Sequence[str]) -> str:
    """The line that tells the model its tools by name, and that it has no others."""
    if not names:
        return "You have no tools."
    if len(names) == 1:
        return f"Your one tool is {names[0]}; you have no others."
    return f"Your tools are {', '.join(names[:-1])} and {names[-1]}; you have no others."


def compose(
    definition: Definition,
    *,
    agent_id: str,
    revision: int,
    sleep: Sleep = asyncio.sleep,
    wiring: Wiring | None = None,
) -> VoiceAgent:
    """The agent `definition` declares, saved as `agent_id` at `revision` (the module's
    docstring), its mock tools' delays waited by `sleep`, its other tools wired by `wiring`
    (`UNLINKED`, `NO_DOCUMENTS` and writes of their own when None); a ComposeError naming the
    field the library refuses."""
    wired = Wiring() if wiring is None else wiring
    servers = server_refs(definition, agent_id)
    tools: list[Tool] = []
    for index, entry in enumerate(definition.tools):
        try:
            tools.append(_tool(entry, servers, wired, sleep))
        except (ConfigurationError, ValidationError):
            raise ComposeError(f"tools[{index}]") from None
    writing = [t.name for t, e in zip(tools, definition.tools, strict=True) if e.changes_things]
    if definition.document_groups:
        try:
            tools.append(documents_tool(definition.document_groups, wired.documents))
        except (ConfigurationError, ValidationError):
            raise ComposeError("document_groups") from None
    said = (tools_line([tool.name for tool in tools]), write_line(writing))
    line = "\n\n".join(each for each in said if each)
    try:
        return VoiceAgent(
            name=agent_id,
            version=f"r{revision}",
            languages=[_language(definition, tag) for tag in definition.languages],
            instructions=dated({tag: _told(definition, tag, line) for tag in definition.languages}),
            tools=tools,
            ask_on_uncertain_overlaps=True,
            time_zone=TIME_ZONE,
            framing="general",
            instructions_as_evidence=True,
        )
    except (ConfigurationError, ValidationError):
        raise ComposeError("") from None


def _tool(entry: ToolEntry, servers: Mapping[str, ServerRef], wiring: Wiring, sleep: Sleep) -> Tool:
    """`entry` made a library `Tool`, wired as the module's docstring says."""
    if isinstance(entry, MockTool):
        if entry.changes_things:
            return mock_write(entry, writes=wiring.writes, sleep=sleep)
        return mock_tool(entry, sleep=sleep)
    server = servers[entry.server]
    if entry.changes_things:
        return mcp_write(entry, server=server, pool=wiring.pool, writes=wiring.writes)
    reads = read_tool if wiring.reads is None else wiring.reads
    return reads(entry, server=server, pool=wiring.pool)


def _language(definition: Definition, tag: Tag) -> Language:
    """`tag`'s preset, with the agent's greeting and the progress line's wordings."""
    progress = {WORKING: WORKING_WORDINGS[tag]}
    return _PRESETS[tag](greeting=definition.greetings[tag], progress=progress)


def _told(definition: Definition, tag: Tag, line: str) -> str:
    """The instructions of a reply in `tag`, after the day's calendar (dated.py): the user's, the
    Najdi line for Saudi Arabic, the tools line and the write line (`line`), then for an agent of
    one language its one-language line."""
    najdi = [NAJDI] if tag == "ar-SA" else []
    alone = [ONE_LANGUAGE[tag]] if len(definition.languages) == 1 else []
    return "\n\n".join([definition.instructions.rstrip(), *najdi, line, *alone])
