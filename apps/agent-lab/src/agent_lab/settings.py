"""Agent Lab's settings: its own under `AGENT_LAB_`, and the library's under `T2V_`, both read
from the environment and, only when one is given, a `.env` file; the environment wins over the
file. This is the only module of the app that reads the environment.

The app's own (`AppSettings`, each field's description says what it does): the most agents saved
at once (`max_agents`, 100).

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
from typing import Final

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from t2_agentic_voice import ConfigurationError, VoiceSettings

from agent_lab.voice_profile import APP_FOLDER, for_the_lab

__all__ = ["APP_FOLDER", "MAX_AGENTS", "PREFIX", "AppSettings", "Settings", "load"]

# The app's prefix: one the library's settings never use.
PREFIX: Final = "AGENT_LAB_"
MAX_AGENTS: Final = 100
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


@dataclass(frozen=True)
class Settings:
    """What the app runs with: its own settings, and the library's."""

    app: AppSettings
    voice: VoiceSettings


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
    return Settings(app=app, voice=for_the_lab(voice))


def _cannot_load(error: ValidationError) -> ConfigurationError:
    """One error naming each setting of the app's that cannot load, never its value."""
    named = []
    for problem in error.errors(include_input=False, include_url=False):
        name = PREFIX + str(problem["loc"][0]).upper()
        why = problem["msg"].removeprefix("Value error, ")
        named.append((name, "is not set" if problem["type"] == "missing" else why))
    listed = "; ".join(f"{name} {why}" for name, why in named)
    return ConfigurationError(
        f"Agent Lab's settings cannot load: {listed}. {_FIX}",
        details={"settings": [*sorted({name for name, _ in named})]},
    )
