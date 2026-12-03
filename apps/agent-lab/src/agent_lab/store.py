"""Saved agents (D-142): one SQLite file in Agent Lab's folder (`STORE_FILE`, under the runtime's
`storage.var_dir`, which voice_profile.py nests at `agent-lab`), made readable by its owner alone
where the system allows, on one connection behind a lock, each operation run off the loop
(`asyncio.to_thread`), since a save needs its answer.

- **`meta`** holds `schema_version`, read before any write: a newer one than `SCHEMA_VERSION`
  stops the start with a ConfigurationError and its FIX, the file untouched; an older one takes
  the additive steps of `SCHEMA_STEPS` in place, its rows kept; it is never stamped down. A new
  database is made at the first version's schema and takes every step. It also keeps each
  built-in agent's voice, picked on the page (`voice:<id>`, `keep_built_in_voice`): a row an
  older Agent Lab ignores, so the schema's version is unchanged.
- **`agents`**: one row an agent, its id (`lab-` and 8 random lowercase letters and digits, an
  agent name and an offer id at once), its revision, its definition's JSON and the time it was
  saved. Anyone may change or delete any agent (the owner's ruling of 2026-11-23), so a save
  carries the revision it edited, `UPDATE ... WHERE id=? AND revision=?`, and when no row
  changed it is `EditedMeanwhileError` (the row exists: someone saved since) or
  `NoSuchAgentError`. A create counts and inserts inside `BEGIN IMMEDIATE`, so two creates at
  one under `max_agents` leave `max_agents` (`AgentsFullError` for the second). A delete removes
  the row: only the latest revision is kept, and an exported file is the user's own copy.
- **`tokens`** (the step to version 2): one row a saved MCP token, apart from the definitions,
  so no read of a definition reads a token (store_tokens.py: a create's and a save's token
  changes in their own transaction, a delete's tokens with its row, the pool's `token_for`).
- **A read** goes through definition_format.py's `upgraded`, never written back: a row of a
  newer format is listed as saved by a newer Agent Lab (`newer`), and one that no longer parses
  as needing a fix, with its problems by field (`needs_fix`); every row is listed.
"""

from __future__ import annotations

import asyncio
import os
import re
import secrets
import sqlite3
import string
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, Literal

from pydantic import ValidationError
from t2_agentic_voice import ConfigurationError

from agent_lab.check import FieldProblem, problems
from agent_lab.definition import Definition
from agent_lab.definition_format import FormatError, upgraded_text
from agent_lab.store_tokens import SavedTokens, agent_deleted, tokens_written

__all__ = [
    "ID",
    "SCHEMA_STEPS",
    "SCHEMA_VERSION",
    "STORE_FILE",
    "AgentStore",
    "AgentsFullError",
    "EditedMeanwhileError",
    "NoSuchAgentError",
    "State",
    "StoredAgent",
]

STORE_FILE: Final = "agents.sqlite3"
SCHEMA_VERSION: Final = 2
# The additive statements that bring a database of each older schema version to the next.
SCHEMA_STEPS: dict[int, tuple[str, ...]] = {
    1: (
        "CREATE TABLE IF NOT EXISTS tokens (agent_id TEXT NOT NULL, server_key TEXT NOT NULL, "
        "address TEXT NOT NULL, token TEXT NOT NULL, PRIMARY KEY (agent_id, server_key))",
    ),
}
# A saved agent's id.
ID: Final = re.compile(r"lab-[a-z0-9]{8}")
# The `meta` key a built-in agent's kept voice is under, before its id.
_VOICE_KEY: Final = "voice:"
_ALPHABET: Final = string.ascii_lowercase + string.digits
# The first version's schema, which a new database is made at before its steps.
_SCHEMA: Final = (
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, "
    "definition TEXT NOT NULL, saved_at TEXT NOT NULL)",
)
_FIX: Final = (
    "FIX: run the newer Agent Lab on this folder, or give this one another folder "
    "(T2V_STORAGE__VAR_DIR)."
)
# A row's state: read as saved, needing a fix, or saved by a newer Agent Lab.
State = Literal["saved", "needs_fix", "newer"]


@dataclass(frozen=True)
class StoredAgent:
    """A saved agent: its id, revision and time saved, its state, its definition when it reads
    as `saved`, and, when it `needs_fix`, its problems by field."""

    id: str
    revision: int
    saved_at: str
    state: State
    definition: Definition | None = None
    problems: tuple[FieldProblem, ...] = ()


class AgentsFullError(Exception):
    """A create past `max_agents`."""


class EditedMeanwhileError(Exception):
    """A save of a revision that is no longer the stored one: someone saved since."""


class NoSuchAgentError(Exception):
    """A save of an agent that has no row."""


class AgentStore(SavedTokens):
    """The saved agents (the module's docstring); made by `open`."""

    def __init__(self, connection: sqlite3.Connection, *, most: int) -> None:
        self._connection, self._most = connection, most
        self._lock = threading.Lock()

    @classmethod
    async def open(cls, folder: Path, *, most: int) -> AgentStore:
        """The store in `folder`, made when new, its schema read first (the module's
        docstring); a ConfigurationError for a newer one, or a file that is not one."""
        return await asyncio.to_thread(cls._opened, folder / STORE_FILE, most)

    @classmethod
    def _opened(cls, path: Path, most: int) -> AgentStore:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():  # its owner's alone, where the system allows
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        connection = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        try:
            _ready(connection)
        except BaseException:
            connection.close()
            raise
        return cls(connection, most=most)

    async def agents(self) -> tuple[StoredAgent, ...]:
        """Every saved agent, in the order each was made, each with its state."""
        rows = await self._run(
            lambda c: c.execute(
                "SELECT id, revision, definition, saved_at FROM agents ORDER BY rowid"
            ).fetchall()
        )
        return tuple(_stored(*row) for row in rows)

    async def get(self, agent_id: str) -> StoredAgent | None:
        """The agent of `agent_id`, None when there is none."""
        row = await self._run(
            lambda c: c.execute(
                "SELECT id, revision, definition, saved_at FROM agents WHERE id = ?", (agent_id,)
            ).fetchone()
        )
        return None if row is None else _stored(*row)

    async def create(self, definition: Definition) -> StoredAgent:
        """A new agent of `definition`, at revision 1 under a new id; AgentsFullError when
        `max_agents` are saved."""
        text, saved_at = definition.model_dump_json(), _now()

        def made(c: sqlite3.Connection) -> str:
            c.execute("BEGIN IMMEDIATE")
            try:
                (count,) = c.execute("SELECT COUNT(*) FROM agents").fetchone()
                if count >= self._most:
                    raise AgentsFullError
                agent_id = _new_id(c)
                c.execute(
                    "INSERT INTO agents (id, revision, definition, saved_at) VALUES (?, 1, ?, ?)",
                    (agent_id, text, saved_at),
                )
                tokens_written(c, agent_id, definition.mcp_servers)
            except BaseException:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")
            return agent_id

        agent_id = await self._run(made)
        return StoredAgent(agent_id, 1, saved_at, "saved", definition)

    async def save(self, agent_id: str, definition: Definition, *, revision: int) -> StoredAgent:
        """`definition` as the next revision of the agent of `agent_id`, saved over `revision`;
        EditedMeanwhileError when the stored revision is another, NoSuchAgentError when there is
        no row, the row unchanged either way."""
        text, saved_at = definition.model_dump_json(), _now()

        def saved(c: sqlite3.Connection) -> Literal["saved", "edited", "missing"]:
            c.execute("BEGIN IMMEDIATE")
            try:
                changed = c.execute(
                    "UPDATE agents SET revision = revision + 1, definition = ?, saved_at = ? "
                    "WHERE id = ? AND revision = ?",
                    (text, saved_at, agent_id, revision),
                ).rowcount
                held = c.execute("SELECT 1 FROM agents WHERE id = ?", (agent_id,)).fetchone()
                if changed:
                    tokens_written(c, agent_id, definition.mcp_servers)
            except BaseException:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")
            return "saved" if changed else ("edited" if held is not None else "missing")

        outcome = await self._run(saved)
        if outcome == "missing":
            raise NoSuchAgentError
        if outcome == "edited":
            raise EditedMeanwhileError
        return StoredAgent(agent_id, revision + 1, saved_at, "saved", definition)

    async def delete(self, agent_id: str) -> bool:
        """Delete the agent of `agent_id` and its tokens, and say whether there was one."""
        return await self._run(lambda c: agent_deleted(c, agent_id))

    async def built_in_voice(self, agent_id: str) -> str | None:
        """The voice kept for the built-in agent of `agent_id` (`meta`'s `voice:<id>`), as
        written; None when none is kept. The caller reads it against the voices offered."""
        row = await self._run(
            lambda c: c.execute(
                "SELECT value FROM meta WHERE key = ?", (_VOICE_KEY + agent_id,)
            ).fetchone()
        )
        return None if row is None else str(row[0])

    async def keep_built_in_voice(self, agent_id: str, voice: str | None) -> None:
        """`voice` kept for the built-in agent of `agent_id`, replacing the one kept; None
        removes it (the server's own)."""
        key = _VOICE_KEY + agent_id

        def kept(c: sqlite3.Connection) -> None:
            if voice is None:
                c.execute("DELETE FROM meta WHERE key = ?", (key,))
            else:
                c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, voice))

        await self._run(kept)

    async def close(self) -> None:
        """Close the connection."""
        await self._run(lambda c: c.close())

    async def _run[T](self, work: Callable[[sqlite3.Connection], T]) -> T:
        """`work` on the connection, off the loop, one at a time."""

        def locked() -> T:
            with self._lock:
                return work(self._connection)

        return await asyncio.to_thread(locked)


def _ready(connection: sqlite3.Connection) -> None:
    """The schema read, then made or stepped up, never stamped down (the module's docstring)."""
    try:
        version = _version(connection)
    except sqlite3.DatabaseError:
        raise ConfigurationError(
            f"Agent Lab's saved agents are not a database it can read. {_FIX}",
            details={"setting": "storage.var_dir"},
        ) from None
    if version is not None and version > SCHEMA_VERSION:
        raise ConfigurationError(
            f"Agent Lab's saved agents were written by a newer Agent Lab. {_FIX}",
            details={"setting": "storage.var_dir"},
        )
    if version == SCHEMA_VERSION:
        return
    steps = list(_SCHEMA) if version is None else []
    for each in range(version or 1, SCHEMA_VERSION):
        steps += SCHEMA_STEPS[each]
    connection.execute("BEGIN IMMEDIATE")
    for statement in steps:
        connection.execute(statement)
    connection.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    connection.execute("COMMIT")


def _version(connection: sqlite3.Connection) -> int | None:
    """The database's schema version, None for a new one."""
    held = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'meta'"
    ).fetchone()
    if held is None:
        return None
    row = connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    return None if row is None else int(row[0])


def _stored(agent_id: str, revision: int, text: str, saved_at: str) -> StoredAgent:
    """A row as it reads (the module's docstring), never written back."""
    try:
        definition = upgraded_text(text)
    except FormatError as error:
        state: State = "newer" if error.fault == "newer" else "needs_fix"
        refused = (FieldProblem(path=error.field, message=error.message),)
        return StoredAgent(agent_id, revision, saved_at, state, problems=refused)
    except ValidationError as error:
        found = tuple(problems(error))
        return StoredAgent(agent_id, revision, saved_at, "needs_fix", problems=found)
    return StoredAgent(agent_id, revision, saved_at, "saved", definition)


def _new_id(connection: sqlite3.Connection) -> str:
    """An id no row holds."""
    while True:
        agent_id = "lab-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if connection.execute("SELECT 1 FROM agents WHERE id = ?", (agent_id,)).fetchone() is None:
            return agent_id


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
