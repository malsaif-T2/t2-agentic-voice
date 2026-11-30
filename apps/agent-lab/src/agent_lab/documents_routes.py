"""Agent Lab's routes for document groups and their documents (plan 013, D-149), beside its own
(routes.py) and the watch's (watch_routes.py): their paths and methods (`ROUTES`) and what each
takes and answers (documents_shapes.py's docstring), over what `running` gives while the app
runs (routes.py's `Lab`, the groups and documents its `knowledge`).

They are stubs for now, laid down before the store behind them, so that the page is built
behind a fake of them: each answers 503 `not_started` with `NOT_YET`, in the one error shape
(answers.py), nothing read or kept.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Final

from fastapi import APIRouter, Request, Response

from agent_lab.answers import RefusedError, answered
from agent_lab.routes import Lab

__all__ = ["NOT_YET", "ROUTES", "documents_router"]

# Each route's path and method (documents_shapes.py's docstring).
ROUTES: Final = (
    ("/api/groups", "GET"),
    ("/api/groups", "POST"),
    ("/api/groups/{group_id}", "PUT"),
    ("/api/groups/{group_id}", "DELETE"),
    ("/api/groups/{group_id}/documents", "POST"),
    ("/api/groups/{group_id}/documents/{document_id}", "DELETE"),
)
# The stubs' one answer.
NOT_YET: Final = "Documents are not in Agent Lab yet."


def documents_router(running: Callable[[], Lab | None]) -> APIRouter:
    """The routes (the module's docstring) over what `running` gives while the app runs."""
    router = APIRouter()

    async def not_yet(request: Request) -> Response:
        raise RefusedError("not_started", message=NOT_YET)

    for path, method in ROUTES:
        router.add_api_route(path, answered(not_yet), methods=[method], include_in_schema=False)
    return router
