"""Agent Lab's server (D-142): one FastAPI app that serves its page (apps/agent-lab/web/), the token
route, its own routes (routes.py) and the library's router mounted under `VOICE_PREFIX`, with its
test console under `env` dev, run by uvicorn with one worker.

`uv run --offline python -m agent_lab.server --env-file .env` serves it on 127.0.0.1:7863, its
settings from the environment and the file given (settings.py). The runtime's own agent is
starter.py's `STARTER`, which answers only a call that chose no agent; every saved agent is put
in the runtime's registry of call agents (`runtime.call_agents`, D-141) by registry.py, so each
call chooses its agent by id, beside its speech-to-text, model and voice among choices.py's
`CALL_OPTIONS`.

- **The lifespan** opens the saved agents (store.py, in `storage.var_dir`, Agent Lab's folder),
  puts each one that builds, then starts the runtime (the library's router's lifespan); as it
  ends, the registry's tasks are cancelled, the runtime stops and the store is closed. A store
  of a newer Agent Lab stops the start with its fix, the file untouched.
- **The token route** is the library's `access_code_router`, open (no access code) and with no
  daily count (`AccessCodeGuard(tokens_per_day=None)`, the owner's ruling of 2026-11-23): each
  token names a new caller of its own (`lab_caller`), which nothing said in a call changes
  (invariant 3), its audio never recorded unless the page's consent says so (the library's
  default is off).

The app is built as the library's mount asks, as the flight app's is:
- FastAPI's own telemetry off (`TELEMETRY_OFF`), since the library instruments no other library
  (D-023);
- CORS for `server.allowed_origins` alone, with POST and PATCH, and as headers `content-type`
  and the offer secret's;
- the page's files from a fixed map (`FILES`) with the library's page headers (`page_headers`): a
  Content-Security-Policy with no inline script and framed by no page; `nosniff`; no referrer;
  the microphone for this origin alone.
uvicorn trusts proxy headers only from `server.forwarded_allow_ips`, none by default; it runs one
worker with no access log, no server header, no log configuration or env file of its own, on a
selector event loop (aioice's sockets stop receiving on Windows's default proactor loop).
"""

from __future__ import annotations

import argparse
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from typing import Any, Final

import uvicorn
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.telemetry import TelemetryConfig
from t2_agentic_voice import (
    Caller,
    ConfigurationError,
    VoiceRuntime,
    VoiceSettings,
    configure_logging,
    get_logger,
)
from t2_agentic_voice.identity import SignedJoinTokens
from t2_agentic_voice.server import AccessCodeGuard, TokenMinter, access_code_router, page_headers

from agent_lab import LOGGERS
from agent_lab.choices import CALL_OPTIONS
from agent_lab.registry import CallAgents, Registry
from agent_lab.routes import PREPARE_ANSWER_S, Lab, lab_router
from agent_lab.settings import Settings, load
from agent_lab.starter import STARTER
from agent_lab.store import AgentStore

HOST: Final = "127.0.0.1"
PORT: Final = 7863
VOICE_PREFIX: Final = "/voice"
# The page's folder, beside the app's src/.
WEB: Final = Path(__file__).resolve().parents[2] / "web"
TELEMETRY_OFF: Final[TelemetryConfig] = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "auto_configure": False,
}
# The header a client may carry a call's offer secret in (t2v/1), allowed through CORS.
OFFER_SECRET_HEADER: Final = "X-T2V-Offer-Secret"  # noqa: S105 - a header's name, not a secret
# A selector loop on every system (uvicorn's `module:attribute` form of a loop factory).
SELECTOR_LOOP: Final = "asyncio:SelectorEventLoop"
_JS: Final = "text/javascript; charset=utf-8"
# The page's files, by path: each file and its media type.
FILES: Final = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", _JS),
    "/form.js": ("form.js", _JS),
    "/agents.js": ("agents.js", _JS),
    "/builder.js": ("builder.js", _JS),
    "/tools.js": ("tools.js", _JS),
    "/call.js": ("call.js", _JS),
    "/captions.js": ("captions.js", _JS),
    "/choices.js": ("choices.js", _JS),
    "/texts.js": ("texts.js", _JS),
}
# The page's files are asked again each load (an ETag answers 304 when unchanged).
REVALIDATE: Final = {"Cache-Control": "no-cache"}
# Each token's caller: `lab-` and 16 random hexadecimal digits.
CALLER_PREFIX: Final = "lab-"

# An app's lifespan, as FastAPI keeps it on its router: the app in, a context out.
Lifespan = Callable[[Any], AbstractAsyncContextManager[Any]]

log = get_logger(__name__)


class Running:
    """What the routes read while the lifespan runs: the saved agents and the registry, None
    before it opened them and after it closed them."""

    def __init__(self) -> None:
        self.lab: Lab | None = None


def lab_caller() -> Caller:
    """A new caller for each token (the module's docstring)."""
    return Caller(subject=CALLER_PREFIX + secrets.token_hex(8))


def build_app(
    settings: Settings,
    *,
    router: APIRouter,
    minter: TokenMinter,
    agents: CallAgents,
    clock: Callable[[], float] = time.monotonic,
    web: Path = WEB,
    prepare_answer_s: float = PREPARE_ANSWER_S,
) -> FastAPI:
    """The app: the page's files from `web`, the token route minting with `minter` (its guard
    on `clock`), Agent Lab's routes over the saved agents kept in `agents`, and the library's
    `router` under VOICE_PREFIX, inside the lifespan (the module's docstring)."""
    app = FastAPI(telemetry=TELEMETRY_OFF, openapi_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.voice.server.allowed_origins),
        allow_methods=["POST", "PATCH"],
        allow_headers=["content-type", OFFER_SECRET_HEADER],
    )
    guard = AccessCodeGuard(clock=clock, tokens_per_day=None)
    app.include_router(access_code_router(None, minter, caller=lab_caller, guard=guard))
    running = Running()
    app.include_router(lab_router(lambda: running.lab, prepare_answer_s=prepare_answer_s))
    app.include_router(router, prefix=VOICE_PREFIX)
    # The router's lifespan, merged into the app's as it was included, runs inside the lab's.
    app.router.lifespan_context = _lab_lifespan(
        app.router.lifespan_context, running, settings, agents
    )
    headers = page_headers(None)
    for path, (name, media_type) in FILES.items():
        endpoint = _file(web / name, media_type, headers)
        app.add_api_route(path, endpoint, methods=["GET"], include_in_schema=False)
    return app


def make_app(settings: Settings) -> FastAPI:
    """The app as it serves Agent Lab's calls: callers verified by the signed join tokens the
    token route mints (the key `join.current_kid` names), each call's agent chosen among the
    saved agents, put in the runtime's `call_agents`, and its choices among `CALL_OPTIONS`."""
    voice = settings.voice
    tokens = SignedJoinTokens.from_settings(voice.join, prefix=voice.prefix)
    runtime = VoiceRuntime(STARTER, settings=voice, identity=tokens, call_options=CALL_OPTIONS)
    return build_app(settings, router=runtime.router(), minter=tokens, agents=runtime.call_agents)


def server_config(app: FastAPI, voice: VoiceSettings, *, host: str, port: int) -> uvicorn.Config:
    """uvicorn's configuration for `app` on `host` and `port` (the module's docstring)."""
    trusted = list(voice.server.forwarded_allow_ips)
    return uvicorn.Config(
        app,
        host=host,
        port=port,
        workers=1,
        proxy_headers=bool(trusted),
        forwarded_allow_ips=trusted,
        access_log=False,
        server_header=False,
        log_config=None,
        env_file=None,
        loop=SELECTOR_LOOP,
        lifespan="on",
    )


def main(argv: Sequence[str] | None = None) -> int:
    """`python -m agent_lab.server`: serve the app until the process is stopped."""
    args = _parser().parse_args(argv)
    try:
        settings = load(args.env_file)
    except ConfigurationError as error:
        configure_logging(loggers=LOGGERS)
        log.error("server_not_started", reason=error.message)
        return 2
    logs = settings.voice.logging
    configure_logging(logs.level, logs.format, loggers=(*LOGGERS, "uvicorn"), content=logs.content)
    try:
        app = make_app(settings)
    except ConfigurationError as error:
        log.error("server_not_started", reason=error.message)
        return 2
    config = server_config(app, settings.voice, host=args.host, port=args.port)
    log.info("server_ready", address=f"http://{args.host}:{args.port}/")
    uvicorn.Server(config).run()
    return 0


def _lab_lifespan(
    inner: Lifespan, running: Running, settings: Settings, agents: CallAgents
) -> Lifespan:
    """A lifespan that opens the saved agents and puts each in `agents`, then runs `inner` (the
    runtime's), the routes reading them through `running` meanwhile (the module's docstring)."""

    @asynccontextmanager
    async def lifespan(app: Any) -> AsyncIterator[Any]:
        folder, most = settings.voice.storage.var_dir, settings.app.max_agents
        try:
            store = await AgentStore.open(folder, most=most)
        except ConfigurationError as error:
            log.error("server_not_started", reason=error.message)
            raise
        registry = Registry(agents)
        try:
            registry.start(await store.agents())
            async with inner(app) as state:
                running.lab = Lab(store=store, registry=registry)
                try:
                    yield state
                finally:
                    running.lab = None
                    await registry.aclose()
        finally:
            await store.close()

    return lifespan


def _file(
    path: Path, media_type: str, headers: Mapping[str, str]
) -> Callable[[], Awaitable[FileResponse]]:
    """An endpoint that answers `path` with its headers, revalidated on every load, so a page
    updated on the server never runs beside a cached older module of itself."""

    async def serve() -> FileResponse:
        return FileResponse(path, media_type=media_type, headers=dict(headers) | REVALIDATE)

    return serve


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m agent_lab.server",
        description="Serve Agent Lab's page, its token route and its calls.",
    )
    parser.add_argument("--env-file", type=Path, default=None, help="a .env file to read too")
    parser.add_argument("--host", default=HOST, help=f"the address to bind (default {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"the port (default {PORT})")
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
