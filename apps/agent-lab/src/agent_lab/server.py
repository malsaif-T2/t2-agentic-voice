"""Agent Lab's server (D-142): one FastAPI app that serves its page (apps/agent-lab/web/), the token
route, its own routes (routes.py) and the library's router mounted under `VOICE_PREFIX`, with its
test console under `env` dev, run by uvicorn with one worker.

`uv run --offline python -m agent_lab.server --env-file .env` serves it on 127.0.0.1:7863, its
settings from the environment and the file given (settings.py). The runtime's own agent is
starter.py's `STARTER`, which answers only a call that chose no agent; every saved agent is put
in the runtime's registry of call agents (`runtime.call_agents`, D-141) by registry.py, so each
call chooses its agent by id, beside its speech-to-text, model and voice among choices.py's
`CALL_OPTIONS`. Beside them the flight app's agent, Saad, is built in (flight_agent.py, D-146):
built here, its observers on the runtime for its own calls alone, put and closed by the lifespan;
the lab starts without it when it cannot be built.

- **The lifespan** (lifespan.py) opens the saved agents, imports `mcp` off the loop, then opens
  the pool of MCP links (`pool`: `lab_pool`'s by default), puts each agent that builds, then
  starts the runtime (the library's router's lifespan), and closes them all as it ends; the
  join never awaits the pool.
- **The document routes** (documents_routes.py, plan 013) read the groups and documents the
  lifespan opens (knowledge/store.py's `lab_knowledge` by default), on the routes' `Lab` (its
  `knowledge`), as routes.py reads the saved agents; the local embedder's indexing reads
  whether a call is live (knowledge/embedding.py's `LiveCalls`, observing the runtime).
- **The rail** of every write tool (writes.py) reads each call's events, which `make_app` has
  the runtime give it (`runtime.on`, rail.py's `OBSERVED`); so does **the watch** (watch.py's
  `WATCHED`), whose routes (watch_routes.py) give each call's tool lines to the page that
  claimed it.
- **The demo notes server's address** (demo_mcp.py's `ADDRESS`) is in the defaults the page
  reads under `env` dev alone, for its button that fills a new server with it.
- **The token route** is the library's `access_code_router`, open (no access code) and with no
  daily count (`AccessCodeGuard(tokens_per_day=None)`, the owner's ruling of 2026-11-23): each
  token names a new caller of its own (`lab_caller`), which nothing said in a call changes
  (invariant 3), its audio never recorded unless the page's consent says so (the library's
  default is off).

The app is built as the library's mount asks, as the flight app's is:
- FastAPI's own telemetry off (`TELEMETRY_OFF`), since the library instruments no other library
  (D-023);
- CORS for `server.allowed_origins` alone, with POST and PATCH, and as headers `content-type`,
  the offer secret's and an upload's document name (documents_shapes.py's
  `DOCUMENT_NAME_HEADER`, plan 013);
- the page's files (the lab at `/`, a saved agent's talk page at `/talk`) from a fixed map
  (`FILES`) with the library's page headers (`page_headers`): a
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
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import Path
from typing import Final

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
from agent_lab.built_in import BuiltIn, its_own
from agent_lab.choices import CALL_OPTIONS
from agent_lab.demo_mcp import ADDRESS as DEMO_ADDRESS
from agent_lab.documents_routes import documents_router
from agent_lab.documents_shapes import DOCUMENT_NAME_HEADER
from agent_lab.flight_agent import flight_agent
from agent_lab.knowledge.embedding import LIVE_CALLS, LiveCalls
from agent_lab.knowledge.store import KnowledgeMaker, lab_knowledge
from agent_lab.lifespan import PoolMaker, Running, Tools, lab_lifespan, lab_pool
from agent_lab.rail import OBSERVED
from agent_lab.registry import CallAgents
from agent_lab.routes import PREPARE_ANSWER_S, lab_router
from agent_lab.settings import Settings, load
from agent_lab.starter import STARTER
from agent_lab.watch import WATCHED, Watch
from agent_lab.watch_routes import watch_router
from agent_lab.writes import Writes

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
    "/builtin.js": ("builtin.js", _JS),
    "/tools.js": ("tools.js", _JS),
    "/servers.js": ("servers.js", _JS),
    "/found.js": ("found.js", _JS),
    "/told.js": ("told.js", _JS),
    "/call.js": ("call.js", _JS),
    "/ready.js": ("ready.js", _JS),
    "/watch.js": ("watch.js", _JS),
    "/lights.js": ("lights.js", _JS),
    "/captions.js": ("captions.js", _JS),
    "/choices.js": ("choices.js", _JS),
    "/texts.js": ("texts.js", _JS),
    "/documents.js": ("documents.js", _JS),
    "/rows.js": ("rows.js", _JS),
    "/groups.js": ("groups.js", _JS),
    "/documents.css": ("documents.css", "text/css; charset=utf-8"),
    "/talk": ("talk.html", "text/html; charset=utf-8"),
    "/talk.css": ("talk.css", "text/css; charset=utf-8"),
    "/talk.js": ("talk.js", _JS),
    "/talk_texts.js": ("talk_texts.js", _JS),
    "/cards.js": ("cards.js", _JS),
    "/orb.js": ("orb.js", _JS),
}
# The page's files are asked again each load (an ETag answers 304 when unchanged).
REVALIDATE: Final = {"Cache-Control": "no-cache"}
# Each token's caller: `lab-` and 16 random hexadecimal digits.
CALLER_PREFIX: Final = "lab-"

log = get_logger(__name__)


def lab_caller() -> Caller:
    """A new caller for each token (the module's docstring)."""
    return Caller(subject=CALLER_PREFIX + secrets.token_hex(8))


def build_app(
    settings: Settings,
    *,
    router: APIRouter,
    minter: TokenMinter,
    agents: CallAgents,
    pool: PoolMaker,
    writes: Writes | None = None,
    watch: Watch | None = None,
    clock: Callable[[], float] = time.monotonic,
    web: Path = WEB,
    prepare_answer_s: float = PREPARE_ANSWER_S,
    built_in: Sequence[BuiltIn] = (),
    knowledge: KnowledgeMaker | None = None,
) -> FastAPI:
    """The app: the page's files from `web`, the token route minting with `minter` (its guard
    on `clock`), Agent Lab's routes over the saved agents kept in `agents` and the `built_in`
    ones put beside them, their MCP tools on the pool `pool` makes and their write tools behind
    `writes` (writes of its own when None), their search over the groups and documents
    `knowledge` opens (`lab_knowledge()`'s when None), the routes of `watch` (one of its own
    when None), and the library's `router` under VOICE_PREFIX, inside the lifespan (the
    module's docstring)."""
    app = FastAPI(telemetry=TELEMETRY_OFF, openapi_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.voice.server.allowed_origins),
        allow_methods=["POST", "PATCH"],
        allow_headers=["content-type", OFFER_SECRET_HEADER, DOCUMENT_NAME_HEADER],
    )
    guard = AccessCodeGuard(clock=clock, tokens_per_day=None)
    app.include_router(access_code_router(None, minter, caller=lab_caller, guard=guard))
    running = Running()
    demo = DEMO_ADDRESS if settings.voice.env == "dev" else None
    app.include_router(
        lab_router(lambda: running.lab, prepare_answer_s=prepare_answer_s, demo=demo)
    )
    app.include_router(documents_router(lambda: running.lab))
    app.include_router(watch_router(Watch() if watch is None else watch))
    app.include_router(router, prefix=VOICE_PREFIX)
    # The router's lifespan, merged into the app's as it was included, runs inside the lab's.
    opened = lab_knowledge() if knowledge is None else knowledge
    tools = Tools(pool, Writes() if writes is None else writes, opened)
    app.router.lifespan_context = lab_lifespan(
        app.router.lifespan_context, running, settings, agents, tools, built_in
    )
    headers = page_headers(None)
    for path, (name, media_type) in FILES.items():
        endpoint = _file(web / name, media_type, headers)
        app.add_api_route(path, endpoint, methods=["GET"], include_in_schema=False)
    return app


def make_app(settings: Settings, *, pool: PoolMaker = lab_pool) -> FastAPI:
    """The app as it serves Agent Lab's calls: callers verified by the signed join tokens the
    token route mints (the key `join.current_kid` names), each call's agent chosen among the
    saved agents and the built-in flight agent, put in the runtime's `call_agents`, its choices
    among `CALL_OPTIONS`, its MCP tools on the pool `pool` makes (`lab_pool`'s by default) and
    its write tools behind one rail, which observes the runtime's calls, as the watch does; the
    flight agent's own observers see its calls alone."""
    voice = settings.voice
    tokens = SignedJoinTokens.from_settings(voice.join, prefix=voice.prefix)
    runtime = VoiceRuntime(STARTER, settings=voice, identity=tokens, call_options=CALL_OPTIONS)
    writes, watch, live = Writes(), Watch(), LiveCalls()
    for kind in OBSERVED:
        runtime.on(kind)(writes.rail.observed)
    for kind in WATCHED:
        runtime.on(kind)(watch.observed)
    for kind in LIVE_CALLS:
        runtime.on(kind)(live.observed)
    built_in = tuple(each for each in (flight_agent(settings),) if each is not None)
    for each in built_in:
        for kind, observer in each.observers:
            runtime.on(kind)(its_own(observer, each.id, runtime.call_choice))
    agents = runtime.call_agents
    router = runtime.router()
    return build_app(
        settings,
        router=router,
        minter=tokens,
        agents=agents,
        pool=pool,
        writes=writes,
        watch=watch,
        built_in=built_in,
        knowledge=lab_knowledge(live=live),
    )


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
    # The built-in flight agent's own lines (its data source, its tools) under the flight app's.
    named = (*LOGGERS, "flight_voice", "uvicorn")
    configure_logging(logs.level, logs.format, loggers=named, content=logs.content)
    try:
        app = make_app(settings)
    except ConfigurationError as error:
        log.error("server_not_started", reason=error.message)
        return 2
    config = server_config(app, settings.voice, host=args.host, port=args.port)
    log.info("server_ready", address=f"http://{args.host}:{args.port}/")
    uvicorn.Server(config).run()
    return 0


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
