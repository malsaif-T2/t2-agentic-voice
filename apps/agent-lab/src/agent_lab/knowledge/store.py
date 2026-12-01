"""The groups and documents Agent Lab keeps (plan 013, D-149): what the lifespan opens between the
saved agents and the registry (`lab_knowledge`), which the document routes (documents_routes.py)
read on routes.py's `Lab`, as its `knowledge`, and the agents' searches through `searches`.

- **Kept** in `knowledge.sqlite3` beside `agents.sqlite3`, through the index's file and its one
  write connection (index_file.py: its tables; store_rows.py: their rows), each operation off
  the loop; the originals by their ids under `<storage.var_dir>/agent-lab/documents/`
  (originals.py). Groups are shared as agents are: everyone sees, edits and deletes every group
  (TD-170).
- **Held in memory** (base.py's `Held`): each group's name and description and each document's
  name, read again after every write, so an agent is built with no IO (`searches`, base.py's
  `IndexDocuments` on the embedder the lab runs: dense with one set, keywords alone with
  `none`).
- **At the start** (`open`): a document left `uploading` by a stop removed, its part too; the
  index's rows of a document no longer kept removed; every original no document names swept;
  then the indexing resumed (jobs.py).
- **A delete** removes the rows at once, then the index's rows, then the originals once the
  worker lets go of them (any left removed at the next start); a document being indexed is
  dropped when its work would be written (jobs.py), and a running call's search leaves a group
  no longer held out (base.py).
- **An original** is served as it was uploaded (`original`, documents_routes.py), once whole.
- **The prepare route** reads each ticked group's state (`states`) and warms the search
  (`warm`): the embedder's query connection opened and the groups' vectors held.
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Mapping, Sequence
from pathlib import Path

from t2_agentic_voice import get_logger

from agent_lab.definition_fields import LIMITS, Limits
from agent_lab.documents_shapes import GroupAsk, GroupsAnswer, GroupState, GroupView
from agent_lab.knowledge.base import IndexDocuments
from agent_lab.knowledge.embedding import Embedding, Loader
from agent_lab.knowledge.index import KnowledgeIndex
from agent_lab.knowledge.index_file import in_transaction
from agent_lab.knowledge.jobs import Jobs, resumed
from agent_lab.knowledge.normalize import for_keywords
from agent_lab.knowledge.originals import Originals
from agent_lab.knowledge.parse_child import Parser, in_child
from agent_lab.knowledge.store_rows import (
    IN_PROGRESS,
    DocumentRow,
    GroupRow,
    document_deleted,
    document_reserved,
    document_rows,
    group_deleted,
    group_made,
    group_rows,
    group_saved,
    status_set,
)
from agent_lab.knowledge.tool import Group
from agent_lab.settings import Settings

__all__ = ["KnowledgeMaker", "KnowledgeStore", "lab_knowledge"]

# What opens the lab's knowledge store on its settings.
KnowledgeMaker = Callable[[Settings], Awaitable["KnowledgeStore"]]

log = get_logger(__name__)


class KnowledgeStore:
    """The groups and documents the lab keeps (the module's docstring); made by `open`."""

    def __init__(
        self,
        index: KnowledgeIndex,
        originals: Originals,
        embedding: Embedding,
        parser: Parser,
        limits: Limits,
    ) -> None:
        self.index, self.embedding, self.limits = index, embedding, limits
        self._originals = originals
        self.jobs = Jobs(index, originals, embedding, parser, limits)
        self._groups: dict[str, Group] = {}
        self._names: dict[str, str] = {}
        self.searches = IndexDocuments(index, self, embedder=embedding.current, mode=embedding.mode)

    @classmethod
    async def open(
        cls, folder: Path, *, embedding: Embedding, parser: Parser, limits: Limits = LIMITS
    ) -> KnowledgeStore:
        """The store in the lab's `folder` (the module's docstring); a ConfigurationError for a
        file a newer Agent Lab wrote, or one that is not a database."""
        index = await KnowledgeIndex.open(folder, normalizer=for_keywords)
        try:
            store = cls(index, Originals(folder), embedding, parser, limits)
            queued = await store._resumed()
        except BaseException:
            await index.close()
            raise
        store.jobs.start(queued)
        return store

    def groups(self) -> Mapping[str, Group]:
        """Every group kept, by id, from memory."""
        return self._groups

    def documents(self) -> Mapping[str, str]:
        """Each document's name shown, by id, from memory."""
        return self._names

    async def listed(self, ticks: Mapping[str, int]) -> GroupsAnswer:
        """Every group with its documents, `ticks` the saved agents that tick each, the
        originals' bytes and why the search runs on keywords alone, if it does."""
        groups, documents = await self.index.read(lambda c: (group_rows(c), document_rows(c)))
        views = tuple(_view(group, documents, ticks) for group in groups)
        return GroupsAnswer(
            groups=views,
            originals_bytes=sum(each.size for each in documents),
            keywords_alone=self.embedding.keywords_alone(),
        )

    async def group(self, group: str, ticks: Mapping[str, int]) -> GroupView | None:
        """The group of `group` with its documents; None when it is not kept."""
        rows = await self.index.read(
            lambda c: (group_rows(c), document_rows(c, "group_id = ?", group))
        )
        found = next((each for each in rows[0] if each.id == group), None)
        return None if found is None else _view(found, rows[1], ticks)

    async def made(self, ask: GroupAsk) -> str:
        """A new group of `ask`; its id. `KeptError` when its name is taken or the groups are
        at their cap."""
        made = await self._written(lambda c: group_made(c, ask.name, ask.description, self.limits))
        log.info("documents_group_made", group_id=made.id)
        return made.id

    async def saved(self, group: str, ask: GroupAsk) -> bool:
        """The group's name and description saved; whether it is kept. `KeptError` when
        another group holds the name."""
        return await self._written(lambda c: group_saved(c, group, ask.name, ask.description))

    async def deleted(self, group: str) -> bool:
        """The group deleted with its documents, their chunks, vectors and originals; whether it
        was kept."""
        documents = await self._written(lambda c: group_deleted(c, group))
        if documents is None:
            return False
        for each in documents:
            await self._dropped(group, each)
        log.info("documents_group_deleted", group_id=group, documents=len(documents))
        return True

    async def reserved(self, group: str, name: str, size: int) -> str | None:
        """A new document's row in `group`, of `size` bytes, before a byte of it is read; its
        id, None when the group is not kept. `KeptError` for a cap or a name taken."""
        return await self._written(lambda c: document_reserved(c, group, name, size, self.limits))

    async def uploaded(
        self, group: str, document: str, body: AsyncIterator[bytes], size: int
    ) -> bool:
        """`body` kept as the reserved document's original and the document queued to index;
        whether it is still kept. Its row removed, and its part, when the body is cut
        (originals.py's `CutError`) or anything else goes wrong."""
        try:
            await self._originals.written(group, document, body, size)
        except BaseException:
            await self._written(lambda c: document_deleted(c, group, document))
            raise
        if not await self.index.write(lambda c: status_set(c, document, "reading")):
            await self._originals.removed(group, document)  # deleted while it was uploaded
            return False
        log.info("document_uploaded", group_id=group, document_id=document, bytes=size)
        self.jobs.queued(document)
        return True

    async def removed(self, group: str, document: str) -> bool:
        """The document of `group` deleted with its chunks, vectors and original; whether it
        was kept."""
        if not await self._written(lambda c: document_deleted(c, group, document)):
            return False
        await self._dropped(group, document)
        return True

    async def original(self, group: str, document: str) -> tuple[DocumentRow, Path] | None:
        """The document of `group`'s row and where its original is kept, to be served; None when
        it is not kept, or its original is not whole yet (still uploading)."""
        found = await self.index.read(
            lambda c: document_rows(c, "id = ? AND group_id = ?", document, group)
        )
        if not found or found[0].status == "uploading":
            return None
        path = self._originals.path(group, document)
        return (found[0], path) if await asyncio.to_thread(path.is_file) else None

    async def states(self, ids: Sequence[str]) -> dict[str, GroupState]:
        """Each of `ids`' state for a call: `missing` when it is not kept, `indexing` while a
        document of it is on its way, `ready` with a document ready, else `empty`."""
        rows = await self.index.read(
            lambda c: c.execute("SELECT group_id, status FROM documents").fetchall()
        )
        statuses: dict[str, set[str]] = {}
        for group, status in rows:
            statuses.setdefault(group, set()).add(status)
        return {each: _state(each in self._groups, statuses.get(each, set())) for each in ids}

    async def warm(self, ids: Iterable[str]) -> None:
        """The search warmed for the groups of `ids` kept (the module's docstring); a failure
        logged by its kind alone."""
        embedder = self.embedding.current()
        held = [each for each in ids if each in self._groups]
        if embedder is None or not held:
            return
        try:
            await embedder.warm()
            await self.index.warm(held, embedder)
        except Exception as error:  # a warm-up never stops a call
            log.warning("documents_not_warmed", kind=type(error).__name__)

    async def close(self) -> None:
        """Stop the indexing, let go of the embedder and close the index."""
        await self.jobs.aclose()
        await self.embedding.aclose()
        await self.index.close()

    async def _written[T](self, work: Callable[[sqlite3.Connection], T]) -> T:
        """`work` on the write connection, then what is held in memory read again there."""
        done, (groups, names) = await self.index.write(lambda c: (work(c), _held(c)))
        self._groups, self._names = groups, names
        return done

    async def _dropped(self, group: str, document: str) -> None:
        """A deleted document's index rows and original removed."""
        await self.index.remove_document(document)
        await self._originals.removed(group, document)

    async def _resumed(self) -> list[str]:
        """The start's sweep (the module's docstring), then the documents to index again."""
        await self._written(lambda c: in_transaction(c, lambda: _swept_rows(c)))
        for entry in await self.index.entries():
            if entry.document not in self._names:
                await self.index.remove_document(entry.document)
        kept: dict[str, set[str]] = {group: set() for group in self._groups}
        for row in await self.index.read(document_rows):
            kept.setdefault(row.group, set()).add(row.id)
        await self._originals.swept(kept)
        return await self.index.write(resumed)


def lab_knowledge(
    *,
    live: Callable[[], bool] | None = None,
    parser: Parser | None = None,
    load: Loader | None = None,
    limits: Limits = LIMITS,
) -> KnowledgeMaker:
    """What opens the lab's knowledge store on its settings: in its folder, on the embedder its
    settings name (the local model's indexing told whether a call is `live`, and loaded by
    `load` when given), each document parsed by `parser` (in a child process when None)."""

    async def opened(settings: Settings) -> KnowledgeStore:
        folder = settings.voice.storage.var_dir
        given = {} if load is None else {"load": load}
        embedding = Embedding.started(settings.app, folder, live=live or (lambda: False), **given)
        try:
            return await KnowledgeStore.open(
                folder, embedding=embedding, parser=parser or in_child(), limits=limits
            )
        except BaseException:
            await embedding.aclose()
            raise

    return opened


def _swept_rows(c: sqlite3.Connection) -> int:
    """Every document left `uploading` removed; how many were."""
    return c.execute("DELETE FROM documents WHERE status = 'uploading'").rowcount


def _held(c: sqlite3.Connection) -> tuple[dict[str, Group], dict[str, str]]:
    """What is held in memory, read on the connection `c`."""
    groups = {row.id: Group(row.name, row.description) for row in group_rows(c)}
    names = dict(c.execute("SELECT id, name FROM documents").fetchall())
    return groups, names


def _view(group: GroupRow, documents: Sequence[DocumentRow], ticks: Mapping[str, int]) -> GroupView:
    held = [each for each in documents if each.group == group.id]
    return GroupView(
        id=group.id,
        name=group.name,
        description=group.description,
        agents=ticks.get(group.id, 0),
        chunks=sum(each.chunks for each in held),
        documents=tuple(each.view() for each in held),
    )


def _state(kept: bool, statuses: set[str]) -> GroupState:
    if not kept:
        return "missing"
    if statuses & IN_PROGRESS:
        return "indexing"
    return "ready" if "ready" in statuses else "empty"
