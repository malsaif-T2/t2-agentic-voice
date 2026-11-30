"""What Agent Lab opens as its app starts and closes as it stops (D-142), around the runtime's own
lifespan (the library's router's), for server.py's app:

- **The saved agents** (store.py, in `storage.var_dir`, Agent Lab's folder): a store of a newer
  Agent Lab stops the start with its fix, the file untouched.
- **The groups and documents** (knowledge/store.py, plan 013), opened by the app's
  `KnowledgeMaker` (`lab_knowledge`'s by default) in the same folder, a file of a newer Agent Lab
  stopping the start as the saved agents' does; its indexing resumed, and, with the local
  embedder, the model's load begun off the loop. The registry builds each agent's search of
  documents on it (`Wiring.documents`), and the routes read it on `Lab` (its `knowledge`); it is
  closed before the saved agents.
- **The SDK** (`mcp`) imported off the loop, once, never at a join or a call (GP-17), its
  loggers and its HTTP clients' silenced unless `logging.content` is on (pool.py's `import_sdk`).
- **The pool of MCP links**, made by the app's `PoolMaker`, given the store as where it finds the
  saved tokens (protocol.py's `Tokens`): `lab_pool` makes the pool's `Links`; a test gives a
  fake of it.
- **The registry** (registry.py): every saved agent that builds put, its MCP tools on that pool
  and its write tools behind the app's one rail (writes.py), and the pool told their servers.
- **The built-in agents** (built_in.py, D-146): each put beside them, with its register; one the
  library refuses is logged by its id and the field at fault and left out.
- Then the runtime starts (`inner`), and the routes read them all through `Running` meanwhile;
  as it ends, the registry's tasks are cancelled, the runtime stops, every link is closed in its
  owner task (`Pool.aclose`), the store is closed, and then what each built-in agent holds open
  is closed (its flight source). The join never awaits the pool.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from t2_agentic_voice import ConfigurationError, get_logger

from agent_lab.built_in import BuiltIn
from agent_lab.compose import Wiring
from agent_lab.knowledge.store import KnowledgeMaker, lab_knowledge
from agent_lab.mcp.pool import Links, import_sdk
from agent_lab.mcp.protocol import Pool, Tokens
from agent_lab.registry import CallAgents, Registry
from agent_lab.routes import Lab
from agent_lab.settings import Settings
from agent_lab.store import AgentStore
from agent_lab.writes import Writes

__all__ = ["Lifespan", "PoolMaker", "Running", "Tools", "lab_lifespan", "lab_pool"]

# An app's lifespan, as FastAPI keeps it on its router: the app in, a context out.
Lifespan = Callable[[Any], AbstractAsyncContextManager[Any]]
# What makes the pool of MCP links, given where it finds the saved tokens.
PoolMaker = Callable[[Tokens], Awaitable[Pool]]

log = get_logger(__name__)


class Running:
    """What the routes read while the lifespan runs (routes.py's `Lab`): the saved agents, the
    groups and documents, the registry and the pool, None before it opened them and after it
    closed them."""

    def __init__(self) -> None:
        self.lab: Lab | None = None


@dataclass(frozen=True)
class Tools:
    """What the saved agents' tools are wired to: what makes the pool, the writes, and what
    opens the groups and documents their search reads."""

    pool: PoolMaker
    writes: Writes
    knowledge: KnowledgeMaker = field(default_factory=lab_knowledge)


async def lab_pool(tokens: Tokens) -> Pool:
    """The pool Agent Lab serves with: its links, the SDK imported by the lifespan before."""
    return Links(tokens)


def lab_lifespan(
    inner: Lifespan,
    running: Running,
    settings: Settings,
    agents: CallAgents,
    tools: Tools,
    built_in: Sequence[BuiltIn] = (),
) -> Lifespan:
    """A lifespan that opens the saved agents and the pool and puts each agent in `agents`, and
    each of `built_in`, then runs `inner` (the runtime's), the routes reading them through
    `running` meanwhile (the module's docstring)."""

    @asynccontextmanager
    async def lifespan(app: Any) -> AsyncIterator[Any]:
        folder, most = settings.voice.storage.var_dir, settings.app.max_agents
        try:
            store = await AgentStore.open(folder, most=most)
        except ConfigurationError as error:
            log.error("server_not_started", reason=error.message)
            raise
        try:
            knowledge = await tools.knowledge(settings)
        except BaseException as error:
            if isinstance(error, ConfigurationError):
                log.error("server_not_started", reason=error.message)
            await store.close()
            raise
        try:
            await import_sdk(content=settings.voice.logging.content)
            pool = await tools.pool(store)
            wiring = Wiring(pool=pool, writes=tools.writes, documents=knowledge.searches)
            registry = Registry(agents, wiring)
            try:
                await registry.start(await store.agents())
                kept = _put(agents, built_in)
                async with inner(app) as state:
                    running.lab = Lab(
                        store=store,
                        registry=registry,
                        pool=pool,
                        knowledge=knowledge,
                        built_in=kept,
                    )
                    try:
                        yield state
                    finally:
                        running.lab = None
                        await registry.aclose()
            finally:
                await pool.aclose()
        finally:
            await knowledge.close()
            await store.close()
            for each in built_in:
                for resource in each.closing:
                    await resource.aclose()

    return lifespan


def _put(agents: CallAgents, built_in: Sequence[BuiltIn]) -> dict[str, BuiltIn]:
    """Each of `built_in` put in `agents`, by its id; one the library refuses, logged and left
    out."""
    put: dict[str, BuiltIn] = {}
    for each in built_in:
        try:
            agents.put(each.agent, register=each.register)
        except ConfigurationError as error:
            field = error.details.get("field") or error.details.get("setting") or "agent"
            log.warning("built_in_not_registered", agent_id=each.id, field=str(field))
            continue
        put[each.id] = each
    return put
