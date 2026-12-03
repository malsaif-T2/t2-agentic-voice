"""The thread operations on our copy of their graph (D-150, D-152): what the thread holds when a
run starts, a fork back to the checkpoint before a run, and what closes a cancelled run's tool
calls.

- **When a run starts** (`thread_now`): the thread's latest checkpoint id, or `THREAD_START` on a
  thread nothing was written to yet, the ids of its messages, and the tool calls with a result.
- **A fork back** writes the state at a checkpoint again as the thread's newest one (an update of
  no values, written as LangGraph's own `__copy__` step), so the turns after it are no longer the
  thread's, however often it is done. Back to `THREAD_START`, the thread is deleted: empty.
- **Closing a run's tool calls** (`closing`), read once its task has ended, for any graph. A tool
  call is answered by a tool's result in the saved thread, or by a finished tool's result that is
  only a pending write of the step still open (`aget_state().tasks[*].result`), which a new input
  drops: so the state's values, which show the pending writes as if saved, never decide it. The
  run finished a tool when one of its own model's calls (a message not in `before`: the thread
  before it, and the messages its input carried) has either. The closing messages are each
  pending result, as it is, then a result saying it was stopped for each call still without one
  (`STOPPED`, with what finished inside the call), then the messages carried from a step that
  shares their thread and never ended (adapters/langgraph_inner.py, from the step's state or the
  run's ledger, adapters/langgraph_ledger.py). The state is always read with each open step's
  own (`subgraphs=True`), since a step keeps what it did in the runs before too; when that read
  fails, it is logged by the error's type (`team_agent_inner_state_unread`) and the root's alone
  is read. `due` names the thread's open steps, read in the same call, and `checkpoint` is the
  checkpoint all of it was read at. A graph with no `messages` finished no tool and has no
  closing messages.
- **Writing the closing messages into the thread** (`carry`), for a graph whose input has no
  `messages` though its state has them (`StateGraph(..., input_schema=...)`, as
  agents-from-scratch's email assistant and data-enrichment are): LangGraph's start writes only
  the input's keys and drops the rest with no error, so closing messages put in the input would
  never reach their thread. They are written as an update of the thread instead
  (`aupdate_state`), as one of its root steps (`closing_step`, read once from the graph's
  builder; None when its input takes `messages` or its schema cannot be read, and the closing
  messages then go in the input, as they always did). An update runs the writers of the step it
  is written as, the paths of that step's branches among them, which are their code; and it
  makes due the steps that step's edges lead to. So the step is, in the order the steps were
  added: the first with no branch and no edge but to the end (a step that ends by LangGraph's
  `Command`, as the email assistant's router does), which runs none of their code and makes no
  step due; else the first with no branch, whose edges make steps due that the run's new input
  discards, as LangGraph discards every unfinished step of a thread given a new input (a step a
  join starts from counts as one with an edge, since a join keeps its mark); else the first
  step. Never LangGraph's own choice when no step is named (the step that ran last), which can
  be its start, whose writers keep only the input's keys, or none when two steps ran last
  together. A pending pause is dropped by the new input, as before. A write that fails is
  raised, logged by its type (`team_agent_closing_unwritten`).
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Final

from t2_agentic_voice.adapters.agent_run import Checkpoint
from t2_agentic_voice.adapters.langgraph_fence import run_config
from t2_agentic_voice.adapters.langgraph_inner import STOPPED as STOPPED
from t2_agentic_voice.adapters.langgraph_inner import Below
from t2_agentic_voice.adapters.langgraph_ledger import RunLedger
from t2_agentic_voice.core.logging import get_logger

log = get_logger(__name__)

# The checkpoint before a thread's first write; a fork back to it empties the thread.
THREAD_START: Final[Checkpoint] = "thread-start"
# LangGraph's step name for an update that copies a checkpoint forward.
_COPY_NODE: Final = "__copy__"
# LangGraph's name for a graph's end: an edge to it makes no step due.
_END: Final = "__end__"


@dataclass(frozen=True)
class ThreadNow:
    """What a thread holds when a run starts: its latest `checkpoint`, its `message_ids`, and the
    tool calls `answered` (the module's docstring)."""

    checkpoint: Checkpoint
    message_ids: frozenset[str]
    answered: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Closing:
    """What closes a cancelled run's tool calls (the module's docstring): whether a tool of the
    run `finished`, the `messages` to send before the caller's words, the tool calls `answered`
    now, saved or pending, the names of the steps still `due`, and the `checkpoint` all of it
    was read at."""

    finished: bool
    messages: tuple[object, ...]
    answered: frozenset[str] = frozenset()
    due: frozenset[str] = frozenset()
    checkpoint: Checkpoint = THREAD_START


def _messages(state: object) -> list[Any]:
    values = getattr(state, "values", None)
    found = values.get("messages") if isinstance(values, Mapping) else None
    return list(found) if isinstance(found, list) else []


def _ids(messages: list[Any]) -> Iterator[str]:
    for each in messages:
        found = getattr(each, "id", None)
        if isinstance(found, str):
            yield found


def _checkpoint(state: object) -> Checkpoint:
    """The id of the checkpoint `state` was read at; `THREAD_START` on an empty thread."""
    configurable = (getattr(state, "config", None) or {}).get("configurable") or {}
    found = configurable.get("checkpoint_id")
    return found if isinstance(found, str) else THREAD_START


async def thread_now(graph: Any, thread_id: str) -> ThreadNow:
    """What `thread_id` holds now (the module's docstring)."""
    state = await graph.aget_state(run_config(thread_id))
    messages = _messages(state)
    return ThreadNow(
        _checkpoint(state),
        frozenset(_ids(messages)),
        _answered(messages, list(_pending(state))),
    )


async def fork_back(graph: Any, thread_id: str, *, to: Checkpoint) -> None:
    """Make the state at `to` the newest of `thread_id` (the module's docstring)."""
    if to == THREAD_START:
        await graph.checkpointer.adelete_thread(thread_id)
        return
    at = run_config(thread_id, checkpoint_ns="", checkpoint_id=to)
    await graph.aupdate_state(at, None, as_node=_COPY_NODE)


def _answered(messages: list[Any], pending: list[Any]) -> frozenset[str]:
    """The tool calls with a result: a tool's message in the state's values (which show the
    pending results too) or a pending result."""
    tools = (each for each in (*messages, *pending) if getattr(each, "type", None) == "tool")
    found = (getattr(each, "tool_call_id", None) for each in tools)
    return frozenset(each for each in found if isinstance(each, str))


def _pending(state: object) -> Iterator[Any]:
    """The tool results of the tasks of the step still open that finished."""
    for task in getattr(state, "tasks", None) or ():
        result = getattr(task, "result", None)
        found = result.get("messages") if isinstance(result, Mapping) else None
        for each in found if isinstance(found, list) else [found]:
            if getattr(each, "type", None) == "tool":
                yield each


async def _read(graph: Any, thread_id: str) -> Any:
    """The thread's state, with each open step's own (the module's docstring)."""
    config = run_config(thread_id)
    try:
        return await graph.aget_state(config, subgraphs=True)
    except Exception as error:  # a step's own state: read without it
        log.warning("team_agent_inner_state_unread", error_type=type(error).__name__)
    return await graph.aget_state(config)


async def closing(
    graph: Any, thread_id: str, *, before: frozenset[str], ledger: RunLedger | None = None
) -> Closing:
    """What closes the tool calls of the run that started on `before`'s messages, with what its
    `ledger` read below the root (the module's docstring)."""
    ledger = RunLedger() if ledger is None else ledger
    state = await _read(graph, thread_id)
    pending = list(_pending(state))
    finished = {getattr(each, "tool_call_id", None) for each in pending}
    messages = _messages(state)
    tools = [each for each in messages if getattr(each, "type", None) == "tool"]
    saved = {getattr(each, "tool_call_id", None) for each in tools} - finished
    calls = [
        (getattr(message, "id", None), call.get("id"))
        for message in messages
        if getattr(message, "type", None) == "ai"
        for call in getattr(message, "tool_calls", None) or ()
    ]
    answered = saved | finished
    ran = any(call in answered for message, call in calls if message not in before)
    still = [call for _, call in calls if call not in answered]
    closed = Below(graph, state, messages, ledger).closed(still)
    return Closing(
        finished=ran,
        messages=(*pending, *closed),
        answered=_answered(messages, pending),
        due=frozenset(_due(state)),
        checkpoint=_checkpoint(state),
    )


def _due(state: object) -> Iterator[str]:
    """The names of the thread's open steps."""
    for task in getattr(state, "tasks", None) or ():
        name = getattr(task, "name", None)
        if isinstance(name, str):
            yield name


def closing_step(graph: object) -> str | None:
    """The root step of `graph` the closing messages are written as (the module's docstring);
    None when its input takes `messages`, or its schema cannot be read."""
    builder = getattr(graph, "builder", None)
    schemas = getattr(builder, "schemas", None)
    if not isinstance(schemas, Mapping):
        return None
    taken = schemas.get(getattr(builder, "input_schema", None))
    steps = tuple(each for each in getattr(builder, "nodes", None) or () if isinstance(each, str))
    if not isinstance(taken, Mapping) or "messages" in taken or not steps:
        return None
    branching = getattr(builder, "branches", None) or {}
    edges = {start for start, end in getattr(builder, "edges", None) or () if end != _END}
    joins = getattr(builder, "waiting_edges", None) or ()
    edges.update(start for starts, _ in joins for start in starts)
    return min(steps, key=lambda step: (step in branching, step in edges))


async def carry(graph: Any, thread_id: str, messages: tuple[object, ...], *, as_step: str) -> None:
    """Write `messages`, the closing messages, into `thread_id` as the root step `as_step` (the
    module's docstring)."""
    try:
        await graph.aupdate_state(
            run_config(thread_id), {"messages": list(messages)}, as_node=as_step
        )
    except Exception as error:  # their branches run in it: logged by the error's type only
        log.warning("team_agent_closing_unwritten", error_type=type(error).__name__)
        raise
