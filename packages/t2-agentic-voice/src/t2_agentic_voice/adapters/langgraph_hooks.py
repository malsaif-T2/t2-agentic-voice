"""A team's per-call hooks (D-154): what `TeamAgent` runs for one call around their agent's runs.
Nothing here holds LangGraph state or loads LangGraph.

- **`on_start(call, thread_id)`** seeds the call's thread before its first run; **`on_end(call,
  thread_id)`** runs once at hang-up, after the thread is deleted.
- **`inputs(turn)` or `inputs(turn, values)`** shapes the input of a run from the caller's
  words; a hook of two parameters also gets the thread's values, read only.
- **`on_pause(value)` or `on_pause(value, context)`** says a pause of theirs
  (adapters/langgraph_pause.py); a hook of two parameters also gets the run's `PauseContext`.
- **One or two parameters** (`takes_two`) are decided once, when `TeamAgent` is made, from the
  hook's signature: two or more positional parameters, or `*args`, mean two. A hook of one
  parameter keeps working.

`CallHooks` holds one call's: `TeamAgent.for_call` makes it beside the call's brain
(adapters/langgraph_call.py), which awaits `seeded` before each run, takes each run's input from
`given`, and awaits `ended` at the call's end. Today `inputs` of one parameter runs on the call's
loop, as before; `seeded`, `ended` and `values` do nothing without a hook that needs them, and are
not built for one yet (NotImplementedError).
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from t2_agentic_voice.domain.ports.brain import BrainCall, PauseContext, PauseVoice, TeamTurn

if TYPE_CHECKING:  # adapters/langgraph_call.py builds this module's hooks
    from t2_agentic_voice.adapters.langgraph_call import GraphPlan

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


class CallHooks:
    """One call's hooks (the module's docstring): `graph`, our copy of their graph; `thread_id`,
    the call's thread; `call`, the call; `plan`, the team's hooks and how they are called."""

    def __init__(self, graph: Any, thread_id: str, call: BrainCall, plan: GraphPlan) -> None:
        self._graph, self._thread, self._call, self._plan = graph, thread_id, call, plan

    async def seeded(self) -> None:
        """Wait until the team's `on_start` has seeded the call's thread; at once without one."""
        if self._plan.on_start is not None:
            raise NotImplementedError("TeamAgent's on_start is not built yet")

    async def given(self, turn: TeamTurn) -> Mapping[str, object] | None:
        """The team's `inputs` of `turn` (its `words` the words to send, its `earlier` empty);
        None when the team gave no `inputs`."""
        inputs = self._plan.inputs
        if inputs is None:
            return None
        if self._plan.inputs_two:
            both = cast("Callable[[TeamTurn, Mapping[str, object]], Given]", inputs)
            return dict(cast("Mapping[str, object]", both(turn, await self.values())))
        alone = cast("Callable[[TeamTurn], Given]", inputs)
        return dict(cast("Mapping[str, object]", alone(turn)))

    async def values(self) -> Mapping[str, object]:
        """The thread's values, read only, for a hook that reads them; empty for none."""
        if self._plan.inputs_two:
            raise NotImplementedError("TeamAgent's inputs(turn, values) is not built yet")
        return MappingProxyType({})

    async def ended(self) -> None:
        """Run the team's `on_end` once, the call over; nothing without one."""
        if self._plan.on_end is not None:
            raise NotImplementedError("TeamAgent's on_end is not built yet")
