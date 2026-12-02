"""`TeamAgent`: a team's own LangGraph agent as a call's brain (D-150), the library's `Brain`: a
`create_agent` agent or a compiled `StateGraph`, given as it is, in `VoiceAgent(brain=...)`.

LangGraph is the team's, never the library's (D-151): this module and the ones it uses load it
by literal names when it is needed, so the library imports and runs without it. Made, a
`TeamAgent` checks at once, before any call:
- that LangGraph is installed and at least `LANGGRAPH_FLOOR`, else a ConfigurationError in one
  line ("TeamAgent needs langgraph 1.2.16 or newer; you have 1.2.9");
- that the graph can be copied onto our own saver, which a hosted agent (`RemoteGraph`) cannot;
- that a graph with no `messages` channel gives `inputs` and speaks its stream.

`speak_nodes` names the root steps whose model writes the answer: by default `model` for a
`create_agent` agent (its steps `model` and `tools`), else every root step. `speak="final"` says
only the last AI message each run adds, whole. `inputs(turn)` shapes a state of the team's own;
`config` is merged into each run's config; `timeout_s` is how long the talker waits on a silent
run; `on_pause(value)` says a pause of theirs we cannot say ourselves, such as LangChain's
approval step, as a `PauseVoice` (adapters/langgraph_pause.py).

Each run's config carries the language tag the turn is answered in (`TeamTurn.language`) under
`TeamAgent.LANGUAGE_KEY` (`"t2v_language"`) in its `configurable`, for a tool that says a line of
its own in the caller's language (adapters/langgraph_call.py).

`for_call` opens one call (adapters/langgraph_call.py): its own copy of their graph on a fenced
in-memory saver (adapters/langgraph_fence.py), with their saver's serializer when they compiled it
with one, and a fresh thread. Their object, their saver and their threads are never touched;
their store is kept.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable, Mapping, Sequence
from importlib import metadata
from typing import Any, ClassVar, Final, Literal

from t2_agentic_voice.adapters.langgraph_call import LANGUAGE_KEY, GraphPlan, TeamCall
from t2_agentic_voice.adapters.langgraph_fence import Fence, fenced_saver
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.domain.ports.brain import BrainCall, CallBrain, PauseVoice, TeamTurn

# The oldest LangGraph a team's agent runs on (D-151).
LANGGRAPH_FLOOR: Final = (1, 2, 16)
# The step `create_agent` calls their model in.
_MODEL_NODE: Final = "model"
_HOSTED = (
    "TeamAgent takes a LangGraph agent that runs in this process (a create_agent agent or a "
    "compiled StateGraph); a hosted agent (RemoteGraph) is not supported"
)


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


class TeamAgent:
    """A team's LangGraph agent as a call's brain (the module's docstring)."""

    # The `configurable` key of each run's config that holds the tag the turn is answered in.
    LANGUAGE_KEY: ClassVar[str] = LANGUAGE_KEY

    def __init__(
        self,
        graph: object,
        *,
        speak: Literal["stream", "final"] = "stream",
        speak_nodes: Sequence[str] | None = None,
        inputs: Callable[[TeamTurn], Mapping[str, object]] | None = None,
        on_pause: Callable[[object], PauseVoice | None] | None = None,
        config: Mapping[str, object] | None = None,
        timeout_s: float = 90.0,
    ) -> None:
        check_langgraph()
        if speak not in ("stream", "final"):
            raise ConfigurationError('TeamAgent speaks "stream" or "final"')
        if timeout_s <= 0:
            raise ConfigurationError("TeamAgent's timeout_s is more than 0")
        _copied(graph, Fence())
        channels = getattr(graph, "channels", None)
        messages = isinstance(channels, Mapping) and "messages" in channels
        if not messages and (speak == "final" or inputs is None):
            raise ConfigurationError(
                'a graph with no "messages" channel needs TeamAgent(..., inputs=...) to shape '
                'its input, and speaks its stream (speak="stream")'
            )
        nodes = getattr(graph, "nodes", None)
        if speak_nodes is None and isinstance(nodes, Mapping) and _MODEL_NODE in nodes:
            speak_nodes = (_MODEL_NODE,)
        self._graph: Any = graph
        self._plan = GraphPlan(
            speak_nodes=None if speak_nodes is None else frozenset(speak_nodes),
            final=speak == "final",
            messages=messages,
            inputs=inputs,
            config=dict(config or {}),
            on_pause=on_pause,
        )
        self.on_pause = on_pause
        self.timeout_s = timeout_s

    def for_call(self, call: BrainCall) -> CallBrain:
        """The brain of one call (the module's docstring)."""
        del call  # the thread is the call's own, named by us
        fence = Fence()
        return TeamCall(
            graph=_copied(self._graph, fence),
            fence=fence,
            thread_id=f"call-{secrets.token_hex(8)}",
            plan=self._plan,
        )
