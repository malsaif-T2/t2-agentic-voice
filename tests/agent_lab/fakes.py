"""A fake of the library's `CallAgents` (D-141), with its signatures, for Agent Lab's tests:
`put(agent, *, register=None) -> int`, `remove`, `get`, `names` and `async prepare(name, *,
voice=None) -> int`. It holds what it is put, with each agent's revision and register, and keeps
every `prepare` asked; and it refuses what the library's registry refuses (D-141), each with a
ConfigurationError naming the field and its FIX, never a value: the call choices off, or a
runtime agent that runs no talker; an agent named outside the agent name rule within an offer
id, or by the runtime agent's name; one that runs no talker; one that declares an action; one
that speaks a language the runtime's own agent does not; and one more than `MOST_AGENTS`. A
prepare is refused for a name not held, a voice not among `voices` (the offers the server's menu
lists), and while the runtime is not `running`; `holding` makes a prepare wait until the test
releases it, and `failing` makes it fail as a provider would.

Agent Lab's code builds against these signatures alone; the contract suite
(tests/agent_lab/contracts.py) holds this fake to the library's registry (plan 012's G6)."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Collection
from typing import Final, Literal

from agent_lab.choices import VOICE_IDS
from t2_agentic_voice import Action, ConfigurationError, ProviderError, VoiceAgent

# The most agents one runtime holds (the library's `MOST_AGENTS`, tied by
# test_library_copies.py), and the agent name rule within an offer id.
MOST_AGENTS: Final = 200
NAME: Final = re.compile(r"[a-z][a-z0-9-]{0,39}")

Register = Literal["saudi", "msa"]


def _refused(field: str, fix: str) -> ConfigurationError:
    return ConfigurationError(
        f"An agent cannot be put: its `{field}` is refused. FIX: {fix}.", details={"field": field}
    )


class FakeCallAgents:
    """The fake registry of a runtime whose own agent is `runtime_agent` (the module's
    docstring)."""

    def __init__(
        self,
        runtime_agent: VoiceAgent,
        *,
        call_choices: bool = True,
        most: int = MOST_AGENTS,
        voices: Collection[str] = VOICE_IDS,
        running: bool = True,
    ) -> None:
        self._runtime, self._choices, self._most = runtime_agent, call_choices, most
        self._voices = frozenset(voices)
        self._held: dict[str, tuple[VoiceAgent, int, Register | None]] = {}
        self._revisions: dict[str, int] = {}
        self.prepared: list[tuple[str, str | None]] = []
        self.holding: asyncio.Event | None = None
        self.failing = False
        self.running = running

    def put(self, agent: VoiceAgent, *, register: Register | None = None) -> int:
        """Hold `agent` under its name, or replace it; its revision."""
        if not self._choices:
            raise _refused("server.call_choices", "turn on server.call_choices")
        if not self._runtime.instructed:
            raise _refused("agent", "give the runtime's own agent instructions")
        if not NAME.fullmatch(agent.name) or agent.name == self._runtime.name:
            raise _refused("name", "name it as an offer id, apart from the runtime's agent")
        if not agent.instructed:
            raise _refused("instructions", "give it instructions, so it runs the talker")
        if any(isinstance(tool, Action) for tool in agent.tools):
            raise _refused("tools", "serve an agent with actions as a runtime's own agent")
        spoken = {language.tag for language in self._runtime.languages}
        if any(language.tag not in spoken for language in agent.languages):
            raise _refused("languages", "speak only the runtime's own agent's languages")
        if agent.name not in self._held and len(self._held) >= self._most:
            raise _refused("agents", f"put at most {self._most} agents")
        revision = self._revisions.get(agent.name, 0) + 1
        self._revisions[agent.name] = revision
        self._held[agent.name] = (agent, revision, register)
        return revision

    def remove(self, name: str) -> bool:
        """Drop the agent of `name`; whether one was held."""
        return self._held.pop(name, None) is not None

    def get(self, name: str) -> VoiceAgent | None:
        """The agent of `name` as last put."""
        held = self._held.get(name)
        return None if held is None else held[0]

    def names(self) -> tuple[str, ...]:
        """The names held, in the order each was first put."""
        return tuple(self._held)

    def register(self, name: str) -> Register | None:
        """The register the agent of `name` was put with (the test's view)."""
        return self._held[name][2]

    def revision(self, name: str) -> int:
        """The revision the agent of `name` holds (the test's view)."""
        return self._held[name][1]

    async def prepare(self, name: str, *, voice: str | None = None) -> int:
        """Record the ask; 0 requests sent."""
        if name not in self._held:
            raise ConfigurationError(
                "No agent of that name is registered. FIX: put it first.",
                details={"field": "name"},
            )
        if voice is not None and voice not in self._voices:
            raise ConfigurationError(
                "That voice is not offered. FIX: name a voice the menu lists.",
                details={"field": "voice"},
            )
        if not self.running:
            raise ConfigurationError(
                "The runtime is not running. FIX: prepare once its lifespan started.",
                details={"field": "runtime"},
            )
        self.prepared.append((name, voice))
        if self.holding is not None:
            await self.holding.wait()
        if self.failing:
            raise ProviderError("server_error", retryable=True)
        return 0
