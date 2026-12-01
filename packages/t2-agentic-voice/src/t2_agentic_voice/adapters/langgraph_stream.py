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
  a call ending at its piece marked `chunk_position="last"` or with its whole message, never by
  message id. A call whose text ended with no space is followed by one, so two calls' words
  never run together.
- **A line of their own**: a `custom` part that is a mapping with a text `say`, from any
  namespace, is said apart (`BrainLine`).
- **`speak="final"`**: nothing of the stream is said but the lines; the answer is the last AI
  message the run added to the thread, whole (`final_answer`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from t2_agentic_voice.domain.ports.brain import BrainEvent, BrainLine, BrainText

# The metadata a model call's own end gives its whole message (a model that does not stream).
_MODEL_MARK: Final = "ls_model_type"
# LangChain's mark on its own model calls inside an agent.
_INTERNAL_MARK: Final = "lc_internal_call"


def _text(message: object) -> str:
    text = getattr(message, "text", "")
    return str(text) if isinstance(text, str) else ""


class StreamReader:
    """Reads their run's stream parts into what is said (the module's docstring): `speak_nodes`,
    the root steps whose model writes the answer (None: every one); `stream`, False under
    `speak="final"`."""

    def __init__(self, *, speak_nodes: frozenset[str] | None, stream: bool) -> None:
        self._speak_nodes = speak_nodes
        self._stream = stream
        self._open: dict[tuple[object, ...], bool] = {}  # each call, and whether it needs a space

    def read(self, part: Mapping[str, Any]) -> list[BrainEvent]:
        """What one stream part says."""
        kind, data = part.get("type"), part.get("data")
        if kind == "custom":
            say = data.get("say") if isinstance(data, Mapping) else None
            return [BrainLine(text=say)] if isinstance(say, str) and say.strip() else []
        if kind != "messages" or not self._stream or part.get("ns"):
            return []
        if not isinstance(data, tuple | list) or len(data) != 2:
            return []
        message, metadata = data
        meta = metadata if isinstance(metadata, Mapping) else {}
        if not self._speaks(message, meta):
            return []
        key = ((), meta.get("langgraph_checkpoint_ns", ""))
        text = _text(message)
        said: list[BrainEvent] = [BrainText(text=text)] if text else []
        if text:
            self._open[key] = not text[-1].isspace()
        ends = getattr(message, "type", None) == "ai" or (
            getattr(message, "chunk_position", None) == "last"
        )
        if ends and self._open.pop(key, False):
            said.append(BrainText(text=" "))
        return said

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
