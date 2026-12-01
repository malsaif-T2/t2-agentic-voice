"""Serve the help desk: `uv run poe team-agent` runs `python -m team_agent_example.server
--env-file .env`, on 127.0.0.1:7865 (`PORT`) under `/voice`, its dev page, the test console, at
`/voice/dev`.

The settings are the library's, from the environment and the `.env` file given (never one it
was not given), with the dev page on, which the library allows under `env` dev alone, and the
runtime's folder nested under `<storage.var_dir>/team-agent` (`APP_FOLDER`), since the runtime's
lock allows one process a folder and the other apps' servers read the same `.env`. A setting
that cannot load, or a missing Groq key, stops it with one line naming the setting.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from t2_agentic_voice import (
    ConfigurationError,
    StorageSettings,
    VoiceSettings,
    configure_logging,
    get_logger,
)
from t2_agentic_voice.server import serve

from team_agent_example import LOGGERS
from team_agent_example.app import make_runtime

HOST: Final = "127.0.0.1"
PORT: Final = 7865
# The example's own folder under the library's `storage.var_dir`.
APP_FOLDER: Final = "team-agent"

log = get_logger(__name__)


def load(env_file: Path | None = None) -> VoiceSettings:
    """The library's settings as the example serves them (the module's docstring)."""
    voice = VoiceSettings.from_env(env_file=env_file, server={"dev_page": True})
    storage = StorageSettings.model_validate(
        voice.storage.model_dump() | {"var_dir": voice.storage.var_dir / APP_FOLDER}
    )
    return voice.model_copy(update={"storage": storage})


def main(argv: Sequence[str] | None = None) -> int:
    """Load the settings, make the runtime, send the library's lines, the example's and
    uvicorn's to the output, and serve until the process is stopped."""
    args = _parser().parse_args(argv)
    try:
        settings = load(args.env_file)
        runtime = make_runtime(settings)
    except ConfigurationError as error:
        configure_logging(loggers=LOGGERS)
        log.error("server_not_started", reason=error.message)
        return 2
    logs = settings.logging
    configure_logging(logs.level, logs.format, loggers=(*LOGGERS, "uvicorn"), content=logs.content)
    log.info("server_ready", dev_page=f"http://{args.host}:{args.port}/voice/dev")
    serve(lambda: runtime, host=args.host, port=args.port)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m team_agent_example.server",
        description="Serve the help desk, a team's LangGraph agent, with the dev page.",
    )
    parser.add_argument("--env-file", type=Path, default=None, help="a .env file to read too")
    parser.add_argument("--host", default=HOST, help=f"the address to bind (default {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"the port (default {PORT})")
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
