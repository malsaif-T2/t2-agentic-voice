"""What Agent Lab's document routes (documents_routes.py; plan 013, D-149) take and answer, laid
down before either so that the routes and the page that calls them build on one shape
(docs/plans/README.md, "Parallel tracks"). Each answer is its model dumped
(`model_dump(mode="json")`), so a page test's fake answers as the routes do.

- **A group** (`GroupView`): its `id` (definition_fields.py's `GROUP_ID`, `grp-` and 8 lowercase
  letters or digits), its `name` (1 to 60 characters, one line, unique in the lab whatever its
  case), its `description` of what it holds (1 to 400, which the model reads), how many saved
  agents tick it (`agents`, which the page's question before a delete names), its chunks counted
  against its cap (`chunks`), and its `documents`, in the order added. Groups are shared as agents
  are: everyone sees, edits and deletes every one (TD-170).
- **A document** (`DocumentView`): its `id` (`DOCUMENT_ID`, `doc-` and 8), its `name` as uploaded,
  a display string alone that never reaches a path (its original is kept by its id), its `type`
  (knowledge/parsed.py's `Format`; None until it is read), its `size` in bytes, its `status`
  (`DocumentStatus`: `uploading`, `reading`, `indexing`, `ready` or `failed`), `why`, our words
  for a failed one (None otherwise), the pages whose Arabic reads reversed (`reversed_pages`,
  flagged on the page, the text indexed as it came) and when it was added (`added_at`, ISO 8601
  in UTC, as a saved agent's time).
- **The routes**, each answering JSON in answers.py's one error shape, never cached:
  - `GET /api/groups` -> `GroupsAnswer`: every group with its documents, the counts against
    the caps (the groups against `groups`, each group's documents and `chunks` against its own,
    `originals_bytes` against `originals_bytes`), and `keywords_alone`, a whole sentence in
    our words saying the search runs on keywords alone and why (no embedder set, T2's
    service's base unset, the local model not loaded), which the page shows as it is, None
    while it runs dense;
  - `POST /api/groups` (`GroupAsk`) -> 201 `GroupView`; 400 with its problems, 409
    `group_name_taken`, 409 `groups_full`;
  - `PUT /api/groups/{id}` (`GroupAsk`) -> 200 `GroupView`, the last save kept (no revision);
    400, 404, 409 `group_name_taken`;
  - `DELETE /api/groups/{id}` -> 204, its documents, chunks, vectors and originals with it; 404;
  - `POST /api/groups/{id}/documents`: the file as the raw body, sent as
    `application/octet-stream` (answers.py's `OCTET_TYPE`) with its length stated, its name in
    the `X-Document-Name` header (`DOCUMENT_NAME_HEADER`), percent-encoded UTF-8, never in the
    address, read as `UploadAsk` -> 202 `UploadAnswer`, its id and status (`reading`, queued to
    be read); 415 before a byte is read, 411 `length_required`, 413 `file_too_large`, 400 for a
    name refused (at `name`: not percent-encoded UTF-8, not a base name, or not of a type
    knowledge/parse.py reads), 404, 409 `document_name_taken`, `group_full` or
    `storage_full`, and 400 when the body ends short of its stated length or runs past it;
  - `DELETE /api/groups/{id}/documents/{doc}` -> 204; 404.
  An id is matched against its pattern before any lookup (404 otherwise), and every route
  answers 503 `not_started` until the lifespan has opened the store.
- **A document's name** (`UploadAsk`): the file's base name alone, 1 to 120 characters on one
  line, with no control character, no character that turns the text's direction (a bidi override
  can show `cod.exe` as `exe.doc`), and no `/`, `\\` or `:`; unique in its group (the store's).
- **A ticked group's state for a call** (`GroupState`): what the prepare route reports for each
  group an agent ticks, as its answer's `groups` (`{<group id>: <state>}`) beside its MCP
  servers' `servers`: `ready`, `indexing`, `empty` or `missing`. A group still indexing never
  refuses a call.
- **A search on the watch** (watch.py, web/watch.js): a finished line of `search_documents`
  carries `titles` beside its cut `result`, the passages' titles in rank order, each whole (a
  list, empty when nothing came back); no other tool's line carries it.
- **The caps** (the owner's of 2026-11-30), definition_fields.py's `Limits`, which
  `GET /api/defaults` serves: 10 MB a file (`document_bytes`), a PDF of at most 300 pages
  (`pdf_pages`, parse_pdf.py's `PAGES_CAP`), 50 documents (`group_documents`) and 2,000 chunks
  (`group_chunks`) a group, 30 groups (`groups`) and 1 GB of originals in all
  (`originals_bytes`); a group's name 1 to 60 characters and its description 1 to 400, a
  document's name 1 to 120.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from agent_lab.definition_fields import (
    GROUP_ID,
    LIMITS,
    FieldError,
    Strict,
    one_line,
    says_something,
)
from agent_lab.knowledge.parsed import Format

__all__ = [
    "DOCUMENT_ID",
    "DOCUMENT_NAME_HEADER",
    "DocumentStatus",
    "DocumentView",
    "GroupAsk",
    "GroupState",
    "GroupView",
    "GroupsAnswer",
    "UploadAnswer",
    "UploadAsk",
    "base_name",
]

# A document's id in the lab's store, and the header an upload names its file in.
DOCUMENT_ID: Final = r"^doc-[a-z0-9]{8}$"
DOCUMENT_NAME_HEADER: Final = "X-Document-Name"
# Where a document is: written to disk, read by its parser, embedded and indexed, searchable, or
# refused with why.
DocumentStatus = Literal["uploading", "reading", "indexing", "ready", "failed"]
# A ticked group's state, as the prepare route reports it.
GroupState = Literal["ready", "indexing", "empty", "missing"]
# The characters that turn text's direction (the Arabic letter mark, the marks, embeddings,
# overrides and isolates), which no document's name holds, and those a path is parted by.
_BIDI: Final = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_PARTED: Final = frozenset("/\\:")


def base_name(value: str) -> str:
    """`value` when it is a file's base name alone (the module's docstring)."""
    one_line(value)
    if not _BIDI.isdisjoint(value):
        raise FieldError("A name with no character that turns the text's direction.")
    if not _PARTED.isdisjoint(value):
        raise FieldError("The file's name alone, with no /, \\ or :.")
    return value


class GroupAsk(Strict):
    """`POST /api/groups`' and `PUT /api/groups/{id}`'s body: a group's name and what it
    holds."""

    name: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.group_name_characters),
        AfterValidator(one_line),
    ]
    description: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.group_description_characters),
        AfterValidator(says_something),
    ]


class UploadAsk(Strict):
    """An upload's name, from its `X-Document-Name` header once percent-decoded."""

    name: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.document_name_characters),
        AfterValidator(base_name),
    ]


class _View(BaseModel):
    """The base of each answer: frozen, extra fields refused."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class DocumentView(_View):
    """A document as the routes show it (the module's docstring)."""

    id: str = Field(pattern=DOCUMENT_ID)
    name: str
    type: Format | None = None
    size: int = Field(ge=0)
    status: DocumentStatus
    why: str | None = None
    reversed_pages: tuple[int, ...] = ()
    added_at: str


class GroupView(_View):
    """A group as the routes show it, with its documents (the module's docstring)."""

    id: str = Field(pattern=GROUP_ID)
    name: str
    description: str
    agents: int = Field(default=0, ge=0)
    chunks: int = Field(default=0, ge=0)
    documents: tuple[DocumentView, ...] = ()


class GroupsAnswer(_View):
    """`GET /api/groups`' answer: every group, the originals' bytes in all, and why the search
    runs on keywords alone, when it does (the module's docstring)."""

    groups: tuple[GroupView, ...] = ()
    originals_bytes: int = Field(default=0, ge=0)
    keywords_alone: str | None = None


class UploadAnswer(_View):
    """An upload's 202 answer: the new document's id and its status."""

    id: str = Field(pattern=DOCUMENT_ID)
    status: DocumentStatus
