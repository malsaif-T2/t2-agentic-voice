"""What a run of `poe lab-knowledge` (arms.py) is built from, each part replaceable by a test's
fake (`RunParts`), and T2's base as the lab's settings read it (`base_url`)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from t2_agentic_voice.evals import Git, run_git
from t2_agentic_voice.ports import ChatModel

from agent_lab.checks.play import ClockKind
from agent_lab.checks.run_args import chat_of
from agent_lab.knowledge.arms_timing import Spawn, spawned
from agent_lab.knowledge.embed import MODEL_FILES, Embedder
from agent_lab.knowledge.embed_local import Tokenizer, load_local, open_tokenizer
from agent_lab.knowledge.embed_t2 import T2Embedder
from agent_lab.settings import load

__all__ = ["Live", "RunParts", "base_url"]

# Whether a call is live, as the local embedder reads it after each batch.
Live = Callable[[], bool]


def _here() -> Path:
    return Path(__file__).resolve().parent


def _now() -> datetime:
    return datetime.now(UTC)


def base_url(env_file: Path | None) -> str | None:
    """T2's embedding service's base, by the lab's own settings from `env_file` and the
    environment."""
    return load(env_file).app.embedding_base_url


async def _local(folder: Path, live: Live) -> Embedder:
    return await load_local(folder, live=live)


@dataclass(frozen=True)
class RunParts:
    """What a run is built from, each replaceable by a test's fake: the folder whose checkout
    runs, `git`, the model's files and their SHA-256, T2's base by the lab's settings, the two
    embedders (the local one told whether a call is live) and the local tokenizer; for the
    recording, the chat adapter (its keys from `--env-file` and the environment alone), the
    clock its calls run on and the day's date; for the load's starts, how a process is run; and
    the run's own clock and sleep."""

    folder: Path = field(default_factory=_here)
    git: Git = run_git
    model_files: Mapping[str, str] = field(default_factory=lambda: dict(MODEL_FILES))
    base_url: Callable[[Path | None], str | None] = base_url
    local: Callable[[Path, Live], Awaitable[Embedder]] = _local
    t2: Callable[[str], Embedder] = T2Embedder
    tokenizer: Callable[[Path], Tokenizer] = open_tokenizer
    chat: Callable[[Path | None, str], ChatModel] = chat_of
    calls: ClockKind = "system"
    now: Callable[[], datetime] = _now
    spawn: Spawn = spawned
    clock: Callable[[], float] = time.perf_counter
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
