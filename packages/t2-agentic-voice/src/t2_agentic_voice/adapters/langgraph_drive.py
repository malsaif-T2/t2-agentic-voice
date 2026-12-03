"""One run of their graph, from its input to its end, in the run's own task (D-150, D-153).

- **The stream.** One `astream` of our copy of their graph, with the run's config (its thread
  and our run's tag), the team's fixed runtime `context` when they gave one (D-154), the stream's
  modes (`stream_modes`: `messages`, `custom` and `updates`, and LangGraph's `tasks` when the
  team named `writes` or gave `on_progress`), `version="v2"` and `subgraphs=True`, inside
  `aclosing`, so a cancel closes the stream and nothing is written after it. Each part goes to the
  run's ledger (adapters/langgraph_ledger.py), then through the stream reader
  (adapters/langgraph_stream.py) to the run.
- **The end.** What the reader holds is said (`StreamReader.end`: a model call still held while
  it may be JSON). The thread is read once more. The team's `answer` (D-153), when given, is
  called once with its values, read only, on a worker thread: its text is said whole and ended;
  None or "" says nothing; anything but text fails the run, logged by its type
  (`team_agent_answer_not_text`); a raise fails it. Else, under `speak="final"`, every reply the
  run added is said, oldest first, each ended (adapters/langgraph_replies.py's `replies`). Then,
  when their agent ended the run waiting for an answer, the run says the pause's question when
  it can be said (adapters/langgraph_pause.py, the team's `on_pause` on a thread, shown the
  run's `PauseContext`: the turn's language, caller and call, and the thread's values, read
  only), else `BrainPause(line=None)`, and notes it with the way to answer it, so the next run
  answers or closes the pause (adapters/langgraph_call.py). Both kinds of pause end the stream
  with no error: a pending `interrupt()` (`state.interrupts`), and a static one
  (`interrupt_before` or `interrupt_after`, seen only in `state.next`, the steps still due, which
  a run that ends has none of), which has no value and is never said.
- **A failure** raises out of here, to the run's guard (adapters/agent_run.py): it is never
  retried.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Collection, Mapping
from types import MappingProxyType
from typing import Any, Final

from t2_agentic_voice.adapters.agent_run import QueuedRun
from t2_agentic_voice.adapters.langgraph_fence import run_config
from t2_agentic_voice.adapters.langgraph_pause import OnPause, asked_of
from t2_agentic_voice.adapters.langgraph_replies import replies
from t2_agentic_voice.adapters.langgraph_stream import Answer, OnProgress, StreamReader
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import BrainPause, BrainText, PauseContext, TeamTurn

log = get_logger(__name__)

# What a run's stream holds: their model's words, their own lines, and each step's end.
STREAM_MODES: Final = ("messages", "custom", "updates")
# Each step's start and result, at every depth, for named writes and the team's progress.
_TASKS: Final = "tasks"


def stream_modes(writes: Collection[str], on_progress: OnProgress | None) -> tuple[str, ...]:
    """The stream's modes for a team's `writes` and `on_progress` (the module's docstring)."""
    return (*STREAM_MODES, _TASKS) if writes or on_progress is not None else STREAM_MODES


async def drive(
    graph: Any,
    given: Any,
    config: Mapping[str, Any],
    *,
    run: QueuedRun,
    thread_id: str,
    reader: StreamReader,
    final: bool,
    turn: TeamTurn,
    on_pause: OnPause | None = None,
    answer: Answer | None = None,
    modes: tuple[str, ...] = STREAM_MODES,
    context: object = None,
) -> None:
    """Run their graph once for `run`, from `given`, over `turn` (the module's docstring)."""
    options: dict[str, Any] = {"stream_mode": list(modes), "subgraphs": True, "version": "v2"}
    if context is not None:
        options["context"] = context
    stream = graph.astream(given, dict(config), **options)
    async with contextlib.aclosing(stream) as parts:
        async for part in parts:
            if isinstance(part, Mapping):
                run.ledger.read(part)
                for event in reader.read(part):
                    run.put(event)
    for event in reader.end():
        run.put(event)
    state = await graph.aget_state(run_config(thread_id))
    values = getattr(state, "values", None)
    values = values if isinstance(values, Mapping) else {}
    if answer is not None:
        said = await asyncio.to_thread(_answered, answer, MappingProxyType(dict(values)))
        if said:
            run.put(BrainText(text=said, ends=True))
    elif final:
        for text in replies(values, before=run.before):
            run.put(BrainText(text=text, ends=True))
    interrupts = tuple(getattr(state, "interrupts", None) or ())
    if interrupts or getattr(state, "next", None):
        seen = PauseContext(
            language=turn.language,
            caller=turn.caller,
            call_id=turn.call_id,
            values=MappingProxyType(dict(values)),
        )
        asked = await asyncio.to_thread(asked_of, interrupts, on_pause, seen)
        run.pause(asked)
        run.put(BrainPause(line=None if asked is None else asked.line))


def _answered(answer: Answer, values: Mapping[str, object]) -> str | None:
    """The team's `answer` of `values` (the module's docstring); TypeError when it is not text."""
    said: object = answer(values)
    if said is None or isinstance(said, str):
        return said
    log.warning("team_agent_answer_not_text", answer_type=type(said).__name__)
    raise TypeError("TeamAgent's answer gives the text to say, or None")
