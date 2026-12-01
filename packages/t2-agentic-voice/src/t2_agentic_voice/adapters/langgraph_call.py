"""One call's brain on a team's LangGraph agent (D-150): `TeamCall`, the `CallBrain` that
`TeamAgent.for_call` opens (adapters/team_agent.py) on its own copy of their graph, one thread.

- **A run** is one turn: its input, the run's own task driving their graph
  (adapters/langgraph_drive.py), and what it says read from its queue as it comes. The input is
  the words as one user message (`{"messages": [{"role": "user", "content": ...}]}`), or the
  team's `inputs` of the turn, handed a turn whose `words` are the words to send and whose
  `earlier` is empty.
- **A cancel** (the talker closed the stream before its end: the caller's new words, a stop, the
  watchdog) puts the run's tag on the fence and cancels its task, without waiting: the reply's
  cancel scope waits 0.1 s. A run that failed is left the same way. Nothing is repaired then.
- **The repair**, at the next run's start, once the old task has ended (at most
  `ABANDON_WAIT_S`), from what was recorded of that run:
  - it was read to its end: nothing to repair, and the new words go alone (an answer the caller
    cut as it played stays whole in their thread);
  - their agent waited for an answer (a pause), or a tool of the run finished: the thread is kept
    as it is, and the input is each finished result that is only a pending write, as it is, then
    a result saying it was stopped for each tool call still without one, then the new words
    alone (adapters/langgraph_threads.py's `closing`): their agent never runs a tool twice for
    our restart, and the thread a provider reads stays whole;
  - otherwise the thread goes back to the checkpoint before that run (deleted when that was its
    start), and the input is the closing results that run's input began with, again, then the
    turns' words joined (`TeamTurn.text`; the new words alone after a stop said alone), less
    the earlier turns the thread already keeps;
  - a graph with no `messages` always goes back, and gets `inputs` of the joined words.
- **`aclose`** fences every run of the call, cancels a live one, waits for it at most
  `ABANDON_WAIT_S`, and deletes the call's thread.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from t2_agentic_voice.adapters.agent_run import QueuedRun, RunBook, guarded, new_run_id
from t2_agentic_voice.adapters.langgraph_drive import drive
from t2_agentic_voice.adapters.langgraph_fence import RUN_TAG, Fence
from t2_agentic_voice.adapters.langgraph_stream import StreamReader
from t2_agentic_voice.adapters.langgraph_threads import closing, fork_back, thread_now
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import BrainEvent, TeamTurn

log = get_logger(__name__)

# How long the next run, or the call's end, waits for a cancelled run's task to end.
ABANDON_WAIT_S: Final = 1.0

# A team's own input for a turn.
type Inputs = Callable[[TeamTurn], Mapping[str, object]]


@dataclass(frozen=True)
class GraphPlan:
    """How every call runs a team's graph: `speak_nodes` (None: every root step), `final`
    (`speak="final"`), whether the graph has `messages`, the team's `inputs`, and the team's
    `config` merged into each run's."""

    speak_nodes: frozenset[str] | None
    final: bool
    messages: bool
    inputs: Inputs | None
    config: Mapping[str, Any]


@dataclass(frozen=True)
class _Input:
    given: Any
    prefix: tuple[object, ...] = ()
    kept: tuple[str, ...] = ()


def _rejoined(turn: TeamTurn, kept: tuple[str, ...]) -> str:
    """The words a rolled-back run's turns send: none of the earlier ones after a stop said
    alone, and none the thread already keeps (`kept`, when `earlier` starts with them)."""
    if turn.after_stop:
        return turn.words
    earlier = turn.earlier
    if kept and earlier[: len(kept)] == kept:
        earlier = earlier[len(kept) :]
    return " ".join((*earlier, turn.words))


class TeamCall:
    """One call's brain on our copy of their graph (the module's docstring): `graph`, the copy;
    `fence`, the call's fence; `thread_id`, the call's thread; `plan`, how it runs."""

    def __init__(self, *, graph: Any, fence: Fence, thread_id: str, plan: GraphPlan) -> None:
        self._graph, self._fence, self._thread, self._plan = graph, fence, thread_id, plan
        self._book = RunBook()

    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        """Their agent's run over `turn`, as it comes (the module's docstring)."""
        run = await self._start(turn)
        whole = False
        try:
            while (event := await run.next()) is not None:
                yield event
            whole = run.finish()
        finally:
            if not whole:
                self._cut(run)

    async def aclose(self) -> None:
        """Ends the call's brain (the module's docstring)."""
        for each in self._book.runs():
            self._fence.close(each.id)
        last = self._book.last
        if last is not None:
            last.abandon()
            if not await last.wait(wait_s=ABANDON_WAIT_S):
                log.warning("team_agent_run_left_fenced", run_id=last.id)
        await self._graph.checkpointer.adelete_thread(self._thread)

    def _cut(self, run: QueuedRun) -> None:
        self._fence.close(run.id)
        run.abandon()

    async def _start(self, turn: TeamTurn) -> QueuedRun:
        made = await self._input(turn)
        now = await thread_now(self._graph, self._thread)
        run = QueuedRun(
            id=new_run_id(),
            checkpoint=now.checkpoint,
            before=now.message_ids,
            prefix=made.prefix,
            kept=made.kept,
        )
        self._book.begin(run)
        plan = self._plan
        reader = StreamReader(speak_nodes=plan.speak_nodes, stream=not plan.final)
        work = drive(
            self._graph,
            made.given,
            self._config(run.id),
            run=run,
            thread_id=self._thread,
            reader=reader,
            final=plan.final,
        )
        run.drive(guarded(run, work))
        return run

    async def _input(self, turn: TeamTurn) -> _Input:
        """The run's input, after the repair of the last run (the module's docstring)."""
        live = self._book.live()
        if live is not None:  # its reader never closed it: cancelled now
            self._cut(live)
        last = self._book.last
        if last is None:
            return self._given(turn, _rejoined(turn, ()))
        if last.clean and not last.paused:
            return self._given(turn, turn.words)
        if not await last.wait(wait_s=ABANDON_WAIT_S):
            log.warning("team_agent_run_left_fenced", run_id=last.id)
        if self._plan.messages:
            closed = await closing(self._graph, self._thread, before=last.before)
            if last.paused or closed.finished:
                return self._given(turn, turn.words, closed.messages, turn.earlier)
        await fork_back(self._graph, self._thread, to=last.checkpoint)
        log.info("team_agent_rolled_back", run_id=last.id)
        return self._given(turn, _rejoined(turn, last.kept), last.prefix, last.kept)

    def _given(
        self,
        turn: TeamTurn,
        words: str,
        prefix: tuple[object, ...] = (),
        kept: tuple[str, ...] = (),
    ) -> _Input:
        inputs = self._plan.inputs
        if inputs is None:
            given: dict[str, Any] = {"messages": [*prefix, {"role": "user", "content": words}]}
            return _Input(given, prefix, kept)
        given = dict(inputs(turn.model_copy(update={"words": words, "earlier": ()})))
        if prefix:
            sent = given.get("messages")
            given["messages"] = [*prefix, *(sent if isinstance(sent, list) else [])]
        return _Input(given, prefix, kept)

    def _config(self, run_id: str) -> dict[str, Any]:
        """The team's config, with our thread and the run's tag."""
        config = dict(self._plan.config)
        configurable = config.get("configurable")
        theirs = dict(configurable) if isinstance(configurable, Mapping) else {}
        config["configurable"] = {**theirs, "thread_id": self._thread, RUN_TAG: run_id}
        return config
