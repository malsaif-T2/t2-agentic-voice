"""The watch's routes (watch.py; D-142), beside Agent Lab's own (routes.py), in its one error shape
(answers.py), never cached, so the page that started a call reads that call's tool lines:

- `POST /api/watch`: a new watch secret, `{"secret": ...}`, nothing kept (watch.py's `mint`).
- `POST /api/calls/{call_id}/watch`, the secret in the `X-Watch-Secret` header: the call claimed
  for that secret, 204 (again too); 409 `watched` when another secret claimed it first. A call
  the watch has not seen yet is claimed all the same, its tool lines kept as they come.
- `GET /api/calls/{call_id}/events?after=N`, the secret in the header: the call's tool lines
  after its Nth (N 0 by default), `{"events": [...], "ended": bool}`, `ended` once the call
  ended and no line is left; held up to `HOLD_S` while the call runs with no new line, so the
  page asks again at once.

The secret is read from its header alone, never the address or a body. A call's ID is matched
against the library's own pattern before any lookup, and one 404 answers a call that is not
known, one claimed by another secret, and a secret missing or not minted here, so an answer
never tells whether a call exists. Another origin's page reads none of them: CORS lets no other
origin send the header, nor read a secret minted.
"""

from __future__ import annotations

import re
from typing import Final

from fastapi import APIRouter, Request, Response

from agent_lab.answers import NO_STORE, RefusedError, answered, json_answer
from agent_lab.check import FieldProblem
from agent_lab.watch import Watch

__all__ = ["CALL_ID", "HOLD_S", "SECRET_HEADER", "watch_router"]

SECRET_HEADER: Final = "X-Watch-Secret"  # noqa: S105 - a header's name, not a secret
HOLD_S: Final = 20.0
# A call's ID as the library mints it (its `CALL_ID_PATTERN`, tied by a test).
CALL_ID: Final = re.compile(r"[A-Za-z0-9_-]{1,64}")
_AFTER: Final = re.compile(r"0|[1-9][0-9]{0,5}")
_NO_AFTER: Final = FieldProblem(
    path="after", message="How many of the call's lines the page has: a whole number from 0."
)
_NO_CALL: Final = "There is no such call."


def watch_router(watch: Watch, *, hold_s: float = HOLD_S) -> APIRouter:
    """The routes (the module's docstring) over `watch`, a poll held up to `hold_s`."""
    router = APIRouter()

    async def minted(request: Request) -> Response:
        return json_answer({"secret": watch.mint()})

    async def claimed(request: Request) -> Response:
        call_id, secret = _call_id(request), request.headers.get(SECRET_HEADER, "")
        said = watch.claim(call_id, secret)
        if said == "refused":
            raise RefusedError("not_found", message=_NO_CALL)
        if said == "taken":
            raise RefusedError("watched")
        return Response(status_code=204, headers=NO_STORE)

    async def events(request: Request) -> Response:
        call_id, secret = _call_id(request), request.headers.get(SECRET_HEADER, "")
        after = _AFTER.fullmatch(request.query_params.get("after", "0"))
        if after is None:
            raise RefusedError("invalid_request", (_NO_AFTER,))
        page = await watch.waited(call_id, secret, int(after[0]), hold_s=hold_s)
        if page is None:
            raise RefusedError("not_found", message=_NO_CALL)
        return json_answer({"events": list(page.events), "ended": page.ended})

    for path, method, route in (
        ("/api/watch", "POST", minted),
        ("/api/calls/{call_id}/watch", "POST", claimed),
        ("/api/calls/{call_id}/events", "GET", events),
    ):
        router.add_api_route(path, answered(route), methods=[method], include_in_schema=False)
    return router


def _call_id(request: Request) -> str:
    """The path's call ID, matched against its pattern before any lookup (404 otherwise)."""
    call_id = str(request.path_params["call_id"])
    if not CALL_ID.fullmatch(call_id):
        raise RefusedError("not_found", message=_NO_CALL)
    return call_id
