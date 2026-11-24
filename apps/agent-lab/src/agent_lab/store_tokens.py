"""Saved MCP tokens (D-142; the owner's ruling 6, "Saved, write-only"), in the store's `tokens`
table (store.py), apart from the definitions, so no read of a definition reads a token: one row a
server with a saved token, its agent's id, its key, the address the token was saved for, and the
token, plain at rest (TD-162). The pool reads a token (`SavedTokens.token_for`, protocol.py's
`Tokens`); no route does, and the page learns only which servers hold one (`tokens_held`, the
`has_token` beside a saved agent's definition).

A save changes them in its own transaction (`tokens_written`), from each server's `token`, which
the definition holds in memory alone (definition_mcp.py's `TokenChange`, never dumped):
- `{"set": "..."}` saves the token, or replaces the one saved, for the server's address now;
- `{"clear": true}` clears it;
- no `token` keeps it, unless the server's address changed: a token saved for another address is
  cleared, since anyone could otherwise point the server elsewhere and receive it (the lead's
  consequence, told to the owner with ruling 6);
- a server the save no longer holds loses its token at once, and so does a deleted agent
  (`agent_deleted`, the agent's row and its tokens in one transaction).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence
from typing import Protocol

from agent_lab.definition import McpServer

__all__ = ["SavedTokens", "agent_deleted", "tokens_written"]


class _Runs(Protocol):
    """The store's way to work on its connection, off the loop, one at a time (store.py)."""

    async def _run[T](self, work: Callable[[sqlite3.Connection], T]) -> T: ...


class SavedTokens:
    """The token reads of the store, which takes them in (the module's docstring)."""

    async def token_for(self: _Runs, agent_id: str, server_key: str, address: str) -> str | None:
        """The token saved for the agent's server when it was saved for `address`; None when none
        is, or when it was saved for another address."""
        row = await self._run(
            lambda c: c.execute(
                "SELECT token FROM tokens WHERE agent_id = ? AND server_key = ? AND address = ?",
                (agent_id, server_key, address),
            ).fetchone()
        )
        return None if row is None else str(row[0])

    async def tokens_held(self: _Runs, agent_id: str) -> dict[str, str]:
        """Each of the agent's servers with a saved token, by its key, and the address the token
        was saved for: never the token."""
        rows = await self._run(
            lambda c: c.execute(
                "SELECT server_key, address FROM tokens WHERE agent_id = ?", (agent_id,)
            ).fetchall()
        )
        return {str(key): str(address) for key, address in rows}


def tokens_written(
    connection: sqlite3.Connection, agent_id: str, servers: Sequence[McpServer]
) -> None:
    """A save's token changes for the agent's `servers`, inside the save's own transaction (the
    module's docstring)."""
    held = dict(
        connection.execute(
            "SELECT server_key, address FROM tokens WHERE agent_id = ?", (agent_id,)
        ).fetchall()
    )
    gone = set(held) - {server.key for server in servers}
    for server in servers:
        change = server.token
        if change is not None and change.value is not None:
            connection.execute(
                "INSERT OR REPLACE INTO tokens (agent_id, server_key, address, token) "
                "VALUES (?, ?, ?, ?)",
                (agent_id, server.key, server.address, change.value.get_secret_value()),
            )
        elif server.key in held and (
            (change is not None and change.clear) or held[server.key] != server.address
        ):
            gone.add(server.key)
    connection.executemany(
        "DELETE FROM tokens WHERE agent_id = ? AND server_key = ?",
        [(agent_id, key) for key in sorted(gone)],
    )


def agent_deleted(connection: sqlite3.Connection, agent_id: str) -> bool:
    """The agent's row and its tokens deleted in one transaction; whether there was a row."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        removed = connection.execute("DELETE FROM agents WHERE id = ?", (agent_id,)).rowcount
        connection.execute("DELETE FROM tokens WHERE agent_id = ?", (agent_id,))
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")
    return bool(removed)
