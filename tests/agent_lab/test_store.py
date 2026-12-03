"""Saved agents (agent_lab/store.py; plan 012's G15), on a scratch folder alone (GP-15): a save of
a stale revision refused with the row unchanged, one of no row told apart; two creates at 99
leave 100; a delete takes its row; a newer `schema_version` stops the start with the file byte
for byte as it was, and an older one takes its additive steps (a first version's database gains
its `tokens` table, its rows kept); six seeded rows listed, each with
its state, and a read rewrites none; a pretend format step read upgraded, the stored bytes
unchanged; a restart reads every agent back; a built-in agent's voice kept, replaced, read back
after a restart and removed, the schema's version unchanged; the file its owner's alone where
the system allows."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import sqlite3
import stat
from pathlib import Path
from typing import Any

import pytest
from agent_lab import definition_format, store
from agent_lab.compose import ComposeError, compose
from agent_lab.definition_format import upgraded
from agent_lab.store import (
    STORE_FILE,
    AgentsFullError,
    AgentStore,
    EditedMeanwhileError,
    NoSuchAgentError,
)
from t2_agentic_voice import ConfigurationError

from tests.agent_lab.drafts import base, example_draft

DEFINITION = upgraded(base())


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _connected(folder: Path) -> contextlib.closing[sqlite3.Connection]:
    """A connection to the store's file, closed at the block's end, each statement committed."""
    return contextlib.closing(sqlite3.connect(folder / STORE_FILE, isolation_level=None))


def _rows(folder: Path) -> list[tuple[Any, ...]]:
    with _connected(folder) as connection:
        return connection.execute("SELECT * FROM agents ORDER BY rowid").fetchall()


def test_a_create_a_save_and_a_stale_save(tmp_path: Path) -> None:
    async def run() -> None:
        agents = await AgentStore.open(tmp_path, most=100)
        made = await agents.create(DEFINITION)
        assert made.revision == 1 and store.ID.fullmatch(made.id) and made.state == "saved"
        changed = upgraded(base(title="Changed"))
        saved = await agents.save(made.id, changed, revision=1)
        assert saved.revision == 2
        before, sha = _rows(tmp_path), _sha(tmp_path / STORE_FILE)
        with pytest.raises(EditedMeanwhileError):
            await agents.save(made.id, upgraded(base(title="Lost")), revision=1)
        assert _rows(tmp_path) == before and _sha(tmp_path / STORE_FILE) == sha
        with pytest.raises(NoSuchAgentError):
            await agents.save("lab-00000000", changed, revision=1)
        got = await agents.get(made.id)
        assert got is not None and got.definition == changed and got.revision == 2
        assert await agents.get("lab-00000000") is None
        await agents.close()

    asyncio.run(run())


def test_two_creates_at_99_leave_100(tmp_path: Path) -> None:
    async def run() -> tuple[int, int]:
        first = await AgentStore.open(tmp_path, most=100)
        second = await AgentStore.open(tmp_path, most=100)  # a second connection, as a race
        for _ in range(99):
            await first.create(DEFINITION)
        outcomes = await asyncio.gather(
            first.create(DEFINITION), second.create(DEFINITION), return_exceptions=True
        )
        full = sum(isinstance(each, AgentsFullError) for each in outcomes)
        stored = len(await first.agents())
        await first.close()
        await second.close()
        return full, stored

    assert asyncio.run(run()) == (1, 100)


def test_a_delete_takes_its_row(tmp_path: Path) -> None:
    async def run() -> None:
        agents = await AgentStore.open(tmp_path, most=100)
        kept, gone = await agents.create(DEFINITION), await agents.create(DEFINITION)
        assert await agents.delete(gone.id) and not await agents.delete(gone.id)
        assert [each.id for each in await agents.agents()] == [kept.id]
        await agents.close()

    asyncio.run(run())
    assert len(_rows(tmp_path)) == 1


def test_a_newer_schema_stops_the_start_and_leaves_the_file(tmp_path: Path) -> None:
    asyncio.run(_made(tmp_path))
    with _connected(tmp_path) as connection:
        newer = str(store.SCHEMA_VERSION + 1)
        connection.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (newer,))
    sha = _sha(tmp_path / STORE_FILE)
    with pytest.raises(ConfigurationError) as refused:
        asyncio.run(AgentStore.open(tmp_path, most=100))
    assert "newer Agent Lab" in refused.value.message and "FIX:" in refused.value.message
    assert _sha(tmp_path / STORE_FILE) == sha


def test_a_file_that_is_not_a_database_stops_the_start_and_is_left(tmp_path: Path) -> None:
    (tmp_path / STORE_FILE).write_bytes(b"not a database, made up by a test" * 40)
    sha = _sha(tmp_path / STORE_FILE)
    with pytest.raises(ConfigurationError) as refused:
        asyncio.run(AgentStore.open(tmp_path, most=100))
    assert "FIX:" in refused.value.message and _sha(tmp_path / STORE_FILE) == sha


def test_an_older_schema_takes_its_additive_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(_made(tmp_path))
    steps = store.SCHEMA_STEPS | {2: ("CREATE TABLE pretend (agent TEXT)",)}
    monkeypatch.setattr(store, "SCHEMA_VERSION", 3)
    monkeypatch.setattr(store, "SCHEMA_STEPS", steps)
    asyncio.run(_made(tmp_path))
    with _connected(tmp_path) as connection:
        (version,) = connection.execute("SELECT value FROM meta").fetchone()
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    assert version == "3" and {"tokens", "pretend"} <= tables and len(_rows(tmp_path)) == 2


# The schema Agent Lab's first version made, as it made it: `meta` at version 1 and `agents`.
BLOCK_ONE: tuple[str, ...] = (
    "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE agents (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, "
    "definition TEXT NOT NULL, saved_at TEXT NOT NULL)",
    "INSERT INTO meta VALUES ('schema_version', '1')",
)


def test_a_first_version_database_gains_its_tokens_table_and_keeps_its_rows(
    tmp_path: Path,
) -> None:
    with _connected(tmp_path) as connection:
        for statement in BLOCK_ONE:
            connection.execute(statement)
        connection.executemany(
            "INSERT INTO agents VALUES (?, 3, ?, '2026-11-23T10:00:00+00:00')", SEEDED[:2]
        )
    before = _rows(tmp_path)

    async def opened() -> list[tuple[str, store.State]]:
        agents = await AgentStore.open(tmp_path, most=100)
        found = [(each.id, each.state) for each in await agents.agents()]
        await agents.close()
        return found

    assert asyncio.run(opened()) == [("lab-valid000", "saved"), ("lab-format02", "newer")]
    assert _rows(tmp_path) == before
    with _connected(tmp_path) as connection:
        (version,) = connection.execute("SELECT value FROM meta").fetchone()
        columns = [row[1] for row in connection.execute("PRAGMA table_info(tokens)")]
        held = connection.execute("SELECT COUNT(*) FROM tokens").fetchone()
    assert (version, held) == (str(store.SCHEMA_VERSION), (0,)) and store.SCHEMA_VERSION == 2
    assert columns == ["agent_id", "server_key", "address", "token"]
    sha = _sha(tmp_path / STORE_FILE)
    assert asyncio.run(opened())[0] == ("lab-valid000", "saved")
    assert _sha(tmp_path / STORE_FILE) == sha  # upgraded once, then read as it is


def test_a_new_database_is_made_with_its_tokens_table(tmp_path: Path) -> None:
    asyncio.run(_made(tmp_path))
    with _connected(tmp_path) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
        (version,) = connection.execute("SELECT value FROM meta").fetchone()
    assert {"meta", "agents", "tokens"} <= tables and version == str(store.SCHEMA_VERSION)


async def _made(folder: Path) -> None:
    agents = await AgentStore.open(folder, most=100)
    await agents.create(DEFINITION)
    await agents.close()


SEEDED: list[tuple[str, str]] = [
    ("lab-valid000", json.dumps(base())),
    ("lab-format02", json.dumps(base(format=2))),
    ("lab-notjson0", "{not json"),
    ("lab-formatt0", json.dumps(base(format=True))),
    ("lab-nformat0", json.dumps({k: v for k, v in base().items() if k != "format"})),
    ("lab-UPPER000", json.dumps(example_draft("clinic"))),  # an id the library refuses
]


def test_six_seeded_rows_are_listed_each_with_its_state(tmp_path: Path) -> None:
    asyncio.run(_made(tmp_path))
    with _connected(tmp_path) as connection:
        connection.execute("DELETE FROM agents")
        connection.executemany(
            "INSERT INTO agents VALUES (?, 1, ?, '2026-11-23T10:00:00+00:00')", SEEDED
        )
    rows, sha = _rows(tmp_path), _sha(tmp_path / STORE_FILE)

    async def listed() -> list[store.StoredAgent]:
        agents = await AgentStore.open(tmp_path, most=100)
        found = list(await agents.agents())
        await agents.close()
        return found

    found = asyncio.run(listed())
    assert [(each.id, each.state) for each in found] == [
        ("lab-valid000", "saved"),
        ("lab-format02", "newer"),
        ("lab-notjson0", "needs_fix"),
        ("lab-formatt0", "needs_fix"),
        ("lab-nformat0", "needs_fix"),
        ("lab-UPPER000", "saved"),
    ]
    assert [[p.path for p in each.problems] for each in found[2:5]] == [
        [""],
        ["format"],
        ["format"],
    ]
    assert found[1].problems[0].path == "format" and found[1].definition is None
    last = found[5].definition
    assert last is not None
    with pytest.raises(ComposeError) as refused:
        compose(last, agent_id=found[5].id, revision=1)
    assert refused.value.field == ""
    assert _rows(tmp_path) == rows and _sha(tmp_path / STORE_FILE) == sha  # no row rewritten


def test_a_pretend_step_reads_a_row_upgraded_its_bytes_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(_made(tmp_path))
    rows, sha = _rows(tmp_path), _sha(tmp_path / STORE_FILE)

    def step(data: dict[str, Any]) -> dict[str, Any]:
        return data | {"title": data["title"] + " (upgraded)"}

    monkeypatch.setattr(definition_format, "FORMAT", 2)
    monkeypatch.setattr(definition_format, "UPGRADES", {1: step})

    async def read() -> store.StoredAgent:
        agents = await AgentStore.open(tmp_path, most=100)
        (found,) = await agents.agents()
        await agents.close()
        return found

    found = asyncio.run(read())
    assert found.definition is not None and found.definition.format == 2
    assert found.definition.title == "Clinic desk (upgraded)"
    assert _rows(tmp_path) == rows and _sha(tmp_path / STORE_FILE) == sha


def test_a_restart_reads_every_agent_back(tmp_path: Path) -> None:
    async def made() -> list[str]:
        agents = await AgentStore.open(tmp_path, most=100)
        ids = [
            (await agents.create(upgraded(example_draft(slug)))).id for slug in ("helper", "clinic")
        ]
        await agents.close()
        return ids

    async def again() -> list[tuple[str, store.State]]:
        agents = await AgentStore.open(tmp_path, most=100)
        found = [(each.id, each.state) for each in await agents.agents()]
        await agents.close()
        return found

    ids = asyncio.run(made())
    assert asyncio.run(again()) == [(agent_id, "saved") for agent_id in ids]


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps no owner-only mode bits")
def test_the_file_is_its_owners_alone(tmp_path: Path) -> None:
    asyncio.run(_made(tmp_path))
    mode = stat.S_IMODE((tmp_path / STORE_FILE).stat().st_mode)
    assert mode & 0o077 == 0


def test_a_built_in_agents_voice_is_kept_replaced_read_again_and_removed(tmp_path: Path) -> None:
    async def kept() -> list[str | None]:
        agents = await AgentStore.open(tmp_path, most=100)
        seen = [await agents.built_in_voice("flight-lean")]
        await agents.keep_built_in_voice("flight-lean", "orpheus-f")
        await agents.keep_built_in_voice("flight-lean", "eleven-v4-turbo")
        seen.append(await agents.built_in_voice("flight-lean"))
        seen.append(await agents.built_in_voice("another"))
        await agents.close()
        return seen

    async def removed() -> list[str | None]:
        agents = await AgentStore.open(tmp_path, most=100)
        seen = [await agents.built_in_voice("flight-lean")]
        await agents.keep_built_in_voice("flight-lean", None)
        seen.append(await agents.built_in_voice("flight-lean"))
        await agents.close()
        return seen

    assert asyncio.run(kept()) == [None, "eleven-v4-turbo", None]
    assert asyncio.run(removed()) == ["eleven-v4-turbo", None]
    with _connected(tmp_path) as connection:
        version = connection.execute("SELECT value FROM meta WHERE key = 'schema_version'")
        assert version.fetchone()[0] == str(store.SCHEMA_VERSION)
