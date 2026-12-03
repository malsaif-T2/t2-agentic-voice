"""What of their graph's stream is said (D-150, D-153), read one `version="v2"` part at a time:
each a mapping of `type`, `ns` (the namespace of the graph it came from, `()` for the root) and
`data`. Nothing here holds LangGraph state or loads LangGraph.

- **How a graph speaks** is decided once, when `TeamAgent` is made (`speak_mode`): the team's
  `speak`; else "final" when they gave `answer`; else "stream" when they named `speak_nodes`, or
  for a graph with a `model` step (`create_agent`'s), on that step; else "steps" for a graph with
  a `messages` channel; else "stream", on every root step.
- **`stream`** says their model's words as they come, from `messages` parts: the text of a piece
  of an AI message (`AIMessageChunk`) from the root graph and from a speaking step. A whole AI
  message is said only when its metadata has `ls_model_type`: the answer of a model that does
  not stream. Never said: a message a step returns, a model tagged `nostream`, a part marked
  `lc_internal_call` (LangChain's own model call), a tool call's pieces, a tool's result, and
  anything of an inner graph (`ns` not the root). Text their model writes before a tool call is
  theirs and is said. Model calls are told apart by their checkpoint namespace. A call ends at
  the first of: its piece marked `chunk_position="last"`, its whole message, its first tool
  call's piece, the `updates` part of its step, or the stream's end (`end`). Its end is
  `BrainText(text="", ends=True)`, so what is pending of its text is said then.
- **Whole JSON is never said** (adapters/langgraph_replies.py). In stream mode, a call whose
  first text that is not blank opens with "{", "[" or "`" is held to its end, then dropped when
  it is wholly JSON, else said whole. Any other call streams with no delay.
- **`steps`** reads root `updates` parts only, and says each new reply a step adds
  (adapters/langgraph_replies.py's rule): one whose id the thread did not hold when the run
  started (`before`), and not yet said. Keys that start with "__" are skipped. Each reply is
  `BrainText(text, ends=True)`, in the order the updates come. A sub-agent's messages arrive in
  its parent step's update, where the old ones are skipped by id.
- **`final`** says nothing of the stream: the drive says every new reply at the run's end, by
  the same rule, or the team's `answer`.
- **A line of their own**: a `custom` part that is a mapping with a text `say`, from any
  namespace, is said apart (`BrainLine`), in every mode.
- **A keep-alive** (`BrainProgress`) is given for a part that says nothing else: every `updates`
  part, at any depth; every custom part that is no line; and each root step's start (a `tasks`
  part with `input`) when the team gave `on_progress`. The team's `on_progress` for the run's
  turn (`progress`) is shown each such start (`TeamProgress` kind "step", its input read only)
  and each custom part that is no line (kind "custom"); its words are the keep-alive's line. It
  raising is logged by its type and counts as no line.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Literal

from t2_agentic_voice.adapters.langgraph_replies import messages_of, reply_of, speakable, text_of
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import (
    BrainEvent,
    BrainLine,
    BrainProgress,
    BrainText,
    TeamProgress,
    TeamTurn,
)

log = get_logger(__name__)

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
_ALIVE: Final = BrainProgress()
# What a model call held while it may be JSON opens with.
_HELD: Final = ("{", "[", "`")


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
    mode: SpeakMode
    if speak is not None:
        mode = speak
    elif answer:
        mode = "final"
    elif speak_nodes is not None or MODEL_NODE in nodes or not messages:
        mode = "stream"
    else:
        mode = "steps"
    if speak_nodes is not None:
        return mode, frozenset(speak_nodes)
    if mode == "stream" and MODEL_NODE in nodes:
        return mode, frozenset({MODEL_NODE})
    return mode, None


@dataclass
class _Call:
    """One model call of theirs that gave text, in stream mode: its step, and its text while it
    is held (None once it streams; `opened`, whether its first text that is not blank came)."""

    step: object
    opened: bool = False
    held: list[str] | None = None

    def feed(self, text: str) -> list[BrainEvent]:
        if self.held is not None:
            self.held.append(text)
            return []
        if not self.opened and text.strip():
            self.opened = True
            if text.lstrip().startswith(_HELD):
                self.held = [text]
                return []
        return [BrainText(text=text)]

    def end(self) -> list[BrainEvent]:
        if self.held is None:
            return [_ENDED]
        whole = "".join(self.held)
        return [] if not speakable(whole) else [BrainText(text=whole), _ENDED]


class StreamReader:
    """Reads their run's stream parts into what is said (the module's docstring): `speak`, how
    their graph speaks; `speak_nodes`, the root steps whose model writes the answer in stream
    mode (None: every one); `before`, the ids of the thread's messages when the run started;
    `progress`, the team's `on_progress` for the run's turn."""

    def __init__(
        self,
        *,
        speak: SpeakMode,
        speak_nodes: frozenset[str] | None,
        before: frozenset[str] = frozenset(),
        progress: Callable[[TeamProgress], str | None] | None = None,
    ) -> None:
        self._speak, self._speak_nodes = speak, speak_nodes
        self._before, self._progress = before, progress
        self._calls: dict[object, _Call] = {}  # stream mode: each call that gave text, by key
        self._said: set[str] = set()  # steps mode: the ids of the replies said

    def read(self, part: Mapping[str, Any]) -> list[BrainEvent]:
        """What one stream part says."""
        kind, data, root = part.get("type"), part.get("data"), not part.get("ns")
        if kind == "custom":
            return self._custom(data)
        if kind == "tasks":
            return self._started(data) if root else []
        if kind == "updates":
            said = self._updated(data) if root else []
            return said or [_ALIVE]
        if kind == "messages" and root and self._speak == "stream":
            return self._piece(data)
        return []

    def end(self) -> list[BrainEvent]:
        """What is left at the stream's end: each open model call, ended."""
        calls, self._calls = list(self._calls.values()), {}
        return [event for call in calls for event in call.end()]

    def _custom(self, data: object) -> list[BrainEvent]:
        say = data.get("say") if isinstance(data, Mapping) else None
        if isinstance(say, str):
            return [BrainLine(text=say)] if say.strip() else [_ALIVE]
        return [BrainProgress(line=self._status(TeamProgress(kind="custom", name="", data=data)))]

    def _started(self, data: object) -> list[BrainEvent]:
        """A keep-alive for a root step's start, with the team's line, when they gave
        `on_progress`."""
        if self._progress is None or not isinstance(data, Mapping) or "input" not in data:
            return []
        name, given = data.get("name"), data.get("input")
        if not isinstance(name, str) or name.startswith("__"):
            return []
        shown = MappingProxyType(dict(given)) if isinstance(given, Mapping) else given
        return [BrainProgress(line=self._status(TeamProgress(kind="step", name=name, data=shown)))]

    def _status(self, event: TeamProgress) -> str | None:
        """The team's status line for `event`; None when they gave none, or it raised."""
        if self._progress is None:
            return None
        try:
            line = self._progress(event)
        except Exception as error:  # the team's hook: logged by its type only
            log.warning("team_agent_progress_failed", error_type=type(error).__name__)
            return None
        return line if isinstance(line, str) and line.strip() else None

    def _updated(self, data: object) -> list[BrainEvent]:
        """What a root step's update says: in stream mode the end of its open model calls, in
        steps mode its new replies."""
        steps = data if isinstance(data, Mapping) else {}
        if self._speak == "stream":
            ended = [key for key, call in self._calls.items() if call.step in steps]
            return [event for key in ended for event in self._calls.pop(key).end()]
        if self._speak != "steps":
            return []
        said: list[BrainEvent] = []
        for name, update in steps.items():
            if isinstance(name, str) and not name.startswith("__"):
                said += [BrainText(text=text, ends=True) for text in self._new(update)]
        return said

    def _new(self, update: object) -> list[str]:
        """The texts of the new replies in a step's `update`, noted as said."""
        texts: list[str] = []
        for message in messages_of(update):
            reply = reply_of(message)
            if reply is None or not speakable(reply[1]):
                continue
            found, text = reply
            if found is not None:
                if found in self._before or found in self._said:
                    continue
                self._said.add(found)
            texts.append(text)
        return texts

    def _piece(self, data: object) -> list[BrainEvent]:
        """What a piece of a model call says in stream mode (the module's docstring)."""
        if not isinstance(data, tuple | list) or len(data) != 2:
            return []
        message, metadata = data
        meta = metadata if isinstance(metadata, Mapping) else {}
        if not self._speaks(message, meta):
            return []
        key = meta.get("langgraph_checkpoint_ns", "")
        text = text_of(message)
        said: list[BrainEvent] = []
        if text:
            call = self._calls.setdefault(key, _Call(step=meta.get("langgraph_node")))
            said = call.feed(text)
        ends = (
            getattr(message, "type", None) == "ai"
            or getattr(message, "chunk_position", None) == "last"
            or bool(getattr(message, "tool_call_chunks", None))
        )
        if ends and key in self._calls:
            said += self._calls.pop(key).end()
        return said

    def _speaks(self, message: object, meta: Mapping[str, Any]) -> bool:
        if _INTERNAL_MARK in meta:
            return False
        nodes = self._speak_nodes
        if nodes is not None and meta.get("langgraph_node") not in nodes:
            return False
        kind = getattr(message, "type", None)
        return kind == "AIMessageChunk" or (kind == "ai" and _MODEL_MARK in meta)
