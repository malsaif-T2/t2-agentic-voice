"""The saved agents kept in step with the runtime's registry of call agents (D-141, D-142): the
library's `runtime.call_agents`, or a test's fake of it, which holds the agents a call may choose
by id.

- **At start** (`start`) every saved agent is built (compose.py, its tools wired by the
  registry's `Wiring`: the server's pool and its writes) and put, with its Arabic
  register (`register_of`). One that no longer builds, or that the library refuses to put, is
  logged by its id and the field at fault, kept as needing a fix (`fault`), with that field, and
  not registered; a row the store reads as needing a fix or saved by a newer Agent Lab is not
  registered either. The shipped examples are never put.
- **On a save** (`saved`) the agent is built and put, replacing the one of its id, so the next
  call that chooses it runs the new revision while a running call keeps the one it started with
  (D-141's snapshot); then it is prepared, its fixed phrases made, on its default voice when the
  server offers it, else on the server's own, in the background: the save never waits for it.
- **On a delete** (`removed`) it is removed.
- **On a document group's change** (`regrouped`: renamed, described again or deleted) every
  registered agent that ticks it is built and put again, as a save does, so the next call's
  search names the group as it is now, or leaves it out (D-149); a running call keeps the agent
  it started with. `groups` gives the groups one agent ticks, which the prepare route reads.
- **The MCP servers kept**: at start, on each save and on each delete, the pool is told the
  servers every registered agent names now (`Pool.keep`, mcp/tools.py's `server_refs`), so a link
  no agent names any longer closes; `servers` gives one agent's, which the prepare route
  connects. The pool is never awaited by a join, nor by a build.
- **Prepared** (`prepare`): one task an agent's revision and voice, so a page asking again while
  it runs (the prepare route's 202, then again) waits on the same one; the library's own
  `prepare` shares its work the same way. A failure is logged by its kind alone and kept in the
  task for the one who asks.

Every task is closed with the registry (`aclose`), as the app's lifespan ends.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Final, Protocol

from pydantic import ValidationError
from t2_agentic_voice import ConfigurationError, ProviderError, VoiceAgent, get_logger

from agent_lab.check import FieldProblem
from agent_lab.choices import VOICE_IDS
from agent_lab.compose import ComposeError, Register, Wiring, compose, register_of
from agent_lab.definition import Definition
from agent_lab.mcp.protocol import ServerRef
from agent_lab.mcp.tools import server_refs
from agent_lab.store import StoredAgent

__all__ = ["NOT_PUT", "CallAgents", "Registry"]

# The fields of a definition a refusal of the library's `put` may name, as its details give them.
_FIELDS: Final = frozenset({"title", "languages", "greetings", "instructions", "voice", "tools"})
NOT_PUT: Final = "Agent Lab cannot serve this agent's calls as it is: change it and save it again."

log = get_logger(__name__)


class CallAgents(Protocol):
    """What the registry needs of the library's `CallAgents` (D-141)."""

    def put(self, agent: VoiceAgent, *, register: Register | None = None) -> int: ...

    def remove(self, name: str) -> bool: ...

    def get(self, name: str) -> VoiceAgent | None: ...

    def names(self) -> tuple[str, ...]: ...

    async def prepare(self, name: str, *, voice: str | None = None) -> int: ...


class Registry:
    """The saved agents in `agents`, their tools wired by `wiring` (compose.py's, `UNLINKED`
    and writes of their own when None; the module's docstring)."""

    def __init__(self, agents: CallAgents, wiring: Wiring | None = None) -> None:
        self._agents = agents
        self._wiring = Wiring() if wiring is None else wiring
        self._servers: dict[str, tuple[ServerRef, ...]] = {}
        self._definitions: dict[str, Definition] = {}
        self._revisions: dict[str, int] = {}
        self._faults: dict[str, tuple[FieldProblem, ...]] = {}
        self._tasks: dict[tuple[str, int, str | None], asyncio.Task[int]] = {}
        self._background: set[asyncio.Task[int]] = set()

    async def start(self, stored: Sequence[StoredAgent]) -> None:
        """Put every saved agent of `stored` that builds, then keep their servers (the module's
        docstring)."""
        for each in stored:
            if each.state == "saved" and each.definition is not None:
                self._put(each.id, each.definition, each.revision)
        log.info("agents_registered", agents=len(self._revisions), not_registered=len(self._faults))
        await self._kept()

    async def saved(self, stored: StoredAgent) -> None:
        """Put `stored`, just saved, keep the servers, and prepare it in the background."""
        put = stored.definition is not None and self._put(
            stored.id, stored.definition, stored.revision
        )
        await self._kept()
        if put and stored.definition is not None:
            voice = stored.definition.voice
            self._background.add(self.prepare(stored.id, voice if voice in VOICE_IDS else None))

    async def removed(self, agent_id: str) -> None:
        """Remove the agent of `agent_id`, just deleted, and keep the servers left."""
        self._revisions.pop(agent_id, None)
        self._faults.pop(agent_id, None)
        self._servers.pop(agent_id, None)
        self._definitions.pop(agent_id, None)
        self._agents.remove(agent_id)
        await self._kept()

    async def regrouped(self, group_id: str) -> None:
        """Put again every registered agent that ticks the group of `group_id`, just changed or
        deleted, and keep the servers (the module's docstring)."""
        ticking = [
            (agent_id, definition)
            for agent_id, definition in self._definitions.items()
            if any(group.id == group_id for group in definition.document_groups)
        ]
        for agent_id, definition in ticking:
            self._put(agent_id, definition, self._revisions[agent_id])
        if ticking:
            log.info("agents_regrouped", agents=len(ticking))
            await self._kept()

    def groups(self, agent_id: str) -> tuple[str, ...]:
        """The ids of the document groups the registered agent of `agent_id` ticks; () for
        none."""
        definition = self._definitions.get(agent_id)
        return () if definition is None else tuple(g.id for g in definition.document_groups)

    def servers(self, agent_id: str) -> tuple[ServerRef, ...]:
        """The MCP servers the registered agent of `agent_id` names; () for none."""
        return self._servers.get(agent_id, ())

    def registered(self, agent_id: str) -> bool:
        """Whether the agent of `agent_id` is put, so a call may choose it."""
        return agent_id in self._revisions

    def fault(self, agent_id: str) -> tuple[FieldProblem, ...]:
        """Why the saved agent of `agent_id` is not registered; () when it is, or is unknown."""
        return self._faults.get(agent_id, ())

    def prepare(self, agent_id: str, voice: str | None = None) -> asyncio.Task[int]:
        """The task that has the agent of `agent_id` ready on `voice` (None: the server's own),
        started when none runs for its revision and that voice."""
        key = (agent_id, self._revisions.get(agent_id, 0), voice)
        running = self._tasks.get(key)
        if running is not None:
            return running
        task = asyncio.create_task(
            self._prepared(agent_id, voice), name=f"agent-lab prepare {agent_id}"
        )
        self._tasks[key] = task
        task.add_done_callback(lambda done: self._done(key, done))
        return task

    async def aclose(self) -> None:
        """Cancel every task still running, and wait for each to end."""
        tasks = [*self._tasks.values(), *self._background]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _put(self, agent_id: str, definition: Definition, revision: int) -> bool:
        """Build and put the agent, or keep why it cannot be; whether it was put."""
        try:
            agent = compose(definition, agent_id=agent_id, revision=revision, wiring=self._wiring)
            self._agents.put(agent, register=register_of(definition))
        except ComposeError as error:
            return self._refused(agent_id, error.field)
        except (ConfigurationError, ValidationError) as error:
            field = error.details.get("field") if isinstance(error, ConfigurationError) else None
            return self._refused(agent_id, field if field in _FIELDS else "")
        self._revisions[agent_id] = revision
        self._definitions[agent_id] = definition
        self._faults.pop(agent_id, None)
        self._servers[agent_id] = tuple(server_refs(definition, agent_id).values())
        return True

    def _refused(self, agent_id: str, field: object) -> bool:
        """Keep the agent of `agent_id` as needing a fix at `field`, unregistered."""
        path = str(field) if isinstance(field, str) else ""
        log.warning("agent_not_registered", agent_id=agent_id, field=path or "definition")
        self._revisions.pop(agent_id, None)
        self._servers.pop(agent_id, None)
        self._definitions.pop(agent_id, None)
        self._agents.remove(agent_id)
        self._faults[agent_id] = (FieldProblem(path=path, message=NOT_PUT),)
        return False

    async def _kept(self) -> None:
        """The pool told the servers every registered agent names now."""
        await self._wiring.pool.keep([ref for refs in self._servers.values() for ref in refs])

    async def _prepared(self, agent_id: str, voice: str | None) -> int:
        """The library's prepare, its failure logged by its kind alone and raised again."""
        try:
            return await self._agents.prepare(agent_id, voice=voice)
        except ProviderError as error:
            log.warning("agent_not_prepared", agent_id=agent_id, kind=error.kind)
            raise
        except ConfigurationError:
            log.warning("agent_not_prepared", agent_id=agent_id, kind="refused")
            raise

    def _done(self, key: tuple[str, int, str | None], task: asyncio.Task[int]) -> None:
        """Forget a task that ended, and its failure once it is read here."""
        if self._tasks.get(key) is task:
            del self._tasks[key]
        self._background.discard(task)
        if not task.cancelled():
            task.exception()  # read, so an ask that no one waited on is never reported unread
