"""The local embedder (D-149): multilingual-e5-small, exported to ONNX with its mean pooling and
L2 normalization inside the graph, run by onnxruntime in the lab's process, and tokenized by
sentencepiece on the model's own `sentencepiece.bpe.model`. It sends nothing anywhere.

- **Its folder** (`check_folder`): each of embed.py's `MODEL_FILES` hashed (SHA-256) before
  anything is loaded; one missing or different is a ConfigurationError in our words, naming the
  file and the section of apps/agent-lab/HOSTING.md that says what to run, never a path.
- **Its ids** (`ids_of`): XLM-R's, as the model was trained with: `<s>` (0), each piece's id
  plus one, sentencepiece's `<unk>` (0) becoming 3, then `</s>` (2); the text stripped and given
  its side's prefix (`PREFIXES`) first, at most `MAX_PIECES` pieces, so `MAX_IDS` ids with the
  two marks. A batch is padded with `<pad>` (1), its attention mask 0 there.
- **Its session**: `THREADS` threads, onnxruntime's memory arena on, inputs `input_ids` and
  `attention_mask` (int64), output `embedding` (`DIMENSION` floats, pooled and normalized).
  onnxruntime lets several threads run one session, so a query runs beside a batch on the same
  session, never queued behind it, and no second session (twice the memory) is made.
- **Indexing** (`documents`): `BATCH` passages a batch, each batch on a thread, never on the
  loop; no batch starts while a query is in flight; while a call is live (`live`, given), it
  waits after each batch as long as the batch took, so it holds the cores at most half the time
  beside the call's own models.
- **Loading** (`load_local`): the hash, the session and the tokenizer, on a thread, off the
  loop, each step a function of its own (`check_folder`, `open_session`, `open_tokenizer`), so a
  measurement times them apart.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final, Literal, Protocol

import numpy as np
from t2_agentic_voice import ConfigurationError, ProviderError

from agent_lab.knowledge.embed import (
    MODEL_FILE,
    MODEL_FILES,
    TOKENIZER_FILE,
    Matrix,
    Role,
    Searches,
    Vector,
    failure_details,
    warmed,
)

__all__ = [
    "BATCH",
    "DIMENSION",
    "MAX_IDS",
    "MAX_PIECES",
    "NAME",
    "PREFIXES",
    "THREADS",
    "LocalEmbedder",
    "Session",
    "Tokenizer",
    "check_folder",
    "ids_of",
    "load_local",
    "open_session",
    "open_tokenizer",
]

NAME: Final = "local"
DIMENSION: Final = 384
THREADS: Final = 4
BATCH: Final = 4
# The most ids the model reads (its positions), and so the most pieces beside its two marks.
MAX_IDS: Final = 512
MAX_PIECES: Final = MAX_IDS - 2
PREFIXES: Final[Mapping[Role, str]] = {"query": "query: ", "passage": "passage: "}
# XLM-R's marks: the start, the padding, the end and the unknown piece.
_START, _PAD, _END, _UNKNOWN = 0, 1, 2, 3
_OUTPUT: Final = "embedding"
_RUN: Final = (
    "FIX: place the model's two files in the local model's folder as apps/agent-lab/HOSTING.md's "
    'section "The local model\'s folder" says, each checked against its SHA-256 there, then '
    "start the lab again."
)


class Session(Protocol):
    """What the embedder runs: onnxruntime's `InferenceSession`, or a test's."""

    def run(self, output_names: list[str], input_feed: dict[str, Any], /) -> list[Any]: ...


class Tokenizer(Protocol):
    """What the embedder tokenizes with: sentencepiece's `SentencePieceProcessor`, or a
    test's; each text's piece ids."""

    def encode(self, input: list[str], /) -> list[list[int]]: ...


def _never() -> bool:
    return False


class LocalEmbedder:
    """The local embedder (the module's docstring) over `session` and `tokenizer`; `live` says
    whether a call is live, `clock` and `sleep` time and take its wait after each batch."""

    name: Final = NAME
    dimension: Final = DIMENSION

    def __init__(
        self,
        session: Session,
        tokenizer: Tokenizer,
        *,
        live: Callable[[], bool] = _never,
        clock: Callable[[], float] = time.perf_counter,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        batch: int = BATCH,
    ) -> None:
        self._session, self._tokenizer = session, tokenizer
        self._live, self._clock, self._sleep, self._batch = live, clock, sleep, batch
        self._searches = Searches()

    async def query(self, text: str) -> Vector:
        with self._searches.held():
            vectors = await asyncio.to_thread(self._embedded, [text], "query")
        vector: Vector = vectors[0]
        return vector

    async def documents(self, texts: Sequence[str]) -> Matrix:
        parts: list[Matrix] = []
        for start in range(0, len(texts), self._batch):
            await self._searches.cleared()
            began = self._clock()
            batch = list(texts[start : start + self._batch])
            parts.append(await asyncio.to_thread(self._embedded, batch, "passage"))
            if self._live():
                await self._sleep(self._clock() - began)
        return np.concatenate(parts) if parts else np.empty((0, DIMENSION), np.float32)

    async def warm(self) -> None:
        await warmed(self)

    async def aclose(self) -> None:
        return None

    def _embedded(self, texts: list[str], role: Role) -> Matrix:
        """`texts`' vectors on `role`'s side, on the calling thread; a `ProviderError` naming no
        text, raised outside the handler so no chain leads to the text."""
        try:
            pieces = self._tokenizer.encode([PREFIXES[role] + text.strip() for text in texts])
            (out,) = self._session.run([_OUTPUT], _feed([ids_of(each) for each in pieces]))
            vectors = np.asarray(out, dtype=np.float32)
        except Exception as error:  # the runtime's text may hold the input's shape, never ours
            failure = ProviderError("server_error", False, details=failure_details("embed", error))
        else:
            if vectors.shape == (len(texts), DIMENSION) and bool(np.isfinite(vectors).all()):
                return vectors
            failure = ProviderError(
                "server_error", False, details=failure_details("embed", "wrong_vector")
            )
        raise failure


def ids_of(pieces: Sequence[int]) -> list[int]:
    """The model's ids of a text's sentencepiece `pieces` (the module's docstring)."""
    kept = (piece + 1 if piece else _UNKNOWN for piece in pieces[:MAX_PIECES])
    return [_START, *kept, _END]


def _feed(rows: list[list[int]]) -> dict[str, Any]:
    """The session's inputs for a batch of `rows` of ids, padded to the longest."""
    width = max(len(row) for row in rows)
    ids = np.full((len(rows), width), _PAD, dtype=np.int64)
    mask = np.zeros((len(rows), width), dtype=np.int64)
    for at, row in enumerate(rows):
        ids[at, : len(row)] = row
        mask[at, : len(row)] = 1
    return {"input_ids": ids, "attention_mask": mask}


def check_folder(folder: Path, files: Mapping[str, str] = MODEL_FILES) -> None:
    """Each of `files` in `folder`, its SHA-256 the one given; a ConfigurationError naming the
    first that is missing or differs, and what to run, never a path."""
    for name, expected in files.items():
        path = folder / name
        if not path.is_file():
            raise _refused(name, "missing")
        with path.open("rb") as read:
            digest = hashlib.file_digest(read, "sha256").hexdigest()
        if digest != expected:
            raise _refused(name, "differs")


def open_session(folder: Path, *, threads: int = THREADS) -> Session:
    """onnxruntime's session of `folder`'s model, at `threads` threads, its arena on."""
    import onnxruntime  # here, so importing the lab never pays for it

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = True
    path = str(folder / MODEL_FILE)
    session: Session = onnxruntime.InferenceSession(
        path, options, providers=["CPUExecutionProvider"]
    )
    return session


def open_tokenizer(folder: Path) -> Tokenizer:
    """sentencepiece's tokenizer of `folder`'s model."""
    import sentencepiece

    return sentencepiece.SentencePieceProcessor(model_file=str(folder / TOKENIZER_FILE))


async def load_local(
    folder: Path, *, live: Callable[[], bool] = _never, threads: int = THREADS
) -> LocalEmbedder:
    """The local embedder of the model in `folder`, its files checked first, all on a thread,
    off the loop (the module's docstring); a ConfigurationError when a file is missing or
    differs."""

    def loaded() -> LocalEmbedder:
        check_folder(folder)
        session = open_session(folder, threads=threads)
        return LocalEmbedder(session, open_tokenizer(folder), live=live)

    return await asyncio.to_thread(loaded)


def _refused(name: str, fault: Literal["missing", "differs"]) -> ConfigurationError:
    said = (
        "is not in the local model's folder"
        if fault == "missing"
        else "in the local model's folder is not the one exported (its SHA-256 differs)"
    )
    return ConfigurationError(
        f"The local embedder cannot start: {name} {said}. {_RUN}",
        details={"file": name, "fault": fault},
    )
