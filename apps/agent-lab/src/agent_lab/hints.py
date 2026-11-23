"""What makes a model use a tool badly, said beside the tool as hints that never block a save
(D-142), ported from the friend's repository (`src/voice_agent/tools/review.py`, its
`weaknesses`, `changes_something` and `review`), in our words.

A model picks a tool and fills its arguments from its name, its description and what each
parameter says of itself, so `hints` reads those as the model does: a description under 6 words
(`FEW_WORDS`); parameters with no description; and a tool marked as one that reads (by its
server's `readOnlyHint` or by the user) whose name says it changes things. That last is read on
every word of the name, split on `_`, `-`, `.` and changes of case, against their 23 verbs and 23
more of ours (`CHANGING`), so `add_note` and `git_commit` are caught where reading the first word
alone misses them; it is a warning only, since the mark decides whether a tool reads. `agent_hints`
says when an agent has more tools than a model picks among well (past `MANY_TOOLS`, 5, where
Groq advises 3 to 5; theirs warned past 20). Their "mark it for confirmation" is dropped: by the
owner's ruling of 2026-11-23 the model judges a write.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

__all__ = ["CHANGING", "FEW_WORDS", "MANY_TOOLS", "ToolText", "agent_hints", "changes", "hints"]

FEW_WORDS: Final = 6
MANY_TOOLS: Final = 5
# The verbs that say a tool changes something: their 23, then ours.
CHANGING: Final = frozenset(
    {
        *("send", "delete", "remove", "create", "update", "modify", "manage", "write"),
        *("edit", "move", "book", "cancel", "buy", "purchase", "pay", "charge", "refund"),
        *("transfer", "block", "post", "publish", "submit", "start"),
        *("add", "set", "save", "insert", "push", "merge", "fork", "commit", "reply", "upload"),
        *("archive", "assign", "close", "invite", "schedule", "reset", "rename", "mark"),
        *("share", "run", "execute", "approve", "reject"),
    }
)
# The words of a name: a run of capitals before a capitalized word, a word with its capital,
# capitals alone, or digits.
_WORD: Final = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")


@dataclass(frozen=True)
class ToolText:
    """What a model reads of a tool: its `name`, its `description`, each parameter's name and
    description, and whether it is marked as one that reads (`reads`)."""

    name: str
    description: str
    parameters: Sequence[tuple[str, str]] = ()
    reads: bool = True


def changes(name: str) -> bool:
    """Whether any word of `name` is a verb that changes things (`CHANGING`)."""
    return any(word.lower() in CHANGING for word in _WORD.findall(name))


def hints(tool: ToolText) -> tuple[str, ...]:
    """What about `tool` would make a model use it badly, each a sentence saying what to change
    (the module's docstring)."""
    found: list[str] = []
    words = len(tool.description.split())
    if words < FEW_WORDS:
        counted = f"{words} word" if words == 1 else f"{words} words"
        found.append(
            f"Its description is {counted}: say what it does, when to call it and what it "
            "gives back."
        )
    bare = sum(1 for _, described in tool.parameters if not described.strip())
    if bare:
        which = "A parameter has" if bare == 1 else f"{bare} parameters have"
        found.append(
            f"{which} no description: say what each takes, with an example where its form matters."
        )
    if tool.reads and changes(tool.name):
        found.append("Marked reads, but its name says it changes things.")
    return tuple(found)


def agent_hints(tools: int) -> tuple[str, ...]:
    """What about an agent of `tools` tools would make its model pick badly."""
    if tools <= MANY_TOOLS:
        return ()
    return (
        f"{tools} tools: past {MANY_TOOLS}, a model picks the wrong one more often, so keep "
        "the ones this agent needs.",
    )
