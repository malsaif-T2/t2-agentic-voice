"""The watch's routes (agent_lab/watch_routes.py over watch.py; D-142), adversarial: a secret
minted for each page, a call claimed by the first page and refused to another (409 `watched`),
a claim before any event binding the call, the secret read from its header alone; the long
poll answering a new line as it comes, then the call's end, and its hold run out with none; one
404 for a call not known and for someone else's, alike but for the reference; a call's ID
matched against the library's own pattern; and, over the whole app on the test's own folder, an
agent's saved MCP token in no answer or log line, and no file holding a call's tool lines. The
polls run on one event loop, in process (no port, no thread), waking on the watch's own
events, never on a clock."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator, Callable, Coroutine, Iterator
from pathlib import Path
from typing import Any, Final

import httpx2
import pytest
from agent_lab.server import build_app
from agent_lab.starter import STARTER
from agent_lab.watch import Watch
from agent_lab.watch_routes import CALL_ID, SECRET_HEADER, watch_router
from agent_lab.writes import NOT_YET
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from t2_agentic_voice.core.ids import CALL_ID_PATTERN

from tests.agent_lab.fake_pool import Pools
from tests.agent_lab.fakes import FakeCallAgents
from tests.agent_lab.lab_support import (
    LOCAL,
    LOOPBACK,
    Minter,
    lab_settings,
    refusal,
    sent,
    web_folder,
)
from tests.agent_lab.mcp.pooling import sdk_levels
from tests.agent_lab.mcp_drafts import TOKEN, server, with_mcp
from tests.agent_lab.test_watch import CALL, PLANTED, ended, finished, started
from tests.leaks import holding, shown

HOLD_S: Final = 5.0  # never run out: each held poll is woken by an event first
Client = httpx2.AsyncClient


@contextlib.asynccontextmanager
async def watching(watch: Watch, *, hold_s: float = HOLD_S) -> AsyncIterator[Client]:
    """The watch's routes alone, in process on this loop."""
    app = FastAPI()
    app.include_router(watch_router(watch, hold_s=hold_s))
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url=LOCAL) as client:
        yield client


async def _secret(client: Client) -> str:
    minted = await client.post("/api/watch")
    assert minted.status_code == 200 and minted.headers["cache-control"] == "no-store"
    secret: str = minted.json()["secret"]
    return secret


def _run(scene: Callable[[], Coroutine[Any, Any, Any]]) -> Any:
    return asyncio.run(scene())


def test_the_first_page_claims_the_call_and_another_is_refused() -> None:
    watch = Watch()

    async def scene() -> None:
        async with watching(watch) as client:
            mine, theirs = await _secret(client), await _secret(client)
            assert mine != theirs
            path = f"/api/calls/{CALL}/watch"
            first = await client.post(path, headers={SECRET_HEADER: mine})
            assert first.status_code == 204 and first.headers["cache-control"] == "no-store"
            again = await client.post(path, headers={SECRET_HEADER: mine})
            assert again.status_code == 204
            refusal(await client.post(path, headers={SECRET_HEADER: theirs}), 409, "watched")
            other = await client.get(f"/api/calls/{CALL}/events", headers={SECRET_HEADER: theirs})
            refusal(other, 404, "not_found", theirs)

    _run(scene)


def test_a_claim_before_any_event_binds_the_call_and_its_lines_arrive_later() -> None:
    watch = Watch()

    async def scene() -> None:
        async with watching(watch) as client:
            secret = await _secret(client)
            held = {SECRET_HEADER: secret}
            assert (await client.post(f"/api/calls/{CALL}/watch", headers=held)).status_code == 204
            await watch.observed(started())
            await watch.observed(finished(ok=False, result=json.dumps({"error": NOT_YET})))
            answer = await client.get(f"/api/calls/{CALL}/events", headers=held)
            assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
            first, second = answer.json()["events"]
            assert (first["kind"], second["kind"], second["outcome"]) == (
                "started",
                "finished",
                "not_run",
            )

    _run(scene)


def test_the_secret_is_taken_from_its_header_alone() -> None:
    watch = Watch()

    async def scene() -> None:
        async with watching(watch) as client:
            secret = await _secret(client)
            path = f"/api/calls/{CALL}/watch"
            for elsewhere in (
                client.post(f"{path}?secret={secret}"),
                client.post(path, json={"secret": secret}),
                client.post(path, headers={"cookie": f"{SECRET_HEADER}={secret}"}),
                client.post(path, headers={"authorization": f"Bearer {secret}"}),
            ):
                refusal(await elsewhere, 404, "not_found", secret)
            assert (await client.post(path, headers={SECRET_HEADER: secret})).status_code == 204
            await watch.observed(started())
            events = f"/api/calls/{CALL}/events"
            refusal(await client.get(f"{events}?secret={secret}"), 404, "not_found", secret)
            answer = await client.get(events, headers={SECRET_HEADER: secret})
            assert len(answer.json()["events"]) == 1

    _run(scene)


async def _waiting(watch: Watch, call: str = CALL) -> None:
    """Until a poll of `call` is held, waiting for its next line: the loop turned, no clock."""
    for _ in range(1000):
        held = watch._calls.get(call)
        if held is not None and held.wake is not None:
            return
        await asyncio.sleep(0)
    raise AssertionError("no poll held")


def test_the_long_poll_answers_a_new_line_as_it_comes_then_the_calls_end() -> None:
    watch = Watch()

    async def scene() -> list[dict[str, Any]]:
        async with watching(watch) as client:
            secret = await _secret(client)
            held = {SECRET_HEADER: secret}
            await client.post(f"/api/calls/{CALL}/watch", headers=held)
            events = f"/api/calls/{CALL}/events"
            poll = asyncio.create_task(client.get(f"{events}?after=0", headers=held))
            await _waiting(watch)
            await watch.observed(started())
            first = (await poll).json()
            poll = asyncio.create_task(client.get(f"{events}?after=1", headers=held))
            await _waiting(watch)
            await watch.observed(finished())
            second = (await poll).json()
            poll = asyncio.create_task(client.get(f"{events}?after=2", headers=held))
            await _waiting(watch)
            await watch.observed(ended())
            return [first, second, (await poll).json()]

    first, second, last = _run(scene)
    assert [line["n"] for line in first["events"]] == [1] and first["ended"] is False
    assert [line["n"] for line in second["events"]] == [2] and second["ended"] is False
    assert last == {"events": [], "ended": True}


def test_a_poll_with_no_new_line_answers_empty_once_its_hold_runs_out() -> None:
    watch = Watch()

    async def scene() -> dict[str, Any]:
        async with watching(watch, hold_s=0) as client:
            secret = await _secret(client)
            held = {SECRET_HEADER: secret}
            await client.post(f"/api/calls/{CALL}/watch", headers=held)
            answer = await client.get(f"/api/calls/{CALL}/events?after=0", headers=held)
            body: dict[str, Any] = answer.json()
            return body

    assert _run(scene) == {"events": [], "ended": False}


def _alike(answer: httpx2.Response) -> tuple[int, str, str]:
    body = answer.json()
    return answer.status_code, body["code"], body["message"]


def test_one_404_for_a_call_not_known_and_for_someone_elses() -> None:
    watch = Watch()

    async def scene() -> list[tuple[int, str, str]]:
        async with watching(watch) as client:
            mine, theirs = await _secret(client), await _secret(client)
            await client.post(f"/api/calls/{CALL}/watch", headers={SECRET_HEADER: theirs})
            await watch.observed(started())
            asked = [
                client.get(f"/api/calls/{CALL}/events", headers={SECRET_HEADER: mine}),
                client.get("/api/calls/c-unknown/events", headers={SECRET_HEADER: mine}),
                client.get(f"/api/calls/{CALL}/events"),
                client.get(f"/api/calls/{CALL}/events", headers={SECRET_HEADER: "made.up"}),
                client.get("/api/calls/c..1/events", headers={SECRET_HEADER: mine}),
                client.post("/api/calls/c..1/watch", headers={SECRET_HEADER: mine}),
                client.post("/api/calls/c-2/watch", headers={SECRET_HEADER: "made.up"}),
            ]
            found = []
            for each in asked:
                answer = await each
                refusal(answer, 404, "not_found", mine, theirs)
                found.append(_alike(answer))
            return found

    found = _run(scene)
    assert set(found) == {(404, "not_found", "There is no such call.")}


@pytest.mark.parametrize("after", ["-1", "x", "1.5", "01", "9999999"])
def test_after_not_a_whole_number_is_400_naming_it(after: str) -> None:
    watch = Watch()

    async def scene() -> httpx2.Response:
        async with watching(watch) as client:
            secret = await _secret(client)
            held = {SECRET_HEADER: secret}
            await client.post(f"/api/calls/{CALL}/watch", headers=held)
            return await client.get(f"/api/calls/{CALL}/events?after={after}", headers=held)

    (problem,) = refusal(_run(scene), 400, "invalid_request")
    assert problem["path"] == "after"


def test_a_calls_id_is_matched_against_the_librarys_own_pattern() -> None:
    assert CALL_ID.pattern == CALL_ID_PATTERN.removeprefix("^").removesuffix("$")


@contextlib.contextmanager
def _lab(folder: Path, watch: Watch) -> Iterator[TestClient]:
    """The whole app on `folder`'s var/ with its lifespan run, its watch `watch`."""
    built = build_app(
        lab_settings(folder / "var"),
        router=APIRouter(),
        minter=Minter(),
        agents=FakeCallAgents(STARTER),
        pool=Pools(),
        watch=watch,
        web=web_folder(folder / "web"),
    )
    with sdk_levels(), TestClient(built, client=LOOPBACK, base_url=LOCAL) as client:
        yield client


def test_no_answer_or_log_holds_a_saved_token_and_no_file_a_calls_lines(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    watch = Watch()
    planted = json.dumps({"text": PLANTED})
    with _lab(tmp_path, watch) as client:
        draft = with_mcp(mcp_servers=[server(token={"set": TOKEN})])
        assert sent(client, "POST", "/api/agents", draft).status_code == 201
        secret = client.post("/api/watch").json()["secret"]
        held = {SECRET_HEADER: secret}
        assert client.post(f"/api/calls/{CALL}/watch", headers=held).status_code == 204
        for event in (started(arguments=planted), finished(result=planted), ended()):
            asyncio.run(watch.observed(event))
        answers = [client.get(f"/api/calls/{CALL}/events?after={n}", headers=held) for n in (0, 2)]
    texts = "\n".join(answer.text for answer in answers)
    assert PLANTED in texts and answers[-1].json() == {"events": [], "ended": True}
    assert holding(TOKEN, shown(caplog=caplog) | {"answers": texts}) == []
    assert holding(PLANTED, shown(caplog=caplog)) == []
    for path in (tmp_path / "var").rglob("*"):
        if path.is_file():
            assert PLANTED.encode() not in path.read_bytes(), path
