"""One connect's session on a link (D-142; link.py's `Link` opens one after another), ported from
the friend's repository (`src/voice_agent/tools/mcp.py`: `_list_tools` and `_first`).

- **`Session(number)`**: what one connect leaves: its `client`, set once it is `opened`; `lost`,
  marked by the client's response hook (protocol.py's lost-session rule, through `mark_lost`);
  `refused`, a 401 or 403 heard (`hear`), so a failed connect is told as needing a token;
  `ended`, set when it must close; `number`, the connects of its link settled before it.
- **`listed(client)`**: the remote names the server lists, page by page, at most `MOST_TOOLS`.
- **`first(*waits)`**: until any of `waits` ends, the others cancelled and awaited.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Final

from agent_lab.mcp.protocol import MOST_TOOLS

if TYPE_CHECKING:
    import httpx2
    from mcp import Client

__all__ = ["Session", "first", "listed"]

# The statuses that say a token is missing or refused.
_REFUSED: Final = frozenset({401, 403})


class Session:
    """One connect's session (the module's docstring)."""

    client: Client

    def __init__(self, number: int) -> None:
        self.number = number
        self.opened = self.lost = self.refused = False
        self.ended = asyncio.Event()

    def mark_lost(self) -> None:
        """The server no longer knows this session (protocol.py's `lost_session`)."""
        self.lost = True

    async def hear(self, response: httpx2.Response) -> None:
        """A response heard on this session's client: a token refused is kept."""
        if response.status_code in _REFUSED:
            self.refused = True


async def listed(client: Client) -> tuple[str, ...]:
    """The remote names the server lists, page by page, at most `MOST_TOOLS`."""
    names: list[str] = []
    cursor: str | None = None
    while True:
        page = await client.list_tools(cursor=cursor)
        names += [tool.name for tool in page.tools]
        cursor = page.next_cursor
        if cursor is None or len(names) >= MOST_TOOLS:
            return tuple(names[:MOST_TOOLS])


async def first(*waits: Awaitable[object]) -> None:
    """Until any of `waits` ends; the others cancelled and awaited."""
    tasks = [asyncio.ensure_future(wait) for wait in waits]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
