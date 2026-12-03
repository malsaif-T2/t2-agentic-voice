"""What a cut run finished below the root of their graph, carried into the thread the repair keeps
(D-152), for `closing` (adapters/langgraph_threads.py): their model then knows a write ran, and
never runs it again for our restart. The run's ledger (adapters/langgraph_ledger.py) read it
from the run's stream. Nothing here loads LangGraph.

- **`STOPPED`** is the result a tool call still open at a cut gets, so their model's provider
  takes the thread. It is the only text of ours that reaches their thread; no prompt, no
  language.
- **A tool call still open** (one whose tool runs an agent, as deepagents' `task` does) gets
  `STOPPED`, then, when tool results finished inside it, a line that names them all
  (`Finished inside it: book returned "Booked Najd for 4."; also finished: read_file (2), ls`):
  every result of a tool the team named in `writes` (the ledger's), then the newest, up to
  `MAX_RESULTS` in all, with their own text, oldest first, each cut to `MAX_TEXT` characters, an
  ellipsis after; then every other one by its tool's name, once a name, with a count when more
  than one, so their model knows a write ran even when the team named none: a sub-agent often
  goes on after its write (deepagents' plans, reads and lists), and a model told only `STOPPED`
  ran the write again. A result is inside a call when it came from below a step still open
  where the call was made, and that step was started for the call (the ledger's `calls`) or for
  no call the ledger knows: such a result is listed on every call still open there, said to be
  inside one of them when more than one is. With none, the result is `STOPPED` alone, as it
  always was.
- **A step that shares their thread** (a root step that is a graph over their `messages`, as
  langgraph-swarm's agents are) never ended, so the new input drops what it did. It shares when
  its state holds a message of the thread above it (the root's values, which show a finished
  step's pending writes too). Its own messages the root lacks are carried, as the step would
  have merged them, with their ids: each AI message that calls a tool, and each tool result of
  one of those calls; a call still open closed as above. A reply that calls no tool is never
  carried: the step never ended, so the caller never heard it. They are read from the step's
  saved state (LangGraph's `aget_state(subgraphs=True)`, `task.state`), the runs before
  included, and from each open step below it that shares its thread in turn (an agent one graph
  deeper), the deepest first. When its state cannot be read and the step is their graph itself,
  they come from the ledger's record of it and of the steps below it that are graphs too, each
  call's results named from below where it was made.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any, Final

from t2_agentic_voice.adapters.langgraph_ledger import RunLedger, calls_of, kind_of

# The result a tool call still open at a cancel gets, so their model's provider takes the thread.
STOPPED: Final = (
    "Stopped: the caller spoke before this returned. It may have run; check before running it "
    "again."
)
# How much of what finished inside a call its result names with their text: the writes and the
# newest results, so many in all (a write over the cap too), each so long.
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
        self._held = frozenset(_ids(messages))
        self._seen = set(self._held)  # the root's messages and those carried, by id
        self._tasks = list(getattr(state, "tasks", None) or ())

    def closed(self, calls: Sequence[Any]) -> list[object]:
        """The results that close the root's `calls` still open, then what is carried from each
        step that shares their thread (the module's docstring)."""
        carried: list[object] = []
        steps: set[str] = set()
        for task in _open(self._tasks):
            found = self._shared(task, (_segment(task),), self._held, self._graph)
            if found is None:
                steps.add(_segment(task))
            else:
                carried += found
        return [*(stopped(call, self._line(call, (), steps, calls)) for call in calls), *carried]

    def _shared(
        self, task: object, at: tuple[str, ...], held: frozenset[str], graph: Any
    ) -> list[object] | None:
        """What is carried from the step `task`, at `at`, and from each step below it that
        shares its thread, when it shares the thread above it, whose messages' ids are `held`;
        None when it does not (the module's docstring)."""
        graph = _graph_of(graph, getattr(task, "name", None))
        state = getattr(task, "state", None)
        values = getattr(state, "values", None)
        found = values.get("messages") if isinstance(values, Mapping) else None
        if not isinstance(found, list) or not found:  # its state unread: the ledger's record
            return None if graph is None or not held else self._from_ledger(at, graph)
        mine = frozenset(_ids(found))
        if not held & mine:
            return None
        steps: set[str] = set()
        deeper: list[object] = []
        for each in _open(getattr(state, "tasks", None) or ()):
            more = self._shared(each, (*at, _segment(each)), mine, graph)
            if more is None:
                steps.add(_segment(each))
            else:
                deeper += more
        return deeper + self._carried([(each, at) for each in found], steps)

    def _from_ledger(self, at: tuple[str, ...], graph: Any) -> list[object]:
        """What the ledger read of the step at `at`, a graph itself, and of the steps below it
        that are graphs too (the module's docstring)."""
        found = [
            (each.message, each.ns)
            for each in self._ledger.inner
            if each.ns[: len(at)] == at and _graphs(graph, each.ns[len(at) :])
        ]
        return self._carried(found, None)

    def _carried(
        self, found: Sequence[tuple[Any, tuple[str, ...]]], steps: set[str] | None
    ) -> list[object]:
        """The messages of `found`, each with where it was made, not seen yet: each AI message
        that calls a tool, then the results of its calls, each call still open closed after
        them, among `steps` open there (the module's docstring)."""
        made: list[Any] = []
        for each, _ in found:
            if calls_of(each) and _id(each) not in {*self._seen, *_ids(made)}:
                made.append(each)
        mine = {id(each) for each in made}
        asked = {_call_id(call) for each in made for call in calls_of(each)}
        answered = {_field(each, "tool_call_id") for each, _ in found if _answers(each, asked)}
        among = [_call_id(call) for each in made for call in calls_of(each)]
        among = [call for call in among if call not in answered]
        carried: list[object] = []
        still: list[Any] = []
        where: tuple[str, ...] = ()
        for each, ns in found:
            if _id(each) in self._seen:  # read twice
                continue
            if id(each) in mine:
                carried += [stopped(call, self._line(call, where, steps, among)) for call in still]
                still = [_call_id(call) for call in calls_of(each)]
                still = [call for call in still if call not in answered]
                where = ns
            elif not _answers(each, asked):
                continue
            carried.append(each)
            self._seen.update(_ids([each]))
        return carried + [stopped(call, self._line(call, where, steps, among)) for call in still]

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
        head = _INSIDE if all(sure for _, sure in found) else _INSIDE_ONE
        return head + _listed([message for message, _ in found], self._ledger.writes)


def _listed(results: Sequence[Any], writes: frozenset[str]) -> str:
    """The `results` a line names (the module's docstring): those of tools in `writes` and the
    newest, up to `MAX_RESULTS` in all, with their text, oldest first; then the rest by name."""
    kept = {at for at, each in enumerate(results) if _tool(each) in writes}
    for at in reversed(range(len(results))):
        if len(kept) >= MAX_RESULTS:
            break
        kept.add(at)
    texts = "; ".join(_named(each) for at, each in enumerate(results) if at in kept)
    rest = Counter(_tool(each) for at, each in enumerate(results) if at not in kept)
    if not rest:
        return texts
    names = ", ".join(name if count == 1 else f"{name} ({count})" for name, count in rest.items())
    return f"{texts}; also finished: {names}"


def _answers(message: object, calls: set[Any]) -> bool:
    """Whether `message` is a tool's result for one of `calls`."""
    return kind_of(message) == "tool" and _field(message, "tool_call_id") in calls


def _tool(message: object) -> str:
    """The tool a result came from, by its `name`; "a tool" when it has none."""
    name = _field(message, "name")
    return name if isinstance(name, str) and name else "a tool"


def _named(message: object) -> str:
    """A tool's result as its line names it: its tool and its text, cut to `MAX_TEXT`."""
    text = _text(message)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT].rstrip() + "…"
    return f'{_tool(message)} returned "{text}"'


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


def _graph_of(graph: Any, name: object) -> Any:
    """The graph that `graph`'s step `name` is (LangGraph's node bound to it); None when it is
    not a graph, or `graph` is not known."""
    nodes = getattr(graph, "nodes", None)
    node = nodes.get(name) if isinstance(nodes, Mapping) and isinstance(name, str) else None
    bound = getattr(node, "bound", None)
    return bound if callable(getattr(bound, "aget_state", None)) else None


def _graphs(graph: Any, below: tuple[str, ...]) -> bool:
    """Whether each step of the namespace `below`, from `graph` down, is a graph itself."""
    for segment in below:
        graph = _graph_of(graph, segment.partition(":")[0])
        if graph is None:
            return False
    return True


def _open(tasks: Sequence[Any]) -> list[Any]:
    """The tasks of a step still open: those with no result."""
    return [task for task in tasks if getattr(task, "result", None) is None]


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
