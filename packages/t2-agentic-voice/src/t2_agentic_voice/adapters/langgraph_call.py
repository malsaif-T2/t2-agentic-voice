"""One call's brain on a team's LangGraph agent (D-150): `TeamCall`, the `CallBrain` that
`TeamAgent.for_call` opens (adapters/team_agent.py) on its own copy of their graph, one thread.

- **A run** is one turn: its input, the run's own task driving their graph
  (adapters/langgraph_drive.py), and what it says read from its queue as it comes. The input is
  the words as one user message (`{"messages": [{"role": "user", "content": ...}]}`), or the
  team's `inputs` of the turn, handed a turn whose `words` are the words to send and whose
  `earlier` is empty (the call's hooks' `given`, adapters/langgraph_hooks.py); or, when the last
  run ended at a pause the caller was asked (adapters/langgraph_pause.py), the turn's words as
  the answer, `Command(resume=...)`. Before each run the call's hooks seed the thread
  (`seeded`), and at the call's end they run the team's `on_end` (`ended`).
- **A cancel** (the talker closed the stream before its end: the caller's new words, a stop, the
  watchdog) puts the run's tag on the fence and cancels its task, without waiting: the reply's
  cancel scope waits 0.1 s. A run that failed is left the same way. Nothing is repaired then.
- **The repair**, at the next run's start, once the old task has ended (at most
  `ABANDON_WAIT_S`), from what was recorded of that run:
  - it was read to its end: nothing to repair, and the turn's words go joined (`TeamTurn.text`:
    the words alone, unless a start was cut before its run began; an answer the caller cut as it
    played stays whole in their thread);
  - it ended at a pause the caller was asked: the words answer it, unless a stop said alone came
    between or the team's `answer` failed. The team's `answer` works on a thread, so a cancel can
    land while it does, before any run began: when the paused run was read to its end, the words
    of the turns cut so are joined to the answer (`TeamTurn.text`), since none reached their
    thread. Without an answer, as for a pause that could not be said, the pause is closed: the
    thread is kept, and the input is the closing results (below), then the new words, a new turn
    (a graph with no `messages` gets its `inputs` alone: any new input drops the pause);
  - a tool of the run finished: the thread is kept as it is, and the input is each finished
    result that is only a pending write, as it is, then a result saying it was stopped for each
    tool call still without one, then the new words alone (adapters/langgraph_threads.py's
    `closing`): their agent never runs a tool twice for our restart, and the thread a provider
    reads stays whole;
  - otherwise the thread goes back to the checkpoint before that run (deleted when that was its
    start), and the input is the closing results that run's input began with, again, then the
    turns' words joined (`TeamTurn.text`; the new words alone after a stop said alone), less
    the earlier turns the thread already keeps;
  - a graph with no `messages` always goes back, and gets `inputs` of the joined words.
- **A run that resumed a pause**, cut, is repaired by the same two rules, judged on that run:
  - a tool finished in it (an approved write ran), or one had finished beside the pause when it
    started: the thread is kept and closed as above, then the new words alone when a tool
    finished in it, or the turns' words joined when not (the caller's answer never reached the
    thread);
  - otherwise the thread goes back to the paused checkpoint by a fork, never by streaming from
    that checkpoint's own id, which would replay the earlier answer; then, when the caller's new
    words restarted it, the pause is answered again with the turns' words joined, and when not
    (a stop, a failure, the watchdog), the pause is closed. The plain rule would run an
    approved write twice, and a fork would drop a result that finished beside the pause.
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
from t2_agentic_voice.adapters.langgraph_pause import Asked, OnPause
from t2_agentic_voice.adapters.langgraph_stream import Answer, OnProgress, SpeakMode, StreamReader
from t2_agentic_voice.adapters.langgraph_threads import closing, fork_back, thread_now
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import (
    BrainCall,
    BrainEvent,
    TeamProgress,
    TeamTurn,
)

log = get_logger(__name__)

# How long the next run, or the call's end, waits for a cancelled run's task to end.
ABANDON_WAIT_S: Final = 1.0
# The `configurable` key that carries the turn's language tag (the module's docstring).
LANGUAGE_KEY: Final = "t2v_language"


@dataclass(frozen=True)
class GraphPlan:
    """How every call runs a team's graph (adapters/team_agent.py): how it speaks (`speak`, and
    `speak_nodes`, None: every root step), whether the graph has `messages`, the team's `inputs`
    (`inputs_two`: of the turn and the thread's values), the team's `config` merged into each
    run's, the team's `on_pause` (of two parameters), `answer`, `on_progress`, `on_start` and
    `on_end`, the steps and tools it names as `writes`, and its fixed runtime `context`."""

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

    @property
    def final(self) -> bool:
        """Whether the graph speaks at its run's end (`speak="final"`)."""
        return self.speak == "final"


@dataclass(frozen=True)
class _Input:
    given: Any
    prefix: tuple[object, ...] = ()
    kept: tuple[str, ...] = ()
    resumes: Asked | None = None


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
            beside=now.pending,
            ledger=RunLedger(plan.writes),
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

    async def _input(self, turn: TeamTurn) -> _Input:
        """The run's input, after the repair of the last run (the module's docstring)."""
        live = self._book.live()
        if live is not None:  # its reader never closed it: cancelled now
            self._cut(live)
        last = self._book.last
        if last is None:
            return await self._given(turn, _rejoined(turn, ()))
        if last.clean and not last.paused:
            return await self._given(turn, turn.text)
        if not await last.wait(wait_s=ABANDON_WAIT_S):
            log.warning("team_agent_run_left_fenced", run_id=last.id)
        if last.paused:
            return await self._answer(turn, last)
        if last.resumes is not None:
            return await self._after_resume(turn, last, last.resumes)
        if self._plan.messages:
            closed = await closing(self._graph, self._thread, before=last.before)
            if closed.finished:
                return await self._given(turn, turn.words, closed.messages, turn.earlier)
        await fork_back(self._graph, self._thread, to=last.checkpoint)
        log.info("team_agent_rolled_back", run_id=last.id)
        return await self._given(turn, _rejoined(turn, last.kept), last.prefix, last.kept)

    async def _answer(self, turn: TeamTurn, last: QueuedRun) -> _Input:
        """The input after `last`, a run that ended at a pause (the module's docstring)."""
        if last.asked is not None and not turn.after_stop:
            words = turn.text if last.clean else turn.words
            made = await self._resumed(last.asked, words)
            if made is not None:
                return made
        return await self._closed(turn)

    async def _after_resume(self, turn: TeamTurn, last: QueuedRun, asked: Asked) -> _Input:
        """The input after `last`, a run that resumed `asked`'s pause, was cut (the module's
        docstring)."""
        if self._plan.messages:
            closed = await closing(self._graph, self._thread, before=last.before)
            if closed.answered - last.answered:  # a tool finished in it
                return await self._given(turn, turn.words, closed.messages, turn.earlier)
            if last.beside:
                return await self._given(turn, _rejoined(turn, ()), closed.messages)
        await fork_back(self._graph, self._thread, to=last.checkpoint)
        log.info("team_agent_rolled_back", run_id=last.id)
        if turn.earlier and not turn.after_stop:  # the caller's new words restarted it
            made = await self._resumed(asked.anew(), turn.text)
            if made is not None:
                return made
        return await self._closed(turn)

    async def _resumed(self, asked: Asked, words: str) -> _Input | None:
        """The input that answers `asked`'s pause with `words`; None when the team's `answer`
        fails (the pause is then closed)."""
        try:
            command = await asked.resume(words)
        except Exception as error:  # the team's answer: logged by its type only
            log.warning("team_agent_pause_answer_failed", error_type=type(error).__name__)
            return None
        return _Input(command, resumes=asked)

    async def _closed(self, turn: TeamTurn) -> _Input:
        """The input that closes the pause the thread waits at: its closing results, then the
        turn's words as a new turn (the module's docstring)."""
        if not self._plan.messages:
            return await self._given(turn, _rejoined(turn, ()))
        closed = await closing(self._graph, self._thread, before=frozenset())
        return await self._given(turn, _rejoined(turn, ()), closed.messages)

    async def _given(
        self,
        turn: TeamTurn,
        words: str,
        prefix: tuple[object, ...] = (),
        kept: tuple[str, ...] = (),
    ) -> _Input:
        shaped = await self._hooks.given(turn.model_copy(update={"words": words, "earlier": ()}))
        if shaped is None:
            given: dict[str, Any] = {"messages": [*prefix, {"role": "user", "content": words}]}
            return _Input(given, prefix, kept)
        given = dict(shaped)
        if prefix:
            sent = given.get("messages")
            given["messages"] = [*prefix, *(sent if isinstance(sent, list) else [])]
        return _Input(given, prefix, kept)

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
