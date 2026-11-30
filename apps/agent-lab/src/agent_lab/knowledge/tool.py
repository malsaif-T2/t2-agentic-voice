"""The lab's search of documents (D-149; plan 013, "The tool"): one read tool an agent,
`search_documents` (definition_fields.py's `DOCUMENTS_TOOL`, a name no mock or MCP tool may
take), over every document group the agent ticks, made by the library's `knowledge_tool` with its
options (D-148) over a `KnowledgeBase` that searches those groups alone.

- **What the model gives it**: the query alone (the library's), so the model never narrows the
  search: no group, no document, no count.
- **What the model is told of it** (`described`): when to call it, then each ticked group the
  lab holds, in the definition's order, by its name and what it holds (its description), as the
  user wrote them, each on one line, unframed (TD-171); a ticked group the lab does not hold is
  left out, and when it holds none, the groups are named by no line (`TOLD_NONE_HELD`).
- **What it gives back**: at most `LIMIT` passages, best first, every group's ranked together,
  each text cut near `PASSAGE_CHARS`, framed as data and every passage the output guard's
  evidence (the library's, invariant 4). Each passage's title and source are the base's, never
  this module's: the base names the passage's group and document in them (`Documents`).
- **Its bounds**: a read (no rail, no ledger), cancelled by a barge-in; at most `TIMEOUT_S`; the
  agent's own working line (D-147) after the lab's `WORKING_AFTER_S`, as every read of the lab's
  (mock_tools.py).

**The seam** `compose` builds the tool on, as `Wiring.documents` (compose.py), which base.py
implements over the index, for the arms' recording and for the lab over its store of groups:

- `Group`: a group as the tool names it, its `name` and its `description`.
- `Documents`, the lab's documents as `compose` sees them. `groups()` gives every group the lab
  keeps, by id (definition_fields.py's `GROUP_ID`), from memory: building an agent does no IO
  and never waits on the store. `searching(ids)` gives a `KnowledgeBase` over the groups of
  `ids`, made with no IO, which searches only when its `search` is called. At each search it
  leaves out any group of `ids` not kept by then (never on this server, or deleted since the
  agent was built: a running call keeps the agent it started with, D-141), as a missing one,
  with no error, and over no group kept it finds nothing (an empty list). Its passages: at most
  `limit`, best first; each id unique across the groups (at most 256 characters); each title
  as chunk.py's `passage_title` makes it (the group's name, the document's and the heading path,
  at most `MAX_TITLE` characters) and each source as its `passage_source` does (the group's and
  the document's). A search that fails raises a `ToolError` in our words, which the model reads,
  or any other exception, which it reads as the tool failing (the library's runner); neither
  holds a document's text or name.
- `NO_DOCUMENTS`: the documents of an agent built to be shown or checked, never searched (the
  check route's preview, lab-check): no group held, and every search a `ToolError` saying the
  documents are not reachable (`NOT_REACHABLE`), nothing searched, as compose's `UNLINKED` is for
  MCP.

`documents_tool` makes the tool of an agent's ticked groups; an agent that ticks none has no such
tool at all (compose.py).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from t2_agentic_voice import Caller, Tool, ToolError, knowledge_tool
from t2_agentic_voice.ports import KnowledgeBase, Passage

from agent_lab.definition import DocumentGroup
from agent_lab.definition_fields import DOCUMENTS_TOOL, Tag
from agent_lab.mock_tools import WORKING, WORKING_AFTER_S

__all__ = [
    "LIMIT",
    "NAME",
    "NOT_REACHABLE",
    "NO_DOCUMENTS",
    "PASSAGE_CHARS",
    "TIMEOUT_S",
    "TOLD",
    "TOLD_NONE_HELD",
    "Documents",
    "Group",
    "NoDocuments",
    "described",
    "documents_tool",
]

# The tool's name; the most passages a search gives back; about the most of a passage's text the
# model reads (the chunker's longest chunk, 2,000 characters, whole); and the seconds a search
# may take (plan 013's bound, "Latency").
NAME: Final = DOCUMENTS_TOOL
LIMIT: Final = 5
PASSAGE_CHARS: Final = 2000
TIMEOUT_S: Final = 3.0
NOT_REACHABLE: Final = "The documents are not reachable just now."
# What the model is told of the tool before the groups (the module's docstring), worded as Ole5's
# measured search is (ole5_voice/agent.py's `SEARCH_DESCRIPTION`).
# "Once for any question" made the model answer a later question from an earlier search's
# passages, "I don't have that", without searching it (the owner's try, 2026-11-30).
_TOLD: Final = (
    "Search the documents uploaded to {where}. Call it once a question for any question about "
    "what they hold, with the caller's question in a few words, in the caller's language; it "
    "searches every group at once, and each passage's title names its group and its document. "
    "Search for each new question, even when an earlier search did not cover it: earlier "
    "passages answer only what they say. Answer from the passages in your own words, and say "
    "you do not know only after searching for that question found nothing that answers it. Do "
    "not call it for a greeting, thanks or small talk."
)
TOLD: Final = _TOLD.format(where="the groups below")
# What it is told when the lab holds none of the groups ticked, so no group follows.
TOLD_NONE_HELD: Final = _TOLD.format(where="this agent's groups")
GROUPS: Final = "The groups:"


@dataclass(frozen=True, slots=True)
class Group:
    """A document group as the tool names it: its `name`, and its `description` of what it holds,
    which the model reads."""

    name: str
    description: str


class Documents(Protocol):
    """The lab's documents as `compose` sees them (the module's docstring, "The seam")."""

    def groups(self) -> Mapping[str, Group]:
        """Every group the lab keeps, by id, from memory: no IO."""

    def searching(self, ids: Sequence[str]) -> KnowledgeBase:
        """A base that searches the groups of `ids` alone, made with no IO."""


class _NotReachable:
    """A base whose every search says the documents are not reachable, nothing searched."""

    async def search(
        self, query: str, *, language: Tag, caller: Caller, limit: int
    ) -> list[Passage]:
        """Nothing searched."""
        raise ToolError(NOT_REACHABLE)


class NoDocuments:
    """The documents of an agent built to be shown, never searched (the module's docstring)."""

    def groups(self) -> Mapping[str, Group]:
        """No group held."""
        return {}

    def searching(self, ids: Sequence[str]) -> KnowledgeBase:
        """A base whose every search says the documents are not reachable."""
        return _NotReachable()


NO_DOCUMENTS: Final = NoDocuments()


def described(groups: Sequence[Group]) -> str:
    """What the model is told of the tool that searches `groups`: `TOLD`, then each group on a
    line of its own, its name and its description each with its spaces made one;
    `TOLD_NONE_HELD` when there is none."""
    if not groups:
        return TOLD_NONE_HELD
    lines = [f"- {' '.join(g.name.split())}: {' '.join(g.description.split())}" for g in groups]
    return "\n".join([TOLD, GROUPS, *lines])


def documents_tool(ticked: Sequence[DocumentGroup], documents: Documents) -> Tool:
    """The search of the `ticked` groups over `documents` (the module's docstring), its
    description naming each of them `documents` holds. ConfigurationError for a tool the library
    refuses."""
    ids = tuple(each.id for each in ticked)
    held = documents.groups()
    return knowledge_tool(
        documents.searching(ids),
        description=described([held[each] for each in ids if each in held]),
        progress=WORKING,
        limit=LIMIT,
        passage_chars=PASSAGE_CHARS,
        name=NAME,
        timeout_s=TIMEOUT_S,
        progress_after_s=WORKING_AFTER_S,
    )
