"""What the pool's tests run it with (D-142; plan 012's G1, G3, G5 and G6), beside the tests'
servers (servers.py) and the loopback (loopback.py).

- **`Recorded()`**: a client factory, pool.py's `lab_client` itself, each client it made kept,
  each request refused at once while `down` as a connect to a stopped server is (on Windows a
  refused connect takes about 2 s, so a gate in the client's transport stands for it).
- **`Paced()`**: a clock and a sleep for the pool, on a time that moves only when the test says
  (`advance`); each sleep kept with its seconds and its task's name (`slept`), and the waits
  between a link's connects, which its owner task takes itself, given apart (`backoffs`).
- **`Saved(tokens)`**: the tokens table (protocol.py's `Tokens`): each agent's server's token,
  given only for the address it was saved for.
- **`owners()`**: the tasks named as a link's owner (protocol.py's `TASK_NAME`).
- **`eventually(ready)`**: until `ready()`, within a few real seconds.
- **`sdk_levels()`**: the SDK's loggers (`SDK_LOGGERS`, which pool.py's `import_sdk` silences)
  at NOTSET within the block, their levels given back after it, so no test leaves them silenced.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Final

import httpx2
from agent_lab.mcp.pool import lab_client
from agent_lab.mcp.protocol import TASK_NAME

__all__ = [
    "OWNED",
    "SDK_LOGGERS",
    "WITHIN_S",
    "Paced",
    "Recorded",
    "Saved",
    "eventually",
    "owners",
    "sdk_levels",
]

# What every link's owner task's name starts with, and the real seconds a test waits at most.
OWNED: Final = TASK_NAME.split("{", 1)[0]
WITHIN_S: Final = 10.0
# The SDK's loggers and its HTTP clients'.
SDK_LOGGERS: Final = ("mcp", "httpx2", "httpcore2", "httpx", "httpcore")


class _Gate(httpx2.AsyncBaseTransport):
    """A client's transport that refuses each request at once while its factory is `down`."""

    def __init__(self, factory: Recorded) -> None:
        self._factory = factory
        self._inner = httpx2.AsyncHTTPTransport(trust_env=False)

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if self._factory.down:
            raise httpx2.ConnectError("refused", request=request)
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


@dataclass
class Recorded:
    """`lab_client`'s clients, each kept, each request refused at once while `down`."""

    down: bool = False
    made: list[httpx2.AsyncClient] = field(default_factory=list)

    def __call__(self, token: str | None, *, on_lost: Callable[[], None]) -> httpx2.AsyncClient:
        client = lab_client(token, on_lost=on_lost, transport=_Gate(self))
        self.made.append(client)
        return client

    def still_open(self) -> int:
        """How many of the clients made are not closed."""
        return sum(not client.is_closed for client in self.made)


class Paced:
    """A clock and a sleep on a time the test moves (the module's docstring)."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[tuple[str, float]] = []
        self._woken = asyncio.Event()

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        task = asyncio.current_task()
        self.slept.append(("" if task is None else task.get_name(), seconds))
        end = self.now + seconds
        while self.now < end:
            await self._woken.wait()

    def advance(self, seconds: float) -> None:
        """Move the time `seconds` on, each sleep that ends by then woken."""
        self.now += seconds
        woken, self._woken = self._woken, asyncio.Event()
        woken.set()

    def backoffs(self) -> list[float]:
        """The waits between connects: those a link's owner task took itself."""
        return [seconds for name, seconds in self.slept if name.startswith(OWNED)]


@dataclass
class Saved:
    """The tokens table: (agent id, server key) to (the address it was saved for, the token)."""

    tokens: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)

    async def token_for(self, agent_id: str, server_key: str, address: str) -> str | None:
        held = self.tokens.get((agent_id, server_key))
        return held[1] if held is not None and held[0] == address else None


def owners() -> list[str]:
    """The names of the links' owner tasks still running."""
    return sorted(
        name for task in asyncio.all_tasks() if (name := task.get_name()).startswith(OWNED)
    )


async def eventually(ready: Callable[[], bool], *, within_s: float = WITHIN_S) -> None:
    """Until `ready()`, polled, within `within_s` real seconds (TimeoutError otherwise)."""
    async with asyncio.timeout(within_s):
        while not ready():
            await asyncio.sleep(0.01)


@contextlib.contextmanager
def sdk_levels() -> Iterator[None]:
    """The SDK's loggers at NOTSET within the block, their levels given back after it."""
    loggers = [logging.getLogger(name) for name in SDK_LOGGERS]
    kept = [each.level for each in loggers]
    for each in loggers:
        each.setLevel(logging.NOTSET)
    try:
        yield
    finally:
        for each, level in zip(loggers, kept, strict=True):
            each.setLevel(level)
