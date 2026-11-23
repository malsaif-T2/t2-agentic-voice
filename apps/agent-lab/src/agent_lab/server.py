"""Agent Lab's server (D-142): one FastAPI app that serves its page (apps/agent-lab/web/) and the
library's router mounted under `VOICE_PREFIX`, run by uvicorn with one worker.

`uv run --offline python -m agent_lab.server --env-file .env` serves it on 127.0.0.1:7863, its
settings from the environment and the file given (settings.py). The page is empty for now; the
runtime's own agent (`STARTER`) speaks Saudi Arabic and English, its callers verified by the
signed join tokens of the library's `join` settings. The app is built as the library's mount
asks, as the flight app's is:
- FastAPI's own telemetry off (`TELEMETRY_OFF`), since the library instruments no other library
  (D-023);
- CORS for `server.allowed_origins` alone, with POST and PATCH, and as headers `content-type`
  and the offer secret's;
- the page's files with the library's page headers (`page_headers`): a Content-Security-Policy
  with no inline script and framed by no page; `nosniff`; no referrer; the microphone for this
  origin alone.
uvicorn trusts proxy headers only from `server.forwarded_allow_ips`, none by default; it runs one
worker with no access log, no server header, no log configuration or env file of its own, on a
selector event loop (aioice's sockets stop receiving on Windows's default proactor loop).
"""

from __future__ import annotations

import argparse
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import Path
from typing import Final

import uvicorn
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.telemetry import TelemetryConfig
from t2_agentic_voice import (
    ConfigurationError,
    Language,
    VoiceAgent,
    VoiceRuntime,
    VoiceSettings,
    configure_logging,
    get_logger,
)
from t2_agentic_voice.identity import SignedJoinTokens
from t2_agentic_voice.server import page_headers

from agent_lab import LOGGERS
from agent_lab.settings import Settings, load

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
# The page's files, by path: each file and its media type.
FILES: Final = {"/": ("index.html", "text/html; charset=utf-8")}
# The page's files are asked again each load (an ETag answers 304 when unchanged).
REVALIDATE: Final = {"Cache-Control": "no-cache"}

# The runtime's own agent: a plain helper in Saudi Arabic and English.
STARTER_NAME: Final = "agent-lab"
# hala, ma'ak mukhtabar al-wukalaa. kaif agdar asaa'dak?: hi, this is Agent Lab. How can I help?
STARTER_GREETING_AR: Final = "هلا، معك مختبر الوكلاء. كيف أقدر أساعدك؟"
STARTER_GREETING_EN: Final = "Hi, this is Agent Lab. How can I help?"
STARTER_INSTRUCTIONS: Final = (
    "You are Agent Lab's own agent on a voice line. Answer the caller plainly and briefly, in "
    "one or two short sentences."
)
STARTER: Final = VoiceAgent(
    name=STARTER_NAME,
    languages=[
        Language.saudi_arabic(greeting=STARTER_GREETING_AR),
        Language.english(greeting=STARTER_GREETING_EN),
    ],
    instructions=STARTER_INSTRUCTIONS,
)

log = get_logger(__name__)


def build_app(settings: Settings, *, router: APIRouter, web: Path = WEB) -> FastAPI:
    """The app: the page's files from `web`, the library's `router` under VOICE_PREFIX."""
    app = FastAPI(telemetry=TELEMETRY_OFF, openapi_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.voice.server.allowed_origins),
        allow_methods=["POST", "PATCH"],
        allow_headers=["content-type", OFFER_SECRET_HEADER],
    )
    app.include_router(router, prefix=VOICE_PREFIX)
    headers = page_headers(None)
    for path, (name, media_type) in FILES.items():
        endpoint = _file(web / name, media_type, headers)
        app.add_api_route(path, endpoint, methods=["GET"], include_in_schema=False)
    return app


def make_app(settings: Settings) -> FastAPI:
    """The app as it serves the runtime's own agent's calls, its callers verified by the signed
    join tokens of the `join` settings."""
    voice = settings.voice
    tokens = SignedJoinTokens.from_settings(voice.join, prefix=voice.prefix)
    runtime = VoiceRuntime(STARTER, settings=voice, identity=tokens)
    return build_app(settings, router=runtime.router())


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
        description="Serve Agent Lab's page and its calls.",
    )
    parser.add_argument("--env-file", type=Path, default=None, help="a .env file to read too")
    parser.add_argument("--host", default=HOST, help=f"the address to bind (default {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"the port (default {PORT})")
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
