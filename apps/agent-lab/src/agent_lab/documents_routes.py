"""Agent Lab's routes for document groups and their documents (plan 013, D-149), beside its own
(routes.py) and the watch's (watch_routes.py): their paths and methods (`ROUTES`) and what each
takes and answers (documents_shapes.py's docstring), over what `running` gives while the app
runs (routes.py's `Lab`: the groups and documents its `knowledge`, knowledge/store.py).

- **The groups**: listed with their documents, the counts against the caps and how many saved
  agents tick each; made, saved (the last save kept) and deleted, each answer in its shape. A
  group renamed, described again or deleted has every agent that ticks it put again by the
  registry, so the next call's search names it as it now is (a running call keeps its own).
- **An upload** is refused before a byte of it is read: 415 unless it is sent as
  `application/octet-stream`, 411 without a stated length, 413 past `document_bytes`, 400 for a
  name refused (at `name`: its header missing, not percent-encoded UTF-8, not a base name, or
  not of a type Agent Lab reads); then its row is reserved against every cap (409) and its body
  streamed to disk (knowledge/originals.py), 400 when it ends short of its stated length or runs
  past it, its row and file removed; then 202 with its id and status, and it is indexed in the
  background (knowledge/jobs.py).
- **An original** (`GET .../documents/{id}/file`) is served as it was uploaded, its name in its
  `Content-Disposition`: a PDF, a text or a Markdown file shown in the browser (`inline`; a
  text or Markdown one as plain text, in a sandbox, so nothing in it runs), a Word file
  downloaded (`attachment`); `nosniff`, no referrer, never cached; 404 while it is uploading.
- **An id** is matched against its pattern before any lookup, and a group or a document not
  kept is 404 in words of its own; every route answers 503 `not_started` until the lifespan has
  opened the store. No log line names a group, a document or a file's name.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from typing import Final
from urllib.parse import unquote

from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse
from pydantic import ValidationError

from agent_lab.answers import NO_STORE, OCTET_TYPE, RefusedError, answered, json_answer, read_json
from agent_lab.check import FieldProblem, problems
from agent_lab.definition_fields import GROUP_ID, Limits
from agent_lab.documents_shapes import (
    DOCUMENT_ID,
    DOCUMENT_NAME_HEADER,
    GroupAsk,
    GroupView,
    UploadAnswer,
    UploadAsk,
)
from agent_lab.knowledge.originals import CutError
from agent_lab.knowledge.parse import EXTENSIONS
from agent_lab.knowledge.store_rows import KeptError
from agent_lab.routes import Lab

__all__ = ["MAX_GROUP_BYTES", "NO_DOCUMENT", "NO_GROUP", "ROUTES", "documents_router"]

# Each route's path and method (documents_shapes.py's docstring).
ROUTES: Final = (
    ("/api/groups", "GET"),
    ("/api/groups", "POST"),
    ("/api/groups/{group_id}", "PUT"),
    ("/api/groups/{group_id}", "DELETE"),
    ("/api/groups/{group_id}/documents", "POST"),
    ("/api/groups/{group_id}/documents/{document_id}", "DELETE"),
    ("/api/groups/{group_id}/documents/{document_id}/file", "GET"),
)
# A group's body with room: 60 + 400 characters, each up to 6 bytes escaped as \uXXXX.
MAX_GROUP_BYTES: Final = 8 * 1024
NO_GROUP: Final = "There is no such group: it may have been deleted."
NO_DOCUMENT: Final = "There is no such document: it may have been deleted."
# How an original is served, by its extension: its media type and whether it is shown in the
# browser (else downloaded), and the headers of a text shown, a sandbox where nothing runs.
_SERVED: Final = {
    "pdf": ("application/pdf", True),
    "txt": ("text/plain; charset=utf-8", True),
    "md": ("text/plain; charset=utf-8", True),
    "markdown": ("text/plain; charset=utf-8", True),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", False),
}
_FILE_HEADERS: Final = NO_STORE | {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
_TEXT_HEADERS: Final = {"Content-Security-Policy": "sandbox; default-src 'none'"}
_CUT: Final = "The upload ended before its stated length, or ran past it: upload the file again."
_NO_NAME: Final = FieldProblem(
    path="name",
    message=f"The file's name, percent-encoded UTF-8, in the {DOCUMENT_NAME_HEADER} header.",
)
_NOT_TAKEN: Final = FieldProblem(
    path="name",
    message="Agent Lab reads PDF (.pdf), Word (.docx), plain text (.txt) and Markdown (.md, "
    ".markdown) files: upload one of those.",
)


def documents_router(running: Callable[[], Lab | None]) -> APIRouter:
    """The routes (the module's docstring) over what `running` gives while the app runs."""
    router = APIRouter()

    def lab() -> Lab:
        held = running()
        if held is None:
            raise RefusedError("not_started")
        return held

    async def groups_listed(request: Request) -> Response:
        held = lab()
        listed = await held.knowledge.listed(await _ticks(held))
        return json_answer(listed.model_dump(mode="json"))

    async def group_made(request: Request) -> Response:
        held = lab()
        ask = _group_ask(await read_json(request, MAX_GROUP_BYTES))
        try:
            group = await held.knowledge.made(ask)
        except KeptError as refused:
            raise RefusedError(refused.code) from None
        return json_answer((await _view(held, group)).model_dump(mode="json"), 201)

    async def group_saved(request: Request) -> Response:
        held = lab()
        group = _id(request, "group_id", GROUP_ID, NO_GROUP)
        ask = _group_ask(await read_json(request, MAX_GROUP_BYTES))
        try:
            kept = await held.knowledge.saved(group, ask)
        except KeptError as refused:
            raise RefusedError(refused.code) from None
        if not kept:
            raise RefusedError("not_found", message=NO_GROUP)
        await held.registry.regrouped(group)
        return json_answer((await _view(held, group)).model_dump(mode="json"))

    async def group_deleted(request: Request) -> Response:
        held = lab()
        group = _id(request, "group_id", GROUP_ID, NO_GROUP)
        if not await held.knowledge.deleted(group):
            raise RefusedError("not_found", message=NO_GROUP)
        await held.registry.regrouped(group)
        return Response(status_code=204, headers=NO_STORE)

    async def document_uploaded(request: Request) -> Response:
        held = lab()
        group = _id(request, "group_id", GROUP_ID, NO_GROUP)
        size = _size(request, held.knowledge.limits)
        name = _name(request)
        try:
            document = await held.knowledge.reserved(group, name, size)
        except KeptError as refused:
            raise RefusedError(refused.code) from None
        if document is None:
            raise RefusedError("not_found", message=NO_GROUP)
        try:
            kept = await held.knowledge.uploaded(group, document, request.stream(), size)
        except CutError:
            raise RefusedError("invalid_request", message=_CUT) from None
        if not kept:
            raise RefusedError("not_found", message=NO_DOCUMENT)
        answer = UploadAnswer(id=document, status="reading")
        return json_answer(answer.model_dump(mode="json"), 202)

    async def document_deleted(request: Request) -> Response:
        held = lab()
        group = _id(request, "group_id", GROUP_ID, NO_GROUP)
        document = _id(request, "document_id", DOCUMENT_ID, NO_DOCUMENT)
        if not await held.knowledge.removed(group, document):
            raise RefusedError("not_found", message=NO_DOCUMENT)
        return Response(status_code=204, headers=NO_STORE)

    async def document_file(request: Request) -> Response:
        held = lab()
        group = _id(request, "group_id", GROUP_ID, NO_GROUP)
        document = _id(request, "document_id", DOCUMENT_ID, NO_DOCUMENT)
        found = await held.knowledge.original(group, document)
        if found is None:
            raise RefusedError("not_found", message=NO_DOCUMENT)
        row, path = found
        kind, shown = _SERVED.get(row.extension, (OCTET_TYPE, False))
        headers = _FILE_HEADERS | (_TEXT_HEADERS if kind.startswith("text/") else {})
        return FileResponse(
            path,
            media_type=kind,
            filename=row.name,
            content_disposition_type="inline" if shown else "attachment",
            headers=headers,
        )

    endpoints = (
        groups_listed,
        group_made,
        group_saved,
        group_deleted,
        document_uploaded,
        document_deleted,
        document_file,
    )
    for (path, method), route in zip(ROUTES, endpoints, strict=True):
        router.add_api_route(path, answered(route), methods=[method], include_in_schema=False)
    return router


def _id(request: Request, key: str, pattern: str, missing: str) -> str:
    """The path's id at `key`, matched against `pattern` before any lookup (404 otherwise)."""
    found = str(request.path_params[key])
    if not re.fullmatch(pattern, found):
        raise RefusedError("not_found", message=missing)
    return found


def _group_ask(raw: object) -> GroupAsk:
    """A group's body read; 400 with its problems."""
    try:
        return GroupAsk.model_validate_json(json.dumps(raw))
    except ValidationError as error:
        raise RefusedError("invalid_request", problems(error)) from None


def _size(request: Request, limits: Limits) -> int:
    """An upload's stated size, before a byte is read: 415 unless it is sent as
    `application/octet-stream`, 411 without a stated length, 413 past `document_bytes`."""
    kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind != OCTET_TYPE:
        raise RefusedError("unsupported_media_type")
    declared = request.headers.get("content-length", "")
    if not (declared.isascii() and declared.isdigit()):
        raise RefusedError("length_required")
    size = int(declared)
    if size > limits.document_bytes:
        raise RefusedError("file_too_large")
    return size


def _name(request: Request) -> str:
    """An upload's name from its header, percent-decoded and checked (the module's docstring);
    400 at `name` otherwise."""
    raw = request.headers.get(DOCUMENT_NAME_HEADER)
    try:
        if raw is None or not raw.isascii():
            raise ValueError
        decoded = unquote(raw, encoding="utf-8", errors="strict")
    except ValueError:  # UnicodeDecodeError among them
        raise RefusedError("invalid_request", (_NO_NAME,)) from None
    try:
        name = UploadAsk.model_validate({"name": decoded}).name
    except ValidationError as error:
        raise RefusedError("invalid_request", problems(error)) from None
    stem, dot, extension = name.rpartition(".")
    if not dot or not stem or extension.lower() not in EXTENSIONS:
        raise RefusedError("invalid_request", (_NOT_TAKEN,))
    return name


async def _ticks(held: Lab) -> dict[str, int]:
    """How many saved agents tick each group, by its id."""
    counted: Counter[str] = Counter()
    for each in await held.store.agents():
        if each.definition is not None:
            counted.update({group.id for group in each.definition.document_groups})
    return dict(counted)


async def _view(held: Lab, group: str) -> GroupView:
    """The group just written, as its answer shows it; 404 when deleted meanwhile."""
    view = await held.knowledge.group(group, await _ticks(held))
    if view is None:
        raise RefusedError("not_found", message=NO_GROUP)
    return view
