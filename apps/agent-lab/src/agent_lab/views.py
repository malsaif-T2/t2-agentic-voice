"""What Agent Lab's routes answer, as JSON (D-142): a saved agent as the list shows it
(`summary`), one saved agent with its definition (`detail`), the shipped examples (`example_list`,
`example_view`) and what a new draft starts from (`defaults`, with each voice's note, which the
page shows beside the voice when picking). No view holds a token: a definition holds none.

A saved agent's `state` is the store's (`saved`, `needs_fix` when its row no longer reads, `newer`
when a newer Agent Lab saved it) or, for one that reads but that the registry could not build or
put, `needs_fix`, with the registry's problems (registry.py).
"""

from __future__ import annotations

from dataclasses import asdict

from agent_lab.check import FieldProblem
from agent_lab.choices import VOICE_NOTES
from agent_lab.definition import DEFAULT_GREETINGS, LIMITS
from agent_lab.definition_format import FORMAT
from agent_lab.examples import Example, listed
from agent_lab.registry import Registry
from agent_lab.store import State, StoredAgent

__all__ = ["defaults", "detail", "example_list", "example_view", "state_of", "summary"]


def state_of(stored: StoredAgent, registry: Registry) -> tuple[State, tuple[FieldProblem, ...]]:
    """`stored`'s state and its problems (the module's docstring)."""
    fault = registry.fault(stored.id) if stored.state == "saved" else ()
    return ("needs_fix", fault) if fault else (stored.state, stored.problems)


def summary(stored: StoredAgent, registry: Registry) -> dict[str, object]:
    """`stored` as the list shows it: its id, title, languages, tool count, revision, time saved,
    state and problems; a row that does not read has no title, languages or tools."""
    state, problems = state_of(stored, registry)
    definition = stored.definition
    return {
        "id": stored.id,
        "title": None if definition is None else definition.title,
        "languages": [] if definition is None else list(definition.languages),
        "tools": 0 if definition is None else len(definition.tools),
        "revision": stored.revision,
        "saved_at": stored.saved_at,
        "state": state,
        "problems": [problem.model_dump() for problem in problems],
    }


def detail(stored: StoredAgent, registry: Registry) -> dict[str, object]:
    """`stored` with its definition, the draft's shape a file holds (None for a row that does
    not read): its id, revision, time saved, state and problems beside it, never in it."""
    state, problems = state_of(stored, registry)
    definition = stored.definition
    return {
        "id": stored.id,
        "revision": stored.revision,
        "saved_at": stored.saved_at,
        "state": state,
        "problems": [problem.model_dump() for problem in problems],
        "definition": None if definition is None else definition.model_dump(mode="json"),
    }


def example_list() -> dict[str, object]:
    """The shipped examples as the list shows them: slug, title, languages and tool count."""
    return {"examples": [asdict(each) | {"languages": list(each.languages)} for each in listed()]}


def example_view(example: Example) -> dict[str, object]:
    """One shipped example: its slug and its definition."""
    return {"slug": example.slug, "definition": example.definition.model_dump(mode="json")}


def defaults() -> dict[str, object]:
    """What a new draft starts from: the format number, the default greeting in each language,
    every limit of a definition (definition.py's `LIMITS`), and each voice's note by its offer's
    id (choices.py's `VOICE_NOTES`)."""
    return {
        "format": FORMAT,
        "greetings": dict(DEFAULT_GREETINGS),
        "limits": LIMITS.model_dump(),
        "voice_notes": dict(VOICE_NOTES),
    }
