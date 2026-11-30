"""The documents' embedder as the lab runs it (D-149), by its setting, `AGENT_LAB_EMBEDDER`
(settings.py): what the search ranks by (`mode`: dense with an embedder, keywords with `none`),
the embedder a search and the indexing use at each step (`current`, None while there is none),
the name a document is indexed for (`name`), and our words for why the search runs on keywords
alone (`keywords_alone`), which the page shows.

- **`none`**: no embedder, the search on keywords alone, and every document indexed for `none`.
- **`t2`**: T2's embedding service (embed_t2.py) at `EMBEDDING_BASE_URL`; unset, it could not
  start, so the search runs on keywords alone.
- **`local`**: the local model (embed_local.py), loaded once at the lab's start, off the loop
  and in the background (`started`), its two files hashed first; until it is loaded a search
  answers from keywords alone, and the indexing waits (`settled`). A file missing or not the one
  exported is logged with the embedder's own words, which name the file and what to run, never
  a path, and the search runs on keywords alone. While a call is live (`live`; the app's
  `LiveCalls`, which observes each call's start and end), its indexing waits after each batch
  as long as the batch took.
- **An embedder that could not start** (`up` false) sends no document to be indexed again at the
  start; only a change of the setting does (jobs.py).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Final

from t2_agentic_voice import ConfigurationError, get_logger
from t2_agentic_voice.events import CallEnded, CallStarted, Event

from agent_lab.knowledge.embed import MODEL_FOLDER, Embedder
from agent_lab.knowledge.embed_local import load_local
from agent_lab.knowledge.embed_t2 import T2Embedder
from agent_lab.knowledge.ranking import Mode
from agent_lab.settings import AppSettings, EmbedderName

__all__ = ["LIVE_CALLS", "NONE", "Embedding", "LiveCalls", "Loader"]

# The name of a document indexed with no embedder, and why the search may run on keywords alone.
NONE: Final = "none"
_SET_NONE: Final = "The documents are searched by keywords alone: AGENT_LAB_EMBEDDER is none."
_NO_BASE: Final = (
    "The documents are searched by keywords alone: EMBEDDING_BASE_URL, T2's embedding "
    "service's address, is not set."
)
_LOADING: Final = "The documents are searched by keywords alone until the local model is loaded."
_NOT_LOADED: Final = "The documents are searched by keywords alone: {why}"
# What loads the local model of a folder, told whether a call is live.
Loader = Callable[[Path, Callable[[], bool]], Awaitable[Embedder]]

log = get_logger(__name__)


async def _loaded(folder: Path, live: Callable[[], bool]) -> Embedder:
    return await load_local(folder, live=live)


def _never() -> bool:
    return False


class LiveCalls:
    """Whether a call is live: each call started and not yet ended, observed on the runtime
    (`runtime.on(kind)(live.observed)` for each kind of `LIVE_CALLS`)."""

    def __init__(self) -> None:
        self._calls: set[str] = set()

    def __call__(self) -> bool:
        return bool(self._calls)

    async def observed(self, event: Event) -> None:
        if isinstance(event, CallStarted):
            self._calls.add(event.call_id)
        elif isinstance(event, CallEnded):
            self._calls.discard(event.call_id)


# The events `LiveCalls` observes.
LIVE_CALLS: Final[tuple[type[Event], ...]] = (CallStarted, CallEnded)


class Embedding:
    """The embedder of `setting` (the module's docstring): `embedder` when it runs, `loading`
    while the local model loads, else `why` the search runs on keywords alone."""

    def __init__(
        self,
        setting: EmbedderName,
        *,
        embedder: Embedder | None = None,
        loading: asyncio.Task[Embedder] | None = None,
        why: str | None = None,
    ) -> None:
        self.setting = setting
        self._embedder, self._loading, self._why = embedder, loading, why

    @classmethod
    def started(
        cls,
        app: AppSettings,
        folder: Path,
        *,
        live: Callable[[], bool] = _never,
        load: Loader = _loaded,
    ) -> Embedding:
        """The embedder `app` names, for the lab's folder `folder`; the local model's load
        begun in the background (the module's docstring)."""
        if app.embedder == "none":
            return cls("none", why=_SET_NONE)
        if app.embedder == "t2":
            if app.embedding_base_url is None:
                log.warning("documents_embedder_not_started", embedder="t2", reason="no_base")
                return cls("t2", why=_NO_BASE)
            return cls("t2", embedder=T2Embedder(app.embedding_base_url, live=live))
        began = time.perf_counter()

        async def loaded() -> Embedder:
            embedder = await load(folder / MODEL_FOLDER, live)
            log.info("documents_embedder_ready", embedder="local", s=time.perf_counter() - began)
            return embedder

        return cls("local", loading=asyncio.create_task(loaded(), name="agent-lab local model"))

    @property
    def mode(self) -> Mode:
        """How the search ranks: dense with an embedder set, keywords alone with `none`."""
        return "keywords" if self.setting == "none" else "dense"

    @property
    def up(self) -> bool:
        """Whether the embedder set runs (`none` always does); false while the local model
        loads, or when it could not start."""
        return self.setting == "none" or self.current() is not None

    @property
    def name(self) -> str:
        """The name a document is indexed for now: the running embedder's, else `NONE`."""
        embedder = self.current()
        return NONE if embedder is None else embedder.name

    def current(self) -> Embedder | None:
        """The embedder a search or the indexing uses now; None while there is none."""
        if self._embedder is None and self._loading is not None and self._loading.done():
            self._settle(self._loading)
        return self._embedder

    def keywords_alone(self) -> str | None:
        """Our words for why the search runs on keywords alone; None while it runs dense."""
        if self.current() is not None:
            return None
        if self._loading is not None and not self._loading.done():
            return _LOADING
        return self._why

    async def settled(self) -> None:
        """Back once the local model's load has ended, loaded or not (at once otherwise)."""
        if self._loading is not None:
            await asyncio.wait({self._loading})
            self.current()

    async def aclose(self) -> None:
        """Stop a load still running, and let go of the embedder."""
        if self._loading is not None and not self._loading.done():
            self._loading.cancel()
            await asyncio.wait({self._loading})
        embedder = self.current()
        if embedder is not None:
            await embedder.aclose()

    def _settle(self, loading: asyncio.Task[Embedder]) -> None:
        """The load's end read once: its embedder kept, or why it could not start."""
        self._loading = None
        if loading.cancelled():
            self._why = _NOT_LOADED.format(why="its load was stopped.")
            return
        error = loading.exception()
        if error is None:
            self._embedder = loading.result()
            return
        refused = isinstance(error, ConfigurationError)
        said = error.message if isinstance(error, ConfigurationError) else "it could not load."
        kind = "refused" if refused else type(error).__name__
        log.warning("documents_embedder_not_started", embedder="local", reason=kind, said=said)
        self._why = _NOT_LOADED.format(why=said)
