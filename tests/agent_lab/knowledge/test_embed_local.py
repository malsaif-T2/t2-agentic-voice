"""The local embedder (agent_lab/knowledge/embed_local.py, D-149) over a fake session and a fake
tokenizer that record what they were given: each text stripped and given its side's prefix, the
model's ids (XLM-R's marks, a piece's id plus one, the unknown piece 3) cut at 512, a batch padded
with its mask; indexing in batches of 4, waiting after each as long as it took while a call is
live and not otherwise; a query run beside a batch, never queued behind it; a failure that names
no text; and the model's folder refused, with what to run and no path, when a file is missing
or its SHA-256 differs (a scratch folder of tiny files, never var/)."""

from __future__ import annotations

import asyncio
import hashlib
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from agent_lab.knowledge.embed import MODEL_FILE, MODEL_FILES, TOKENIZER_FILE, Embedder
from agent_lab.knowledge.embed_local import (
    DIMENSION,
    MAX_IDS,
    LocalEmbedder,
    check_folder,
    ids_of,
    load_local,
)
from t2_agentic_voice import ConfigurationError, ProviderError

from tests.leaks import holding, shown

PLANTED = "Made-up passage 4417 about a refund"


class Pieces:
    """A tokenizer whose pieces are each character's code point modulo 1,000, a space piece 0
    (sentencepiece's unknown), every batch of texts kept."""

    def __init__(self) -> None:
        self.given: list[list[str]] = []

    def encode(self, texts: list[str], /) -> list[list[int]]:
        self.given.append(list(texts))
        return [[0 if c == " " else ord(c) % 1000 for c in text] for text in texts]


class Session:
    """A session that keeps each feed, answers unit vectors, and advances `now` by `took` a run;
    a run of more than one row waits for `release` once `hold` is set."""

    def __init__(self, now: list[float] | None = None, took: float = 0.0) -> None:
        self.feeds: list[dict[str, Any]] = []
        self.now, self.took = now, took
        self.hold, self.entered, self.release = False, threading.Event(), threading.Event()

    def run(self, output_names: list[str], input_feed: dict[str, Any], /) -> list[Any]:
        assert output_names == ["embedding"]
        self.feeds.append(input_feed)
        rows = len(input_feed["input_ids"])
        if self.hold and rows > 1:
            self.entered.set()
            assert self.release.wait(10)
        if self.now is not None:
            self.now[0] += self.took
        out = np.zeros((rows, DIMENSION), np.float32)
        out[:, 0] = 1.0
        return [out]


class Refusing(Session):
    """A session whose every run fails with the text it was given in its error."""

    def run(self, output_names: list[str], input_feed: dict[str, Any], /) -> list[Any]:
        raise RuntimeError(f"cannot run on {PLANTED}")


def test_it_is_an_embedder_of_384_dimensions() -> None:
    embedder: Embedder = LocalEmbedder(Session(), Pieces())
    assert (embedder.name, embedder.dimension) == ("local", 384)


def test_each_text_is_stripped_and_given_its_sides_prefix() -> None:
    tokenizer, session = Pieces(), Session()
    embedder = LocalEmbedder(session, tokenizer)

    async def run() -> None:
        vector = await embedder.query("  where is my bag? \n")
        matrix = await embedder.documents(["Bags go here.", " Two lines\nhere. "])
        assert vector.shape == (DIMENSION,) and matrix.shape == (2, DIMENSION)

    asyncio.run(run())
    assert tokenizer.given == [
        ["query: where is my bag?"],
        ["passage: Bags go here.", "passage: Two lines\nhere."],
    ]


def test_the_ids_are_xlmrs_cut_at_512_and_a_batch_is_padded_with_its_mask() -> None:
    assert ids_of([5, 0, 7]) == [0, 6, 3, 8, 2]
    long = ids_of(list(range(1, 2000)))
    assert len(long) == MAX_IDS and long[:2] == [0, 2] and long[-2:] == [511, 2]
    session = Session()
    embedder = LocalEmbedder(session, Pieces())
    asyncio.run(embedder.documents(["ab", "x" * 900]))
    (feed,) = session.feeds
    ids, mask = feed["input_ids"], feed["attention_mask"]
    assert ids.dtype == mask.dtype == np.int64 and ids.shape == mask.shape == (2, MAX_IDS)
    # the space after "passage:" is piece 0, the unknown piece, so its id is 3
    expected = [0, *(3 if c == " " else ord(c) % 1000 + 1 for c in "passage: ab"), 2]
    assert ids[0, :13].tolist() == expected
    assert set(ids[0, 13:].tolist()) == {1} and mask[0].tolist() == [1] * 13 + [0] * (512 - 13)
    assert ids[1, -1] == 2 and mask[1].all()


@pytest.mark.parametrize(("live", "waits"), [(True, [0.5, 0.5]), (False, [])])
def test_indexing_waits_after_each_batch_as_long_as_it_took_while_a_call_is_live(
    live: bool, waits: list[float]
) -> None:
    now, slept = [0.0], []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    session = Session(now, took=0.5)
    embedder = LocalEmbedder(
        session, Pieces(), live=lambda: live, clock=lambda: now[0], sleep=sleep
    )
    matrix = asyncio.run(embedder.documents([f"passage {n}" for n in range(6)]))
    assert matrix.shape == (6, DIMENSION)
    assert [len(feed["input_ids"]) for feed in session.feeds] == [4, 2]
    assert slept == waits


def test_a_query_runs_beside_a_batch_never_queued_behind_it() -> None:
    session = Session()
    session.hold = True
    embedder = LocalEmbedder(session, Pieces())

    async def run() -> None:
        indexing = asyncio.create_task(embedder.documents(["one", "two"]))
        assert await asyncio.to_thread(session.entered.wait, 10)
        vector = await asyncio.wait_for(embedder.query("a question"), 10)
        assert vector.shape == (DIMENSION,) and not indexing.done()
        session.release.set()
        assert (await indexing).shape == (2, DIMENSION)

    asyncio.run(run())


def test_a_failure_names_no_text(caplog: pytest.LogCaptureFixture) -> None:
    embedder = LocalEmbedder(Refusing(), Pieces())
    with pytest.raises(ProviderError) as refused:
        asyncio.run(embedder.documents([PLANTED]))
    assert refused.value.details == {"step": "embed", "error": "RuntimeError"}
    assert holding(PLANTED, shown(refused.value, caplog=caplog)) == []


def _tiny(folder: Path) -> dict[str, str]:
    """Two tiny files under the model's names in `folder`, and their SHA-256 by name."""
    folder.mkdir()
    hashes = {}
    for name in MODEL_FILES:
        (folder / name).write_bytes(f"made-up {name}".encode())
        hashes[name] = hashlib.sha256(f"made-up {name}".encode()).hexdigest()
    return hashes


def test_the_folder_is_checked_by_each_files_sha256(tmp_path: Path) -> None:
    hashes = _tiny(tmp_path / "models")
    check_folder(tmp_path / "models", hashes)
    assert set(MODEL_FILES) == {"model.onnx", "sentencepiece.bpe.model"}


@pytest.mark.parametrize("fault", ["missing", "differs"])
def test_a_folder_with_a_file_missing_or_different_is_refused_with_what_to_run(
    tmp_path: Path, fault: str
) -> None:
    folder = tmp_path / "models"
    _tiny(folder)  # tiny files: each differs from the export's SHA-256
    if fault == "missing":
        (folder / MODEL_FILE).unlink()
    with pytest.raises(ConfigurationError) as refused:
        asyncio.run(load_local(folder))
    message = refused.value.message
    assert refused.value.details == {"file": MODEL_FILE, "fault": fault}
    assert "FIX" in message and "HOSTING.md's section \"The local model's folder\"" in message
    assert holding(str(tmp_path), shown(refused.value)) == []


def test_the_tokenizer_is_checked_too(tmp_path: Path) -> None:
    folder = tmp_path / "models"
    hashes = _tiny(folder)
    (folder / TOKENIZER_FILE).write_bytes(b"another")
    with pytest.raises(ConfigurationError) as refused:
        check_folder(folder, hashes)
    assert refused.value.details == {"file": TOKENIZER_FILE, "fault": "differs"}
