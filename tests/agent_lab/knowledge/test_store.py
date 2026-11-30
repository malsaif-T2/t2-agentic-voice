"""The groups and documents the lab keeps (agent_lab/knowledge/store.py, store_rows.py,
originals.py; D-149), on a scratch folder alone: a group made, saved and deleted, its name unique
whatever its case; each id of its pattern; every cap counted before a byte is read, with two
reservations at once at the last free slot leaving one; what the agents' searches read held in
memory and read again after each write; a body cut short, or run past its length, leaving no
row and no file; each ticked group's state for a call; and the start's sweep. Every group,
document and text is made up for the test."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest
from agent_lab.definition_fields import GROUP_ID, LIMITS
from agent_lab.documents_shapes import DOCUMENT_ID, GroupAsk
from agent_lab.knowledge.originals import CutError
from agent_lab.knowledge.store_rows import KeptError
from agent_lab.knowledge.tool import Group

from tests.agent_lab.knowledge.store_support import (
    BAGS,
    CAFE,
    TEXT,
    Gated,
    body,
    files,
    opened,
    rows,
    uploaded,
)


def test_a_group_is_made_saved_and_deleted_and_held_in_memory(tmp_path: Path) -> None:
    async def run() -> None:
        store = await opened(tmp_path)
        try:
            group = await store.made(BAGS)
            assert re.fullmatch(GROUP_ID, group)
            assert store.groups() == {group: Group(BAGS.name, BAGS.description)}
            renamed = GroupAsk(name="Made-up luggage", description="Its bag rules, again.")
            assert await store.saved(group, renamed)
            assert store.groups()[group] == Group("Made-up luggage", "Its bag rules, again.")
            assert not await store.saved("grp-a1b2c3d4", renamed)  # none of that id
            view = await store.group(group, {group: 2})
            assert view is not None and (view.name, view.agents, view.chunks) == (
                "Made-up luggage",
                2,
                0,
            )
            assert await store.deleted(group) and not await store.deleted(group)
            assert store.groups() == {} and await store.group(group, {}) is None
        finally:
            await store.close()

    asyncio.run(run())


def test_a_groups_name_is_unique_whatever_its_case(tmp_path: Path) -> None:
    async def run() -> None:
        store = await opened(tmp_path)
        try:
            first, other = await store.made(BAGS), await store.made(CAFE)
            for taken in (BAGS.name, BAGS.name.upper()):
                with pytest.raises(KeptError) as refused:
                    await store.made(GroupAsk(name=taken, description="Another."))
                assert refused.value.code == "group_name_taken"
            with pytest.raises(KeptError):
                await store.saved(other, GroupAsk(name=BAGS.name.lower(), description="x"))
            assert await store.saved(first, GroupAsk(name=BAGS.name.upper(), description="x"))
        finally:
            await store.close()

    asyncio.run(run())


def test_each_cap_is_counted_before_a_byte_is_read(tmp_path: Path) -> None:
    limits = LIMITS.model_copy(
        update={"groups": 2, "group_documents": 2, "originals_bytes": 3 * len(TEXT)}
    )

    async def run() -> None:
        store = await opened(tmp_path, limits=limits)
        try:
            group, other = await store.made(BAGS), await store.made(CAFE)
            with pytest.raises(KeptError) as refused:
                await store.made(GroupAsk(name="A third", description="Past the cap."))
            assert refused.value.code == "groups_full"
            await uploaded(store, group, "made-up-1.md")
            await uploaded(store, group, "made-up-2.md")
            for name, code in (("made-up-1.MD", "document_name_taken"), ("x.md", "group_full")):
                with pytest.raises(KeptError) as refused:
                    await store.reserved(group, name, len(TEXT))
                assert refused.value.code == code
            with pytest.raises(KeptError) as refused:
                await store.reserved(other, "made-up-3.md", len(TEXT) + 1)
            assert refused.value.code == "storage_full"
            assert await store.reserved("grp-a1b2c3d4", "made-up.md", 1) is None
        finally:
            await store.close()

    asyncio.run(run())


def test_a_group_past_its_cap_on_chunks_takes_no_upload(tmp_path: Path) -> None:
    limits = LIMITS.model_copy(update={"group_chunks": 1})

    async def run() -> None:
        store = await opened(tmp_path, limits=limits)
        try:
            group = await store.made(BAGS)
            await uploaded(store, group, "made-up-1.md")
            await store.jobs.idle()
            with pytest.raises(KeptError) as refused:
                await store.reserved(group, "made-up-2.md", len(TEXT))
            assert refused.value.code == "group_full"
        finally:
            await store.close()

    asyncio.run(run())


def test_two_reservations_at_once_at_the_last_free_slot_leave_one(tmp_path: Path) -> None:
    limits = LIMITS.model_copy(update={"group_documents": 3})

    async def run() -> None:
        store = await opened(tmp_path, limits=limits)
        try:
            group = await store.made(BAGS)
            await uploaded(store, group, "made-up-1.md")
            await uploaded(store, group, "made-up-2.md")
            both = await asyncio.gather(
                store.reserved(group, "made-up-a.md", len(TEXT)),
                store.reserved(group, "made-up-b.md", len(TEXT)),
                return_exceptions=True,
            )
            kept = [each for each in both if isinstance(each, str)]
            refused = [each for each in both if isinstance(each, KeptError)]
            assert len(kept) == 1 and [each.code for each in refused] == ["group_full"]
            assert re.fullmatch(DOCUMENT_ID, kept[0])
        finally:
            await store.close()
        assert len(rows(tmp_path)) == 3

    asyncio.run(run())


@pytest.mark.parametrize("given", [TEXT[:-3], TEXT + b"past"])
def test_a_body_not_of_its_length_leaves_no_row_and_no_file(tmp_path: Path, given: bytes) -> None:
    async def run() -> None:
        store = await opened(tmp_path)
        try:
            group = await store.made(BAGS)
            document = await store.reserved(group, "made-up.md", len(TEXT))
            assert document is not None and rows(tmp_path)[0][1] == "uploading"
            with pytest.raises(CutError):
                await store.uploaded(group, document, body(given), len(TEXT))
            assert store.documents() == {}
        finally:
            await store.close()
        assert rows(tmp_path) == [] and files(tmp_path) == []

    asyncio.run(run())


def test_a_document_deleted_while_it_uploads_is_not_kept(tmp_path: Path) -> None:
    async def run() -> None:
        store = await opened(tmp_path)
        try:
            group = await store.made(BAGS)
            document = await store.reserved(group, "made-up.md", len(TEXT))
            assert document is not None and store.documents() == {document: "made-up.md"}
            assert await store.removed(group, document)
            assert not await store.uploaded(group, document, body(TEXT), len(TEXT))
        finally:
            await store.close()
        assert rows(tmp_path) == [] and files(tmp_path) == []

    asyncio.run(run())


def test_each_ticked_groups_state_for_a_call(tmp_path: Path) -> None:
    gated = Gated()

    async def run() -> None:
        store = await opened(tmp_path, parser=gated)
        try:
            ready, indexing, empty = [await store.made(ask) for ask in _asks(3)]
            await uploaded(store, ready, "made-up.md")
            gated.release.set()
            await store.jobs.idle()
            gated.release.clear()
            await uploaded(store, indexing, "made-up.md")
            ids = [ready, indexing, empty, "grp-gone0001"]
            assert await store.states(ids) == {
                ready: "ready",
                indexing: "indexing",
                empty: "empty",
                "grp-gone0001": "missing",
            }
            gated.release.set()
            await store.jobs.idle()
            assert (await store.states([indexing]))[indexing] == "ready"
        finally:
            await store.close()

    asyncio.run(run())


def test_the_start_sweeps_what_a_stop_left(tmp_path: Path) -> None:
    async def run() -> None:
        store = await opened(tmp_path)
        group = await store.made(BAGS)
        kept = await uploaded(store, group, "made-up.md")
        await store.jobs.idle()
        left = await store.reserved(group, "left-uploading.md", 10)
        await store.close()
        folder = tmp_path / "documents"
        (folder / group / f"{left}.part").write_bytes(b"cut")
        (folder / group / "doc-zzzzzzzz").write_bytes(b"no row names it")
        (folder / "grp-zzzzzzzz").mkdir()
        (folder / "notes.txt").write_bytes(b"not ours: left as it is")
        store = await opened(tmp_path)
        try:
            assert store.documents() == {kept: "made-up.md"}
            assert [row[0] for row in rows(tmp_path)] == [kept]
            assert files(tmp_path) == [
                f"documents/{group}",
                f"documents/{group}/{kept}",
                "documents/notes.txt",
            ]
        finally:
            await store.close()

    asyncio.run(run())


def _asks(n: int) -> list[GroupAsk]:
    return [GroupAsk(name=f"Made-up group {at}", description="Made up.") for at in range(n)]
