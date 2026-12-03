"""The ledger: our record of what one run of their graph did, read from its stream at every depth
(D-152), so the repair at the next run's start (adapters/langgraph_call.py) can tell whether the
run did something it must not do again. Nothing here holds LangGraph state or loads LangGraph.

- **What it reads.** The drive (adapters/langgraph_drive.py) hands it every part of the run's
  stream, from any namespace, before the stream reader: `updates` parts, and `tasks` parts when
  the team named `writes` (`stream_modes`).
- **`writes`** are the names the team gave (`TeamAgent(writes=...)`): steps of their graph, or of
  a graph it runs, and tools, at any depth.
- **`keeps`** says whether the run must keep its thread: a tool of it finished, or a named write
  began, was called or finished.

Today it notes nothing and keeps nothing: a run is repaired as before (D-150).
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any


class RunLedger:
    """What one run did (the module's docstring), for the team's named `writes`."""

    def __init__(self, writes: Collection[str] = ()) -> None:
        self.writes = frozenset(writes)

    def read(self, part: Mapping[str, Any]) -> None:
        """Note what one stream part of the run shows (the module's docstring)."""
        del part  # nothing is noted yet

    @property
    def keeps(self) -> bool:
        """Whether the run must keep its thread (the module's docstring)."""
        return False
