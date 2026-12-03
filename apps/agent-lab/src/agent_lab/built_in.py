"""The agents built into Agent Lab (D-146), beside the saved ones: each made by the lab's own code
from an app's composition (flight_agent.py's Saad), never from a definition, and put in the
runtime's registry of call agents as the saved agents are (D-141).

- **Its id** is its agent's name, which a call's choice names: never the saved agents' pattern
  (store.py's `ID`, `lab-` and eight letters or digits), so the two never meet.
- **Listed first** (`summary`), marked built in, with the model offer its calls use (`model`),
  which the page and its talk page send in the choice for it.
- **Shown read only** (`view`): its title, languages, greetings and its tools' names and
  descriptions, and no definition, so nothing on the page can export, copy or save it; every
  change the routes take (a save, a delete) is refused (answers.py's `built_in`). Its voice
  alone is picked on the page like a saved agent's, kept in the store rather than in a
  definition (routes.py's `PUT /api/agents/{id}/voice`, which adds it to the view).
- **Its observers** see the events of its own calls alone (`its_own`): the runtime's
  `call_choice` names the agent a call chose, so a saved agent's call never reaches them.
- **What it holds open** (`closing`) is closed as the app's lifespan ends, after the runtime's.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from t2_agentic_voice import VoiceAgent
from t2_agentic_voice.events import Event
from t2_agentic_voice.server import CallChoice

from agent_lab.compose import Register

__all__ = ["BuiltIn", "Closable", "Observer", "its_own"]

# What a built-in agent's calls are observed with: an event in, nothing out.
Observer = Callable[[Event], Awaitable[None]]


class Closable(Protocol):
    """What a built-in agent holds open: its data source."""

    async def aclose(self) -> None: ...


@dataclass(frozen=True)
class BuiltIn:
    """One built-in agent (the module's docstring): its `agent`, its `title` on the page, the
    model offer its calls use (`model`, choices.py's), the Arabic register it is put with, the
    observers its calls need by the kind of event, and what it holds open."""

    agent: VoiceAgent
    title: str
    model: str
    register: Register | None = None
    observers: tuple[tuple[type[Event], Observer], ...] = ()
    closing: tuple[Closable, ...] = ()

    @property
    def id(self) -> str:
        """Its id: its agent's name, which a call's choice names."""
        return self.agent.name

    def summary(self) -> dict[str, object]:
        """As the list shows it, beside the saved agents' (views.py's `summary`): its id, title,
        languages, tool count and a saved state, marked built in, with its model; it has no
        revision a page edits nor a time it was saved."""
        return {
            "id": self.id,
            "title": self.title,
            "languages": [language.tag for language in self.agent.languages],
            "tools": len(self.agent.tools),
            "revision": 1,
            "saved_at": None,
            "state": "saved",
            "problems": [],
            "built_in": True,
            "model": self.model,
        }

    def view(self) -> dict[str, object]:
        """`GET /api/agents/{id}` of it: its summary with its greetings by language and, in the
        place of the tool count, its tools' names and descriptions; read only, no definition."""
        agent = self.agent
        return self.summary() | {
            "greetings": {language.tag: language.greeting for language in agent.languages},
            "tools": [{"name": t.name, "description": t.description} for t in agent.tools],
        }


def its_own(observer: Observer, name: str, chosen: Callable[[str], CallChoice | None]) -> Observer:
    """`observer` given only the events of the calls whose choice names the agent `name`, as
    `chosen` (the runtime's `call_choice`) reads a call's choice."""

    async def observed(event: Event) -> None:
        choice = chosen(event.call_id)
        if choice is not None and choice.agent == name:
            await observer(event)

    return observed
