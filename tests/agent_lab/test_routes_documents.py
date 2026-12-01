"""The document routes (agent_lab/documents_routes.py, knowledge/store.py; plan 013, D-149) with
the lifespan run, on a scratch folder, a made-up embedder and a parser in the test's process: a
group made, listed, saved and deleted in its shapes, with how many saved agents tick it; an
upload refused before a byte is read (415, 411, 413, a name refused at `name`), then reserved
against every cap (409), indexed in the background and listed ready; a cut upload leaving no
row and no file; a document's original served as uploaded, shown or downloaded; a document
deleted; everything kept through a restart; 404 for an id outside
its pattern; 503 before the lifespan; an allowed origin sending a document's name; the caps
among the defaults; and the page's files served. Every group, document and text is made up."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Iterator, Mapping
from pathlib import Path
from typing import Any, Final
from urllib.parse import quote

import httpx2
import pytest
from agent_lab.definition_fields import LIMITS
from agent_lab.documents_routes import NO_DOCUMENT, NO_GROUP, ROUTES
from agent_lab.documents_shapes import (
    DOCUMENT_NAME_HEADER,
    GroupsAnswer,
    GroupView,
    UploadAnswer,
)
from agent_lab.knowledge.embed import FakeEmbedder
from agent_lab.knowledge.store import KnowledgeStore
from agent_lab.lifespan import Running, Tools, lab_lifespan
from agent_lab.server import FILES, build_app
from agent_lab.settings import Settings
from agent_lab.starter import STARTER
from agent_lab.writes import Writes
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from t2_agentic_voice import ServerSettings

from tests.agent_lab.fake_pool import Pools
from tests.agent_lab.fakes import FakeCallAgents
from tests.agent_lab.knowledge.store_support import TEXT, files, maker, rows
from tests.agent_lab.lab_support import (
    LOCAL,
    Lab,
    Minter,
    lab_settings,
    refusal,
    sent,
    serving,
    web_folder,
)
from tests.agent_lab.mcp.pooling import sdk_levels

ORIGIN: Final = "https://lab.example.test"
IDS: Final = {"group_id": "grp-k3m9x2pq", "document_id": "doc-a1b2c3d4"}
GROUP: Final = {"name": "Made-up bags", "description": "The made-up airline's bag rules."}
OCTET: Final = "application/octet-stream"


@pytest.fixture
def lab(tmp_path: Path) -> Iterator[Lab]:
    """The app served on `tmp_path`, its documents on a made-up embedder."""
    with serving(tmp_path, knowledge=maker(embedder=FakeEmbedder(dimension=4))) as served:
        yield served


def upload(
    client: TestClient,
    group: str,
    name: str,
    data: bytes = TEXT,
    headers: Mapping[str, str] | None = None,
) -> httpx2.Response:
    """`data` uploaded as `name` (percent-encoded) into `group`, with `headers` beside."""
    given = {"content-type": OCTET, DOCUMENT_NAME_HEADER: quote(name, safe="")}
    given |= headers or {}
    return client.post(f"/api/groups/{group}/documents", content=data, headers=given)


def made(client: TestClient, **fields: str) -> dict[str, Any]:
    answer = sent(client, "POST", "/api/groups", GROUP | fields)
    assert answer.status_code == 201, answer.text
    body: dict[str, Any] = answer.json()
    return body


def listed(client: TestClient, *, until: str | None = None) -> dict[str, Any]:
    """`GET /api/groups`, asked again until no document is on its way when `until` names a
    status to wait out (a few real seconds at most)."""
    for _ in range(200):
        body: dict[str, Any] = client.get("/api/groups").json()
        statuses = {d["status"] for g in body["groups"] for d in g["documents"]}
        if until is None or (until not in statuses and not statuses & {"reading", "indexing"}):
            return body
        time.sleep(0.05)
    raise AssertionError("still indexing")


def test_a_group_is_made_listed_saved_and_deleted(lab: Lab) -> None:
    group = made(lab.client)
    assert GroupView.model_validate(group).model_dump(mode="json") == group
    assert (group["name"], group["agents"], group["chunks"], group["documents"]) == (
        GROUP["name"],
        0,
        0,
        [],
    )
    body = listed(lab.client)
    assert GroupsAnswer.model_validate(body).model_dump(mode="json") == body
    assert body == {"groups": [group], "originals_bytes": 0, "keywords_alone": None}
    path = f"/api/groups/{group['id']}"
    saved = sent(lab.client, "PUT", path, {"name": "Made-up luggage", "description": "Again."})
    assert saved.status_code == 200 and saved.json()["name"] == "Made-up luggage"
    gone = lab.client.delete(path)
    assert gone.status_code == 204 and gone.headers["cache-control"] == "no-store"
    for answer in (lab.client.delete(path), sent(lab.client, "PUT", path, GROUP)):
        assert refusal(answer, 404, "not_found") == [] and answer.json()["message"] == NO_GROUP
    assert listed(lab.client)["groups"] == []


def test_a_groups_body_and_name_are_checked(lab: Lab) -> None:
    made(lab.client)
    for fields, path in (
        ({"name": "x" * 61}, "name"),
        ({"name": "two\nlines"}, "name"),
        ({"description": "   "}, "description"),
    ):
        answer = sent(lab.client, "POST", "/api/groups", GROUP | fields)
        assert [p["path"] for p in refusal(answer, 400, "invalid_request")] == [path]
    taken = sent(lab.client, "POST", "/api/groups", GROUP | {"name": GROUP["name"].upper()})
    assert refusal(taken, 409, "group_name_taken") == []
    for bad in ("grp-UPPER123", "grp-k3m9x2p", "x"):
        answer = lab.client.delete(f"/api/groups/{bad}")
        assert refusal(answer, 404, "not_found") == [] and answer.json()["message"] == NO_GROUP


def test_an_upload_is_indexed_in_the_background_and_listed_ready(lab: Lab) -> None:
    group = made(lab.client)["id"]
    answer = upload(lab.client, group, "مستند-تجريبي.md")
    assert answer.status_code == 202 and answer.headers["cache-control"] == "no-store"
    assert UploadAnswer.model_validate(answer.json()).status == "reading"
    body = listed(lab.client, until="reading")
    ((shown,),) = [g["documents"] for g in body["groups"]]
    assert (shown["id"], shown["name"], shown["type"], shown["size"], shown["status"]) == (
        answer.json()["id"],
        "مستند-تجريبي.md",
        "markdown",
        len(TEXT),
        "ready",
    )
    assert body["originals_bytes"] == len(TEXT) and body["groups"][0]["chunks"] == 1


def test_an_upload_is_refused_before_a_byte_is_read(tmp_path: Path) -> None:
    small = LIMITS.model_copy(update={"document_bytes": len(TEXT)})
    with serving(tmp_path, knowledge=maker(limits=small)) as lab:
        group = made(lab.client)["id"]
        for kind in ("application/json", "text/plain", "multipart/form-data; boundary=x"):
            answer = upload(lab.client, group, "made-up.md", headers={"content-type": kind})
            assert refusal(answer, 415, "unsupported_media_type") == []
        chunked = lab.client.post(
            f"/api/groups/{group}/documents",
            content=iter([TEXT]),
            headers={"content-type": OCTET, DOCUMENT_NAME_HEADER: "made-up.md"},
        )
        assert refusal(chunked, 411, "length_required") == []
        past = upload(lab.client, group, "made-up.md", TEXT + b"x")
        assert refusal(past, 413, "file_too_large") == []
        assert refusal(upload(lab.client, "grp-a1b2c3d4", "made-up.md"), 404, "not_found") == []
    assert rows(tmp_path) == [] and files(tmp_path) == []


@pytest.mark.parametrize(
    "header",
    [
        None,
        "café.md".encode(),  # not percent-encoded: its UTF-8 bytes as they are
        "%FF.md",  # not UTF-8
        quote("../made-up.md"),
        quote("..\\made-up.md"),
        quote("C:made-up.md"),
        quote("made-up‮gpj.md"),  # a bidi override
        quote("made\x01up.md"),
        quote("made-up.exe"),
        quote("made-up"),
        quote(".md"),
        quote("x" * 118 + ".md"),
    ],
)
def test_an_uploads_name_is_refused_at_name(lab: Lab, header: str | bytes | None) -> None:
    group = made(lab.client)["id"]
    given = [(b"content-type", OCTET.encode())]
    if header is not None:
        named = header if isinstance(header, bytes) else header.encode()
        given.append((DOCUMENT_NAME_HEADER.encode(), named))
    answer = lab.client.post(f"/api/groups/{group}/documents", content=TEXT, headers=given)
    assert [p["path"] for p in refusal(answer, 400, "invalid_request")] == ["name"]
    assert listed(lab.client)["groups"][0]["documents"] == []


def test_con_and_nul_are_display_names_and_never_reach_a_path(tmp_path: Path) -> None:
    with serving(tmp_path, knowledge=maker()) as lab:
        group = made(lab.client)["id"]
        ids = [upload(lab.client, group, name).json()["id"] for name in ("CON.txt", "NUL.md")]
        shown = listed(lab.client, until="reading")["groups"][0]["documents"]
        assert [d["name"] for d in shown] == ["CON.txt", "NUL.md"]
        assert {d["status"] for d in shown} == {"ready"}
    assert files(tmp_path) == [f"documents/{group}", *sorted(f"documents/{group}/{i}" for i in ids)]


def test_a_name_taken_and_each_cap_are_409(tmp_path: Path) -> None:
    caps = {"groups": 2, "group_documents": 2, "originals_bytes": 3 * len(TEXT)}
    with serving(tmp_path, knowledge=maker(limits=LIMITS.model_copy(update=caps))) as lab:
        group, other = made(lab.client)["id"], made(lab.client, name="Made-up cafe")["id"]
        assert (
            refusal(
                sent(lab.client, "POST", "/api/groups", GROUP | {"name": "x"}), 409, "groups_full"
            )
            == []
        )
        assert upload(lab.client, group, "made-up.md").status_code == 202
        taken = upload(lab.client, group, "MADE-UP.md")
        assert refusal(taken, 409, "document_name_taken") == []
        assert upload(lab.client, group, "made-up-2.md").status_code == 202
        assert refusal(upload(lab.client, group, "made-up-3.md"), 409, "group_full") == []
        assert upload(lab.client, other, "made-up.md").status_code == 202
        assert refusal(upload(lab.client, other, "made-up-2.md"), 409, "storage_full") == []


def test_a_cut_upload_leaves_no_row_and_no_file(tmp_path: Path) -> None:
    with serving(tmp_path, knowledge=maker()) as lab:
        group = made(lab.client)["id"]
        cut = lab.client.post(
            f"/api/groups/{group}/documents",
            content=iter([TEXT]),
            headers={
                "content-type": OCTET,
                "content-length": str(len(TEXT) + 10),
                DOCUMENT_NAME_HEADER: "made-up.md",
            },
        )
        assert refusal(cut, 400, "invalid_request") == []
        assert listed(lab.client)["groups"][0]["documents"] == []
    assert rows(tmp_path) == [] and files(tmp_path) == []


def test_a_document_is_deleted_with_its_original(tmp_path: Path) -> None:
    with serving(tmp_path, knowledge=maker()) as lab:
        group = made(lab.client)["id"]
        document = upload(lab.client, group, "made-up.md").json()["id"]
        listed(lab.client, until="reading")
        path = f"/api/groups/{group}/documents/{document}"
        assert lab.client.delete(path).status_code == 204
        for answer in (
            lab.client.delete(path),
            lab.client.delete(f"/api/groups/{group}/documents/doc-UPPER123"),
        ):
            assert refusal(answer, 404, "not_found") == []
            assert answer.json()["message"] == NO_DOCUMENT
        assert listed(lab.client)["groups"][0]["documents"] == []
    assert rows(tmp_path) == [] and files(tmp_path) == []


def test_a_documents_original_is_served_as_uploaded_shown_or_downloaded(lab: Lab) -> None:
    group, other = made(lab.client)["id"], made(lab.client, name="Made-up cafe")["id"]
    given = {"مستند.md": TEXT, "made-up.pdf": b"%PDF made up", "made-up.docx": b"PK made up"}
    ids = {name: upload(lab.client, group, name, data).json()["id"] for name, data in given.items()}
    listed(lab.client, until="reading")  # the PDF and the Word file fail: still served

    def served(name: str) -> httpx2.Response:
        answer = lab.client.get(f"/api/groups/{group}/documents/{ids[name]}/file")
        assert answer.status_code == 200 and answer.content == given[name], name
        kept = ("x-content-type-options", "referrer-policy", "cache-control")
        assert [answer.headers[h] for h in kept] == ["nosniff", "no-referrer", "no-store"]
        return answer

    text = served("مستند.md")
    assert text.headers["content-type"] == "text/plain; charset=utf-8"
    assert text.headers["content-disposition"] == f"inline; filename*=utf-8''{quote('مستند.md')}"
    assert text.headers["content-security-policy"] == "sandbox; default-src 'none'"
    pdf = served("made-up.pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"] == 'inline; filename="made-up.pdf"'
    word = served("made-up.docx")
    assert word.headers["content-disposition"] == 'attachment; filename="made-up.docx"'
    assert word.headers["content-type"].startswith("application/vnd.openxmlformats")
    gone = ids["made-up.pdf"]
    lab.client.delete(f"/api/groups/{group}/documents/{gone}")
    for path in (
        f"/api/groups/{other}/documents/{ids['made-up.docx']}/file",  # not of this group
        f"/api/groups/{group}/documents/{gone}/file",
        f"/api/groups/{group}/documents/doc-UPPER123/file",
        f"/api/groups/grp-a1b2c3d4/documents/{ids['made-up.docx']}/file",
    ):
        answer = lab.client.get(path)
        assert refusal(answer, 404, "not_found") == [], path


def test_a_restart_keeps_every_group_document_and_status(tmp_path: Path) -> None:
    with serving(tmp_path, knowledge=maker()) as lab:
        group = made(lab.client)["id"]
        upload(lab.client, group, "made-up.md")
        upload(lab.client, group, "made-up-refused.pdf")  # not a PDF inside: failed
        before = listed(lab.client, until="reading")
    with serving(tmp_path, knowledge=maker()) as lab:
        assert listed(lab.client) == before
    statuses = [d["status"] for d in before["groups"][0]["documents"]]
    assert statuses == ["ready", "failed"]


def test_every_route_is_503_before_the_lifespan_has_opened_the_store(tmp_path: Path) -> None:
    unstarted = TestClient(_app(tmp_path, lab_settings(tmp_path)), base_url=LOCAL)
    for path, method in ROUTES:
        answer = unstarted.request(method, path.format(**IDS))
        assert refusal(answer, 503, "not_started") == [], (method, path)


def test_the_lifespan_opens_the_store_and_closes_it(tmp_path: Path) -> None:
    running = Running()
    seen: list[object] = []

    @contextlib.asynccontextmanager
    async def inner(app: object) -> AsyncIterator[None]:
        yield None

    tools = Tools(Pools(), Writes(), maker())
    lifespan = lab_lifespan(inner, running, lab_settings(tmp_path), FakeCallAgents(STARTER), tools)

    async def run() -> None:
        async with lifespan(None):
            assert running.lab is not None
            seen.append(running.lab.knowledge)
        assert running.lab is None

    with sdk_levels():
        asyncio.run(run())
    assert len(seen) == 1 and isinstance(seen[0], KnowledgeStore)
    assert (tmp_path / "knowledge.sqlite3").is_file()


def test_an_allowed_origin_may_send_a_documents_name(tmp_path: Path) -> None:
    held = lab_settings(tmp_path)
    voice = held.voice.model_copy(update={"server": ServerSettings(allowed_origins=(ORIGIN,))})
    client = TestClient(_app(tmp_path, Settings(app=held.app, voice=voice)), base_url=LOCAL)
    asked = {
        "origin": ORIGIN,
        "access-control-request-method": "POST",
        "access-control-request-headers": f"content-type, {DOCUMENT_NAME_HEADER.lower()}",
    }
    path = "/api/groups/{group_id}/documents".format(**IDS)
    answer = client.options(path, headers=asked)
    assert answer.status_code == 200
    assert answer.headers["access-control-allow-origin"] == ORIGIN
    allowed = answer.headers["access-control-allow-headers"].lower()
    assert "x-document-name" in allowed and "content-type" in allowed
    other = client.options(path, headers=asked | {"origin": "https://elsewhere.example.test"})
    assert other.status_code == 400 and "access-control-allow-origin" not in other.headers


def test_the_caps_are_among_the_defaults_and_the_pages_files_are_served(lab: Lab) -> None:
    limits = lab.client.get("/api/defaults").json()["limits"]
    shown = {name: limits[name] for name in ("document_bytes", "pdf_pages", "groups")}
    assert shown == {"document_bytes": 10 * 1024 * 1024, "pdf_pages": 300, "groups": 30}
    files_ = {"/documents.js": "text/javascript", "/groups.js": "text/javascript"}
    files_["/documents.css"] = "text/css"
    for path, kind in files_.items():
        assert FILES[path][0] == path.removeprefix("/")
        served = lab.client.get(path)
        assert served.status_code == 200, path
        assert served.headers["content-type"] == f"{kind}; charset=utf-8"


def _app(var_dir: Path, settings: Settings) -> FastAPI:
    """The app as `build_app` builds it on `settings`, over fakes, its lifespan not run."""
    return build_app(
        settings,
        router=APIRouter(),
        minter=Minter(),
        agents=FakeCallAgents(STARTER),
        pool=Pools(),
        web=web_folder(var_dir / "web"),
    )
