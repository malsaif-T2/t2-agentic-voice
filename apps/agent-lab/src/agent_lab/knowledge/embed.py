"""The documents' embedders (D-149): what turns a text into a vector for the dense half of the
documents' search, on one of two sides, a query's or a passage's.

- **`Embedder`**: its `name`, the key its vectors are kept under in the index, so two embedders'
  vectors never meet in one search; its `dimension`; `query(text)`, one search's text, never
  queued behind indexing; `documents(texts)`, passages, in the background and paced; each gives
  float32 vectors of unit length, the model's role set inside (e5's "query: " and "passage: "
  prefixes, none for bge-m3); `warm()`, one made-up query, so the first search does not pay for
  a connection or a first run (a failure logged by its kind alone); and `aclose()`.
- **`local`** is embed_local.py's (multilingual-e5-small in the lab's process, its two files
  `MODEL_FILES`, each checked by its SHA-256 at load) and **`t2`** embed_t2.py's (T2's bge-m3
  service); **`FakeEmbedder`**, here, is the tests': each text's vector given, or drawn from its
  hash, and every text it was asked recorded with its side.
- **`Searches`**: the searches in flight, so no indexing batch starts while one is (one under way
  finishes), and a search never waits on the batches that would have followed.

No failure or log line names a text: a failure is the library's `ProviderError`, its details
the step and the failure's class name, never a text or a vector (`failure_details` writes them).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Final, Literal, Protocol

import numpy as np
import numpy.typing as npt
from pydantic import JsonValue
from t2_agentic_voice import ProviderError, get_logger

__all__ = [
    "MODEL_FILE",
    "MODEL_FILES",
    "MODEL_FOLDER",
    "TOKENIZER_FILE",
    "WARM_TEXT",
    "Embedder",
    "FakeEmbedder",
    "Matrix",
    "Role",
    "Searches",
    "Vector",
    "failure_details",
    "warmed",
]

log = get_logger(__name__)

# One vector, and a row of vectors, float32.
Vector = npt.NDArray[np.float32]
Matrix = npt.NDArray[np.float32]
# The side a text is embedded on.
Role = Literal["query", "passage"]
# The local model's folder under the lab's own (`<storage.var_dir>/agent-lab`), and its two files
# with their SHA-256, as apps/agent-lab/HOSTING.md's section "The local model's folder" gives them.
MODEL_FOLDER: Final = Path("models") / "multilingual-e5-small"
MODEL_FILE: Final = "model.onnx"
TOKENIZER_FILE: Final = "sentencepiece.bpe.model"
MODEL_FILES: Final[Mapping[str, str]] = {
    MODEL_FILE: "66219065728d57a857f015a803d0df3ff2f0082110f5f25fafeafe9abaa3d5f3",
    TOKENIZER_FILE: "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
}
# What `warm` asks: made up, naming nothing of anyone's.
WARM_TEXT: Final = "warm up"


class Embedder(Protocol):
    """An embedder of the documents' search (the module's docstring)."""

    @property
    def name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    async def query(self, text: str) -> Vector:
        """`text`'s vector on the query's side."""
        ...

    async def documents(self, texts: Sequence[str]) -> Matrix:
        """Each of `texts`' vectors on the passage's side, one row each, in order."""
        ...

    async def warm(self) -> None:
        """One made-up query, a failure logged by its kind alone."""
        ...

    async def aclose(self) -> None:
        """Let go of what it holds."""
        ...


class Searches:
    """The searches in flight (the module's docstring), counted on one event loop."""

    def __init__(self) -> None:
        self._held = 0
        self._clear = asyncio.Event()
        self._clear.set()

    @contextlib.contextmanager
    def held(self) -> Iterator[None]:
        """A search in flight for the block."""
        self._held += 1
        self._clear.clear()
        try:
            yield
        finally:
            self._held -= 1
            if not self._held:
                self._clear.set()

    async def cleared(self) -> None:
        """Back once no search is in flight."""
        while self._held:
            await self._clear.wait()


class FakeEmbedder:
    """The tests' embedder: each text's vector from `vectors` when given there, else drawn from
    the text's SHA-256, each made of unit length; every text asked kept in `asked` with its
    side."""

    def __init__(
        self,
        vectors: Mapping[str, Sequence[float]] | None = None,
        *,
        name: str = "fake",
        dimension: int = 8,
    ) -> None:
        self.name, self.dimension = name, dimension
        self._given = {
            text: _unit(np.asarray(v, np.float32)) for text, v in (vectors or {}).items()
        }
        self.asked: list[tuple[Role, str]] = []

    def vector(self, text: str) -> Vector:
        """`text`'s vector (the class's docstring), on either side."""
        given = self._given.get(text)
        if given is not None:
            return given
        seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
        return _unit(np.random.default_rng(seed).standard_normal(self.dimension).astype(np.float32))

    async def query(self, text: str) -> Vector:
        self.asked.append(("query", text))
        return self.vector(text)

    async def documents(self, texts: Sequence[str]) -> Matrix:
        self.asked += [("passage", text) for text in texts]
        if not texts:
            return np.empty((0, self.dimension), np.float32)
        return np.stack([self.vector(text) for text in texts])

    async def warm(self) -> None:
        await warmed(self)

    async def aclose(self) -> None:
        return None


def failure_details(
    step: str, error: BaseException | str, status: int | None = None
) -> dict[str, JsonValue]:
    """A `ProviderError`'s details for a failure of `step`: the step, the failure's name (an
    exception's class, never its text) and the HTTP status, if any."""
    name = error if isinstance(error, str) else type(error).__name__
    details: dict[str, JsonValue] = {"step": step, "error": name}
    if status is not None:
        details["status"] = status
    return details


async def warmed(embedder: Embedder) -> None:
    """`embedder`'s query of `WARM_TEXT`, a `ProviderError` logged by its kind alone."""
    try:
        await embedder.query(WARM_TEXT)
    except ProviderError as error:
        log.warning("documents_embedder_warm_up_failed", embedder=embedder.name, kind=error.kind)


def _unit(vector: Vector) -> Vector:
    """`vector` scaled to unit length (one of zeros left as it is)."""
    norm = float(np.linalg.norm(vector))
    return vector if norm == 0.0 else (vector / norm).astype(np.float32)
