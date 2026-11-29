"""An agent as a file, the shipped examples and the defaults at Agent Lab's routes (agent_lab/
routes.py, views.py; plan 012's G15): the file round trip of the 3 examples, the 10 seeded
agents and one that ticks a document group no server holds (read, its definition kept as the
file, posted back) gives an agent equal but for its id
and revision, and no file holds the server's fields or a token; a file holding `id`, `revision`
or `has_token` is refused naming that field, one of a newer format at its `format`; the examples
are listed and read, never saved, listed as agents, edited or deleted, and 10 picks with no save
store no agent; a draft of an example posted is a new agent; the defaults are the definition's;
an agent a newer Agent Lab saved is listed as such and never rewritten; and saved agents a newer
Agent Lab's store holds stop the start, the file byte for byte as it was."""

from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest
from agent_lab.check import SERVER_FIELDS
from agent_lab.choices import VOICE_NOTES
from agent_lab.definition import DEFAULT_GREETINGS, LIMITS, Definition
from agent_lab.definition_format import upgraded
from agent_lab.demo_mcp import ADDRESS as DEMO
from agent_lab.examples import SLUGS
from agent_lab.store import SCHEMA_VERSION, STORE_FILE
from t2_agentic_voice import ConfigurationError
from t2_agentic_voice.core.config import Environment

from tests.agent_lab.drafts import PLANTED, TOLD, Draft, base, example_draft
from tests.agent_lab.lab_support import refusal, rows, seeded, sent, serving

# The fields a file holds: the definition's own, never the server's.
DRAFT_FIELDS = set(Definition.model_fields)
FILES: list[tuple[str, Callable[[], Draft]]] = [
    *((f"the example {slug}", lambda slug=slug: example_draft(slug)) for slug in SLUGS),
    *TOLD,
    # A group no server holds (plan 013): saved, read and imported all the same.
    ("document groups", lambda: base(document_groups=[{"id": "grp-carecafe", "name": "Care"}])),
]


def _keys(value: object) -> set[str]:
    """Every key of every object `value` holds, at any depth."""
    if isinstance(value, dict):
        return set(value) | {key for each in value.values() for key in _keys(each)}
    if isinstance(value, list):
        return {key for each in value for key in _keys(each)}
    return set()


@pytest.mark.parametrize(("name", "make"), FILES, ids=[name for name, _ in FILES])
def test_an_agent_exported_and_imported_back_is_equal_but_for_its_id_and_revision(
    tmp_path: Path, name: str, make: Callable[[], Draft]
) -> None:
    with serving(tmp_path) as lab:
        made = sent(lab.client, "POST", "/api/agents", make())
        assert made.status_code == 201, (name, made.text)
        agent_id = made.json()["id"]
        sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision=1", make())  # revision 2
        read = lab.client.get(f"/api/agents/{agent_id}").json()
        file = json.dumps(read["definition"], ensure_ascii=False)  # what Export saves
        held = json.loads(file)
        assert set(held) <= DRAFT_FIELDS
        groups = held.pop("document_groups", [])  # a group's id is the store's, not the agent's
        assert all(set(group) == {"id", "name"} for group in groups)  # never a document
        assert not _keys(held) & {*SERVER_FIELDS, "token"}
        assert agent_id not in file and "token" not in file
        imported = lab.client.post(
            "/api/agents", content=file.encode(), headers={"content-type": "application/json"}
        )
        assert imported.status_code == 201, imported.text
        back = lab.client.get(f"/api/agents/{imported.json()['id']}").json()
        assert back["id"] != agent_id and (back["revision"], read["revision"]) == (1, 2)
        assert back["definition"] == read["definition"]


@pytest.mark.parametrize("field", ["id", "revision", "saved_at", "has_token"])
def test_a_file_holding_a_servers_field_is_refused_naming_that_field(
    tmp_path: Path, field: str
) -> None:
    with serving(tmp_path) as lab:
        answer = sent(lab.client, "POST", "/api/agents", base(**{field: PLANTED}))
        (problem,) = refusal(answer, 400, "invalid_request", PLANTED)
        assert problem["path"] == "" and f"`{field}`" in problem["message"]


def test_a_file_of_a_newer_format_is_refused_at_its_format(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        (problem,) = refusal(
            sent(lab.client, "POST", "/api/agents", base(format=2)), 400, "invalid_request"
        )
        assert problem["path"] == "format" and "newer" in problem["message"]


def test_the_examples_are_listed_and_read_and_never_saved(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        listed = lab.client.get("/api/examples").json()["examples"]
        assert [each["slug"] for each in listed] == list(SLUGS)
        assert [each["tools"] for each in listed] == [0, 2, 1]
        assert all(each["languages"] == ["ar-SA", "en"] and each["title"] for each in listed)
        for _ in range(10):  # picks with no save
            for slug in SLUGS:
                read = lab.client.get(f"/api/examples/{slug}")
                assert read.status_code == 200 and read.headers["cache-control"] == "no-store"
                assert read.json()["slug"] == slug
                assert upgraded(read.json()["definition"]) == upgraded(example_draft(slug))
        assert lab.client.get("/api/agents").json() == {"agents": []}
        assert lab.agents.names() == () and rows(tmp_path) == []
        for method in ("PUT", "POST", "DELETE"):
            assert sent(lab.client, method, "/api/examples/helper", {}).status_code == 405
        refusal(lab.client.get("/api/examples/no-such-example"), 404, "not_found")
        refusal(lab.client.get("/api/examples/Helper"), 404, "not_found")
        made = sent(lab.client, "POST", "/api/agents", example_draft("clinic"))
        assert made.status_code == 201 and made.json()["title"] == "Family clinic"
        assert [each["slug"] for each in lab.client.get("/api/examples").json()["examples"]] == [
            *SLUGS
        ]


def test_the_defaults_are_the_definitions(tmp_path: Path) -> None:
    """The demo MCP server's address is among them under `env` dev alone (D-142)."""
    shown: tuple[tuple[Environment, str | None], ...] = (("dev", DEMO), ("test", None))
    for env, demo in shown:
        with serving(tmp_path / env, env=env) as lab:
            answer = lab.client.get("/api/defaults")
            assert answer.headers["cache-control"] == "no-store"
            assert answer.json() == {
                "format": 1,
                "greetings": dict(DEFAULT_GREETINGS),
                "limits": LIMITS.model_dump(mode="json"),
                "voice_notes": dict(VOICE_NOTES),
                "demo_mcp": demo,
            }


def test_an_agent_a_newer_agent_lab_saved_is_listed_so_and_never_rewritten(
    tmp_path: Path,
) -> None:
    seeded(tmp_path, ("lab-newer000", json.dumps(base(format=2))))
    before = rows(tmp_path)
    with serving(tmp_path) as lab:
        (listed,) = lab.client.get("/api/agents").json()["agents"]
        assert (listed["id"], listed["state"], listed["title"]) == ("lab-newer000", "newer", None)
        assert [problem["path"] for problem in listed["problems"]] == ["format"]
        read = lab.client.get("/api/agents/lab-newer000").json()
        assert read["definition"] is None and read["state"] == "newer"
        saved = sent(lab.client, "PUT", "/api/agents/lab-newer000?revision=1", base())
        refusal(saved, 409, "newer")
        assert rows(tmp_path) == before and lab.agents.names() == ()
        assert lab.client.delete("/api/agents/lab-newer000").status_code == 204  # not rewritten


def test_a_store_a_newer_agent_lab_wrote_stops_the_start_and_is_left_as_it_was(
    tmp_path: Path,
) -> None:
    seeded(tmp_path, ("lab-valid000", json.dumps(base())))
    with contextlib.closing(sqlite3.connect(tmp_path / STORE_FILE, isolation_level=None)) as db:
        newer = str(SCHEMA_VERSION + 1)
        db.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (newer,))
    before = hashlib.sha256((tmp_path / STORE_FILE).read_bytes()).hexdigest()
    with pytest.raises(ConfigurationError) as refused, serving(tmp_path):
        pass
    assert "newer Agent Lab" in refused.value.message and "FIX" in refused.value.message
    assert hashlib.sha256((tmp_path / STORE_FILE).read_bytes()).hexdigest() == before
