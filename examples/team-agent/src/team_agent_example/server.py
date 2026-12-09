"""Serve the help desk: `uv run poe team-agent` runs `python -m team_agent_example.server
--env-file .env`, on 127.0.0.1:7865 (`PORT`) under `/voice`, its dev page, the test console, at
`/voice/dev`.

The settings are the library's, from the environment and the `.env` file given (never one it
was not given), with the dev page on, which the library allows under `env` dev alone, and the
runtime's folder nested under `<storage.var_dir>/team-agent` (`APP_FOLDER`), since the runtime's
lock allows one process a folder and the other apps' servers read the same `.env`. A setting
that cannot load, or a missing Groq key, stops it with one line naming the setting.

**Turned on** (`TURNED_ON`), each key unless the environment or the file sets it (by
`model_fields_set`): the settings the flight app and Agent Lab turn on (agent_lab's
voice_profile.py gives each one's reasons) that act on a call of a team's agent, each off in the
library by default (GP-18). None of them adds to or changes their agent's words, its language or
its run (D-150): they decide when a turn ends, and our own waiting lines' language and beat.

- **The warm-up** (`WARMUP`, core/settings/warmup.py; D-119): the start imports a call's modules
  and makes its speech detector and turn analyzer ahead, and each join opens the
  speech-to-text's and the voice's connections. Off, the first call's offer imported Pipecat and
  aiortc on the event loop: its connect took 4.5 s against 0.2 s for the next call. The join's
  chat request and `after_cancel` touch only the library's own chat adapter, which the help
  desk's calls never use (a call reads it only for an agent that sets
  `ask_on_uncertain_overlaps` or `ask_on_unlisted_answers`): both matter only for such an agent.
- **A sooner end of a turn** (D-119, D-120): Smart Turn judges each pause on two threads
  (`turns.smart_turn_threads`), about 40 ms against 60 ms on one; and a turn's speech goes to
  speech-to-text as the speech detector hears it stop (`turns.early_at_stop`), Smart Turn's time
  before its verdict (about 230 ms on the owner's calls of 2026-11-17), its answer kept when
  Smart Turn calls the turn finished, or through a pause it calls unfinished for the turn's end
  by the silence, dropped when the caller speaks again (plan 018's Fix 1). Only the
  transcript comes sooner: their agent's run still starts at the turn's end, on the turn's own
  transcript, since a call with a brain has no early start (the session's `Talking.held`). So it
  is not the early start the owner turned off for their agent (which would run it on held
  words, its tools perhaps called before the caller finished): it never starts their run on a
  turn not yet judged finished, and never stops one.
- **A shorter wait after an "unfinished"** (`turns.smart_turn_stop_ms` 2000, the owner's word of
  2026-12-02, in place of the library's 3000): a pause Smart Turn judges unfinished ends the turn
  after 2 s of silence. In the owner's calls of 2026-12-02 it judged two whole questions
  unfinished (p 0.09 on an Arabic one, 0.46 on an English one), so each waited 3 s before their
  agent heard it. The cost: a caller who pauses 2 s mid-thought is answered on half a turn.
- **The beat after a waiting line** (`session.progress_beat_ms` 100, D-118): 0.1 s of silence
  from the end of the line's speech before what comes next, in place of the line's take as it is
  and then 400 ms. The working and still lines are progress lines, so the beat follows each.
- **A short turn keeps the caller's last plain language** (`words.hold_reply_language`): a turn
  of under 3 words in each script ("Yes, please.", «إي نعم») gets our waiting lines and notices
  in the language of the caller's last turn that plainly said one (their agent's answer is in
  the language it writes). The owner's call of 2026-12-02 (HMadTi3_EItpaI0K) heard «خلني أشوف»
  after "Yes, please." in a call of English turns: every turn was heard in the call's join
  language, Arabic. The session sets it on a turn only in a call whose language never moves
  (voice/session/talking.py's `_turn`), as under the library's `stt.live_language` session,
  which the example keeps: so in that call "Yes, please." gets an English line and the owner's
  «إي نعم.» after «إي نعم، نصور.» still gets a Saudi one.

Left as the library has them: `stt.live_language` at session, since `detected` (Agent Lab's,
D-103) moves the call on an English question and so turns the hold off, while a short turn,
never detected, is sent naming the moved call's language and heard in it: the owner's «إي نعم.»,
approving the ticket after English questions, would get an English line and go to
speech-to-text named English. Under session Scribe wrote each of the six English turns of the
owner's five calls in English words, and the script of a question's words gives it the English
line (agent/language.py); `TeamTurn.language` and the run's `TeamAgent.LANGUAGE_KEY` carry that
same tag, the one the turn is answered in. Also as the
library has them: `session.early_over_reply`, which stops a reply on held words; the output
guard, `llm.*` and `interruptions.*`, which act on the library's own talker;
`session.model_progress_line`, a line a model of ours writes, which the owner declined for this
path; and `tts.*`.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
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
# The warm-up's keys turned on, each unless the environment sets it (the module's docstring).
WARMUP: Final[Mapping[str, bool]] = {"at_start": True, "at_join": True, "after_cancel": True}
# Each group's settings turned on, by name, with their values (the module's docstring).
TURNED_ON: Final[Mapping[str, Mapping[str, object]]] = {
    "warmup": WARMUP,
    "turns": {"smart_turn_threads": 2, "early_at_stop": True, "smart_turn_stop_ms": 2000},
    "session": {"progress_beat_ms": 100},
    "words": {"hold_reply_language": True},
}

log = get_logger(__name__)


def load(env_file: Path | None = None) -> VoiceSettings:
    """The library's settings as the example serves them (the module's docstring)."""
    voice = VoiceSettings.from_env(env_file=env_file, server={"dev_page": True})
    storage = StorageSettings.model_validate(
        voice.storage.model_dump() | {"var_dir": voice.storage.var_dir / APP_FOLDER}
    )
    update: dict[str, object] = {"storage": storage}
    for name, values in TURNED_ON.items():
        group = getattr(voice, name)
        unset = {key: value for key, value in values.items() if key not in group.model_fields_set}
        if unset:
            update[name] = type(group).model_validate(group.model_dump() | unset)
    return voice.model_copy(update=update)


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
