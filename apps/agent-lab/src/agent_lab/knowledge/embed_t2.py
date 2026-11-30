"""T2's embedder (D-149): T2's bge-m3 service, the one the Ole5 app's search uses, at
`EMBEDDING_BASE_URL`: `POST {base}/embed` with `{"input": [text], "return_sparse": false,
"include_stats": false}`, each vector `DIMENSION` finite floats from `data[i].embedding`, with
no sign-in and no prefix (bge-m3 takes none). Raw HTTPS on httpx2, the lab's declared client, as
mcp/pool.py's `lab_client` makes one: no proxy read from the environment, no redirect followed.

- **Two clients**: one for queries, its connection kept open `KEEP_OPEN_S` (reconnecting cost
  about a second in the Ole5 prototype), under the service's own idle close (about 30 s, seen
  in plan 013's dev run), so no query is sent on a connection the service has dropped; and one
  for indexing, so a query never waits behind a
  passage's request.
- **Indexing** (`documents`): one passage a request and a `PAUSE_S` pause after each, so no
  request holds the shared service long while the Ole5 app's live search uses it; no request
  starts while a query is in flight (one under way finishes), nor while a call is live (`live`,
  given; checked every `LIVE_WAIT_S`), since a passage's request beside a call's search made the
  query's embedding late and the search fell back to keywords (plan 013's smoke; the owner's
  ruling of 2026-11-30): a document uploaded during a call is indexed after it.
- **Failures**: each a `ProviderError`, its details the step (`query` or `index`), the failure's
  class name and the HTTP status, never a text or a vector; raised outside the handler, so no
  chain leads to httpx2's error, which holds the request. A timeout, a lost connection, a 408, a
  409, a 429 or a 5xx may pass; any other status is refused.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Awaitable, Callable, Sequence
from typing import TYPE_CHECKING, Final

import numpy as np
from pydantic import BaseModel, ConfigDict, ValidationError
from t2_agentic_voice import ProviderError

from agent_lab.knowledge.embed import Matrix, Searches, Vector, failure_details, warmed

if TYPE_CHECKING:
    import httpx2

__all__ = ["DIMENSION", "KEEP_OPEN_S", "LIVE_WAIT_S", "NAME", "PAUSE_S", "T2Embedder"]

NAME: Final = "t2"
DIMENSION: Final = 1024
KEEP_OPEN_S: Final = 20.0
PAUSE_S: Final = 0.25
LIVE_WAIT_S: Final = 1.0
# A query's request is bounded by the search's own wait (1.0 s); a passage's ran 0.6 s at most
# in the probe of T2's service, 2.4 s for four.
_QUERY_TIMEOUT: Final = (3.0, 2.0)
_BULK_TIMEOUT: Final = (10.0, 5.0)


class _Item(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    embedding: list[float]


class _Embedded(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    data: list[_Item]


class T2Embedder:
    """T2's embedder at `base_url` (the module's docstring); `transport` a test's, for both
    clients; `sleep` takes the pause after each passage's request and the waits while `live`
    says a call is live."""

    name: Final = NAME
    dimension: Final = DIMENSION

    def __init__(
        self,
        base_url: str,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        pause_s: float = PAUSE_S,
        live: Callable[[], bool] = lambda: False,
    ) -> None:
        import httpx2

        self._url = base_url.rstrip("/") + "/embed"
        self._sleep, self._pause_s, self._live = sleep, pause_s, live
        self._searches = Searches()
        kept = httpx2.Limits(max_connections=4, keepalive_expiry=KEEP_OPEN_S)
        self._queries = httpx2.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=httpx2.Timeout(_QUERY_TIMEOUT[0], connect=_QUERY_TIMEOUT[1]),
            limits=kept,
            transport=transport,
        )
        self._bulk = httpx2.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=httpx2.Timeout(_BULK_TIMEOUT[0], connect=_BULK_TIMEOUT[1]),
            limits=httpx2.Limits(max_connections=1),
            transport=transport,
        )

    async def query(self, text: str) -> Vector:
        with self._searches.held():
            vectors = await self._embedded(self._queries, "query", text)
        vector: Vector = vectors[0]
        return vector

    async def documents(self, texts: Sequence[str]) -> Matrix:
        rows: list[Vector] = []
        for text in texts:
            while self._live():
                await self._sleep(LIVE_WAIT_S)
            await self._searches.cleared()
            rows.append((await self._embedded(self._bulk, "index", text))[0])
            await self._sleep(self._pause_s)
        return np.stack(rows) if rows else np.empty((0, DIMENSION), np.float32)

    async def warm(self) -> None:
        await warmed(self)

    async def aclose(self) -> None:
        await self._queries.aclose()
        await self._bulk.aclose()

    async def _embedded(self, client: httpx2.AsyncClient, step: str, text: str) -> Matrix:
        """`text`'s vector, one row, through `client`; a `ProviderError` naming no text."""
        import httpx2

        body = {"input": [text], "return_sparse": False, "include_stats": False}
        try:
            response = await client.post(self._url, json=body)
        except httpx2.TimeoutException as error:
            failure = ProviderError("timeout", True, details=failure_details(step, error))
        except httpx2.TransportError as error:
            failure = ProviderError("connection_lost", True, details=failure_details(step, error))
        except httpx2.HTTPError as error:
            failure = ProviderError("server_error", False, details=failure_details(step, error))
        else:
            return _read(step, response.status_code, response.content)
        raise failure


def _read(step: str, status: int, content: bytes) -> Matrix:
    """One vector from an answer of `status` and `content`; a `ProviderError` otherwise, its
    text never shown."""
    if not 200 <= status < 300:  # not a success
        raise _refused(step, status)
    try:
        data = _Embedded.model_validate_json(content).data
    except ValidationError:
        unreadable = ProviderError(
            "server_error", False, details=failure_details(step, "unreadable", status)
        )
    else:
        vectors = [item.embedding for item in data]
        if len(vectors) == 1 and _whole(vectors[0]):
            return np.asarray(vectors, dtype=np.float32)
        unreadable = ProviderError(
            "server_error", False, details=failure_details(step, "wrong_vector", status)
        )
    raise unreadable


def _whole(vector: list[float]) -> bool:
    return len(vector) == DIMENSION and all(math.isfinite(x) for x in vector)


def _refused(step: str, status: int) -> ProviderError:
    """The `ProviderError` of a status that is not a success (the module's Failures)."""
    details = failure_details(step, "status", status)
    if status == 429:  # too many requests
        return ProviderError("rate_limited", True, details=details)
    if status == 408:  # the request timed out
        return ProviderError("timeout", True, details=details)
    if status == 409 or status >= 500:  # a conflict, a server error
        return ProviderError("server_error", True, details=details)
    return ProviderError("rejected", False, details=details)
