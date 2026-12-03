"""What of their graph's stream is said (D-150), read one `version="v2"` part at a time: each a
mapping of `type`, `ns` (the namespace of the graph it came from, `()` for the root) and `data`.
Nothing here holds LangGraph state or loads LangGraph.

- **Their answer** comes from `messages` parts, as it streams: the text of a piece of an AI
  message (`AIMessageChunk`) from the root graph and from a speaking step (`speak_nodes`; every
  root step when None). A whole AI message is said only when its metadata has `ls_model_type`:
  the answer of a model that does not stream. A message a step returns, or a model tagged
  `nostream`, comes whole with no such mark and is never said. Never said either: a part marked
  `lc_internal_call` (LangChain's own model call, such as a middleware's summary of the talk),
  a tool call's pieces (they hold no text), a tool's result, and anything of an inner graph or an
  agent used as a tool (`ns` not the root). Text their model writes before a tool call is theirs
  and is said: it fills the wait.
- **Model calls are told apart** by the part's namespace and the call's checkpoint namespace,
  never by message id. A call that gave text ends at the first of: its piece marked
  `chunk_position="last"`, its whole message, its first tool call's piece (its text is done
  before a tool call), or the `updates` part of the step it ran in. Its end is `BrainText(text="",
  ends=True)`: what is pending of its text is said then, before a tool runs, whatever the
  provider's chunks, and two calls' words never run together.
- **A line of their own**: a `custom` part that is a mapping with a text `say`, from any
  namespace, is said apart (`BrainLine`).
- **`speak="final"`**: nothing of the stream is said but the lines; the answer is the last AI
  message the run added to the thread, whole (`final_answer`).
- **How a graph speaks** is decided once, when `TeamAgent` is made (`speak_mode`): the team's
  `speak`, else `final` for a team that gave `answer`, else `stream`; and the speaking steps,
  the team's `speak_nodes`, else `model` for a streaming graph with that step (`create_agent`'s),
  else every root step. `speak="steps"` (each reply a step adds, whole, D-153) is not built yet:
  a reader for it raises NotImplementedError. The reader is also given the ids of the thread's
  messages when the run started (`before`) and the team's `on_progress` for the run's turn
  (`progress`), neither read yet.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Any, Final, Literal

from t2_agentic_voice.domain.ports.brain import (
    BrainEvent,
    BrainLine,
    BrainText,
    TeamProgress,
    TeamTurn,
)

# How a team's graph speaks (the module's docstring).
type SpeakMode = Literal["stream", "steps", "final"]
# A team's `on_progress`: the part of their run, and the turn; their status line, or None.
type OnProgress = Callable[[TeamProgress, TeamTurn], str | None]
# A team's `answer`: their thread's values at the run's end; the answer to say, or None.
type Answer = Callable[[Mapping[str, object]], str | None]

# The step `create_agent` calls their model in.
MODEL_NODE: Final = "model"
# The metadata a model call's own end gives its whole message (a model that does not stream).
_MODEL_MARK: Final = "ls_model_type"
# LangChain's mark on its own model calls inside an agent.
_INTERNAL_MARK: Final = "lc_internal_call"
# A model call's text ended (the module's docstring).
_ENDED: Final = BrainText(text="", ends=True)


def _text(message: object) -> str:
    text = getattr(message, "text", "")
    return str(text) if isinstance(text, str) else ""


def speak_mode(
    speak: SpeakMode | None,
    *,
    speak_nodes: Sequence[str] | None,
    answer: bool,
    nodes: Collection[str],
    messages: bool,
) -> tuple[SpeakMode, frozenset[str] | None]:
    """How a team's graph speaks (the module's docstring): its mode, and its speaking steps (None:
    every root step), from the team's `speak` and `speak_nodes`, whether it gave `answer`, its
    graph's root `nodes` and whether that graph has a `messages` channel."""
    del messages  # no default reads it yet
    mode: SpeakMode = speak if speak is not None else ("final" if answer else "stream")
    if speak_nodes is not None:
        return mode, frozenset(speak_nodes)
    if mode == "stream" and MODEL_NODE in nodes:
        return mode, frozenset({MODEL_NODE})
    return mode, None


class StreamReader:
    """Reads their run's stream parts into what is said (the module's docstring): `speak`, how
    their graph speaks; `speak_nodes`, the root steps whose model writes the answer (None: every
    one); `before`, the ids of the thread's messages when the run started; `progress`, the team's
    `on_progress` for the run's turn."""

    def __init__(
        self,
        *,
        speak: SpeakMode,
        speak_nodes: frozenset[str] | None,
        before: frozenset[str] = frozenset(),
        progress: Callable[[TeamProgress], str | None] | None = None,
    ) -> None:
        if speak == "steps":
            raise NotImplementedError('TeamAgent(speak="steps") is not built yet')
        self._speak_nodes = speak_nodes
        self._stream = speak == "stream"
        self._before, self._progress = before, progress
        self._open: dict[object, object] = {}  # each call that gave text, and its step

    def read(self, part: Mapping[str, Any]) -> list[BrainEvent]:
        """What one stream part says."""
        kind, data = part.get("type"), part.get("data")
        if kind == "custom":
            say = data.get("say") if isinstance(data, Mapping) else None
            return [BrainLine(text=say)] if isinstance(say, str) and say.strip() else []
        if not self._stream or part.get("ns"):
            return []
        if kind == "updates":
            return self._steps_ended(data)
        if kind != "messages" or not isinstance(data, tuple | list) or len(data) != 2:
            return []
        message, metadata = data
        meta = metadata if isinstance(metadata, Mapping) else {}
        if not self._speaks(message, meta):
            return []
        key = meta.get("langgraph_checkpoint_ns", "")
        text = _text(message)
        said: list[BrainEvent] = [BrainText(text=text)] if text else []
        if text:
            self._open[key] = meta.get("langgraph_node")
        ends = (
            getattr(message, "type", None) == "ai"
            or getattr(message, "chunk_position", None) == "last"
            or bool(getattr(message, "tool_call_chunks", None))
        )
        if ends and key in self._open:
            del self._open[key]
            said.append(_ENDED)
        return said

    def _steps_ended(self, data: object) -> list[BrainEvent]:
        """The end of each open call of a root step whose `updates` part came: that step is
        done, its model calls with it."""
        steps = data if isinstance(data, Mapping) else {}
        ended = [key for key, step in self._open.items() if step in steps]
        for key in ended:
            del self._open[key]
        return [_ENDED] if ended else []

    def _speaks(self, message: object, meta: Mapping[str, Any]) -> bool:
        if _INTERNAL_MARK in meta:
            return False
        nodes = self._speak_nodes
        if nodes is not None and meta.get("langgraph_node") not in nodes:
            return False
        kind = getattr(message, "type", None)
        return kind == "AIMessageChunk" or (kind == "ai" and _MODEL_MARK in meta)


def final_answer(values: Mapping[str, Any], *, before: frozenset[str]) -> str | None:
    """The text of the last AI message of `values`'s messages that is not among `before` (the
    ids of the thread's messages when the run started), when it has text; else None."""
    messages = values.get("messages")
    if not isinstance(messages, list):
        return None
    for message in reversed(messages):
        if getattr(message, "id", None) in before:
            return None
        if getattr(message, "type", None) == "ai":
            return _text(message) or None
    return None
