"""The documents' embedder as the lab runs it (agent_lab/knowledge/embedding.py; D-149), by its
setting, with no model loaded and nothing sent: `none` keywords alone; `t2` with no base
keywords alone, with one T2's embedder; `local` loaded in the background from the model's folder
under the lab's own, keywords alone until it is and when its files are missing (the real check,
which refuses before anything is loaded), naming the file and what to run, never a path; and
whether a call is live, from each call's start and end."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import pytest
from agent_lab.knowledge.embed import MODEL_FOLDER, Embedder, FakeEmbedder
from agent_lab.knowledge.embed_t2 import T2Embedder
from agent_lab.knowledge.embedding import Embedding, LiveCalls
from agent_lab.settings import AppSettings
from t2_agentic_voice.events import CallEnded, CallReport, CallStarted

from tests.leaks import holding, shown

BASE: Final = "https://embed.example.test/v1"
AT: Final = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)


def _app(**given: object) -> AppSettings:
    return AppSettings.model_validate(given)


def test_none_and_t2_with_no_base_search_by_keywords_alone() -> None:
    async def run() -> None:
        for setting, said in (
            (_app(embedder="none"), "AGENT_LAB_EMBEDDER is none"),
            (_app(embedder="t2"), "EMBEDDING_BASE_URL"),
        ):
            held = Embedding.started(setting, Path("made-up"))
            assert held.current() is None and held.name == "none"
            assert said in (held.keywords_alone() or "")
            assert held.up == (setting.embedder == "none")
            assert held.mode == ("keywords" if setting.embedder == "none" else "dense")
            await held.settled()
            await held.aclose()

    asyncio.run(run())


def test_t2_with_its_base_runs_dense_on_t2s_embedder() -> None:
    async def run() -> None:
        held = Embedding.started(_app(embedding_base_url=BASE), Path("made-up"))
        try:
            assert isinstance(held.current(), T2Embedder)
            assert (held.name, held.up, held.mode, held.keywords_alone()) == (
                "t2",
                True,
                "dense",
                None,
            )
        finally:
            await held.aclose()

    asyncio.run(run())


def test_t2s_indexing_is_told_whether_a_call_is_live() -> None:
    live = LiveCalls()

    async def run() -> None:
        held = Embedding.started(_app(embedding_base_url=BASE), Path("made-up"), live=live)
        try:
            embedder = held.current()
            assert isinstance(embedder, T2Embedder) and embedder._live is live
        finally:
            await held.aclose()

    asyncio.run(run())


def test_local_is_loaded_in_the_background_from_the_labs_models_folder(tmp_path: Path) -> None:
    asked: list[tuple[Path, bool]] = []
    gate = asyncio.Event

    async def run() -> None:
        release = gate()

        async def load(folder: Path, live: object) -> Embedder:
            asked.append((folder, callable(live)))
            await release.wait()
            return FakeEmbedder(name="local", dimension=4)

        held = Embedding.started(_app(embedder="local"), tmp_path, load=load)
        await asyncio.sleep(0)
        loading = (held.current(), held.up, held.keywords_alone() or "")
        assert loading[:2] == (None, False) and "until the local model is loaded" in loading[2]
        release.set()
        await held.settled()
        assert (held.name, held.up, held.keywords_alone()) == ("local", True, None)
        await held.aclose()

    asyncio.run(run())
    assert asked == [(tmp_path / MODEL_FOLDER, True)]


def test_local_with_its_files_missing_searches_by_keywords_alone_saying_why(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    async def run() -> Embedding:
        held = Embedding.started(_app(embedder="local"), tmp_path)
        await held.settled()
        await held.aclose()
        return held

    held = asyncio.run(run())
    said = held.keywords_alone() or ""
    assert held.current() is None and not held.up and held.name == "none"
    assert "model.onnx" in said and "HOSTING.md" in said
    assert holding(str(tmp_path), shown(caplog=caplog) | {"said": said}) == []


def test_a_load_that_fails_otherwise_searches_by_keywords_alone(tmp_path: Path) -> None:
    async def run() -> Embedding:
        async def load(folder: Path, live: object) -> Embedder:
            raise MemoryError

        held = Embedding.started(_app(embedder="local"), tmp_path, load=load)
        await held.settled()
        await held.aclose()
        return held

    held = asyncio.run(run())
    assert held.current() is None and "it could not load" in (held.keywords_alone() or "")


def test_a_load_stopped_as_the_lab_stops_leaves_keywords_alone(tmp_path: Path) -> None:
    async def run() -> Embedding:
        async def load(folder: Path, live: object) -> Embedder:
            await asyncio.Event().wait()
            raise AssertionError("never")

        held = Embedding.started(_app(embedder="local"), tmp_path, load=load)
        await held.aclose()
        return held

    held = asyncio.run(run())
    assert held.current() is None and "stopped" in (held.keywords_alone() or "")


def test_a_call_is_live_from_its_start_to_its_end() -> None:
    live = LiveCalls()
    report = CallReport(call_id="c-1", agent="lab", started_at=AT, ended_at=AT, ended_by="hangup")

    async def run() -> list[bool]:
        seen = [live()]
        await live.observed(CallStarted(call_id="c-1", at=AT))
        seen.append(live())
        await live.observed(CallEnded(call_id="c-1", at=AT, report=report))
        seen.append(live())
        return seen

    assert asyncio.run(run()) == [False, True, False]
