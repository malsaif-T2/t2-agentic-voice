"""Serve the example: `uv run poe worker-desk` runs `python -m worker_desk_example.server
--env-file .env`, its page on 127.0.0.1:7874 (`PORT`) and the voice under `/voice`.

One server, one desk, one person: it is a try on this machine, so callers are `DevIdentity`'s,
which takes `env` dev and this machine alone. `--words` picks how the person's words reach the
worker at the start (words.py), and the page changes it between calls. The pretend web agent runs
on gpt-oss-120b through the library's own chat model (`Providers.chat_model`), so it needs the same
key as the talker, and each job spends a few short requests."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from t2_agentic_voice import (
    ConfigurationError,
    Providers,
    VoiceRuntime,
    VoiceSettings,
    configure_logging,
    get_logger,
)
from t2_agentic_voice.identity import DevIdentity
from t2_agentic_voice.ports import ChatModel
from t2_agentic_voice.server import page_headers

from worker_desk_example import LOGGERS
from worker_desk_example.agent import notices, talker
from worker_desk_example.desk import OBSERVED, Desk
from worker_desk_example.model_player import ModelPlayer
from worker_desk_example.profile import load
from worker_desk_example.routes import WordsInUse, desk_router
from worker_desk_example.voices import TELEMETRY_OFF, Voices
from worker_desk_example.words import DEFAULT, WAYS, Words
from worker_desk_example.worker import PretendWorker

HOST: Final = "127.0.0.1"
PORT: Final = 7874
# The page's folder, beside the example's src/.
WEB: Final = Path(__file__).resolve().parents[2] / "web"
_JS: Final = "text/javascript; charset=utf-8"
FILES: Final = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", _JS),
    "/job.js": ("job.js", _JS),
    "/lines.js": ("lines.js", _JS),
    "/texts.js": ("texts.js", _JS),
}

log = get_logger(__name__)


def runtime_of(desk: Desk, settings: VoiceSettings, words: Words) -> VoiceRuntime:
    """The voice of `desk`, its words carried as `words` says: the desk hears the calls' events,
    and reaches each call while it lasts."""
    runtime = VoiceRuntime(talker(desk, words), settings=settings, identity=DevIdentity())
    for kind in OBSERVED:
        runtime.on(kind)(desk.observed)
    desk.bell.live = runtime.live_call
    return runtime


def build_app(desk: Desk, way: WordsInUse, voices: Voices, *, web: Path = WEB) -> FastAPI:
    """The app: the page's files, the desk's routes and the voice, started with it."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await voices.use(way.words)
        looking = asyncio.create_task(desk.run())
        try:
            yield
        finally:
            looking.cancel()
            await asyncio.gather(looking, return_exceptions=True)
            await voices.aclose()
            await desk.aclose()

    app = FastAPI(telemetry=TELEMETRY_OFF, openapi_url=None, lifespan=lifespan)
    app.include_router(desk_router(desk, way))
    for path, (name, media_type) in FILES.items():
        page = _file(web / name, media_type, page_headers(None))
        app.add_api_route(path, page, methods=["GET"], include_in_schema=False)
    app.mount("/voice", voices)
    return app


def make_app(settings: VoiceSettings, *, words: Words, chat: ChatModel) -> FastAPI:
    """The app as it is served: the pretend web agent on `chat`, its desk, and the talker."""
    player = ModelPlayer(chat)
    desk = Desk(PretendWorker(player), notices=notices())
    player.lately = lambda: desk.chat.lately()
    voices = Voices(lambda chosen: runtime_of(desk, settings, chosen))
    return build_app(desk, WordsInUse(words, voices.use), voices)


def _file(
    path: Path, media_type: str, headers: Mapping[str, str]
) -> Callable[[], Awaitable[FileResponse]]:
    """An endpoint that answers `path`, asked again at each load."""
    given = {**headers, "Cache-Control": "no-cache"}

    async def serve() -> FileResponse:
        return FileResponse(path, media_type=media_type, headers=given)

    return serve


def main(argv: Sequence[str] | None = None) -> int:
    """Load the settings and serve until the process is stopped."""
    args = _parser().parse_args(argv)
    try:
        settings = load(args.env_file)
        chat = Providers.chat_model(settings)
        app = make_app(settings, words=args.words, chat=chat)
    except ConfigurationError as error:
        configure_logging(loggers=LOGGERS)
        log.error("server_not_started", reason=error.message)
        return 2
    logs = settings.logging
    configure_logging(logs.level, logs.format, loggers=(*LOGGERS, "uvicorn"), content=logs.content)
    log.info("server_ready", address=f"http://{HOST}:{args.port}/", words=args.words)
    config = uvicorn.Config(
        app,
        host=HOST,
        port=args.port,
        workers=1,
        access_log=False,
        server_header=False,
        log_config=None,
        env_file=None,
        proxy_headers=False,
        forwarded_allow_ips=[],
        lifespan="on",
    )
    # A selector loop: the calls' sockets stop receiving on Windows's default one (api/server.py).
    asyncio.run(_serve(uvicorn.Server(config), chat), loop_factory=asyncio.SelectorEventLoop)
    return 0


async def _serve(server: uvicorn.Server, chat: ChatModel) -> None:
    """Serve, then close the worker's model."""
    try:
        await server.serve()
    finally:
        await chat.aclose()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m worker_desk_example.server",
        description="Serve our talker in front of a pretend web job, with its page.",
    )
    parser.add_argument("--env-file", type=Path, default=None, help="a .env file to read too")
    parser.add_argument("--port", type=int, default=PORT, help=f"the port (default {PORT})")
    parser.add_argument(
        "--words",
        choices=WAYS,
        default=DEFAULT,
        help=f"how the person's words reach the worker (default {DEFAULT})",
    )
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
