"""One call's brain on a team's LangGraph agent (D-150): `TeamCall`, the `CallBrain` that
`TeamAgent.for_call` opens (adapters/team_agent.py) on its own copy of their graph, one thread.

- **A run** is one turn: its input, the run's own task driving their graph
  (adapters/langgraph_drive.py), and what it says read from its queue as it comes. The input is
  the repair's (adapters/langgraph_repair.py), from what was recorded of the run before: the
  words as one user message, or the team's `inputs` of the turn (the call's hooks' `given`,
  adapters/langgraph_hooks.py), after the results that close a cut run's tool calls (written into
  the thread before the run instead, for a graph whose input has no `messages`); or, when the
  last run ended at a pause the caller was asked (adapters/langgraph_pause.py), the turn's words
  as the answer, `Command(resume=...)`. Before each run the call's hooks seed the thread
  (`seeded`), and at the call's end they run the team's `on_end` (`ended`).
- **The run's record** (adapters/agent_run.py): the checkpoint and messages it started from, the
  input's closing results and kept turns, the pause it answers, and its ledger of what it did at
  every depth (adapters/langgraph_ledger.py, read from the stream with the team's `writes`; a run
  that resumes a pause starts it with what the paused run finished below the root).
- **A cancel** (the talker closed the stream before its end: the caller's new words, a stop, the
  watchdog) puts the run's tag on the fence and cancels its task, without waiting: the reply's
  cancel scope waits 0.1 s. A run that failed is left the same way. Nothing is repaired then:
  the repair waits for the next run's start (D-152: a write runs once, and a pause is answered
  once).
- **`aclose`** fences every run of the call, cancels a live one, waits for it at most
  `ABANDON_WAIT_S`, deletes the call's thread, then runs the team's `on_end`.
- **The run's config** is the team's `config`, with our thread, our run's tag (the fence's) and
  the language tag the turn is answered in (`TeamTurn.language`: read from its words, not the
  one it was heard in) under `LANGUAGE_KEY` in its `configurable`, so a tool of theirs can word a
  line of its own in the caller's language (`get_config()`); their own keys are kept, and the
  tag never reaches their thread's messages. The team's fixed runtime `context`, when given, goes
  to every run (D-154).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from t2_agentic_voice.adapters.agent_run import QueuedRun, RunBook, guarded, new_run_id
from t2_agentic_voice.adapters.langgraph_drive import drive, stream_modes
from t2_agentic_voice.adapters.langgraph_fence import RUN_TAG, Fence
from t2_agentic_voice.adapters.langgraph_hooks import CallHooks, Inputs, OnEnd, OnStart
from t2_agentic_voice.adapters.langgraph_ledger import RunLedger
from t2_agentic_voice.adapters.langgraph_pause import OnPause
from t2_agentic_voice.adapters.langgraph_repair import ABANDON_WAIT_S, Repair, RunInput
from t2_agentic_voice.adapters.langgraph_stream import Answer, OnProgress, SpeakMode, StreamReader
from t2_agentic_voice.adapters.langgraph_threads import thread_now
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import (
    BrainCall,
    BrainEvent,
    TeamProgress,
    TeamTurn,
)

log = get_logger(__name__)

# The `configurable` key that carries the turn's language tag (the module's docstring).
LANGUAGE_KEY: Final = "t2v_language"


@dataclass(frozen=True)
class GraphPlan:
    """How every call runs a team's graph (adapters/team_agent.py): how it speaks (`speak`, and
    `speak_nodes`, None: every root step), whether the graph has `messages`, the team's `inputs`
    (`inputs_two`: of the turn and the thread's values), the team's `config` merged into each
    run's, the team's `on_pause` (of two parameters), `answer`, `on_progress`, `on_start` and
    `on_end`, the steps and tools it names as `writes`, its fixed runtime `context`, and
    `closing_as`, the root step a cut run's closing results are written into the thread as when
    the graph's input has no `messages` (adapters/langgraph_threads.py's `closing_step`; None:
    they go in the input)."""

    speak: SpeakMode
    speak_nodes: frozenset[str] | None
    messages: bool
    inputs: Inputs | None
    config: Mapping[str, Any]
    on_pause: OnPause | None = None
    inputs_two: bool = False
    answer: Answer | None = None
    on_progress: OnProgress | None = None
    on_start: OnStart | None = None
    on_end: OnEnd | None = None
    writes: frozenset[str] = frozenset()
    context: object = None
    closing_as: str | None = None

    @property
    def final(self) -> bool:
        """Whether the graph speaks at its run's end (`speak="final"`)."""
        return self.speak == "final"


class TeamCall:
    """One call's brain on our copy of their graph (the module's docstring): `graph`, the copy;
    `fence`, the call's fence; `thread_id`, the call's thread; `plan`, how it runs; `call`, the
    call; `hooks`, the team's hooks for it."""

    def __init__(
        self,
        *,
        graph: Any,
        fence: Fence,
        thread_id: str,
        plan: GraphPlan,
        call: BrainCall,
        hooks: CallHooks,
    ) -> None:
        self._graph, self._fence, self._thread, self._plan = graph, fence, thread_id, plan
        self._call, self._hooks = call, hooks
        self._book = RunBook()
        self._repair = Repair(
            graph=graph,
            thread_id=thread_id,
            messages=plan.messages,
            writes=plan.writes,
            hooks=hooks,
            closing_as=plan.closing_as,
        )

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
        await self._hooks.ended()

    def _cut(self, run: QueuedRun) -> None:
        self._fence.close(run.id)
        run.abandon()

    async def _start(self, turn: TeamTurn) -> QueuedRun:
        await self._hooks.seeded()
        made = await self._input(turn)
        now = await thread_now(self._graph, self._thread)
        plan = self._plan
        reader = StreamReader(
            speak=plan.speak,
            speak_nodes=plan.speak_nodes,
            before=now.message_ids,
            progress=_progress_of(plan.on_progress, turn),
        )
        run = QueuedRun(
            id=new_run_id(),
            checkpoint=now.checkpoint,
            before=now.message_ids,
            prefix=made.prefix,
            kept=made.kept,
            resumes=made.resumes,
            answered=now.answered,
            ledger=RunLedger(plan.writes, resumed=self._paused_ledger(made)),
        )
        self._book.begin(run)
        work = drive(
            self._graph,
            made.given,
            self._config(run.id, turn.language),
            run=run,
            thread_id=self._thread,
            reader=reader,
            final=plan.final,
            turn=turn,
            on_pause=plan.on_pause,
            answer=plan.answer,
            modes=stream_modes(plan.writes, plan.on_progress),
            context=plan.context,
        )
        run.drive(guarded(run, work))
        return run

    async def _input(self, turn: TeamTurn) -> RunInput:
        """The run's input, after the repair of the last run (the module's docstring)."""
        live = self._book.live()
        if live is not None:  # its reader never closed it: cancelled now
            self._cut(live)
        return await self._repair.input(turn, self._book.last)

    def _paused_ledger(self, made: RunInput) -> RunLedger | None:
        """The ledger of the paused run that `made` resumes, if it resumes one."""
        last = self._book.last
        return last.ledger if made.resumes is not None and last is not None else None

    def _config(self, run_id: str, language: str) -> dict[str, Any]:
        """The team's config, with our thread, the run's tag and the turn's `language`."""
        config = dict(self._plan.config)
        configurable = config.get("configurable")
        theirs = dict(configurable) if isinstance(configurable, Mapping) else {}
        ours = {"thread_id": self._thread, RUN_TAG: run_id, LANGUAGE_KEY: language}
        config["configurable"] = {**theirs, **ours}
        return config


def _progress_of(
    on_progress: OnProgress | None, turn: TeamTurn
) -> Callable[[TeamProgress], str | None] | None:
    """The team's `on_progress` for the run over `turn`, if they gave one."""
    if on_progress is None:
        return None
    return lambda event: on_progress(event, turn)
