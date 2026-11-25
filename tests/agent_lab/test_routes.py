"""Agent Lab's routes for saved agents (agent_lab/routes.py, answers.py; plan 012's G13 and G15),
on the test's own folder and the fake registry: a create, a read, a save and a delete, the
registry kept in step; a stale revision 409 with the row unchanged, no row 404, past
`max_agents` 409; a body of 320 KB and one byte 413 before it is parsed on every route that takes
a definition, one not sent as JSON 415 before a byte is read, one that is not JSON 400; each of
the 40 seeded faults refused by a save with the check route's own problems, naming no value sent
(tests/leaks.py); an id matched against its pattern before any lookup; the one error shape on
every refusal, a crash's included; and 503 before the lifespan has opened the saved agents."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from agent_lab import store
from agent_lab.routes import MAX_DEFINITION_BYTES
from agent_lab.server import build_app
from agent_lab.starter import STARTER
from fastapi import APIRouter
from fastapi.testclient import TestClient

from tests.agent_lab.drafts import FAULTS, PLANTED, Fault, base, maximal_arabic
from tests.agent_lab.fake_pool import Pools
from tests.agent_lab.fakes import FakeCallAgents
from tests.agent_lab.lab_support import (
    LOCAL,
    Minter,
    lab_settings,
    refusal,
    rows,
    sent,
    serving,
    web_folder,
)
from tests.leaks import holding, shown

DEFINITION_ROUTES = (("POST", "/api/agents"), ("POST", "/api/agents/check"))


def _made(lab_client: TestClient, **fields: object) -> dict[str, object]:
    made = sent(lab_client, "POST", "/api/agents", base(**fields))
    assert made.status_code == 201, made.text
    body: dict[str, object] = made.json()
    return body


def test_a_create_a_read_a_save_and_a_delete_keep_the_registry_in_step(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        made = _made(lab.client)
        agent_id = str(made["id"])
        assert store.ID.fullmatch(agent_id) and made["revision"] == 1
        assert made["state"] == "saved" and made["title"] == "Clinic desk"
        assert made["languages"] == ["ar-SA", "en"] and made["tools"] == 1
        assert made["problems"] == []
        held = lab.agents.get(agent_id)
        assert held is not None and held.version == "r1" and lab.agents.register(agent_id)
        assert lab.client.get("/api/agents").json() == {"agents": [made]}
        read = lab.client.get(f"/api/agents/{agent_id}").json()
        assert read["definition"] == json.loads(json.dumps(read["definition"]))
        assert read["definition"]["title"] == "Clinic desk" and read["revision"] == 1
        assert "id" not in read["definition"] and "revision" not in read["definition"]

        changed = base(greetings={"ar-SA": "هلا.", "en": "Hello again."})
        saved = sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision=1", changed)
        assert saved.status_code == 200 and saved.json()["revision"] == 2
        again = lab.agents.get(agent_id)
        assert again is not None and lab.agents.revision(agent_id) == 2
        assert again.call_language("en", locale=None).greeting == "Hello again."

        assert lab.client.delete(f"/api/agents/{agent_id}").status_code == 204
        assert lab.agents.get(agent_id) is None and lab.agents.names() == ()
        assert lab.client.get("/api/agents").json() == {"agents": []}
        refusal(lab.client.get(f"/api/agents/{agent_id}"), 404, "not_found")
        refusal(lab.client.delete(f"/api/agents/{agent_id}"), 404, "not_found")
        gone = sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision=2", base())
        refusal(gone, 404, "not_found")


def test_the_newest_agent_is_listed_first_and_a_save_again_keeps_its_place(
    tmp_path: Path,
) -> None:
    with serving(tmp_path) as lab:
        made = [_made(lab.client, title=title)["id"] for title in ("One", "Two", "Three")]
        listed = [agent["id"] for agent in lab.client.get("/api/agents").json()["agents"]]
        assert listed == made[::-1]
        again = sent(lab.client, "PUT", f"/api/agents/{made[0]}?revision=1", base(title="Uno"))
        assert again.status_code == 200, again.text
        agents = lab.client.get("/api/agents").json()["agents"]
        assert [(agent["id"], agent["title"]) for agent in agents] == [
            (made[2], "Three"),
            (made[1], "Two"),
            (made[0], "Uno"),
        ]


def test_a_stale_revision_is_409_with_the_row_unchanged(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        agent_id = _made(lab.client)["id"]
        path = f"/api/agents/{agent_id}"
        assert sent(lab.client, "PUT", f"{path}?revision=1", base(title="First")).status_code == 200
        before = rows(tmp_path)
        stale = sent(lab.client, "PUT", f"{path}?revision=1", base(title=PLANTED))
        refusal(stale, 409, "edited_meanwhile", PLANTED)
        assert rows(tmp_path) == before
        assert lab.client.get(path).json()["definition"]["title"] == "First"
        assert lab.agents.revision(str(agent_id)) == 2


@pytest.mark.parametrize("revision", ["", "0", "-1", "two", "1.5", "01"])
def test_a_save_without_a_whole_revision_names_the_field(tmp_path: Path, revision: str) -> None:
    with serving(tmp_path) as lab:
        agent_id = _made(lab.client)["id"]
        answer = sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision={revision}", base())
        assert refusal(answer, 400, "invalid_request")[0]["path"] == "revision"
        both = sent(lab.client, "PUT", f"/api/agents/{agent_id}", base(title=""))
        paths = [problem["path"] for problem in refusal(both, 400, "invalid_request")]
        assert paths == ["revision", "title"]


def test_past_max_agents_a_create_is_409(tmp_path: Path) -> None:
    with serving(tmp_path, max_agents=2) as lab:
        _made(lab.client)
        _made(lab.client)
        refusal(sent(lab.client, "POST", "/api/agents", base()), 409, "full")
        assert len(lab.client.get("/api/agents").json()["agents"]) == 2


@pytest.mark.parametrize(("method", "path"), [*DEFINITION_ROUTES, ("PUT", "/api/agents/{id}")])
def test_a_body_of_320_kb_and_one_byte_is_413_before_it_is_parsed(
    tmp_path: Path, method: str, path: str
) -> None:
    with serving(tmp_path) as lab:
        where = path.format(id=_made(lab.client)["id"]) + "?revision=1"
        json_type = {"content-type": "application/json"}
        over = b"x" * (MAX_DEFINITION_BYTES + 1)  # not JSON: a parse would answer 400
        refusal(
            lab.client.request(method, where, content=over, headers=json_type), 413, "too_large"
        )
        streamed = lab.client.request(method, where, content=iter([over]), headers=json_type)
        refusal(streamed, 413, "too_large")
        at_cap = b" " * (MAX_DEFINITION_BYTES - 2) + b"{}"
        assert lab.client.request(method, where, content=at_cap, headers=json_type).status_code in (
            200,
            400,
        )


@pytest.mark.parametrize(
    ("method", "path"),
    [*DEFINITION_ROUTES, ("PUT", "/api/agents/{id}"), ("POST", "/api/agents/{id}/prepare")],
)
@pytest.mark.parametrize("kind", ["text/plain", "application/x-www-form-urlencoded", None])
def test_a_body_not_sent_as_json_is_415(
    tmp_path: Path, method: str, path: str, kind: str | None
) -> None:
    with serving(tmp_path) as lab:
        where = path.format(id=_made(lab.client)["id"]) + "?revision=1"
        headers = {} if kind is None else {"content-type": kind}
        answer = lab.client.request(method, where, content=json.dumps(base()), headers=headers)
        refusal(answer, 415, "unsupported_media_type")


@pytest.mark.parametrize(("method", "path"), DEFINITION_ROUTES)
def test_a_body_that_is_not_json_is_400_at_the_whole_draft(
    tmp_path: Path, method: str, path: str
) -> None:
    with serving(tmp_path) as lab:
        headers = {"content-type": "application/json"}
        for body in (b"{not json", b"\xff\xfe", b"[" * 100_000):
            answer = lab.client.request(method, path, content=body, headers=headers)
            assert refusal(answer, 400, "invalid_request") == [{"path": "", "message": "Not JSON."}]


@pytest.mark.parametrize("fault", FAULTS, ids=lambda fault: fault.name)
def test_each_fault_is_refused_by_a_save_as_the_check_route_names_it(
    tmp_path: Path, fault: Fault, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with serving(tmp_path) as lab:
        checked = sent(lab.client, "POST", "/api/agents/check", fault.draft)
        assert checked.status_code == 200 and checked.json()["ok"] is False
        saved = sent(lab.client, "POST", "/api/agents", fault.draft)
        problems = refusal(saved, 400, "invalid_request")
        assert problems == checked.json()["problems"]
        assert {problem["path"] for problem in problems} == {fault.path}
        assert lab.client.get("/api/agents").json() == {"agents": []}
        surfaces = shown(caplog=caplog) | {"save": saved.text, "check": checked.text}
        reference = saved.json()["reference"]  # random: it may hold a short planted value
        unreferenced = {name: text.replace(reference, "") for name, text in surfaces.items()}
        assert holding(fault.planted, unreferenced) == []


def test_a_maximal_arabic_agent_saves_and_its_escaped_file_imports(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        raw = json.dumps(maximal_arabic(), ensure_ascii=False).encode()
        escaped = json.dumps(maximal_arabic(), ensure_ascii=True).encode()
        assert len(raw) < len(escaped) <= MAX_DEFINITION_BYTES
        headers = {"content-type": "application/json"}
        for body in (raw, escaped):
            made = lab.client.post("/api/agents", content=body, headers=headers)
            assert made.status_code == 201, made.text
        first, second = lab.client.get("/api/agents").json()["agents"]
        one = lab.client.get(f"/api/agents/{first['id']}").json()["definition"]
        assert one == lab.client.get(f"/api/agents/{second['id']}").json()["definition"]


@pytest.mark.parametrize("path", ["LAB-ABCDEFGH", "lab-abc", "lab-abcdefghi", "lab-ab..cdef"])
def test_an_id_not_of_its_pattern_is_404_before_any_lookup(tmp_path: Path, path: str) -> None:
    with serving(tmp_path) as lab:
        refusal(lab.client.get(f"/api/agents/{path}"), 404, "not_found", path)
        refusal(lab.client.delete(f"/api/agents/{path}"), 404, "not_found", path)
        refusal(sent(lab.client, "PUT", f"/api/agents/{path}?revision=1", base()), 404, "not_found")


def test_a_crash_answers_the_one_shape_logged_by_its_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    async def broken(self: store.AgentStore) -> tuple[store.StoredAgent, ...]:
        raise RuntimeError(PLANTED)

    with serving(tmp_path) as lab:
        monkeypatch.setattr(store.AgentStore, "agents", broken)
        answer = lab.client.get("/api/agents")
        body = answer.json()
        refusal(answer, 500, "internal_error", PLANTED)
    logged = shown(caplog=caplog)
    assert holding(PLANTED, logged) == []
    assert body["reference"] in logged["log records"] and "RuntimeError" in logged["log records"]


def test_before_the_lifespan_the_routes_that_need_the_agents_are_503(tmp_path: Path) -> None:
    built = build_app(
        lab_settings(tmp_path),
        router=APIRouter(),
        minter=Minter(),
        agents=FakeCallAgents(STARTER),
        pool=Pools(),
        web=web_folder(tmp_path / "web"),
    )
    client = TestClient(built, base_url=LOCAL)  # no lifespan: the store is not opened
    refusal(client.get("/api/agents"), 503, "not_started")
    refusal(sent(client, "POST", "/api/agents", base()), 503, "not_started")
    assert sent(client, "POST", "/api/agents/check", base()).json()["ok"] is True  # no IO
    assert not (tmp_path / store.STORE_FILE).exists()
