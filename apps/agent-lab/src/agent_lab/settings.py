"""Agent Lab's settings: its own under `AGENT_LAB_`, and the library's under `T2V_`, both read
from the environment and, only when one is given, a `.env` file; the environment wins over the
file. This is the only module of the app that reads the environment.

The app's own (`AppSettings`, each field's description says what it does): the most agents saved
at once (`max_agents`, 100), whether the flight app's agent is built in (`flight_agent`, on;
flight_agent.py, D-146), and the documents' search's embedder (D-149): `embedder`, `none`,
`local` or `t2` (`t2` unless set, the embedder of the arm plan 013's measurement kept, D-T2): the
search is dense on it, on keywords alone when the query's embedding is late or fails, and with
`none`; and T2's embedding service's base, which `t2` posts to. That service is T2's, shared by
every team, so its base is read under a general name with no prefix (the owner's ruling, quoted
in the Ole5 app's settings), `EMBEDDING_BASE_URL` (`UNPREFIXED`), an https:// address with a host
and no user name or password, with no default: unset, `t2` is not offered and the search runs on
keywords alone. It is not the Ole5 app's `EMBEDDING_URL`.

The flight agent's flights' settings (`Settings.flight`), when it is on: read as the flight app
reads them, under its own names (`FLIGHT_VOICE_...`) and from the same file given (its
`load_flight_data`). Ones that cannot load never stop the lab: `flight` is then None and
`flight_refused` says why (the flight app's error, naming each setting, never its value), and the
lab starts without the flight agent.

The library's settings as Agent Lab runs every agent: voice_profile.py's `for_the_lab`, which
`load` applies: it nests the runtime's folder under `<storage.var_dir>/agent-lab` (`APP_FOLDER`),
its used tokens, phrase cache, saved agents and lock apart from the other apps', since the
runtime's lock allows one process a folder and every app's server starts with `--env-file .env`,
as the flight app's does; and it sets the flight line's voice profile, each setting unless the
environment sets it.

A blank value counts as unset, as the library's do. The token route signs every join token with
the join key `T2V_JOIN__CURRENT_KID` names, so that one is required too, as the flight app's is.
Every failure is one ConfigurationError naming each setting that cannot load, never its value,
with a FIX line.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal
from urllib.parse import urlsplit

from flight_voice.flight_data.settings import FlightDataFields
from flight_voice.settings import load_flight_data
from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from t2_agentic_voice import ConfigurationError, VoiceSettings

from agent_lab.voice_profile import APP_FOLDER, for_the_lab

__all__ = [
    "APP_FOLDER",
    "MAX_AGENTS",
    "PREFIX",
    "UNPREFIXED",
    "AppSettings",
    "EmbedderName",
    "Settings",
    "load",
]

# The app's prefix: one the library's settings never use.
PREFIX: Final = "AGENT_LAB_"
MAX_AGENTS: Final = 100
# The settings read under a general name with no prefix: T2's shared services' (the module's
# docstring).
UNPREFIXED: Final = ("EMBEDDING_BASE_URL",)
# The documents' search's embedder: none (keywords alone), the local model in the lab's process,
# or T2's embedding service.
EmbedderName = Literal["none", "local", "t2"]
_FIX: Final = "FIX: set each one in the environment or the .env file given."


class AppSettings(BaseSettings):
    """Agent Lab's own settings, read-only once loaded."""

    model_config = SettingsConfigDict(
        env_prefix=PREFIX,
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    max_agents: int = Field(default=MAX_AGENTS, ge=1, description="The most agents saved at once.")
    flight_agent: bool = Field(
        default=True,
        description="Whether the flight app's agent, Saad, is built in beside the saved agents, on "
        "real flights: SerpApi's with FLIGHT_VOICE_SERPAPI_KEY, else the flight app's recorded "
        "ones (D-146).",
    )
    embedder: EmbedderName = Field(
        default="t2",
        description="The embedder the documents' search ranks passages with (D-149): the "
        "search is dense on it, on keywords alone when the query's embedding is late or fails, "
        "and with none. local is multilingual-e5-small in the lab's process, from the model's "
        "folder that apps/agent-lab/HOSTING.md names; t2, the default (plan 013's kept arm), is "
        "T2's embedding service at EMBEDDING_BASE_URL, which every passage and query is sent to.",
    )
    embedding_base_url: str | None = Field(
        default=None,
        validation_alias="EMBEDDING_BASE_URL",
        description="T2's embedding service's base, over HTTPS, which the t2 embedder posts to "
        "at /embed, with no sign-in (the owner's: https://ds.t2.sa/text_embed/v1). Unset: t2 is "
        "not offered and the documents' search runs on keywords alone.",
    )

    @field_validator("embedding_base_url")
    @classmethod
    def _https(cls, value: str | None) -> str | None:
        """`value` when it is an https:// address with a host, a valid port and no user name or
        password; the error never repeats it (the Ole5 app's rule for T2's addresses)."""
        if value is None:
            return None
        try:
            parts = urlsplit(value)
            port = parts.port  # read, so urllib checks it
        except ValueError:  # its error repeats the value: not chained
            parts, port = None, None
        if parts is None or parts.scheme != "https" or not parts.hostname or port == 0:
            raise ValueError("must be an https:// URL with a host")
        if parts.username is not None or parts.password is not None:
            raise ValueError("must hold no user name or password")
        return value


@dataclass(frozen=True)
class Settings:
    """What the app runs with: its own settings, the library's, and the flight agent's flights'
    (None while it is off or when they cannot load, `flight_refused` then saying why)."""

    app: AppSettings
    voice: VoiceSettings
    flight: FlightDataFields | None = None
    flight_refused: str | None = None


def load(env_file: Path | None = None) -> Settings:
    """The app's settings and the library's, from the environment and `env_file` when given, the
    library's as `for_the_lab` runs them (the module's docstring); ConfigurationError naming each
    setting that cannot load."""
    voice = VoiceSettings.from_env(env_file=env_file)
    refused: ConfigurationError | None = None
    try:
        app = AppSettings(_env_file=env_file, _env_file_encoding="utf-8")
    except ValidationError as error:
        refused = _cannot_load(error)
    if refused is not None:  # raised here, so no chain leads back to the values refused
        raise refused
    if voice.join.current_kid is None:
        name = voice.env_name("join", "current_kid")
        raise ConfigurationError(
            f"{name} is not set, and the token route signs every join token with that key. "
            f"FIX: set it to the ID of a key in {voice.env_name('join', 'keys')}.",
            details={"settings": [name]},
        )
    flight, flight_refused = None, None
    if app.flight_agent:
        try:
            flight = load_flight_data(env_file)
        except ConfigurationError as error:
            flight_refused = error.message
    voiced = for_the_lab(voice)
    return Settings(app=app, voice=voiced, flight=flight, flight_refused=flight_refused)


def _cannot_load(error: ValidationError) -> ConfigurationError:
    """One error naming each setting of the app's that cannot load, never its value: a general
    name as it is (`UNPREFIXED`), every other under the app's prefix."""
    named = []
    for problem in error.errors(include_input=False, include_url=False):
        name = str(problem["loc"][0]).upper()
        name = name if name in UNPREFIXED else PREFIX + name
        why = problem["msg"].removeprefix("Value error, ")
        named.append((name, "is not set" if problem["type"] == "missing" else why))
    listed = "; ".join(f"{name} {why}" for name, why in named)
    return ConfigurationError(
        f"Agent Lab's settings cannot load: {listed}. {_FIX}",
        details={"settings": [*sorted({name for name, _ in named})]},
    )
