"""How Agent Lab's own routes (routes.py) read a body and refuse a request (D-142), as the flight
app's write route and the library's choices route do:

- **A body** is JSON alone: a request not sent as `application/json` is 415 before a byte of it
  is read, so no plain form from another site posts one; it is read up to its route's cap, 413 as
  soon as it passes it, by its stated length or as it streams, so it is refused before it is
  parsed; and a body that is not JSON is 400 (`read_json`). One route takes a second kind (plan
  013): a document's upload (documents_routes.py) is its file's bytes alone, sent as
  `application/octet-stream` (`OCTET_TYPE`), which no plain form from another site sends either,
  its name in a header (documents_shapes.py's `DOCUMENT_NAME_HEADER`): 415 before a byte is read
  for any other type, 411 `length_required` without a stated length, and 413 `file_too_large`
  past its cap.
- **One error shape** (GP-19): every refusal and failure answers `ErrorBody`, `{code, message,
  reference, problems}`: a `code` from `CODES`, our `message` for it, safe to show, which never
  holds a value the request sent; a `reference` made for it, random, which its log line carries,
  so a report leads to its line; and the `problems` by field (check.py's `FieldProblem`), empty
  unless the refusal names fields. A route raises `RefusedError`; `answered` turns it into its
  answer, and any other exception into a 500 logged by its kind alone.
- Every answer is JSON, never cached (`NO_STORE`).
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Awaitable, Callable, Sequence
from typing import Final, Literal

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from t2_agentic_voice import get_logger

from agent_lab.check import FieldProblem
from agent_lab.definition_fields import LIMITS

__all__ = [
    "CODES",
    "JSON_TYPE",
    "NOT_JSON",
    "NO_STORE",
    "OCTET_TYPE",
    "Code",
    "ErrorBody",
    "RefusedError",
    "answered",
    "json_answer",
    "read_json",
]

JSON_TYPE: Final = "application/json"
OCTET_TYPE: Final = "application/octet-stream"
NO_STORE: Final = {"Cache-Control": "no-store"}
NOT_JSON: Final = FieldProblem(path="", message="Not JSON.")
# Why a request was refused, by its code: its status and our words for it.
Code = Literal[
    "invalid_request",
    "not_found",
    "edited_meanwhile",
    "full",
    "newer",
    "needs_fix",
    "built_in",
    "not_built_in",
    "watched",
    "group_name_taken",
    "document_name_taken",
    "group_full",
    "groups_full",
    "storage_full",
    "too_large",
    "file_too_large",
    "length_required",
    "unsupported_media_type",
    "not_started",
    "voice_unavailable",
    "internal_error",
]
CODES: Final[dict[Code, tuple[int, str]]] = {
    "invalid_request": (400, "Not done: fix each problem at its field, then try again."),
    "not_found": (404, "There is no such agent: it may have been deleted."),
    "edited_meanwhile": (
        409,
        "Someone saved this agent since you opened it: reload it to see their changes, then "
        "make yours again.",
    ),
    "full": (409, "Agent Lab holds as many agents as it can: delete one to save another."),
    "newer": (409, "A newer Agent Lab saved this agent, so this one leaves it as it is."),
    "needs_fix": (
        409,
        "This agent needs a fix before it can be called: open it, fix what is marked and save it.",
    ),
    "built_in": (
        409,
        "This agent is built into Agent Lab: only its voice is picked; it is never edited, "
        "exported or deleted.",
    ),
    "not_built_in": (
        409,
        "A saved agent's voice is saved with it: pick it under Options, then Save.",
    ),
    "watched": (409, "Another page follows this call."),
    "group_name_taken": (409, "A group of this name is in Agent Lab: pick another name."),
    "document_name_taken": (409, "A document of this name is in the group: delete it first."),
    "group_full": (
        409,
        f"This group holds as many documents as it can ({LIMITS.group_documents} documents, "
        f"or {LIMITS.group_chunks:,} passages): delete one to upload another.",
    ),
    "groups_full": (
        409,
        f"Agent Lab holds as many groups as it can ({LIMITS.groups}): delete one to make another.",
    ),
    "storage_full": (
        409,
        f"Agent Lab's documents fill the {LIMITS.originals_bytes // 1024**3} GB kept for them: "
        "delete some to upload another.",
    ),
    "too_large": (413, "The request's body is too large."),
    "file_too_large": (
        413,
        f"The file is past {LIMITS.document_bytes // 1024**2} MB, the most a document may be: "
        "upload a smaller one.",
    ),
    "length_required": (411, "The upload did not state its length: upload the file again."),
    "unsupported_media_type": (
        415,
        "The request's body is sent as application/json, a document's as application/octet-stream.",
    ),
    "not_started": (503, "Agent Lab is still starting: try again in a moment."),
    "voice_unavailable": (
        503,
        "That voice could not get the agent ready just now: try again, or pick another voice.",
    ),
    "internal_error": (500, "Something went wrong on the server: try again."),
}

log = get_logger(__name__)


class ErrorBody(BaseModel):
    """Every refusal's and failure's answer (the module's docstring)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: Code
    message: str = Field(min_length=1)
    reference: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")
    problems: tuple[FieldProblem, ...] = ()


class RefusedError(Exception):
    """A request refused: its `code`, the `problems` by field it names, and, when given, a
    `message` of the route's own in place of the code's."""

    def __init__(
        self, code: Code, problems: Sequence[FieldProblem] = (), message: str | None = None
    ) -> None:
        super().__init__(code)
        self.code, self.problems = code, tuple(problems)
        self.message = CODES[code][1] if message is None else message


def answered(
    route: Callable[[Request], Awaitable[Response]],
) -> Callable[[Request], Awaitable[Response]]:
    """`route`, its refusals and failures answered in the one error shape (the module's
    docstring)."""

    async def endpoint(request: Request) -> Response:
        try:
            return await route(request)
        except RefusedError as refused:
            return _refusal(refused)
        except Exception as error:  # a crash still answers the one shape, logged by its kind
            reference = secrets.token_urlsafe(12)
            log.error("lab_route_failed", kind=type(error).__name__, reference=reference)
            return _refusal(RefusedError("internal_error"), reference)

    return endpoint


def json_answer(body: object, status: int = 200) -> JSONResponse:
    """`body` as a JSON answer, never cached."""
    return JSONResponse(body, status_code=status, headers=NO_STORE)


async def read_json(request: Request, limit: int) -> object:
    """The request's body, decoded: 415, 413 or 400 refused (the module's docstring)."""
    kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind != JSON_TYPE:
        raise RefusedError("unsupported_media_type")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise RefusedError("too_large")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise RefusedError("too_large")
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise RefusedError("invalid_request", (NOT_JSON,)) from None


def _refusal(refused: RefusedError, reference: str | None = None) -> JSONResponse:
    """`refused` in the one error shape, its code logged with its reference."""
    status, _ = CODES[refused.code]
    if reference is None:
        reference = secrets.token_urlsafe(12)
        log.info("lab_request_refused", code=refused.code, reference=reference)
    body = ErrorBody(
        code=refused.code,
        message=refused.message,
        reference=reference,
        problems=refused.problems,
    )
    return json_answer(body.model_dump(mode="json"), status)
