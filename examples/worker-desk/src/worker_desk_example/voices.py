"""The voice's runtime, one at a time (`Voices`), made anew when the page chooses another way of
carrying the words: an agent's tools are fixed when its runtime is built, and an agent with an
action is served only as a runtime's own. It is mounted as an app; each runtime is started and
stopped in one task of its own, its lifespan entered and left there, on the same folder, so the
phrases made for one serve the next."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any, Final, Protocol

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from fastapi.telemetry import TelemetryConfig

from worker_desk_example.words import Words

# The ASGI standard's own shapes.
type Scope = MutableMapping[str, Any]
type Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
type Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]

TELEMETRY_OFF: Final[TelemetryConfig] = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "auto_configure": False,
}


class Served(Protocol):
    """What is served of a `VoiceRuntime`: its router, which carries its lifespan."""

    def router(self) -> APIRouter: ...


class Voices:
    """The runtime in use (the module's docstring), an ASGI app; `make` builds one for a way."""

    def __init__(self, make: Callable[[Words], Served]) -> None:
        self._make = make
        self._app: FastAPI | None = None
        self._held: tuple[asyncio.Task[None], asyncio.Event] | None = None
        self._one = asyncio.Lock()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        app = self._app
        if app is None:
            body = {"code": "not_ready", "message": "The voice is starting. Try again shortly."}
            await JSONResponse(body, status_code=503)(scope, receive, send)
            return
        await app(scope, receive, send)

    async def use(self, words: Words) -> None:
        """Serve the calls with the words carried as `words` says, the runtime before it stopped
        first; whatever stops the new one from starting is raised."""
        async with self._one:
            await self._stop()
            app = FastAPI(telemetry=TELEMETRY_OFF, openapi_url=None)
            app.include_router(self._make(words).router())
            ready: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            leave = asyncio.Event()
            self._held = (asyncio.create_task(_hold(app, ready, leave)), leave)
            await ready
            self._app = app

    async def aclose(self) -> None:
        """Stop the runtime in use."""
        async with self._one:
            await self._stop()

    async def _stop(self) -> None:
        self._app = None
        if self._held is not None:
            (task, leave), self._held = self._held, None
            leave.set()
            await asyncio.gather(task, return_exceptions=True)


async def _hold(app: FastAPI, ready: asyncio.Future[None], leave: asyncio.Event) -> None:
    """`app`'s lifespan, entered, told `ready`, and left when asked."""
    try:
        async with app.router.lifespan_context(app):
            ready.set_result(None)
            await leave.wait()
    except Exception as error:
        if ready.done():
            raise
        ready.set_exception(error)
