"""What the knowledge store's tests build on (agent_lab/knowledge/store.py, jobs.py; D-149), on a
scratch folder alone: the store opened on a made-up embedder (or none) and a parser of the
test's, a document's bytes as an upload's body, documents uploaded and indexed through the
store as the route does, parsers that parse in the test's process, wait until released or
refuse, an embedder whose indexing fails as a provider's would, and the store's rows as its file
holds them. Every group, document and text is made up for the test."""

from __future__ import annotations

import asyncio
import contextlib
import sqlite3
from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Any, Final

from agent_lab.definition_fields import LIMITS, Limits
from agent_lab.documents_shapes import GroupAsk
from agent_lab.knowledge.embed import Embedder, FakeEmbedder, Matrix
from agent_lab.knowledge.embedding import Embedding
from agent_lab.knowledge.index import INDEX_FILE
from agent_lab.knowledge.parse import ParsedDocument, parse
from agent_lab.knowledge.parse_child import Parser
from agent_lab.knowledge.store import KnowledgeMaker, KnowledgeStore
from agent_lab.settings import Settings
from t2_agentic_voice import ProviderError

BAGS: Final = GroupAsk(name="Made-up bags", description="The made-up airline's bag rules.")
CAFE: Final = GroupAsk(name="Made-up cafe", description="The made-up cafe's hours.")
TEXT: Final = b"# Fees\n\nA made-up bag costs 40 riyals at the desk.\n"
OTHER_TEXT: Final = b"# Hours\n\nThe made-up cafe opens at seven.\n"


async def in_process(data: bytes, extension: str) -> ParsedDocument:
    """A parse in the test's process, on a thread: no child."""
    return await asyncio.to_thread(parse, data, name=f"document.{extension}")


class Gated:
    """A parser that waits until `release` is set, then parses in the test's process; each
    extension it was given kept in `asked`, and `entered` set at each parse's start."""

    def __init__(self) -> None:
        self.release, self.entered = asyncio.Event(), asyncio.Event()
        self.asked: list[str] = []

    async def __call__(self, data: bytes, extension: str) -> ParsedDocument:
        self.asked.append(extension)
        self.entered.set()
        await self.release.wait()
        return await in_process(data, extension)


class Counted:
    """A parser that counts its parses, then parses in the test's process."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    async def __call__(self, data: bytes, extension: str) -> ParsedDocument:
        self.asked.append(extension)
        return await in_process(data, extension)


class FailingIndexing(FakeEmbedder):
    """A made-up embedder whose every passage's request fails as a provider's would."""

    async def documents(self, texts: Sequence[str]) -> Matrix:
        raise ProviderError("timeout", True, details={"step": "index", "error": "made-up"})


def embedding(embedder: Embedder | None = None) -> Embedding:
    """The lab's embedding on `embedder` (a made-up one of 4 dimensions by default)."""
    return Embedding("t2", embedder=FakeEmbedder(dimension=4) if embedder is None else embedder)


async def opened(
    folder: Path,
    *,
    embedder: Embedder | None = None,
    parser: Parser = in_process,
    limits: Limits = LIMITS,
    held: Embedding | None = None,
) -> KnowledgeStore:
    """The store in `folder` on `embedder` (or the embedding `held`) and `parser`."""
    given = embedding(embedder) if held is None else held
    return await KnowledgeStore.open(folder, embedding=given, parser=parser, limits=limits)


def maker(
    *, embedder: Embedder | None = None, parser: Parser = in_process, limits: Limits = LIMITS
) -> KnowledgeMaker:
    """What opens the store as the lifespan does, on the test's embedder and parser."""

    async def made(settings: Settings) -> KnowledgeStore:
        return await opened(
            settings.voice.storage.var_dir, embedder=embedder, parser=parser, limits=limits
        )

    return made


async def body(data: bytes, piece: int = 7) -> AsyncIterator[bytes]:
    """`data` as an upload's body, in pieces."""
    for start in range(0, len(data), piece):
        yield data[start : start + piece]


async def uploaded(store: KnowledgeStore, group: str, name: str, data: bytes = TEXT) -> str:
    """`data` uploaded as `name` into `group`, as the route does; its id."""
    document = await store.reserved(group, name, len(data))
    assert document is not None
    assert await store.uploaded(group, document, body(data), len(data))
    return document


def rows(folder: Path, query: str = "SELECT id, status, why FROM documents ORDER BY rowid") -> Any:
    """`query`'s rows of the store's file."""
    with contextlib.closing(sqlite3.connect(folder / INDEX_FILE)) as connection:
        return connection.execute(query).fetchall()


def files(folder: Path) -> list[str]:
    """Every file kept under the originals' folder, by its path from the lab's folder."""
    root = folder / "documents"
    if not root.exists():
        return []
    return sorted(str(path.relative_to(folder).as_posix()) for path in root.rglob("*"))
