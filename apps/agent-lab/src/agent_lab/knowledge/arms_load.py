"""One start of the local model in a fresh process, for K2's load timings (plan 013's K2;
arms_timing.py's `started` runs `STARTS` of them): `python -m agent_lab.knowledge.arms_load
--models FOLDER`.

It imports onnxruntime first, as the lab's voice runtime has it imported at its start, then the
lab's embedder (numpy and the library with it), each import timed apart; then it times apart
each step of the lab's load of the model in `FOLDER` (embed_local.py's): the hash of its two
files (`check_folder`), the tokenizer's load (`open_tokenizer`), the session's (`open_session`)
and the first query's embedding, of embed.py's made-up `WARM_TEXT` (`timed_load`). It writes
the seconds as one JSON line, the first query's in milliseconds, and exits 0; a step that fails
exits 1 with nothing written, so the parent counts the start as failed. It sends nothing
anywhere and writes no file.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Callable, Coroutine, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = ["LoadSteps", "main", "timed_load"]


@dataclass(frozen=True)
class LoadSteps:
    """The load's steps, each replaceable by a test's: the hash check, the tokenizer's load, the
    session's, and the first query's embedding over the two."""

    check: Callable[[Path], None]
    tokenizer: Callable[[Path], Any]
    session: Callable[[Path], Any]
    first_query: Callable[[Any, Any], Coroutine[Any, Any, object]]


def timed_load(
    folder: Path, steps: LoadSteps, clock: Callable[[], float] = time.perf_counter
) -> dict[str, float]:
    """Each step of the load of the model in `folder` timed apart, in seconds (the first query
    in milliseconds)."""
    began = clock()
    steps.check(folder)
    hashed = clock()
    tokenizer = steps.tokenizer(folder)
    tokenized = clock()
    session = steps.session(folder)
    opened = clock()
    asyncio.run(steps.first_query(session, tokenizer))
    queried = clock()
    return {
        "hash_s": hashed - began,
        "tokenizer_s": tokenized - hashed,
        "session_s": opened - tokenized,
        "first_query_ms": (queried - opened) * 1000.0,
    }


def _lab_steps() -> LoadSteps:
    """The lab's own steps (embed_local.py's), imported once onnxruntime is."""
    from agent_lab.knowledge.embed import WARM_TEXT
    from agent_lab.knowledge.embed_local import (
        LocalEmbedder,
        check_folder,
        open_session,
        open_tokenizer,
    )

    async def first_query(session: Any, tokenizer: Any) -> object:
        return await LocalEmbedder(session, tokenizer).query(WARM_TEXT)

    return LoadSteps(check_folder, open_tokenizer, open_session, first_query)


def main(argv: Sequence[str] | None = None) -> int:
    """One start (the module's docstring): 0 with its line written, 1 when a step failed."""
    began = time.perf_counter()
    import onnxruntime  # noqa: F401 - first, as the lab's voice runtime has it at its start

    imported = time.perf_counter()
    steps = _lab_steps()
    lab = time.perf_counter()
    made = argparse.ArgumentParser(prog="python -m agent_lab.knowledge.arms_load")
    made.add_argument("--models", type=Path, required=True, help="the local model's folder")
    args = made.parse_args(argv)
    try:
        found = timed_load(args.models, steps)
    except Exception:  # any failure is the start's: the parent counts it, and nothing is shown
        return 1
    line = {"onnxruntime_s": imported - began, "imports_s": lab - imported, **found}
    sys.stdout.write(json.dumps(line) + "\n")  # the parent reads this line
    return 0


if __name__ == "__main__":
    sys.exit(main())
