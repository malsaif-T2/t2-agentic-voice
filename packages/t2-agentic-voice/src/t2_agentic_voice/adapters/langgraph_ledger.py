"""The ledger: our record of what one run of their graph did, read from its stream at every depth
(D-152), so the repair at the next run's start (adapters/langgraph_repair.py) can tell whether the
run did something it must not do again, and what of it to carry into the thread it keeps
(adapters/langgraph_inner.py). Nothing here holds LangGraph state or loads LangGraph.

- **What it reads.** The drive (adapters/langgraph_drive.py) hands it every part of the run's
  stream, from any namespace (a sub-agent's or an inner graph's too, its `ns`), before the
  stream reader: `updates` parts, and `tasks` parts when the team named `writes` or gave
  `on_progress` (`stream_modes`). Other parts show nothing it notes.
- **`writes`** are the names the team gave (`TeamAgent(writes=...)`): steps of their graph, or of
  a graph it runs, and tools, at any depth.
- **In an `updates` part**, for each step's update (keys that start with "__", such as
  `__interrupt__`, and empty updates skipped): a step named in `writes` finished; each message in
  the update's `messages` (one message or a list, in a mapping or a list of mappings; LangGraph's
  `Overwrite` read through its `value`) is a tool's result, so a tool finished, or an AI message
  that calls a named tool. A message is a LangChain message or a dict, read by its `type` or
  `role` and its `tool_calls`. A part LangGraph marks `cached` is skipped: a resumed run's
  stream replays so a step that finished beside the pause, in the run before.
- **In a `tasks` part** that starts a step (it has `input`): a step named in `writes` began; and
  when its input holds tool calls, each a mapping with an `id` and `args` (`create_agent` starts
  one `tools` step a call, its input a list that holds the call; an older one gave a mapping
  whose `tool_call` is the call), the step's namespace (the part's, then `<name>:<id>`) is noted
  as run for those calls (`calls`).
- **`keeps`** says whether the run must keep its thread: a tool of it finished, or a named write
  began, was called or finished.
- **`inner`** is what the run finished below the root, in the order read: each tool's result,
  and each AI message that calls a tool, from a part whose namespace is not the root's, each
  with that namespace (`Inner`), as their graph gave it.
- **A run that resumes a pause** starts its ledger with the paused run's `inner` and `calls`
  (`resumed`): the steps still open at the pause hold what they finished before it, and keep
  their namespaces when resumed, so a cut of the resumed run carries it too. `keeps` is the
  run's own.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

# How a tool's result and a model's message call themselves, as a type or a dict's role.
_TOOL = frozenset({"tool"})
_AI = frozenset({"ai", "AIMessageChunk", "assistant"})


@dataclass(frozen=True)
class Inner:
    """A message of the run below the root (the module's docstring): the namespace `ns` it came
    from, and the `message` as their graph gave it."""

    ns: tuple[str, ...]
    message: object

    @property
    def result(self) -> bool:
        """Whether it is a tool's result (else an AI message that calls a tool)."""
        return kind_of(self.message) in _TOOL


class RunLedger:
    """What one run did (the module's docstring), for the team's named `writes`, after the
    ledger of the paused run it resumes (`resumed`), if it resumes one."""

    def __init__(self, writes: Collection[str] = (), *, resumed: RunLedger | None = None) -> None:
        self.writes = frozenset(writes)
        self._keeps = False
        self._inner: list[Inner] = [] if resumed is None else list(resumed.inner)
        self._calls: dict[tuple[str, ...], frozenset[str]] = (
            {} if resumed is None else dict(resumed.calls)
        )

    def read(self, part: Mapping[str, Any]) -> None:
        """Note what one stream part of the run shows (the module's docstring)."""
        data = part.get("data")
        if not isinstance(data, Mapping):
            return
        kind, ns = part.get("type"), _ns(part.get("ns"))
        if kind == "tasks":
            self._keeps |= "input" in data and self._named(data.get("name"))
            self._started(ns, data)
        elif kind == "updates" and not _cached(data):
            for step, update in data.items():
                if not isinstance(step, str) or step.startswith("__") or update is None:
                    continue
                self._keeps |= self._named(step)
                for each in _messages(update):
                    self._keeps |= self._counts(each)
                    if ns and (kind_of(each) in _TOOL or calls_of(each)):
                        self._inner.append(Inner(ns, each))

    @property
    def keeps(self) -> bool:
        """Whether the run must keep its thread (the module's docstring)."""
        return self._keeps

    @property
    def inner(self) -> tuple[Inner, ...]:
        """What the run finished below the root (the module's docstring)."""
        return tuple(self._inner)

    @property
    def calls(self) -> Mapping[tuple[str, ...], frozenset[str]]:
        """The tool calls each step was started for, by the step's namespace."""
        return MappingProxyType(self._calls)

    def _started(self, ns: tuple[str, ...], data: Mapping[str, Any]) -> None:
        """Note the tool calls a step that starts was run for (the module's docstring)."""
        name, task = data.get("name"), data.get("id")
        if "input" not in data or not isinstance(name, str) or not isinstance(task, str):
            return
        given = data["input"]
        found = [given.get("tool_call")] if isinstance(given, Mapping) else given
        calls = frozenset(
            each["id"]
            for each in (found if isinstance(found, list | tuple) else ())
            if isinstance(each, Mapping) and isinstance(each.get("id"), str) and "args" in each
        )
        if calls:
            self._calls[(*ns, f"{name}:{task}")] = calls

    def _named(self, name: object) -> bool:
        return isinstance(name, str) and name in self.writes

    def _counts(self, message: object) -> bool:
        """Whether `message` shows a tool that finished, or a call of a named tool."""
        if kind_of(message) in _TOOL:
            return True
        return any(self._named(_name(each)) for each in calls_of(message))


def kind_of(message: object) -> str | None:
    """A message's type, else its role; None when it has neither as text."""
    kind = _field(message, "type") or _field(message, "role")
    return kind if isinstance(kind, str) else None


def calls_of(message: object) -> tuple[object, ...]:
    """The tool calls of an AI message; () for any other message."""
    calls = _field(message, "tool_calls")
    return tuple(calls) if kind_of(message) in _AI and isinstance(calls, list | tuple) else ()


def _ns(value: object) -> tuple[str, ...]:
    """A part's namespace: () at the root."""
    return tuple(str(each) for each in value) if isinstance(value, list | tuple) else ()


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
