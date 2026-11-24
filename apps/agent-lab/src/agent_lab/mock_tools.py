"""A mock tool made a library `Tool` (D-142): a tool whose answer the user writes, so an agent can
try tool use and the progress line with no server.

- **Its parameters** are its schema (definition.py's `schema_of`) through the bridge (bridge.py),
  as an MCP tool's are, so a wrong or missing argument is told to the model by its name.
- **Its answer**: after its delay, its reply, as JSON data when the reply parses as JSON, and as
  `{"text": ...}` otherwise, each `{name}` in a text reply filled from the argument of that name
  (`filled`): a pattern over the tool's own parameter names alone, never `str.format`, so any
  other brace in pasted text stays text, as does a placeholder of an argument the model left
  out. A text argument is put as it is, any other as JSON. The result is the guard's evidence,
  so an ID the reply gives may be said.
- **Its bounds**: its timeout is its delay plus 5 s (`TIMEOUT_AFTER_S`); its progress line
  (`WORKING`, compose.py gives each language its wordings) is said 1.5 s after the caller stopped
  (`WORKING_AFTER_S`), unless a clause of the reply was asked for by then, once a reply: the
  owner's answer of 2026-11-23 ("1.5 s line, 10 s cap"), D-118's lesson that a slow tool's line
  is said as it starts. A barge-in cancels it, as any read tool.
- **One that changes things** is a write tool (writes.py's `mock_write`): its answer
  (`answering`) given behind the rail, its writes kept in memory per call (rail.py's `Ledger`),
  so a try shows them; a barge-in never cuts it.

The wait is `sleep`, given so a test waits on no clock.
"""

from __future__ import annotations

import asyncio
import copy
import json
import re
from collections.abc import Awaitable, Callable, Mapping
from typing import Final

from pydantic import JsonValue
from t2_agentic_voice import Tool

from agent_lab.bridge import arguments, parameters
from agent_lab.definition import MockTool, schema_of

__all__ = [
    "TIMEOUT_AFTER_S",
    "WORKING",
    "WORKING_AFTER_S",
    "Answer",
    "answering",
    "filled",
    "mock_tool",
]

# The progress line's key, which every language of an agent gives (compose.py).
WORKING: Final = "working"
WORKING_AFTER_S: Final = 1.5
TIMEOUT_AFTER_S: Final = 5.0

Sleep = Callable[[float], Awaitable[None]]
# What a mock tool answers, given its arguments by their own names.
Answer = Callable[[Mapping[str, JsonValue]], Awaitable[JsonValue]]


def answering(mock: MockTool, *, sleep: Sleep = asyncio.sleep) -> Answer:
    """What a call of `mock` answers, given its arguments: its reply after its delay, waited by
    `sleep` (the module's docstring)."""
    answer = _answer(mock.reply)

    async def answered(said: Mapping[str, JsonValue]) -> JsonValue:
        if mock.delay_s:
            await sleep(mock.delay_s)
        return answer(said)

    return answered


def mock_tool(mock: MockTool, *, sleep: Sleep = asyncio.sleep) -> Tool:
    """`mock` as a library `Tool` (the module's docstring), its delay waited by `sleep`. Built
    directly, so a field the library refuses is pydantic's ValidationError."""
    model = parameters(schema_of(mock))
    answered = answering(mock, sleep=sleep)

    async def run(**given: JsonValue) -> JsonValue:
        return await answered(arguments(model, given))

    return Tool(
        name=mock.name,
        description=mock.description,
        parameters=model,
        function=run,
        timeout_s=mock.delay_s + TIMEOUT_AFTER_S,
        progress=WORKING,
        progress_after_s=WORKING_AFTER_S,
    )


def _answer(reply: str) -> Callable[[Mapping[str, JsonValue]], JsonValue]:
    """What a call answers, given its arguments: the reply as JSON data when it parses, else its
    text filled."""
    try:
        data: JsonValue = json.loads(reply)
    except (ValueError, RecursionError):
        return lambda said: {"text": filled(reply, said)}
    return lambda said: copy.deepcopy(data)


def filled(text: str, said: Mapping[str, JsonValue]) -> str:
    """`text` with each `{name}` of an argument in `said` replaced by its value: a text as it is,
    any other value as JSON; every other brace left as written."""
    if not said:
        return text
    names = "|".join(re.escape(name) for name in sorted(said, key=len, reverse=True))
    pattern = re.compile(r"\{(" + names + r")\}")

    def value(found: re.Match[str]) -> str:
        given = said[found.group(1)]
        return given if isinstance(given, str) else json.dumps(given, ensure_ascii=False)

    return pattern.sub(value, text)
