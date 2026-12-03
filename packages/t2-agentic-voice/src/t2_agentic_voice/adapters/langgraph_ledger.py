"""The ledger: our record of what one run of their graph did, read from its stream at every depth
(D-152), so the repair at the next run's start (adapters/langgraph_repair.py) can tell whether the
run did something it must not do again. Nothing here holds LangGraph state or loads LangGraph.

- **What it reads.** The drive (adapters/langgraph_drive.py) hands it every part of the run's
  stream, from any namespace (a sub-agent's or an inner graph's too), before the stream reader:
  `updates` parts, and `tasks` parts when the team named `writes` (`stream_modes`). Other parts
  show nothing it notes.
- **`writes`** are the names the team gave (`TeamAgent(writes=...)`): steps of their graph, or of
  a graph it runs, and tools, at any depth.
- **In an `updates` part**, for each step's update (keys that start with "__", such as
  `__interrupt__`, and empty updates skipped): a step named in `writes` finished; each message in
  the update's `messages` (one message or a list, in a mapping or a list of mappings; LangGraph's
  `Overwrite` read through its `value`) is a tool's result, so a tool finished, or an AI message
  that calls a named tool. A message is a LangChain message or a dict, read by its `type` or
  `role` and its `tool_calls`. A part LangGraph marks `cached` is skipped: a resumed run's
  stream replays so a step that finished beside the pause, in the run before.
- **In a `tasks` part** that starts a step (it has `input`): a step named in `writes` began.
- **`keeps`** says whether the run must keep its thread: a tool of it finished, or a named write
  began, was called or finished.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping
from typing import Any

# How a tool's result and a model's message call themselves, as a type or a dict's role.
_TOOL = frozenset({"tool"})
_AI = frozenset({"ai", "AIMessageChunk", "assistant"})


class RunLedger:
    """What one run did (the module's docstring), for the team's named `writes`."""

    def __init__(self, writes: Collection[str] = ()) -> None:
        self.writes = frozenset(writes)
        self._keeps = False

    def read(self, part: Mapping[str, Any]) -> None:
        """Note what one stream part of the run shows (the module's docstring)."""
        data = part.get("data")
        if not isinstance(data, Mapping):
            return
        kind = part.get("type")
        if kind == "tasks":
            self._keeps |= "input" in data and self._named(data.get("name"))
        elif kind == "updates" and not _cached(data):
            for step, update in data.items():
                if not isinstance(step, str) or step.startswith("__") or update is None:
                    continue
                self._keeps |= self._named(step)
                self._keeps |= any(self._counts(each) for each in _messages(update))

    @property
    def keeps(self) -> bool:
        """Whether the run must keep its thread (the module's docstring)."""
        return self._keeps

    def _named(self, name: object) -> bool:
        return isinstance(name, str) and name in self.writes

    def _counts(self, message: object) -> bool:
        """Whether `message` shows a tool that finished, or a call of a named tool."""
        kind = _field(message, "type") or _field(message, "role")
        if not isinstance(kind, str):
            return False
        if kind in _TOOL:
            return True
        if kind not in _AI:
            return False
        calls = _field(message, "tool_calls")
        return isinstance(calls, list | tuple) and any(self._named(_name(each)) for each in calls)


def _cached(data: Mapping[str, Any]) -> bool:
    """Whether an `updates` part only replays a step that finished in an earlier run, as a
    resumed run's stream does for a step that finished beside the pause."""
    meta = data.get("__metadata__")
    return isinstance(meta, Mapping) and bool(meta.get("cached"))


def _field(message: object, name: str) -> Any:
    """A message's field, of a LangChain message or a dict."""
    if isinstance(message, Mapping):
        return message.get(name)
    return getattr(message, name, None)


def _name(call: object) -> object:
    """The tool a call names: LangChain's `name`, or OpenAI's `function.name`."""
    if not isinstance(call, Mapping):
        return None
    function = call.get("function")
    return call.get("name") or (function.get("name") if isinstance(function, Mapping) else None)


def _unwrapped(value: object) -> object:
    """LangGraph's `Overwrite` read through its `value`, by its name (D-151)."""
    return getattr(value, "value", None) if type(value).__name__ == "Overwrite" else value


def _messages(update: object) -> Iterator[object]:
    """The messages a step's update holds (the module's docstring)."""
    for each in update if isinstance(update, list | tuple) else (update,):
        found = _unwrapped(each.get("messages")) if isinstance(each, Mapping) else None
        if isinstance(found, list | tuple):
            yield from found
        elif found is not None:
            yield found
