"""The team-agent example's runtime and server (app.py, server.py): the runtime is the help desk
on Groq with its approval hook, made with no IO from the settings given or the environment's; a
missing Groq key is refused naming the setting; and `python -m team_agent_example.server --env-file`
reads the file given, turns the dev page on, nests its folder under `team-agent`, turns the
warm-up on unless the environment sets it, and serves on 127.0.0.1:7865 unless told otherwise,
or stops with exit code 2 and one line. No key and no network: the keys are made up and nothing
is served."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from t2_agentic_voice import (
    ConfigurationError,
    GroqSettings,
    StorageSettings,
    TeamAgent,
    VoiceRuntime,
    VoiceSettings,
)
from t2_agentic_voice.identity import DevIdentity
from team_agent_example import LOGGERS
from team_agent_example import server as started
from team_agent_example.app import groq_model, make_runtime

KEY = "gsk_" + "b" * 40


def test_the_runtime_is_the_help_desk_on_groq_with_its_approval_hook(tmp_path: Path) -> None:
    settings = VoiceSettings(
        env="dev",
        storage=StorageSettings(var_dir=tmp_path / "var"),
        groq=GroqSettings.model_validate({"api_key": KEY}),
    )
    runtime = make_runtime(settings)
    assert isinstance(runtime, VoiceRuntime) and runtime._settings is settings
    assert isinstance(runtime._identity, DevIdentity)
    brain = runtime._agent.brain
    assert isinstance(brain, TeamAgent) and brain.on_pause is not None
    assert not settings.storage.var_dir.exists()


def test_a_missing_key_is_refused_naming_the_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigurationError, match="needs T2V_GROQ__API_KEY") as refused:
        groq_model(VoiceSettings(env="dev"))
    assert refused.value.details == {"setting": "T2V_GROQ__API_KEY"}
    monkeypatch.setenv("T2V_ENV", "dev")
    with pytest.raises(ConfigurationError, match="T2V_GROQ__API_KEY_FILE"):
        make_runtime()


def _env_file(tmp_path: Path, *lines: str) -> Path:
    found = tmp_path / "team.env"
    found.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return found


def test_it_serves_the_help_desk_from_the_env_file_with_the_dev_page(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = _env_file(tmp_path, "T2V_ENV=dev", f"T2V_GROQ__API_KEY={KEY}")
    served: list[tuple[Callable[[], VoiceRuntime], dict[str, Any]]] = []

    def serve(factory: Callable[[], VoiceRuntime], **where: Any) -> None:
        served.append((factory, where))

    monkeypatch.setattr(started, "serve", serve)
    assert started.main(["--env-file", str(env_file)]) == 0
    [(factory, where)] = served
    assert where == {"host": "127.0.0.1", "port": 7865}
    settings = factory()._settings
    var = VoiceSettings.from_env(env="dev").storage.var_dir  # the suite's own folder
    assert settings.server.dev_page and settings.storage.var_dir == var / "team-agent"
    assert LOGGERS == ("team_agent_example", "__main__")


def test_the_warm_up_is_on_unless_the_environment_sets_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The first call's offer imports nothing on the event loop and each join opens its
    connections (the server's docstring); a key the environment or the file sets is kept."""
    warmup = started.load(_env_file(tmp_path, "T2V_ENV=dev")).warmup
    assert (warmup.at_start, warmup.at_join, warmup.after_cancel) == (True, True, True)
    assert started.WARMUP == {"at_start": True, "at_join": True, "after_cancel": True}
    monkeypatch.setenv("T2V_WARMUP__AT_JOIN", "false")
    env_file = _env_file(tmp_path, "T2V_ENV=dev", "T2V_WARMUP__AFTER_CANCEL=false")
    warmup = started.load(env_file).warmup
    assert (warmup.at_start, warmup.at_join, warmup.after_cancel) == (True, False, False)


@pytest.mark.parametrize(
    "lines",
    [("T2V_ENV=dev",), ("T2V_ENV=prod", f"T2V_GROQ__API_KEY={KEY}")],
)
def test_it_stops_with_one_line_when_it_cannot_start(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    lines: tuple[str, ...],
) -> None:
    monkeypatch.setattr(started, "serve", lambda *args, **kwargs: pytest.fail("served"))
    assert started.main(["--env-file", str(_env_file(tmp_path, *lines))]) == 2
    shown = capsys.readouterr()
    assert "server_not_started" in shown.out + shown.err
    assert KEY not in shown.out + shown.err
