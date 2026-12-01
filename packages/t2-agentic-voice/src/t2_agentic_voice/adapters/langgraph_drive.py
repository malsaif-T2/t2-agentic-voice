"""One run of their graph, from its input to its end, in the run's own task (D-150).

- **The stream.** One `astream` of our copy of their graph, with the run's config (its thread
  and our run's tag), `stream_mode=["messages", "custom", "updates"]`, `version="v2"` and
  `subgraphs=True`, inside `aclosing`, so a cancel closes the stream and nothing is written after
  it. Each part goes through the stream reader (adapters/langgraph_stream.py) to the run.
- **The end.** The thread is read once more: under `speak="final"`, the last AI message the run
  added is said whole; and when their agent ended the run waiting for an answer, the run says
  the pause's question when it can be said (adapters/langgraph_pause.py, the team's `on_pause`
  on a thread), else `BrainPause(line=None)`, and notes it with the way to answer it, so the
  next run answers or closes the pause (adapters/langgraph_call.py). Both kinds of pause end
  the stream with no error: a pending `interrupt()` (`state.interrupts`), and a static one
  (`interrupt_before` or `interrupt_after`, seen only in `state.next`, the steps still due,
  which a run that ends has none of), which has no value and is never said.
- **A failure** raises out of here, to the run's guard (adapters/agent_run.py): it is never
  retried.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Mapping
from typing import Any, Final

from t2_agentic_voice.adapters.agent_run import QueuedRun
from t2_agentic_voice.adapters.langgraph_fence import run_config
from t2_agentic_voice.adapters.langgraph_pause import OnPause, asked_of
from t2_agentic_voice.adapters.langgraph_stream import StreamReader, final_answer
from t2_agentic_voice.domain.ports.brain import BrainPause, BrainText

# What a run's stream holds: their model's words, their own lines, and each step's end.
STREAM_MODES: Final = ("messages", "custom", "updates")


async def drive(
    graph: Any,
    given: Any,
    config: Mapping[str, Any],
    *,
    run: QueuedRun,
    thread_id: str,
    reader: StreamReader,
    final: bool,
    on_pause: OnPause | None = None,
) -> None:
    """Run their graph once for `run`, from `given` (the module's docstring)."""
    stream = graph.astream(
        given, dict(config), stream_mode=list(STREAM_MODES), subgraphs=True, version="v2"
    )
    async with contextlib.aclosing(stream) as parts:
        async for part in parts:
            if isinstance(part, Mapping):
                for event in reader.read(part):
                    run.put(event)
    state = await graph.aget_state(run_config(thread_id))
    if final:
        values = getattr(state, "values", None)
        answer = final_answer(values, before=run.before) if isinstance(values, Mapping) else None
        if answer:
            run.put(BrainText(text=answer))
    interrupts = tuple(getattr(state, "interrupts", None) or ())
    if interrupts or getattr(state, "next", None):
        asked = await asyncio.to_thread(asked_of, interrupts, on_pause)
        run.pause(asked)
        run.put(BrainPause(line=None if asked is None else asked.line))
