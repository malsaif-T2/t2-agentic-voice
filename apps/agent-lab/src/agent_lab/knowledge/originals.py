"""The originals of the documents the lab keeps (D-149): each file under
`<storage.var_dir>/agent-lab/documents/<group id>/<document id>` (`FOLDER`), named by its ids
alone, each matched against its pattern before a path is made of it, so an uploaded name never
reaches a path. Every operation runs off the loop.

- **An upload** (`written`) streams the body to `<document id>.part`, made new (its owner's alone
  where the system allows), never held whole, and renames it once it holds the stated size; a
  body that ends short of it, or runs past it, is `CutError`, and its part removed whatever went
  wrong, with its group's folder once empty.
- **A removal** (`removed`) takes the file and, once its folder holds no other, the group's
  folder; one the system will not let go of yet (Windows refuses to remove a file held open)
  is left, and removed by the next start's sweep.
- **The sweep** (`swept`, at the start): every part, and every file or folder of ours (by its
  pattern) that no kept document or group names, removed; anything else left as it is.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
from collections.abc import AsyncIterator, Mapping, Set
from pathlib import Path
from typing import BinaryIO, Final

from t2_agentic_voice import get_logger

from agent_lab.definition_fields import GROUP_ID
from agent_lab.documents_shapes import DOCUMENT_ID

__all__ = ["FOLDER", "PART", "CutError", "Originals"]

FOLDER: Final = "documents"
PART: Final = ".part"

log = get_logger(__name__)


class CutError(Exception):
    """An upload's body that was not its stated size."""


class Originals:
    """The originals under `folder`'s `FOLDER` (the module's docstring)."""

    def __init__(self, folder: Path) -> None:
        self.root = folder / FOLDER

    def path(self, group: str, document: str) -> Path:
        """Where the original of `document` of `group` is kept; a ValueError for an id outside
        its pattern."""
        if not re.fullmatch(GROUP_ID, group) or not re.fullmatch(DOCUMENT_ID, document):
            raise ValueError("an id outside its pattern")
        return self.root / group / document

    async def written(
        self, group: str, document: str, body: AsyncIterator[bytes], size: int
    ) -> None:
        """`body`, of `size` bytes, kept as the original of `document` (the module's
        docstring)."""
        kept = self.path(group, document)
        part = kept.with_name(kept.name + PART)
        handle = await asyncio.to_thread(_made, part)
        try:
            held = 0
            try:
                async for piece in body:
                    held += len(piece)
                    if held > size:
                        raise CutError
                    await asyncio.to_thread(handle.write, piece)
            finally:
                await asyncio.to_thread(handle.close)
            if held != size:
                raise CutError
            await asyncio.to_thread(part.replace, kept)
        except BaseException:
            await asyncio.to_thread(_unlinked, part)
            await asyncio.to_thread(_emptied, part.parent)
            raise

    async def read(self, group: str, document: str) -> bytes:
        """The original's bytes; an OSError when it cannot be read."""
        return await asyncio.to_thread(self.path(group, document).read_bytes)

    async def removed(self, group: str, document: str) -> None:
        """The original removed, and its group's folder once empty (the module's docstring)."""
        kept = self.path(group, document)
        await asyncio.to_thread(_unlinked, kept)
        await asyncio.to_thread(_emptied, kept.parent)

    async def swept(self, kept: Mapping[str, Set[str]]) -> int:
        """Every part and every file or folder of ours that `kept` (each group's documents, by
        the group's id) does not name, removed; how many were."""
        return await asyncio.to_thread(self._swept, kept)

    def _swept(self, kept: Mapping[str, Set[str]]) -> int:
        removed = 0
        if not self.root.is_dir():
            return 0
        for folder in self.root.iterdir():
            if not folder.is_dir() or not re.fullmatch(GROUP_ID, folder.name):
                continue
            documents = kept.get(folder.name, frozenset())
            for file in folder.iterdir():
                name = file.name.removesuffix(PART)
                ours = file.is_file() and re.fullmatch(DOCUMENT_ID, name)
                if ours and (file.name.endswith(PART) or name not in documents):
                    removed += _unlinked(file)
            _emptied(folder)
        if removed:
            log.info("documents_originals_swept", files=removed)
        return removed


def _made(path: Path) -> BinaryIO:
    """A new file at `path`, open to write, its owner's alone where the system allows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    return os.fdopen(os.open(path, flags, 0o600), "wb")


def _unlinked(path: Path) -> int:
    """`path` removed: 1, or 0 when it is not there or the system will not let it go yet."""
    try:
        path.unlink()
    except FileNotFoundError:
        return 0
    except OSError as error:  # held open: the next start's sweep removes it
        log.info("documents_original_kept_for_now", kind=type(error).__name__)
        return 0
    return 1


def _emptied(folder: Path) -> None:
    """`folder` removed when it holds nothing."""
    with contextlib.suppress(OSError):  # not empty, or already gone
        folder.rmdir()
