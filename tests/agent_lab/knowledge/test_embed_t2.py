"""T2's embedder (agent_lab/knowledge/embed_t2.py, D-149) on a fake transport: Ole5's body with
the text alone, no prefix, at `{base}/embed`; indexing one passage a request with the pause after
each; no passage's request started while a query is in flight, and a query never waiting behind
one; each failure a `ProviderError` of its kind that names no text, in its error, its chain or a
log line."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Coroutine

import httpx2
import numpy as np
import pytest
from agent_lab.knowledge.embed import Embedder
from agent_lab.knowledge.embed_t2 import DIMENSION, KEEP_OPEN_S, LIVE_WAIT_S, PAUSE_S, T2Embedder
from t2_agentic_voice import ProviderError

from tests.leaks import holding, shown

BASE = "https://embed.example.test/text_embed/v1"
PLANTED = "Made-up question 5521 about a lost bag"
Handler = Callable[[httpx2.Request], Coroutine[None, None, httpx2.Response]]


def _answer(count: int = 1, dimension: int = DIMENSION) -> httpx2.Response:
    vector = [1.0] + [0.0] * (dimension - 1)
    body = {"model": "bge-m3", "dimension": dimension, "data": [{"embedding": vector}] * count}
    return httpx2.Response(200, json=body)


class Recorded:
    """A fake service: each request's input kept in the order it arrived, each answered at
    once unless its text is in `held`, which waits for `release`."""

    def __init__(self) -> None:
        self.inputs: list[list[str]] = []
        self.bodies: list[dict[str, object]] = []
        self.urls: list[str] = []
        self.held: set[str] = set()
        self.arrived = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.bodies.append(body)
        self.inputs.append(body["input"])
        self.urls.append(str(request.url))
        if set(body["input"]) & self.held:
            self.arrived.set()
            await self.release.wait()
        return _answer(len(body["input"]))


def _embedder(handler: Handler, slept: list[float] | None = None) -> T2Embedder:
    async def sleep(seconds: float) -> None:
        if slept is not None:
            slept.append(seconds)

    return T2Embedder(BASE + "/", transport=httpx2.MockTransport(handler), sleep=sleep)


def test_it_is_an_embedder_that_sends_the_text_alone() -> None:
    service = Recorded()
    embedder: Embedder = _embedder(service)

    async def run() -> None:
        vector = await embedder.query("  where is my bag? ")
        assert vector.shape == (DIMENSION,) and vector.dtype == np.float32
        await embedder.aclose()

    asyncio.run(run())
    assert (embedder.name, embedder.dimension) == ("t2", 1024)
    assert service.urls == [BASE + "/embed"]
    assert service.bodies == [
        {"input": ["  where is my bag? "], "return_sparse": False, "include_stats": False}
    ]


def test_the_query_connection_is_let_go_before_t2s_service_drops_it() -> None:
    # T2's service closes an idle connection at about 30 s (plan 013's dev run): a query sent on
    # one it dropped reconnects or fails, so the lab lets it go first.
    assert KEEP_OPEN_S == 20.0 and KEEP_OPEN_S < 30.0


def test_indexing_sends_one_passage_a_request_with_the_pause_after_each() -> None:
    service, slept = Recorded(), list[float]()
    embedder = _embedder(service, slept)
    matrix = asyncio.run(embedder.documents(["one", "two", "three"]))
    assert matrix.shape == (3, DIMENSION)
    assert service.inputs == [["one"], ["two"], ["three"]]
    assert slept == [PAUSE_S] * 3 and PAUSE_S == 0.25


def test_no_passage_is_sent_while_a_call_is_live() -> None:
    # The owner's ruling after plan 013's smoke: a passage's request beside a call's search made
    # the query's embedding late, so the search fell back to keywords and missed its answer.
    service, sent_at_each_wait = Recorded(), list[tuple[float, int]]()
    live_checks = [True, True]

    async def sleep(seconds: float) -> None:
        sent_at_each_wait.append((seconds, len(service.inputs)))

    embedder = T2Embedder(
        BASE,
        transport=httpx2.MockTransport(service),
        sleep=sleep,
        live=lambda: live_checks.pop(0) if live_checks else False,
    )
    asyncio.run(embedder.documents(["one", "two"]))
    assert sent_at_each_wait == [(LIVE_WAIT_S, 0), (LIVE_WAIT_S, 0), (PAUSE_S, 1), (PAUSE_S, 2)]
    assert service.inputs == [["one"], ["two"]] and LIVE_WAIT_S == 1.0


def test_no_passage_is_sent_while_a_query_is_in_flight() -> None:
    service = Recorded()
    service.held = {"a question"}
    embedder = _embedder(service)

    async def run() -> None:
        asking = asyncio.create_task(embedder.query("a question"))
        await asyncio.wait_for(service.arrived.wait(), 10)
        indexing = asyncio.create_task(embedder.documents(["one", "two"]))
        for _ in range(50):
            await asyncio.sleep(0)
        assert service.inputs == [["a question"]] and not indexing.done()
        service.release.set()
        await asking
        await asyncio.wait_for(indexing, 10)

    asyncio.run(run())
    assert service.inputs == [["a question"], ["one"], ["two"]]


def test_a_query_never_waits_behind_a_passage_under_way() -> None:
    service = Recorded()
    service.held = {"one"}
    embedder = _embedder(service)

    async def run() -> None:
        indexing = asyncio.create_task(embedder.documents(["one", "two"]))
        await asyncio.wait_for(service.arrived.wait(), 10)
        vector = await asyncio.wait_for(embedder.query("a question"), 10)
        assert vector.shape == (DIMENSION,) and not indexing.done()
        service.release.set()
        await asyncio.wait_for(indexing, 10)

    asyncio.run(run())
    assert service.inputs == [["one"], ["a question"], ["two"]]


async def _echoing_500(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(500, text=f"failed on {request.content.decode()}")


async def _refusing(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError(f"refused {request.content.decode()}", request=request)


async def _timing_out(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ReadTimeout(f"no answer to {request.content.decode()}", request=request)


async def _unreadable(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, text=f"not json: {request.content.decode()}")


async def _short(request: httpx2.Request) -> httpx2.Response:
    return _answer(dimension=8)


async def _rejecting(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(400, json={"detail": request.content.decode()})


@pytest.mark.parametrize(
    ("handler", "kind", "retryable", "error"),
    [
        (_echoing_500, "server_error", True, "status"),
        (_refusing, "connection_lost", True, "ConnectError"),
        (_timing_out, "timeout", True, "ReadTimeout"),
        (_unreadable, "server_error", False, "unreadable"),
        (_short, "server_error", False, "wrong_vector"),
        (_rejecting, "rejected", False, "status"),
    ],
)
def test_each_failure_is_a_provider_error_that_names_no_text(
    handler: Handler,
    kind: str,
    retryable: bool,
    error: str,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    embedder = _embedder(handler)
    with pytest.raises(ProviderError) as failed:
        asyncio.run(embedder.query(PLANTED))
    assert (failed.value.kind, failed.value.retryable) == (kind, retryable)
    assert failed.value.details["step"] == "query" and failed.value.details["error"] == error
    assert holding(PLANTED, shown(failed.value, caplog=caplog, capsys=capsys)) == []


def test_a_passages_failure_names_its_step_and_no_text(caplog: pytest.LogCaptureFixture) -> None:
    embedder = _embedder(_echoing_500)
    with pytest.raises(ProviderError) as failed:
        asyncio.run(embedder.documents([PLANTED]))
    assert failed.value.details == {"step": "index", "error": "status", "status": 500}
    assert holding(PLANTED, shown(failed.value, caplog=caplog)) == []


def test_a_warm_up_that_fails_is_logged_by_its_kind_alone(
    caplog: pytest.LogCaptureFixture,
) -> None:
    asyncio.run(_embedder(_refusing).warm())
    assert "documents_embedder_warm_up_failed" in caplog.text
    assert holding("warm up", shown(caplog=caplog)) == []
