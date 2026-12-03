"""The repair at a run's start (D-150, D-152): the input of the next run of their graph, worked out
from what was recorded of the run before it (adapters/agent_run.py), once that run's task has
ended (at most `ABANDON_WAIT_S`). `TeamCall` (adapters/langgraph_call.py) asks it for every run.

- **The input** is the words as one user message, after the closing results when there are any
  (adapters/langgraph_threads.py's `closing`), or the team's `inputs` of a turn whose `words` are
  the words to send and whose `earlier` is empty (the call's hooks' `given`,
  adapters/langgraph_hooks.py), the closing results put before its messages; or, to answer a
  pause, LangGraph's `Command(resume=...)` (adapters/langgraph_pause.py).
- **After a run read to its end**: nothing to repair, and the turn's words go joined
  (`TeamTurn.text`: the words alone, unless a start was cut before its run began; an answer the
  caller cut as it played stays whole in their thread).
- **After a run that ended at a pause the caller was asked**, the words answer it. The team's
  `answer` works on a thread, so a cancel can land while it does, before any run began: when
  the paused run was read to its end, the words of the turns cut so are joined to the answer
  (`TeamTurn.text`), since none reached their thread. After a stop said alone, the team's
  `after_stop`, when it gave one, makes the value from the caller's next words, and the pause is
  resumed with it once; that value is all their agent gets. Otherwise, as for a pause that could
  not be said, or an `answer` or `after_stop` that raised, the pause is closed: the thread is
  kept, and the input is the closing results, then the turn's words as a new turn (a graph with
  no `messages` gets its `inputs` alone: any new input drops the pause). The stop is kept with
  the paused run until a run begins: words cut while `after_stop` or the close works come after
  the stop too, so the next turn, its words joined, goes the same way.
- **After a run that resumed a pause and was cut** (new words, a stop, a failure or the
  watchdog), the pause is closed, never answered a second time, and the thread is kept. The
  input is the closing results, then the new words alone when a tool finished in that run or its
  ledger keeps it (adapters/langgraph_ledger.py), since the caller's answer was used; else the
  turns' words joined, since the caller's answer never reached their thread as text (the words
  alone after a stop said alone). A graph with no `messages` gets `inputs` of the joined words.
  The new input drops the pending pause and the steps still due: their agent asks again if it
  still needs to.
- **After any other run that was cut or failed**, the thread is kept when a tool of that run
  finished (`Closing.finished`; a call its input carried from the run before is not its own),
  its ledger keeps it, or a step named in `writes` is still due at the root (`Closing.due`, for
  a step whose start never reached the ledger) once the thread moved past the run's start (a
  run cut before LangGraph saved anything leaves the steps the run before it left due, and its
  words never reached the thread). The input is then the closing results and the new words
  alone: their agent never runs a write twice for our restart, and the thread a provider reads
  stays whole. The closing results carry what the run, and the pause it resumed, finished below
  the root (adapters/langgraph_inner.py): a call's result names what finished inside it, and a
  step that shares their thread and never ended gives its own calls and results. Otherwise the
  thread goes back to the checkpoint before that run (deleted when that was its start), and the
  input is the closing results that run's input began with, again, then the turns' words joined
  (`TeamTurn.text`; the new words alone after a stop said alone), less the earlier turns the
  thread already keeps. A graph with no `messages` follows the same rule and gets its `inputs`.
- **A graph whose input has no `messages`** though its state has them (as agents-from-scratch's
  email assistant and data-enrichment are; adapters/langgraph_threads.py's `closing_step`):
  LangGraph's start drops every key its input lacks, so the closing results, on every path
  above, are written into their thread before the run (`carry`), once the team's `inputs` made
  the input, which then holds theirs alone. The run's start is read after the write
  (adapters/langgraph_call.py), so the closing results are among the messages it began with,
  and the checkpoint before it holds them: a roll back to it sends the turns' words alone, never
  writing them again (the "Stopped" results would come again under new ids). A write that fails
  fails the run, before it begins, as any failure of its input does.
- **Logs**: `team_agent_thread_kept` and `team_agent_rolled_back`, each with the run's id only;
  `team_agent_closing_unwritten`, by the error's type only.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, Final

from t2_agentic_voice.adapters.agent_run import QueuedRun
from t2_agentic_voice.adapters.langgraph_hooks import CallHooks
from t2_agentic_voice.adapters.langgraph_pause import Asked
from t2_agentic_voice.adapters.langgraph_threads import Closing, carry, closing, fork_back
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import TeamTurn

log = get_logger(__name__)

# How long the next run, or the call's end, waits for a cancelled run's task to end.
ABANDON_WAIT_S: Final = 1.0


@dataclass(frozen=True)
class RunInput:
    """A run's input (the module's docstring): `given`, what their graph is streamed; `prefix`,
    the closing results it begins with; `kept`, the earlier turns' words its thread already
    holds; `resumes`, the pause it answers, if it answers one."""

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


def _ids_of(messages: tuple[object, ...]) -> frozenset[str]:
    """The ids of `messages` that have one, LangChain messages or dicts."""
    found = (
        each.get("id") if isinstance(each, Mapping) else getattr(each, "id", None)
        for each in messages
    )
    return frozenset(each for each in found if isinstance(each, str))


class Repair:
    """The repair of one call's thread (the module's docstring): `graph`, the call's copy of
    their graph; `thread_id`, its thread; `messages`, whether the graph has `messages`;
    `closing_as`, the root step the closing results are written into the thread as, before the
    run, when its input has no `messages` (None: they go in the input); `writes`, the names the
    team gave; `hooks`, the call's hooks."""

    def __init__(
        self,
        *,
        graph: Any,
        thread_id: str,
        messages: bool,
        writes: Collection[str],
        hooks: CallHooks,
        closing_as: str | None = None,
    ) -> None:
        self._graph, self._thread, self._hooks = graph, thread_id, hooks
        self._messages, self._writes = messages, frozenset(writes)
        self._closing_as = closing_as
        self._stopped: QueuedRun | None = None  # the paused run a stop came after

    async def input(self, turn: TeamTurn, last: QueuedRun | None) -> RunInput:
        """The input of the run over `turn`, after `last`, the call's run before it, if any
        (the module's docstring)."""
        if last is not self._stopped:  # a run began since the stop
            self._stopped = None
        if last is None:
            return await self._given(turn, _rejoined(turn, ()))
        if last.clean and not last.paused:
            return await self._given(turn, turn.text)
        if not await last.wait(wait_s=ABANDON_WAIT_S):
            log.warning("team_agent_run_left_fenced", run_id=last.id)
        if last.paused:
            return await self._answer(turn, last)
        before = last.before | _ids_of(last.prefix)  # the calls its input carried are not its own
        closed = await closing(self._graph, self._thread, before=before, ledger=last.ledger)
        if last.resumes is not None:
            return await self._after_resume(turn, last, closed)
        moved = closed.checkpoint != last.checkpoint  # else `due` is the run before's
        if closed.finished or last.ledger.keeps or (moved and closed.due & self._writes):
            log.info("team_agent_thread_kept", run_id=last.id)
            return await self._given(turn, turn.words, closed.messages, turn.earlier)
        await fork_back(self._graph, self._thread, to=last.checkpoint)
        log.info("team_agent_rolled_back", run_id=last.id)
        words = _rejoined(turn, last.kept)
        return await self._given(turn, words, last.prefix, last.kept, held=True)

    async def _answer(self, turn: TeamTurn, last: QueuedRun) -> RunInput:
        """The input after `last`, a run that ended at a pause (the module's docstring)."""
        if turn.after_stop:
            self._stopped = last
        stopped = self._stopped is last
        asked = last.asked
        if asked is not None and (not stopped or asked.after_stop is not None):
            words = turn.text if last.clean or stopped else turn.words
            made = await self._resumed(asked, words, after_stop=stopped)
            if made is not None:
                return made
        return await self._closed(turn, last)

    async def _after_resume(self, turn: TeamTurn, last: QueuedRun, closed: Closing) -> RunInput:
        """The input after `last`, a run that resumed a pause and was cut: the pause closed,
        the thread kept (the module's docstring)."""
        log.info("team_agent_thread_kept", run_id=last.id)
        if not self._messages:
            return await self._given(turn, _rejoined(turn, ()))
        if closed.answered - last.answered or last.ledger.keeps:
            return await self._given(turn, turn.words, closed.messages, turn.earlier)
        return await self._given(turn, _rejoined(turn, ()), closed.messages)

    async def _resumed(self, asked: Asked, words: str, *, after_stop: bool) -> RunInput | None:
        """The input that answers `asked`'s pause with `words`, by the team's `after_stop` when
        `after_stop` says so; None when their hook fails (the pause is then closed)."""
        try:
            command = await asked.resume(words, after_stop=after_stop)
        except Exception as error:  # the team's hook: logged by its type only
            hook = "after_stop" if after_stop else "answer"
            log.warning(
                "team_agent_pause_answer_failed", hook=hook, error_type=type(error).__name__
            )
            return None
        return RunInput(command, resumes=asked)

    async def _closed(self, turn: TeamTurn, last: QueuedRun) -> RunInput:
        """The input that closes the pause the thread waits at, after `last`: its closing
        results, then the turn's words as a new turn (the module's docstring)."""
        if not self._messages:
            return await self._given(turn, _rejoined(turn, ()))
        closed = await closing(self._graph, self._thread, before=frozenset(), ledger=last.ledger)
        return await self._given(turn, _rejoined(turn, ()), closed.messages)

    async def _given(
        self,
        turn: TeamTurn,
        words: str,
        prefix: tuple[object, ...] = (),
        kept: tuple[str, ...] = (),
        *,
        held: bool = False,
    ) -> RunInput:
        """The input of the run that sends `words`, after `prefix`, the closing results, with
        `kept`, the earlier turns' words the thread holds; `held`: the thread already holds
        `prefix` when the graph's input has no `messages` (a roll back, the module's
        docstring)."""
        shaped = await self._hooks.given(turn.model_copy(update={"words": words, "earlier": ()}))
        sent = prefix
        if self._closing_as is not None:  # their input drops `messages`: written now
            if prefix and not held:
                await carry(self._graph, self._thread, prefix, as_step=self._closing_as)
            sent = ()
        if shaped is None:
            given: dict[str, Any] = {"messages": [*sent, {"role": "user", "content": words}]}
            return RunInput(given, prefix, kept)
        given = dict(shaped)
        if sent:
            theirs = given.get("messages")
            given["messages"] = [*sent, *(theirs if isinstance(theirs, list) else [])]
        return RunInput(given, prefix, kept)
