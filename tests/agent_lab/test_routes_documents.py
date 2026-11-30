"""The document routes as stubs (agent_lab/documents_routes.py; plan 013): each of them included
in the app and answering the stubs' one refusal, 503 `not_started` with `NOT_YET`, in the one
error shape, before and after the lifespan; an upload's document name a header the lab's CORS
lets an allowed origin send (`X-Document-Name`); the caps among the defaults the page reads; the
page's three new files served with their types; and the lifespan holding the knowledge store's
stand-in on the routes' `Lab` while it runs."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Final

from agent_lab.documents_routes import NOT_YET, ROUTES
from agent_lab.documents_shapes import DOCUMENT_NAME_HEADER
from agent_lab.knowledge.store import NO_KNOWLEDGE, KnowledgeStore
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
from tests.agent_lab.lab_support import LOCAL, Minter, lab_settings, refusal, serving, web_folder
from tests.agent_lab.mcp.pooling import sdk_levels

ORIGIN: Final = "https://lab.example.test"
IDS: Final = {"group_id": "grp-k3m9x2pq", "document_id": "doc-a1b2c3d4"}
PLANTED: Final = "made-up-report.pdf"


def _asked(client: TestClient, path: str, method: str) -> Any:
    """`method` on `path`, its ids filled, with the body its route takes."""
    filled = path.format(**IDS)
    if path.endswith("/documents"):
        headers = {"content-type": "application/octet-stream", DOCUMENT_NAME_HEADER: PLANTED}
        return client.request(method, filled, content=b"%PDF-1.7 made up", headers=headers)
    if method in ("POST", "PUT"):
        body = b'{"name": "Bags", "description": "Each bag\'s allowance."}'
        return client.request(
            method, filled, content=body, headers={"content-type": "application/json"}
        )
    return client.request(method, filled)


def test_each_document_route_answers_the_stubs_refusal(tmp_path: Path) -> None:
    assert [(method, path) for path, method in ROUTES] == [
        ("GET", "/api/groups"),
        ("POST", "/api/groups"),
        ("PUT", "/api/groups/{group_id}"),
        ("DELETE", "/api/groups/{group_id}"),
        ("POST", "/api/groups/{group_id}/documents"),
        ("DELETE", "/api/groups/{group_id}/documents/{document_id}"),
    ]
    with serving(tmp_path) as lab:
        for path, method in ROUTES:
            answer = _asked(lab.client, path, method)
            assert refusal(answer, 503, "not_started", PLANTED) == [], (method, path)
            assert answer.json()["message"] == NOT_YET
        limits = lab.client.get("/api/defaults").json()["limits"]
    shown = {name: limits[name] for name in ("document_bytes", "pdf_pages", "groups")}
    assert shown == {"document_bytes": 10 * 1024 * 1024, "pdf_pages": 300, "groups": 30}
    built = _app(tmp_path / "before", lab_settings(tmp_path / "before"))
    unstarted = TestClient(built, base_url=LOCAL)  # its lifespan not run
    answer = _asked(unstarted, "/api/groups", "GET")
    assert refusal(answer, 503, "not_started") == [] and answer.json()["message"] == NOT_YET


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


def test_the_pages_documents_files_are_served(tmp_path: Path) -> None:
    files = {"/documents.js": "text/javascript", "/groups.js": "text/javascript"}
    files["/documents.css"] = "text/css"
    with serving(tmp_path) as lab:
        for path, kind in files.items():
            assert FILES[path][0] == path.removeprefix("/")
            served = lab.client.get(path)
            assert served.status_code == 200, path
            assert served.headers["content-type"] == f"{kind}; charset=utf-8"


def test_the_lifespan_holds_the_knowledge_stores_stand_in(tmp_path: Path) -> None:
    running = Running()
    seen: list[KnowledgeStore] = []

    @contextlib.asynccontextmanager
    async def inner(app: object) -> AsyncIterator[None]:
        yield None

    settings = lab_settings(tmp_path)
    tools = Tools(Pools(), Writes())
    lifespan = lab_lifespan(inner, running, settings, FakeCallAgents(STARTER), tools)

    async def run() -> None:
        async with lifespan(None):
            assert running.lab is not None
            seen.append(running.lab.knowledge)
        assert running.lab is None

    with sdk_levels():
        asyncio.run(run())
    assert seen == [NO_KNOWLEDGE]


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
