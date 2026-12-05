"""`TeamAgent`: a team's own LangGraph agent as a call's brain (D-150), the library's `Brain`: a
`create_agent` agent or a compiled `StateGraph`, given as it is, in `VoiceAgent(brain=...)`.

LangGraph is the team's, never the library's (D-151): this module and the ones it uses load it
by literal names when it is needed, so the library imports and runs without it. Made, a
`TeamAgent` checks at once, before any call:
- that LangGraph is installed and at least `LANGGRAPH_FLOOR`, else a ConfigurationError in one
  line ("TeamAgent needs langgraph 1.2.16 or newer; you have 1.2.9");
- that the graph can be copied onto our own saver, which a hosted agent (`RemoteGraph`) cannot;
- whether its input takes `messages`, read from its builder (adapters/langgraph_threads.py's
  `closing_step`): when it does not, a cut run's closing results are written into the thread
  before the next run, since LangGraph would drop them from its input;
- that each argument fits (every refusal is a ConfigurationError in one line): `speak` is
  "steps", "stream" or "final"; `speak_nodes` goes with streaming; `answer` with "final"; a
  graph whose input positively has no `messages` (its state has them, its input schema not)
  gives `inputs`, since LangGraph would drop the caller's words from our default input too (an
  input schema that cannot be read is taken as it is); a graph with no `messages` channel gives
  `inputs`, never speaks "steps", and speaks "final" only with `answer`; each hook is a
  function, `answer` and `on_progress` plain ones (not `async`); `writes` is a list of names;
  `timeout_s` is more than 0.

How it speaks (adapters/langgraph_stream.py's `speak_mode`, decided here once, D-153): `speak`,
else "final" when the team gave `answer`, else "stream" when it gave `speak_nodes`, its graph has
a `model` step (a `create_agent` agent) or no `messages` channel, else "steps". "stream" says
their model's words as they come; `speak_nodes` names the root steps whose model writes the
answer, by default `model` for a `create_agent` agent, else every root step. "steps" says each
reply a root step adds, whole, as the step ends. "final" says every reply the run adds, each
whole, or `answer(values)`, an answer kept in their state, instead.

The team's hooks (D-154, adapters/langgraph_hooks.py): `inputs(turn)` or `inputs(turn, values)`
shapes a state of the team's own; `on_pause(value)` or `on_pause(value, context)` is asked first
about every pause of theirs, a text question included, and says it as a `PauseVoice`, such as
LangChain's approval step (adapters/langgraph_pause.py); a text pause it gives no voice for is
said as it is; `on_progress(event, turn)` gives their own status lines (D-153);
`on_start(call, thread_id)` seeds each call's thread, and `on_end(call, thread_id)` runs at its
end. Whether `inputs` and `on_pause` take one parameter or two is read once, here
(`takes_two`). `writes` names their steps and tools that change the world, at any depth (D-152).
`config` is merged into each run's config, and `context`, one fixed value, is each run's runtime
context (LangGraph's `context=`). `timeout_s` is how long the talker waits on a silent run.

Each run's config carries the language tag the turn is answered in (`TeamTurn.language`) under
`TeamAgent.LANGUAGE_KEY` (`"t2v_language"`) in its `configurable`, for a tool that says a line of
its own in the caller's language (adapters/langgraph_call.py).

`for_call` opens one call (adapters/langgraph_call.py): its own copy of their graph on a fenced
in-memory saver (adapters/langgraph_fence.py), with their saver's serializer when they compiled it
with one, a fresh thread, and the call's hooks. Their object, their saver and their threads are
never touched; their store is kept.
"""

from __future__ import annotations

import inspect
import re
import secrets
from collections.abc import Iterable, Mapping, Sequence
from importlib import metadata
from typing import Any, ClassVar, Final

from t2_agentic_voice.adapters.langgraph_call import LANGUAGE_KEY, GraphPlan, TeamCall
from t2_agentic_voice.adapters.langgraph_fence import Fence, fenced_saver
from t2_agentic_voice.adapters.langgraph_hooks import (
    CallHooks,
    Inputs,
    OnEnd,
    OnStart,
    TeamOnPause,
    takes_two,
    with_context,
)
from t2_agentic_voice.adapters.langgraph_stream import Answer, OnProgress, SpeakMode, speak_mode
from t2_agentic_voice.adapters.langgraph_threads import closing_step
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.domain.ports.brain import BrainCall, CallBrain

# The oldest LangGraph a team's agent runs on (D-151).
LANGGRAPH_FLOOR: Final = (1, 2, 16)
_SPEAKS: Final = ("steps", "stream", "final")
_HOSTED = (
    "TeamAgent takes a LangGraph agent that runs in this process (a create_agent agent or a "
    "compiled StateGraph); a hosted agent (RemoteGraph) is not supported"
)
_WRITES = 'TeamAgent\'s writes names steps or tools, such as writes=["send_email"]'
_NO_MESSAGES = 'a graph with no "messages" channel'
_NARROW = 'a graph whose input has no "messages"'


def _floor() -> str:
    return ".".join(str(each) for each in LANGGRAPH_FLOOR)


def check_langgraph() -> None:
    """A ConfigurationError in one line when LangGraph is not installed or older than the
    floor."""
    try:
        found = metadata.version("langgraph")
    except metadata.PackageNotFoundError:
        raise ConfigurationError(
            f"TeamAgent needs langgraph {_floor()} or newer; it is not installed"
        ) from None
    numbers = re.match(r"\d+(?:\.\d+)*", found)
    version = tuple(int(each) for each in numbers.group().split(".")) if numbers else ()
    if version < LANGGRAPH_FLOOR:
        raise ConfigurationError(f"TeamAgent needs langgraph {_floor()} or newer; you have {found}")


def _their_serde(graph: object) -> object | None:
    saver = getattr(graph, "checkpointer", None)
    return getattr(saver, "serde", None) if not isinstance(saver, bool | None) else None


def _copied(graph: Any, fence: Fence) -> Any:
    """Our copy of `graph` on a fenced saver behind `fence`; a ConfigurationError when it cannot
    be made."""
    saver = fenced_saver(fence, serde=_their_serde(graph))
    try:
        copy = graph.copy(update={"checkpointer": saver})
    except Exception:
        raise ConfigurationError(_HOSTED) from None
    if not callable(getattr(copy, "astream", None)) or copy.checkpointer is not saver:
        raise ConfigurationError(_HOSTED)
    return copy


def _is_async(hook: object) -> bool:
    """Whether `hook` is an async function, or an object whose call is one."""
    return inspect.iscoroutinefunction(hook) or inspect.iscoroutinefunction(type(hook).__call__)


def _check_hooks(hooks: Mapping[str, object]) -> None:
    """Each hook given is a function, and `answer` and `on_progress` are plain ones."""
    for name, hook in hooks.items():
        if hook is None:
            continue
        if not callable(hook):
            raise ConfigurationError(f"TeamAgent's {name} is a function")
        if name in ("answer", "on_progress") and _is_async(hook):
            raise ConfigurationError(f"TeamAgent's {name} is a plain function, not an async one")


def _checked_writes(writes: object) -> frozenset[str]:
    """The names in `writes`: a list of names, never a plain string, an empty name or another
    value."""
    if isinstance(writes, str | bytes) or not isinstance(writes, Iterable):
        raise ConfigurationError(_WRITES)
    names = tuple(writes)
    if not all(isinstance(each, str) and each.strip() for each in names):
        raise ConfigurationError(_WRITES)
    return frozenset(names)


def _check_speaking(
    mode: SpeakMode,
    *,
    speak_nodes: bool,
    answer: bool,
    messages: bool,
    narrow: bool,
    inputs: bool,
) -> None:
    """The refusals of how a graph speaks and what it is given (the module's docstring);
    `narrow`, whether its input positively has no `messages` though its state has them."""
    if narrow and not inputs:
        raise ConfigurationError(f"{_NARROW} needs TeamAgent(..., inputs=...) to shape its input")
    if speak_nodes and mode != "stream":
        raise ConfigurationError(
            "TeamAgent's speak_nodes names the steps whose words stream; it goes with "
            'speak="stream"'
        )
    if answer and mode != "final":
        raise ConfigurationError(
            'TeamAgent\'s answer is said at the end of each run; it goes with speak="final"'
        )
    if messages:
        return
    if not inputs:
        raise ConfigurationError(
            f"{_NO_MESSAGES} needs TeamAgent(..., inputs=...) to shape its input"
        )
    if mode == "steps":
        raise ConfigurationError(
            f'{_NO_MESSAGES} has no replies to say step by step: speak="stream", or "final" with '
            "TeamAgent(..., answer=...)"
        )
    if mode == "final" and not answer:
        raise ConfigurationError(
            f'{_NO_MESSAGES} needs TeamAgent(..., answer=...) to speak "final"'
        )


class TeamAgent:
    """A team's LangGraph agent as a call's brain (the module's docstring)."""

    # The `configurable` key of each run's config that holds the tag the turn is answered in.
    LANGUAGE_KEY: ClassVar[str] = LANGUAGE_KEY

    def __init__(
        self,
        graph: object,
        *,
        speak: SpeakMode | None = None,
        speak_nodes: Sequence[str] | None = None,
        answer: Answer | None = None,
        inputs: Inputs | None = None,
        on_pause: TeamOnPause | None = None,
        on_progress: OnProgress | None = None,
        on_start: OnStart | None = None,
        on_end: OnEnd | None = None,
        writes: Sequence[str] = (),
        config: Mapping[str, object] | None = None,
        context: object = None,
        timeout_s: float = 90.0,
    ) -> None:
        check_langgraph()
        if speak is not None and speak not in _SPEAKS:
            raise ConfigurationError('TeamAgent speaks "steps", "stream" or "final"')
        if timeout_s <= 0:
            raise ConfigurationError("TeamAgent's timeout_s is more than 0")
        _check_hooks(
            {
                "answer": answer,
                "inputs": inputs,
                "on_pause": on_pause,
                "on_progress": on_progress,
                "on_start": on_start,
                "on_end": on_end,
            }
        )
        named = _checked_writes(writes)
        _copied(graph, Fence())
        channels, nodes = getattr(graph, "channels", None), getattr(graph, "nodes", None)
        messages = isinstance(channels, Mapping) and "messages" in channels
        mode, speaking = speak_mode(
            speak,
            speak_nodes=speak_nodes,
            answer=answer is not None,
            nodes=tuple(nodes) if isinstance(nodes, Mapping) else (),
            messages=messages,
        )
        closing_as = closing_step(graph) if messages else None
        _check_speaking(
            mode,
            speak_nodes=speak_nodes is not None,
            answer=answer is not None,
            messages=messages,
            narrow=closing_as is not None,
            inputs=inputs is not None,
        )
        self._graph: Any = graph
        self._plan = GraphPlan(
            speak=mode,
            speak_nodes=speaking,
            messages=messages,
            inputs=inputs,
            config=dict(config or {}),
            on_pause=None if on_pause is None else with_context(on_pause),
            inputs_two=inputs is not None and takes_two(inputs),
            answer=answer,
            on_progress=on_progress,
            on_start=on_start,
            on_end=on_end,
            writes=named,
            context=context,
            closing_as=closing_as,
        )
        self.on_pause = on_pause
        self.timeout_s = timeout_s

    def for_call(self, call: BrainCall) -> CallBrain:
        """The brain of one call (the module's docstring)."""
        fence = Fence()
        graph = _copied(self._graph, fence)
        thread_id = f"call-{secrets.token_hex(8)}"
        return TeamCall(
            graph=graph,
            fence=fence,
            thread_id=thread_id,
            plan=self._plan,
            call=call,
            hooks=CallHooks(graph, thread_id, call, self._plan),
        )
