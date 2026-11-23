"""The agents an app registers for its runtime's calls while it runs, beside the runtime's own
(D-141): `CallAgents`, one per runtime (`VoiceRuntime.call_agents`), made with it, empty, with no
IO; provisional until a second team uses it.

It holds each agent under its own `name`, with its revision (1 when the name is new, one more at
each replace) and the Arabic register it was put with. In this version it holds what it is given
and nothing more: `put` checks nothing, no call runs on an agent it holds (a page's choice that
names one is refused as an id not offered: api/choices_route.py's `NOT_OFFERED`), and `prepare`
sends no request. So whether an app puts none or some, nothing a call does changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.text.arabic_numbers import Register

# The most agents one runtime holds.
MOST_AGENTS: Final = 200


@dataclass(frozen=True)
class _Held:
    """An agent as it was put: its revision and the register its calls are held in."""

    agent: VoiceAgent
    revision: int
    register: Register | None


class CallAgents:
    """The agents an app registers for the calls of the runtime whose own agent is `agent` and
    whose settings are `settings`, by name (the module's docstring)."""

    def __init__(self, agent: VoiceAgent, settings: VoiceSettings) -> None:
        self._agent, self._settings = agent, settings
        self._held: dict[str, _Held] = {}

    def put(self, agent: VoiceAgent, *, register: Register | None = None) -> int:
        """Register `agent` under its own `name`, or replace the one of that name, and return its
        revision: 1 for a name not held, one more than the replaced one's otherwise. `register`
        (`"saudi"` or `"msa"`) is the Arabic the agent's calls are to be held in, whatever the
        caller speaks; None keeps the runtime's settings. It is kept with the agent and its
        revision. The agent is held as given: nothing is checked."""
        held = self._held.get(agent.name)
        revision = 1 if held is None else held.revision + 1
        self._held[agent.name] = _Held(agent=agent, revision=revision, register=register)
        return revision

    def remove(self, name: str) -> bool:
        """Drop the agent of `name`, and say whether one was held."""
        return self._held.pop(name, None) is not None

    def get(self, name: str) -> VoiceAgent | None:
        """The agent of `name` as it was last put; None for a name not held."""
        held = self._held.get(name)
        return None if held is None else held.agent

    def names(self) -> tuple[str, ...]:
        """The names held, in the order each was first put."""
        return tuple(self._held)

    async def prepare(self, name: str, *, voice: str | None = None) -> int:
        """Have the fixed phrases of the agent of `name` at hand on `voice` (an offer's id; None
        for the runtime's own), and return the requests sent: none is sent, so 0. A
        ConfigurationError for a name not held, which never repeats the name."""
        if name not in self._held:
            raise ConfigurationError(
                "No agent of that name is registered. FIX: put it with "
                "runtime.call_agents.put(agent) first.",
                details={"field": "name"},
            )
        return 0
