"""What a cut run finished below the root of their graph, carried into the thread the repair keeps
(D-152), for `closing` (adapters/langgraph_threads.py): their model then knows a write ran, and
never runs it again for our restart. The run's ledger (adapters/langgraph_ledger.py) read it
from the run's stream. Nothing here loads LangGraph.

- **`STOPPED`** is the result a tool call still open at a cut gets, so their model's provider
  takes the thread. It is the only text of ours that reaches their thread; no prompt, no
  language.
- **A tool call still open** (one whose tool runs an agent, as deepagents' `task` does) gets
  `STOPPED`, then, when tool results finished inside it, a line that names each with its own
  text (`Finished inside it: book returned "Booked Najd for 4."`): the newest `MAX_RESULTS`,
  each cut to `MAX_TEXT` characters, an ellipsis after. A result is inside a call when it came
  from below a step still open where the call was made, and that step was started for the call
  (the ledger's `calls`) or for no call the ledger knows: such a result is listed on every call
  still open there, said to be inside one of them when more than one is. With none, the result
  is `STOPPED` alone, as it always was.
- **A step that shares their thread** (a root step that is a graph over their `messages`, as
  langgraph-swarm's agents are) never ended, so the new input drops what it did. Its own
  messages the root lacks are carried, as the step would have merged them, with their ids:
  each AI message that calls a tool, and each tool result of one of those calls; a call still
  open closed as above. A reply that calls no tool is never carried: the step never ended, so
  the caller never heard it. They are read from the step's saved state (LangGraph's
  `aget_state(subgraphs=True)`, `task.state`) when it holds the root's newest message; when its
  state cannot be read and the step is their graph itself, from the ledger's record of it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from t2_agentic_voice.adapters.langgraph_ledger import RunLedger, calls_of, kind_of

# The result a tool call still open at a cancel gets, so their model's provider takes the thread.
STOPPED: Final = (
    "Stopped: the caller spoke before this returned. It may have run; check before running it "
    "again."
)
# How much of what finished inside a call its result names: the newest results, each so long.
MAX_RESULTS: Final = 5
MAX_TEXT: Final = 300
_INSIDE: Final = "Finished inside it: "
_INSIDE_ONE: Final = "Finished inside one of the calls still open: "


def stopped(call: Any, line: str | None = None) -> dict[str, Any]:
    """The result that closes `call`, still open: `STOPPED`, then `line` when one is given."""
    content = STOPPED if line is None else f"{STOPPED}\n{line}"
    return {"role": "tool", "tool_call_id": call, "content": content}


class Below:
    """What a cut run left below the root (the module's docstring): `graph`, our copy of their
    graph; `state`, its root's state (`aget_state`, with `subgraphs=True` to read a step's own);
    `messages`, the root's messages; `ledger`, the run's."""

    def __init__(
        self, graph: Any, state: object, messages: Sequence[Any], ledger: RunLedger
    ) -> None:
        self._graph, self._ledger = graph, ledger
        self._ids = frozenset(_ids(messages))
        self._newest = _id(messages[-1]) if messages else None
        self._tasks = list(getattr(state, "tasks", None) or ())

    def closed(self, calls: Sequence[Any]) -> list[object]:
        """The results that close the root's `calls` still open, then what is carried from each
        step that shares their thread (the module's docstring)."""
        carried: list[object] = []
        shared: set[str] = set()
        still = [task for task in self._tasks if getattr(task, "result", None) is None]
        for task in still:
            at = _segment(task)
            found = self._own(task, at)
            if found is not None:
                shared.add(at)
                carried += self._carried(found[0], (at,), found[1])
        steps = {_segment(task) for task in still} - shared
        return [*(stopped(call, self._line(call, (), steps, calls)) for call in calls), *carried]

    def _own(self, task: object, at: str) -> tuple[list[Any], set[str] | None] | None:
        """A step's own messages and its open steps, when it shares their thread; None if not."""
        state = getattr(task, "state", None)
        values = getattr(state, "values", None)
        found = values.get("messages") if isinstance(values, Mapping) else None
        if isinstance(found, list) and found:  # its saved state
            if self._newest is None or self._newest not in set(_ids(found)):
                return None
            tasks = getattr(state, "tasks", None) or ()
            return found, {
                _segment(each) for each in tasks if getattr(each, "result", None) is None
            }
        if self._newest is None or not _graph_node(self._graph, getattr(task, "name", None)):
            return None
        return [each.message for each in self._ledger.inner if each.ns == (at,)], None

    def _carried(
        self, found: list[Any], at: tuple[str, ...], steps: set[str] | None
    ) -> list[object]:
        """The messages of `found` the root lacks, each call still open closed after its AI
        message's results (the module's docstring)."""
        made = [each for each in found if calls_of(each) and _id(each) not in self._ids]
        mine = {id(each) for each in made}
        asked = {_call_id(call) for each in made for call in calls_of(each)}
        answered = {
            _field(each, "tool_call_id")
            for each in found
            if kind_of(each) == "tool" and _field(each, "tool_call_id") in asked
        }
        among = [_call_id(call) for each in made for call in calls_of(each)]
        among = [call for call in among if call not in answered]
        carried: list[object] = []
        still: list[Any] = []
        for each in found:
            if id(each) in mine:
                carried += [stopped(call, self._line(call, at, steps, among)) for call in still]
                still = [_call_id(call) for call in calls_of(each)]
                still = [call for call in still if call not in answered]
                carried.append(each)
            elif kind_of(each) == "tool" and _field(each, "tool_call_id") in asked:
                carried.append(each)
        return carried + [stopped(call, self._line(call, at, steps, among)) for call in still]

    def _line(
        self, call: Any, at: tuple[str, ...], steps: set[str] | None, among: Sequence[Any]
    ) -> str | None:
        """The line naming what finished inside `call`, made at `at` among the calls still open
        there, `among` (the module's docstring); None when nothing did."""
        depth, calls = len(at), self._ledger.calls
        found: list[tuple[object, bool]] = []
        for each in self._ledger.inner:
            ns = each.ns
            if not each.result or len(ns) <= depth or ns[:depth] != at:
                continue
            if steps is not None and ns[depth] not in steps:
                continue
            made_for = calls.get(ns[: depth + 1])
            if made_for is None or call in made_for:
                found.append((each.message, made_for is not None or len(among) == 1))
        if not found:
            return None
        newest = found[-MAX_RESULTS:]
        head = _INSIDE if all(sure for _, sure in newest) else _INSIDE_ONE
        return head + "; ".join(_named(message) for message, _ in newest)


def _named(message: object) -> str:
    """A tool's result as its line names it: its tool and its text, cut to `MAX_TEXT`."""
    name = _field(message, "name")
    text = _text(message)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT].rstrip() + "…"
    return f'{name if isinstance(name, str) and name else "a tool"} returned "{text}"'


def _text(message: object) -> str:
    """A message's text: LangChain's `text`, else its content's text."""
    text = getattr(message, "text", None)
    if isinstance(text, str):
        return text
    content = _field(message, "content")
    if isinstance(content, str):
        return content
    parts = content if isinstance(content, list) else []
    return "".join(
        each if isinstance(each, str) else str(each.get("text") or "")
        for each in parts
        if isinstance(each, str | Mapping)
    )


def _graph_node(graph: Any, name: object) -> bool:
    """Whether the root step `name` is a graph itself (LangGraph's node bound to it)."""
    nodes = getattr(graph, "nodes", None)
    node = nodes.get(name) if isinstance(nodes, Mapping) and isinstance(name, str) else None
    return callable(getattr(getattr(node, "bound", None), "aget_state", None))


def _segment(task: object) -> str:
    """A step's part of a namespace: `<name>:<id>`, as LangGraph writes it."""
    return f"{getattr(task, 'name', '')}:{getattr(task, 'id', '')}"


def _field(message: object, name: str) -> Any:
    if isinstance(message, Mapping):
        return message.get(name)
    return getattr(message, name, None)


def _id(message: object) -> str | None:
    found = _field(message, "id")
    return found if isinstance(found, str) else None


def _ids(messages: Sequence[Any]) -> list[str]:
    return [found for found in map(_id, messages) if found is not None]


def _call_id(call: object) -> Any:
    return call.get("id") if isinstance(call, Mapping) else None
