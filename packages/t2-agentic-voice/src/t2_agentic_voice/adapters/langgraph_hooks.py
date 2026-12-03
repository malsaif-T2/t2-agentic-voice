"""A team's per-call hooks (D-154): what `TeamAgent` runs for one call around their agent's runs.
Nothing here holds LangGraph state or loads LangGraph.

- **`on_start(call, thread_id)`** begins when the call's brain is made (`TeamAgent.for_call`).
  It runs on its own daemon thread (`START_THREAD`), with the context variables copied, so it
  runs while our greeting plays. It gives None, a mapping of state values, or LangGraph's
  `StateUpdate(values, as_node)`, read by its shape. An awaitable it gives is awaited on the
  call's loop. A brain made on the call's loop, as the server makes it, begins that wait at
  once, so an async `on_start` also runs while our greeting plays. A brain made off a loop
  begins it at the first run.
- **The seed.** The first run waits for `on_start`, then writes what it gave once
  (`aupdate_state`), as the thread's first checkpoint. A mapping is written as LangGraph picks
  the step: `__start__` on an empty thread, which runs their START branches. A `StateUpdate` is
  written as its `as_node`. Every rollback then goes back to the seed, never to an empty thread.
  A run cancelled while it waits does not stop the write.
- **A failure of `on_start`**, or of its write, is raised by every run of the call, so the caller
  hears the error notice. It is logged once, by its type (`team_agent_on_start_failed`), and
  never retried.
- **`on_end(call, thread_id)`** runs once, at the call's end: after our runs are fenced and the
  thread deleted, and after `on_start` ended, so the two never overlap. It runs on a worker
  thread, even when `on_start` failed, and an awaitable it gives is awaited. A failure is logged
  by its type (`team_agent_on_end_failed`). A seed not written by then never is.
- **`inputs(turn)` or `inputs(turn, values)`** shapes the input of a run from the caller's
  words. It runs on a worker thread, and an awaitable it gives is awaited. A hook of two
  parameters also gets the thread's values, read after the last run's repair, as a read-only
  copy.
- **`on_pause(value)` or `on_pause(value, context)`** says a pause of theirs
  (adapters/langgraph_pause.py); a hook of two parameters also gets the run's `PauseContext`.
- **One or two parameters** (`takes_two`) are decided once, when `TeamAgent` is made, from the
  hook's signature: two or more positional parameters, or `*args`, mean two. A hook of one
  parameter keeps working.

`CallHooks` holds one call's: `TeamAgent.for_call` makes it beside the call's brain
(adapters/langgraph_call.py), which awaits `seeded` before each run, takes each run's input from
`given`, and awaits `ended` at the call's end.
"""

from __future__ import annotations

import asyncio
import contextvars
import inspect
import threading
from collections.abc import Awaitable, Callable, Mapping
from concurrent.futures import Future
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, cast

from t2_agentic_voice.adapters.langgraph_fence import run_config
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import BrainCall, PauseContext, PauseVoice, TeamTurn

if TYPE_CHECKING:  # adapters/langgraph_call.py builds this module's hooks
    from t2_agentic_voice.adapters.langgraph_call import GraphPlan

log = get_logger(__name__)

# What a team's `inputs` gives: their graph's input, or an awaitable of it.
type Given = Mapping[str, object] | Awaitable[Mapping[str, object]]
# A team's `inputs`, of the turn alone or of the turn and the thread's values.
type Inputs = Callable[[TeamTurn], Given] | Callable[[TeamTurn, Mapping[str, object]], Given]
# A team's `on_pause` as they give it, of the pause's value alone or with the run's context.
type TeamOnPause = (
    Callable[[object], PauseVoice | None] | Callable[[object, PauseContext], PauseVoice | None]
)
# A team's `on_start` and `on_end`: the call and its thread's id. `on_start` gives None, a
# mapping of state values, or LangGraph's `StateUpdate(values, as_node)`, read by its shape.
type OnStart = Callable[[BrainCall, str], object]
type OnEnd = Callable[[BrainCall, str], object]

# The name of the worker thread a team's `on_start` runs on.
START_THREAD: Final = "t2v-team-start"
_SEED = (
    "TeamAgent's on_start gives None, a mapping of state values, or StateUpdate(values, as_node)"
)
_POSITIONAL = (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)


def takes_two(hook: Callable[..., object]) -> bool:
    """Whether `hook` takes two parameters (the module's docstring): two or more positional
    ones, or `*args`. A hook whose signature cannot be read takes one."""
    try:
        parameters = inspect.signature(hook).parameters.values()
    except (TypeError, ValueError):
        return False
    if any(each.kind is inspect.Parameter.VAR_POSITIONAL for each in parameters):
        return True
    return sum(each.kind in _POSITIONAL for each in parameters) >= 2


def with_context(
    hook: TeamOnPause,
) -> Callable[[object, PauseContext], PauseVoice | None]:
    """The team's `on_pause` as a hook of two parameters: as it is when it takes two, else one
    that drops the context."""
    if takes_two(hook):
        return cast("Callable[[object, PauseContext], PauseVoice | None]", hook)
    alone = cast("Callable[[object], PauseVoice | None]", hook)

    def said(value: object, context: PauseContext) -> PauseVoice | None:
        del context  # the team's hook reads the value alone
        return alone(value)

    return said


def _on_a_loop() -> bool:
    """Whether a loop runs here, as on the call's loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _retrieved(seeding: asyncio.Future[None]) -> None:
    """Mark the seed's failure as seen: `_seed` logs it by its type, so asyncio never logs it
    whole, even for a call that never ran nor ended."""
    if not seeding.cancelled():
        seeding.exception()


def _started(on_start: OnStart, call: BrainCall, thread_id: str) -> Future[object]:
    """The team's `on_start` begun on its own daemon thread, with the context variables copied;
    what it gives, or raises, comes in the future."""
    done: Future[object] = Future()
    done.set_running_or_notify_cancel()  # running from now on: no cancel can drop its result
    context = contextvars.copy_context()

    def work() -> None:
        try:
            done.set_result(context.run(on_start, call, thread_id))
        except BaseException as error:  # the team's: every run raises it (`seeded`)
            done.set_exception(error)

    threading.Thread(target=work, name=START_THREAD, daemon=True).start()
    return done


async def _write_seed(graph: Any, thread_id: str, made: Any) -> None:
    """Write what `on_start` gave as the thread's first checkpoint (the module's docstring)."""
    if made is None:
        return
    config = run_config(thread_id)
    if isinstance(made, Mapping):
        await graph.aupdate_state(config, dict(made))
    elif hasattr(made, "values") and hasattr(made, "as_node"):  # LangGraph's StateUpdate
        await graph.aupdate_state(config, made.values, as_node=made.as_node)
    else:
        raise TypeError(_SEED)


class CallHooks:
    """One call's hooks (the module's docstring): `graph`, our copy of their graph; `thread_id`,
    the call's thread; `call`, the call; `plan`, the team's hooks and how they are called. Made,
    it begins the team's `on_start`."""

    def __init__(self, graph: Any, thread_id: str, call: BrainCall, plan: GraphPlan) -> None:
        self._graph, self._thread, self._call, self._plan = graph, thread_id, call, plan
        start = plan.on_start
        self._start = None if start is None else _started(start, call, thread_id)
        self._seeding: asyncio.Future[None] | None = None
        self._writing = False
        self._over = False
        if self._start is not None and _on_a_loop():
            self._seeding_of(self._start)  # an async on_start runs from now on

    def _seeding_of(self, start: Future[object]) -> asyncio.Future[None]:
        """The task that waits for `start`, the team's `on_start`, and writes its seed; begun
        once, on the loop it is first asked on."""
        if self._seeding is None:
            self._seeding = asyncio.ensure_future(self._seed(start))
            self._seeding.add_done_callback(_retrieved)
        return self._seeding

    async def seeded(self) -> None:
        """Wait until the team's `on_start` has seeded the call's thread; at once without one.
        A cancel of this wait leaves the seed to be written; its failure is raised each time."""
        if self._start is None:
            return
        seeding = self._seeding_of(self._start)
        if seeding.done():
            seeding.result()
            return
        await asyncio.shield(seeding)

    async def _seed(self, start: Future[object]) -> None:
        """Wait for the end of `start`, the team's `on_start`, then write its seed, unless the
        call is over."""
        try:
            made = await asyncio.wrap_future(start)
            if inspect.isawaitable(made):
                made = await made
            if not self._over:
                self._writing = True
                await _write_seed(self._graph, self._thread, made)
        except Exception as error:  # the team's: logged by its type only
            log.warning("team_agent_on_start_failed", error_type=type(error).__name__)
            raise

    async def given(self, turn: TeamTurn) -> Mapping[str, object] | None:
        """The team's `inputs` of `turn` (its `words` the words to send, its `earlier` empty), on
        a worker thread, its awaitable awaited; None when the team gave no `inputs`."""
        inputs = self._plan.inputs
        if inputs is None:
            return None
        if self._plan.inputs_two:
            both = cast("Callable[[TeamTurn, Mapping[str, object]], Given]", inputs)
            shaped = await asyncio.to_thread(both, turn, await self.values())
        else:
            alone = cast("Callable[[TeamTurn], Given]", inputs)
            shaped = await asyncio.to_thread(alone, turn)
        if inspect.isawaitable(shaped):
            shaped = await shaped
        return dict(shaped)

    async def values(self) -> Mapping[str, object]:
        """The thread's values now, a fresh read, as a read-only copy."""
        state = await self._graph.aget_state(run_config(self._thread))
        found = getattr(state, "values", None)
        return MappingProxyType(dict(found) if isinstance(found, Mapping) else {})

    async def ended(self) -> None:
        """Once, the call over: wait for `on_start`'s end, then run the team's `on_end`
        (the module's docstring)."""
        if self._over:
            return
        self._over = True
        await self._start_ended()
        on_end = self._plan.on_end
        if on_end is None:
            return
        try:
            done = await asyncio.to_thread(on_end, self._call, self._thread)
            if inspect.isawaitable(done):
                await done
        except Exception as error:  # the team's: logged by its type only
            log.warning("team_agent_on_end_failed", error_type=type(error).__name__)

    async def _start_ended(self) -> None:
        """Wait for `on_start`'s end. A seed being written as the call ended, after the thread
        was deleted, is deleted again; one not yet begun is never written."""
        if self._start is None:
            return
        seeding = self._seeding_of(self._start)
        if seeding.done():
            return
        await asyncio.gather(seeding, return_exceptions=True)
        if self._writing:  # begun before the call was over, so maybe after the thread's delete
            await self._graph.checkpointer.adelete_thread(self._thread)
