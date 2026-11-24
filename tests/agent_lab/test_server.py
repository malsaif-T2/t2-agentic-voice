"""Agent Lab's server and settings (agent_lab/server.py, settings.py): the command parses its
arguments, so `--help` only prints help; `make_app` builds the runtime's own agent's app on
settings built in code, with a var dir of the test's and no key of the developer's, its page
and a saved agent's talk page (`/talk`) served with the library's page headers and the
library's router under `/voice`; uvicorn configured as the mount needs; `load` reading the file
given, nesting the runtime's folder and refusing a setting it cannot load by its name alone; the
command refusing settings it cannot run with, and serving the app it makes."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar, Final

import pytest
import uvicorn
from agent_lab import server
from agent_lab.server import HOST, PORT, VOICE_PREFIX, WEB, make_app, server_config
from agent_lab.settings import APP_FOLDER, MAX_AGENTS, AppSettings, Settings, load
from fastapi.testclient import TestClient
from pydantic import SecretStr
from t2_agentic_voice import ConfigurationError, JoinSettings, StorageSettings, VoiceSettings
from t2_agentic_voice.server import page_headers

KEY: Final = "a-made-up-join-key-of-forty-bytes-0123456"
LOCAL: Final = "http://127.0.0.1:7863"
MADE_UP: Final = "made-up-value-from-a-test"


@pytest.fixture
def dev(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """`env` dev in the environment, the one setting `from_env` needs, and a made-up join key
    named as the one tokens are signed with; the session's var dir is tests/conftest.py's."""
    monkeypatch.setenv("T2V_ENV", "dev")
    monkeypatch.setenv("T2V_JOIN__KEYS", f'{{"k1": "{KEY}"}}')
    monkeypatch.setenv("T2V_JOIN__CURRENT_KID", "k1")
    return monkeypatch


def _settings(var_dir: Path) -> Settings:
    voice = VoiceSettings(
        env="dev",
        storage=StorageSettings(var_dir=var_dir),
        join=JoinSettings(keys={"k1": SecretStr(KEY)}, current_kid="k1"),
    )
    return Settings(app=AppSettings.model_validate({}), voice=voice)


def test_the_command_prints_its_help_and_runs_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as done:
        server.main(["--help"])
    assert done.value.code == 0
    printed = capsys.readouterr().out
    assert all(option in printed for option in ("--env-file", "--host", "--port", str(PORT)))


def test_make_app_serves_the_page_and_the_librarys_router(tmp_path: Path) -> None:
    client = TestClient(make_app(_settings(tmp_path)), base_url=LOCAL)
    page = client.get("/")
    assert page.status_code == 200
    assert page.content == (WEB / "index.html").read_bytes()
    assert page.headers["content-type"] == "text/html; charset=utf-8"
    for header, value in page_headers(None).items():
        assert page.headers[header] == value
    assert page.headers["cache-control"] == "no-cache"
    # The library's router under its prefix: before the lifespan starts the runtime, each of its
    # routes answers 503 `not_started`.
    ready = client.get(f"{VOICE_PREFIX}/ready")
    assert (ready.status_code, ready.json()["code"]) == (503, "not_started")
    assert client.get("/ready").status_code == 404
    assert list(tmp_path.iterdir()) == []  # built with no IO: the runtime starts in the lifespan


def test_the_talk_page_is_served_with_the_librarys_page_headers(tmp_path: Path) -> None:
    client = TestClient(make_app(_settings(tmp_path)), base_url=LOCAL)
    page = client.get("/talk", params={"agent": "lab-k3m9x2pq"})
    assert page.status_code == 200
    assert page.content == (WEB / "talk.html").read_bytes()
    assert page.headers["content-type"] == "text/html; charset=utf-8"
    for header, value in page_headers(None).items():
        assert page.headers[header] == value
    assert page.headers["cache-control"] == "no-cache"
    for path, kind in (("talk.css", "text/css"), ("talk.js", "text/javascript")):
        served = client.get(f"/{path}")
        assert served.content == (WEB / path).read_bytes()
        assert served.headers["content-type"] == f"{kind}; charset=utf-8"


def test_uvicorn_runs_as_the_server_needs(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    config = server_config(make_app(settings), settings.voice, host=HOST, port=PORT)
    assert (config.host, config.port, config.workers) == ("127.0.0.1", 7863, 1)
    assert config.proxy_headers is False
    assert config.access_log is False
    assert config.server_header is False
    assert config.loop == "asyncio:SelectorEventLoop"


def test_load_reads_the_file_given_and_nests_the_runtimes_folder(
    dev: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = tmp_path / "lab.env"
    env_file.write_text("AGENT_LAB_MAX_AGENTS=7\n", encoding="utf-8")
    loaded = load(env_file)
    assert loaded.app.max_agents == 7
    assert loaded.voice.storage.var_dir == VoiceSettings.from_env().storage.var_dir / APP_FOLDER
    assert load().app.max_agents == MAX_AGENTS == 100


def test_a_setting_that_cannot_load_is_named_never_its_value(dev: pytest.MonkeyPatch) -> None:
    dev.setenv("AGENT_LAB_MAX_AGENTS", MADE_UP)
    with pytest.raises(ConfigurationError) as refused:
        load()
    assert "AGENT_LAB_MAX_AGENTS" in refused.value.message
    assert MADE_UP not in refused.value.message
    assert refused.value.details == {"settings": ["AGENT_LAB_MAX_AGENTS"]}
    assert refused.value.__cause__ is None and refused.value.__context__ is None


def test_the_command_refuses_settings_it_cannot_run_with(
    dev: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dev.setenv("AGENT_LAB_MAX_AGENTS", MADE_UP)
    assert server.main([]) == 2
    printed = capsys.readouterr().out
    assert "AGENT_LAB_MAX_AGENTS" in printed and MADE_UP not in printed
    dev.delenv("AGENT_LAB_MAX_AGENTS")
    dev.delenv("T2V_JOIN__KEYS")
    assert server.main([]) == 2  # no join key: the runtime could verify no caller
    assert "T2V_JOIN__KEYS" in capsys.readouterr().out
    dev.delenv("T2V_JOIN__CURRENT_KID")
    assert server.main([]) == 2  # no key named: the token route could sign no token
    assert "T2V_JOIN__CURRENT_KID" in capsys.readouterr().out


def test_the_join_key_tokens_are_signed_with_is_required(dev: pytest.MonkeyPatch) -> None:
    dev.delenv("T2V_JOIN__CURRENT_KID")
    with pytest.raises(ConfigurationError) as refused:
        load()
    assert refused.value.details == {"settings": ["T2V_JOIN__CURRENT_KID"]}
    assert "T2V_JOIN__KEYS" in refused.value.message and KEY not in refused.value.message


def test_the_command_serves_the_app_it_makes(dev: pytest.MonkeyPatch) -> None:
    dev.setattr(uvicorn, "Server", _Served)
    assert server.main(["--port", "7999"]) == 0
    assert (_Served.ran[-1].host, _Served.ran[-1].port) == ("127.0.0.1", 7999)


class _Served:
    """A server that keeps the configuration it ran with, and runs nothing."""

    ran: ClassVar[list[uvicorn.Config]] = []

    def __init__(self, config: uvicorn.Config) -> None:
        self.config = config

    def run(self) -> None:
        _Served.ran.append(self.config)


def test_the_page_folder_sits_beside_the_apps_source() -> None:
    assert WEB.parent.name == "agent-lab"
