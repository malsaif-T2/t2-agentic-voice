"""Agent Lab's write tools (D-142; the owner's ruling 4, "Writes, model judges yes"): a tool marked
"changes things", an MCP tool's or a mock tool's, is a library `Tool` that writes, as the lean
flight agent's `book_trip` does (D-113): no read-back and no yes rule; the model judges that the
caller agreed, and the app's rail (rail.py) holds a write until a reply of the agent's ended and
the caller spoke after it. The model-facing words are ported from the friend's repository
(`src/voice_agent/prompts.yaml`, its write outcomes, and `src/voice_agent/tools/registry.py`'s),
reworded from their live calls: a model told only that a write was not run once told a caller the
service had refused it.

- **The write line** (`write_line`), after the instructions of an agent with any write tool, one
  sentence of manner and no template, naming its write tools; and each write tool's description
  ends with `DESCRIPTION_END`.
- **A write's outcome**, told to the model in one of four fixed lines, each a `ToolError`: (a)
  `NOT_YET`, the rail's refusal (or, with the switch on, `caller_agreed` not true), after which
  the rail starts again, so a retry with no new turn of the caller's is refused again; (b)
  `NOT_REACHABLE`, the link down before the call, nothing sent (protocol.py's `LinkDownError`);
  (c) `NOT_CONFIRMED`, a write whose end is not known (`EndUnknownError`: the connection closed,
  the server's timeout or the call's own), after which the tool is locked for the rest of the
  call and never sent again (invariant 6's own rule; TD-165), every later call of it told (c)
  too; (d) `STILL_RUNNING`, a second call of a write while the same tool's earlier call in the
  call still runs, or a call with the arguments of a write made in the call that no reply of the
  agent's, ended and answered by the caller, has followed since it ended (rail.py's `Made.seen`):
  refused at once, nothing sent and nothing waiting, since a write still running when its reply
  is cut joins the history only once it ends, so the cut-in's request shows no call of it and
  the model may call it again, its call coming while the write runs or once it ended; the line
  tells the model nothing failed and gives it words to say, so the turn neither spends its
  requests calling again nor ends with no words (and the library's `error` notice). A tool that
  failed (`ToolFailedError`) is told in the pool's words, and a result the server marked an
  error comes back as its `ToolError`.
- **A barge-in never cuts one** (`on_interrupt="finish"`), and the reply to the cut-in does not
  wait for it. Its progress line is the mock tools' `working` at 1.5 s, the stock line always,
  never the model's own (`model_line=False`, under the lab's `session.model_progress_line`): the
  line is said while the rail may still hold the write, and plan 012's G22 heard "Saving your
  note" so, the write held and its question after it.
- **Its bounds**: an MCP write is called within `bounds(changes_things=True)`'s 20 s, its runner's
  own timeout a second over it, so the pool's outcome always answers first and a write past its
  bound is told (c) with the tool locked, never the runner's generic failure; a mock write's
  timeout is its delay plus 5 s, as any mock tool's.
- **`caller_agreed`**, one switch, off by default (`CALLER_AGREED`), kept on only on the write
  replay's evidence (plan 012's G9), rebuilt from the friend's speech-to-speech consent field
  (`src/voice_agent/pipeline/speech_session.py`): each write tool's schema gains a required
  boolean `caller_agreed` (`AGREED_TOLD`), stripped before the server call (a server property of
  that name shown to the model under another, `caller_agreed_2`, and sent under its own); a write
  then runs only when it is true and the rail passes, never on their "or the caller spoke since".
- **No claims**: a write tool declares no claim phrases (the owner's answer of 2026-11-24, "leave
  it up to the agent"), so the write line's "never say it is done before its answer says so" is
  the agent's to keep, and the write replay counts the writes said done before their result.
"""

from __future__ import annotations

import asyncio
import copy
from collections.abc import Awaitable, Callable, Mapping, Sequence
from itertools import count
from typing import Any, Final

from pydantic import JsonValue
from t2_agentic_voice import CallContext, Tool, ToolError

from agent_lab.bridge import arguments, parameters
from agent_lab.definition import McpTool, MockTool, schema_of
from agent_lab.mcp.protocol import (
    EndUnknownError,
    LinkDownError,
    Pool,
    ServerRef,
    ToolFailedError,
    bounds,
)
from agent_lab.mock_tools import TIMEOUT_AFTER_S, WORKING, WORKING_AFTER_S, Sleep, answering
from agent_lab.rail import Made, Rail

__all__ = [
    "AGREED",
    "AGREED_TOLD",
    "CALLER_AGREED",
    "DESCRIPTION_END",
    "NOT_CONFIRMED",
    "NOT_REACHABLE",
    "NOT_YET",
    "STILL_RUNNING",
    "WRITE_LINE",
    "Send",
    "Writes",
    "agreed_schema",
    "described",
    "mcp_write",
    "mock_write",
    "write_line",
]

WRITE_LINE: Final = (
    "Some tools change things ({names}): before using one, say in one short sentence what it "
    "will do and ask; use it once the caller clearly agrees, and never say it is done before its "
    "answer says so."
)
DESCRIPTION_END: Final = (
    "It changes something for the caller: use it only after the caller agreed to exactly this."
)
NOT_YET: Final = (
    "Not done yet, and nothing failed: say in one short sentence what it will do and ask the "
    "caller; use it once they agree."
)
NOT_REACHABLE: Final = "Not done: that service is not reachable just now. Nothing was changed."
NOT_CONFIRMED: Final = (
    "It may or may not have gone through: tell the caller you could not confirm it."
)
STILL_RUNNING: Final = (
    "Already sent once, and nothing failed: do not call it again; tell the caller in one short "
    "sentence that it is going through."
)
# The switch, and the argument it adds to each write tool's schema.
CALLER_AGREED: Final = False
AGREED: Final = "caller_agreed"
AGREED_TOLD: Final = "true only when the caller clearly agreed to exactly this, after you asked"
_ENDS: Final = (".", "!", "?")

# A write sent: its arguments, by the names its server or its mock reply knows, in; its answer
# out, or one of the pool's outcomes raised.
Send = Callable[[Mapping[str, JsonValue]], Awaitable[JsonValue]]


def write_line(names: Sequence[str]) -> str | None:
    """The write line naming the write tools `names` (the module's docstring); None for none."""
    return WRITE_LINE.format(names=", ".join(names)) if names else None


def described(description: str) -> str:
    """A write tool's description as the model reads it, ending with `DESCRIPTION_END`."""
    said = description.rstrip()
    return f"{said if said.endswith(_ENDS) else said + '.'} {DESCRIPTION_END}"


def agreed_schema(schema: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """`schema` with the required boolean `caller_agreed` added, and the server's own property
    of that name, if any, shown under a free name: the schema the model sees, and each renamed
    property's shown name with its own."""
    shown: dict[str, Any] = copy.deepcopy(dict(schema))
    properties: dict[str, Any] = dict(shown.get("properties") or {})
    required = [str(name) for name in shown.get("required") or ()]
    renamed: dict[str, str] = {}
    if AGREED in properties:
        free = next(f"{AGREED}_{n}" for n in count(2) if f"{AGREED}_{n}" not in properties)
        properties = {free if name == AGREED else name: held for name, held in properties.items()}
        required = [free if name == AGREED else name for name in required]
        renamed[free] = AGREED
    properties[AGREED] = {"type": "boolean", "description": AGREED_TOLD}
    shown["properties"], shown["required"] = properties, [*required, AGREED]
    return shown, renamed


class Writes:
    """The write tools of every agent of one server, behind one `rail`, with the `caller_agreed`
    switch (the module's docstring)."""

    def __init__(self, rail: Rail | None = None, *, caller_agreed: bool = CALLER_AGREED) -> None:
        self.rail = Rail() if rail is None else rail
        self.caller_agreed = caller_agreed

    def tool(
        self,
        *,
        name: str,
        description: str,
        schema: Mapping[str, Any],
        send: Send,
        timeout_s: float,
    ) -> Tool:
        """A write tool `name` whose arguments `schema` describes, each write sent by `send`
        behind the rail. Built directly, so a field the library refuses is pydantic's
        ValidationError."""
        shown, renamed = agreed_schema(schema) if self.caller_agreed else (dict(schema), {})
        model = parameters(shown)

        async def run(call: CallContext, **given: JsonValue) -> JsonValue:
            said = arguments(model, given)
            return await self._written(call.call_id, name, said, renamed, send)

        return Tool(
            name=name,
            description=described(description),
            parameters=model,
            function=run,
            timeout_s=timeout_s,
            progress=WORKING,
            progress_after_s=WORKING_AFTER_S,
            model_line=False,
            on_interrupt="finish",
        )

    async def _written(
        self,
        call_id: str,
        tool: str,
        said: Mapping[str, JsonValue],
        renamed: Mapping[str, str],
        send: Send,
    ) -> JsonValue:
        """One call of the write tool `tool` in the call `call_id` (the module's outcomes)."""
        ledger = self.rail.ledger(call_id)
        if tool in ledger.locked:
            raise ToolError(NOT_CONFIRMED)
        given = dict(said)
        agreed = given.pop(AGREED, None) if self.caller_agreed else True
        given = {renamed.get(name, name): value for name, value in given.items()}
        if tool in ledger.running or self._repeated(call_id, tool, given):
            raise ToolError(STILL_RUNNING)
        if agreed is not True or not self.rail.passed(call_id, tool):
            self.rail.refused(call_id, tool)
            raise ToolError(NOT_YET)
        ledger.running.add(tool)
        try:
            answer = await send(given)
        except LinkDownError:
            raise ToolError(NOT_REACHABLE) from None
        except EndUnknownError:
            ledger.locked.add(tool)
            raise ToolError(NOT_CONFIRMED) from None
        except ToolFailedError as failed:
            raise ToolError(str(failed)) from None
        except asyncio.CancelledError:
            ledger.locked.add(tool)  # sent, and cut off with the call: its end is not known
            raise
        finally:
            ledger.running.discard(tool)
        ledger.made.append(Made(tool, given, self.rail.seen(call_id)))
        return answer

    def _repeated(self, call_id: str, tool: str, given: Mapping[str, JsonValue]) -> bool:
        """Whether `given` repeats a write of `tool` made in the call that no reply, ended and
        answered by the caller, has followed since it ended (line (d))."""
        return any(
            made.tool == tool
            and made.arguments == given
            and not self.rail.answered_since(call_id, made.seen)
            for made in self.rail.ledger(call_id).made
        )


def mcp_write(entry: McpTool, *, server: ServerRef, pool: Pool, writes: Writes) -> Tool:
    """`entry`, a tool that changes things, as a write tool calling `server` through `pool` by
    its remote name, within a write's bounds (the module's docstring)."""
    bound = bounds(changes_things=True)

    async def send(given: Mapping[str, JsonValue]) -> JsonValue:
        return await pool.call(server, entry.remote_name, given, bound_s=bound.call_s)

    return writes.tool(
        name=entry.name,
        description=entry.description,
        schema=entry.input_schema,
        send=send,
        timeout_s=bound.runner_s,
    )


def mock_write(mock: MockTool, *, writes: Writes, sleep: Sleep = asyncio.sleep) -> Tool:
    """`mock`, a mock tool that changes things, as a write tool answering its reply after its
    delay, waited by `sleep` (mock_tools.py), behind the rail."""
    return writes.tool(
        name=mock.name,
        description=mock.description,
        schema=schema_of(mock),
        send=answering(mock, sleep=sleep),
        timeout_s=mock.delay_s + TIMEOUT_AFTER_S,
    )
