"""What Agent Lab's route tests share: settings built in code on the test's own folder, with a
made-up join key; a minter that keeps each caller it minted for; the app as `build_app` builds it
over a router of the test's, the page's files from a folder of the test's, the fake registry
(fakes.py), a fake pool of MCP links over the test's servers (fake_pool.py) and the built-in
agents given (none unless given), served with its lifespan run (`serving`); a body posted as
JSON; and the one error shape read back (`refusal`), its message checked to hold none of the
values given."""

from __future__ import annotations

import contextlib
import json
import re
import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import httpx2
from agent_lab.answers import ErrorBody
from agent_lab.built_in import BuiltIn
from agent_lab.knowledge.store import KnowledgeMaker
from agent_lab.server import FILES, build_app
from agent_lab.settings import AppSettings, Settings
from agent_lab.starter import STARTER
from agent_lab.store import STORE_FILE
from agent_lab.writes import Writes
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import SecretStr
from t2_agentic_voice import (
    Caller,
    Consent,
    JoinSettings,
    LoggingSettings,
    StorageSettings,
    VoiceSettings,
)
from t2_agentic_voice.core.config import Environment

from tests.agent_lab.fake_pool import FakePool, FakeServer, Pools
from tests.agent_lab.fakes import FakeCallAgents
from tests.agent_lab.mcp.pooling import sdk_levels

KEY: Final = "a-made-up-join-key-of-forty-bytes-0123456"
LOCAL: Final = "http://127.0.0.1:7863"
LOOPBACK: Final = ("127.0.0.1", 50000)
CONSENT: Final = {"version": None, "record_audio": False}
REFERENCE: Final = re.compile(r"[A-Za-z0-9_-]{8,64}")
SHAPE: Final = {"code", "message", "reference", "problems"}


class Minter:
    """A minter that keeps each caller and consent it was asked to mint for."""

    def __init__(self) -> None:
        self.minted: list[tuple[Caller, Consent]] = []

    def mint(self, caller: Caller, *, consent: Consent) -> str:
        self.minted.append((caller, consent))
        return "made-up-token"


def lab_settings(
    var_dir: Path, *, env: Environment = "dev", content: bool = False, **app: object
) -> Settings:
    """The app's settings built in code: `env` (dev by default) on `var_dir`, a made-up join key,
    content logged when `content`, and `app`'s own."""
    voice = VoiceSettings(
        env=env,
        storage=StorageSettings(var_dir=var_dir),
        join=JoinSettings(keys={"k1": SecretStr(KEY)}, current_kid="k1"),
        logging=LoggingSettings(content=content),
    )
    return Settings(app=AppSettings.model_validate(app), voice=voice)


def web_folder(folder: Path) -> Path:
    """A page folder holding each of the page's files, each file's text its own name."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, _ in FILES.values():
        (folder / name).write_bytes(name.encode())
    return folder


@dataclass
class Lab:
    """A served app's client, the fake registry it keeps, the minter it mints with, what made
    its fake pool, and its writes."""

    client: TestClient
    agents: FakeCallAgents
    minter: Minter = field(default_factory=Minter)
    pools: Pools = field(default_factory=Pools)
    writes: Writes = field(default_factory=Writes)

    @property
    def pool(self) -> FakePool:
        """The fake pool the lifespan made."""
        return self.pools.pool


@contextlib.contextmanager
def serving(
    var_dir: Path,
    *,
    agents: FakeCallAgents | None = None,
    prepare_answer_s: float = 5.0,
    servers: Mapping[str, FakeServer] | None = None,
    writes: Writes | None = None,
    env: Environment = "dev",
    content: bool = False,
    built_in: Sequence[BuiltIn] = (),
    knowledge: KnowledgeMaker | None = None,
    **app: object,
) -> Iterator[Lab]:
    """The app on `var_dir` with its lifespan run under `env` (content logged when `content`),
    over `agents` (a new fake by default), a fake pool of `servers` by address and the
    `built_in` agents, its write tools behind `writes`, its groups and documents opened by
    `knowledge` (the app's own when None); the SDK's loggers, which the lifespan sets, given
    back after it."""
    held = FakeCallAgents(STARTER) if agents is None else agents
    minter, pools = Minter(), Pools(servers)
    writing = Writes() if writes is None else writes
    built = build_app(
        lab_settings(var_dir, env=env, content=content, **app),
        router=APIRouter(),
        minter=minter,
        agents=held,
        pool=pools,
        writes=writing,
        web=web_folder(var_dir / "web"),
        prepare_answer_s=prepare_answer_s,
        built_in=built_in,
        knowledge=knowledge,
    )
    with sdk_levels(), TestClient(built, client=LOOPBACK, base_url=LOCAL) as client:
        yield Lab(client=client, agents=held, minter=minter, pools=pools, writes=writing)


def sent(client: TestClient, method: str, path: str, body: object) -> httpx2.Response:
    """`body` sent as JSON to `path`."""
    return client.request(
        method, path, content=json.dumps(body), headers={"content-type": "application/json"}
    )


def refusal(answer: httpx2.Response, status: int, code: str, *given: str) -> list[dict[str, str]]:
    """`answer`'s problems, checked to be the one error shape of `code` at `status`, never
    cached, naming none of `given`."""
    assert answer.status_code == status, answer.text
    body: dict[str, Any] = answer.json()
    assert set(body) == SHAPE and body["code"] == code, body
    assert ErrorBody.model_validate(body).model_dump(mode="json") == body
    assert REFERENCE.fullmatch(body["reference"]) and body["message"]
    assert answer.headers["cache-control"] == "no-store"
    for value in given:
        assert value not in answer.text, value
    problems: list[dict[str, str]] = body["problems"]
    return problems


def rows(var_dir: Path) -> list[tuple[Any, ...]]:
    """The store's rows as its file holds them."""
    with contextlib.closing(sqlite3.connect(var_dir / STORE_FILE)) as connection:
        return connection.execute("SELECT * FROM agents ORDER BY rowid").fetchall()


def seeded(var_dir: Path, *held: tuple[str, str]) -> None:
    """The store's file on `var_dir` holding these rows (id, definition text) alone, at revision
    1, made as the store makes it."""
    with serving(var_dir):
        pass  # the lifespan opens the store, making its file and schema
    with contextlib.closing(sqlite3.connect(var_dir / STORE_FILE, isolation_level=None)) as db:
        db.execute("DELETE FROM agents")
        db.executemany(
            "INSERT INTO agents VALUES (?, 1, ?, '2026-11-23T10:00:00+00:00')", list(held)
        )
