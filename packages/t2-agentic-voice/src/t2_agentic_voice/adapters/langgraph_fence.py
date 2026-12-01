"""The fence that keeps a cancelled run's writes out of a call's thread of their graph (D-150).

Each run of their graph carries our run's tag in its config's `configurable` (`RUN_TAG`), which
LangGraph hands on to every nested run: a sub-agent bound as a node, an inner graph invoked in a
node, an agent invoked in a tool. Once a run is cancelled, its tag is closed (`Fence.close`), and
the saver our copy of their graph is compiled with (`fenced_saver`) drops every checkpoint and
pending write a config with a closed tag brings, before any storage is touched: a sync step or
tool that runs on in a worker thread after its run was cancelled, or a late write of a cancelled
stream, can neither overwrite the thread nor bring back a thread already deleted. Every other
method is LangGraph's in-memory saver's.

The saver's class subclasses LangGraph's, loaded by its literal name when the first saver is
made (D-151), so loading this module loads no LangGraph.
"""

from __future__ import annotations

import functools
import importlib
import threading
from collections.abc import Mapping, Sequence
from typing import Any, Final

from t2_agentic_voice.adapters.agent_run import RunId

# The `configurable` key that carries our run's tag.
RUN_TAG: Final = "t2v_run"


class Fence:
    """The closed runs of one call (the module's docstring); safe from any thread, since a sync
    step saves from LangGraph's own worker threads."""

    def __init__(self) -> None:
        self._closed: set[str] = set()
        self._lock = threading.Lock()

    def close(self, run_id: RunId) -> None:
        """Close the run `run_id`: nothing it writes from now on is kept."""
        with self._lock:
            self._closed.add(run_id)

    def holds(self, config: Mapping[str, Any] | None) -> bool:
        """Whether `config` carries the tag of a closed run."""
        configurable = (config or {}).get("configurable")
        if not isinstance(configurable, Mapping):
            return False
        tag = configurable.get(RUN_TAG)
        if not isinstance(tag, str):
            return False
        with self._lock:
            return tag in self._closed


def run_config(
    thread_id: str,
    *,
    run_id: RunId | None = None,
    checkpoint_ns: str | None = None,
    checkpoint_id: str | None = None,
) -> dict[str, Any]:
    """The config our calls to their graph pass: the thread, and our run's tag and a checkpoint
    when given."""
    configurable: dict[str, Any] = {"thread_id": thread_id}
    if run_id is not None:
        configurable[RUN_TAG] = run_id
    if checkpoint_ns is not None:
        configurable["checkpoint_ns"] = checkpoint_ns
    if checkpoint_id is not None:
        configurable["checkpoint_id"] = checkpoint_id
    return {"configurable": configurable}


def fenced_saver(fence: Fence, *, serde: object | None = None) -> Any:
    """A new in-memory saver behind `fence` (the module's docstring), with `serde`, the
    serializer of the saver their graph was compiled with, when it had one, so their state's
    types load."""
    return _saver_class()(fence, serde=serde)


def _kept_config(config: Mapping[str, Any], checkpoint: Mapping[str, Any]) -> dict[str, Any]:
    configurable = config["configurable"]
    return {
        "configurable": {
            "thread_id": configurable["thread_id"],
            "checkpoint_ns": configurable.get("checkpoint_ns", ""),
            "checkpoint_id": checkpoint["id"],
        }
    }


@functools.cache
def _saver_class() -> type[Any]:
    memory = importlib.import_module("langgraph.checkpoint.memory")
    base: Any = memory.InMemorySaver

    class FencedSaver(base):  # type: ignore[misc]  # LangGraph's saver, loaded now (D-151)
        """LangGraph's in-memory saver, dropping every write a closed run brings."""

        def __init__(self, fence: Fence, *, serde: Any = None) -> None:
            super().__init__(serde=serde)
            self._fence = fence

        def put(self, config: Any, checkpoint: Any, metadata: Any, new_versions: Any) -> Any:
            if self._fence.holds(config):
                return _kept_config(config, checkpoint)
            return super().put(config, checkpoint, metadata, new_versions)

        async def aput(self, config: Any, checkpoint: Any, metadata: Any, new_versions: Any) -> Any:
            return self.put(config, checkpoint, metadata, new_versions)

        def put_writes(
            self,
            config: Any,
            writes: Sequence[tuple[str, Any]],
            task_id: str,
            task_path: str = "",
        ) -> None:
            if self._fence.holds(config):
                return
            super().put_writes(config, writes, task_id, task_path)

        async def aput_writes(
            self,
            config: Any,
            writes: Sequence[tuple[str, Any]],
            task_id: str,
            task_path: str = "",
        ) -> None:
            self.put_writes(config, writes, task_id, task_path)

    return FencedSaver
