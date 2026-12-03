"""What a reply of a team's agent is (D-153), for the stream reader's `steps` and the drive's
`final` (adapters/langgraph_stream.py, adapters/langgraph_drive.py). Nothing here holds LangGraph
state or loads LangGraph.

- **A reply** is an AI message (a whole one, or the sum of a model's pieces, `AIMessageChunk`),
  a mapping whose role is "assistant" or "ai" (with no role, its type) and whose content is text,
  or an ("ai", text) pair, with no tool calls (`reply_of`, its id with its text).
- **Their messages in a step's update** (`messages_of`): one message or a list, in a mapping or a
  list of mappings; LangGraph's `Overwrite` is unwrapped (`.value`).
- **Whole JSON is never said** (`whole_json`): the text, stripped and out of one code fence, is
  a JSON mapping or list alone. "[1] See the guide." is no JSON. A text is said when it holds
  more than blanks and is not whole JSON (`speakable`).
- **`replies`**: the texts of the new replies of a thread's values, oldest first.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from string import ascii_letters
from typing import Any, Final

# A code fence around a model's text.
_FENCE: Final = "```"
# The roles of a reply given as a mapping or a pair.
_AI_ROLES: Final = frozenset({"ai", "assistant"})
# The types of an AI message: a whole one, and a model's pieces summed.
_AI_TYPES: Final = frozenset({"ai", "AIMessageChunk"})


def text_of(message: object) -> str:
    """A message's text, or "" when it has none."""
    text = getattr(message, "text", "")
    return str(text) if isinstance(text, str) else ""


def whole_json(text: str) -> bool:
    """Whether `text`, stripped and out of one code fence, is a JSON mapping or list alone."""
    body = text.strip()
    if body.startswith(_FENCE) and body.endswith(_FENCE) and len(body) > 2 * len(_FENCE):
        body = body[len(_FENCE) : -len(_FENCE)].lstrip(ascii_letters).strip()  # its language
    if not body.startswith(("{", "[")):
        return False
    try:
        value = json.loads(body)
    except ValueError:
        return False
    return isinstance(value, dict | list)


def _unwrapped(value: object) -> object:
    """LangGraph's `Overwrite` of a channel's value, as the value it carries."""
    return getattr(value, "value", value) if type(value).__name__ == "Overwrite" else value


def messages_of(update: object) -> list[object]:
    """The messages a step's update gives: one message or a list, in a mapping or a list of
    mappings, `Overwrite` unwrapped."""
    update = _unwrapped(update)
    found: list[object] = []
    for each in update if isinstance(update, list | tuple) else [update]:
        given = _unwrapped(each.get("messages")) if isinstance(each, Mapping) else None
        if given is not None:
            found += given if isinstance(given, list) else [given]
    return found


def reply_of(message: object) -> tuple[str | None, str] | None:
    """`message`'s id and its text when it is a reply (the module's docstring); else None."""
    if isinstance(message, tuple) and len(message) == 2:
        role, text = message
        return (None, text) if role in _AI_ROLES and isinstance(text, str) else None
    if isinstance(message, Mapping):
        # Its role, else its type, as LangChain reads a message given as a mapping.
        role = message["role"] if "role" in message else message.get("type")
        text, calls = message.get("content"), message.get("tool_calls")
        if role not in _AI_ROLES or not isinstance(text, str) or calls:
            return None
        found = message.get("id")
        return (found if isinstance(found, str) else None), text
    if getattr(message, "type", None) not in _AI_TYPES or getattr(message, "tool_calls", None):
        return None
    found = getattr(message, "id", None)
    return (found if isinstance(found, str) else None), text_of(message)


def replies(values: Mapping[str, Any], *, before: frozenset[str]) -> tuple[str, ...]:
    """The text of each reply in `values`'s messages whose id is not among `before` (the ids of
    the thread's messages when the run started), oldest first."""
    messages = values.get("messages")
    said: list[str] = []
    for message in messages if isinstance(messages, list) else ():
        reply = reply_of(message)
        if reply is not None and reply[0] not in before and speakable(reply[1]):
            said.append(reply[1])
    return tuple(said)


def speakable(text: str) -> bool:
    """Whether `text` holds more than blanks and is not whole JSON."""
    return bool(text.strip()) and not whole_json(text)
