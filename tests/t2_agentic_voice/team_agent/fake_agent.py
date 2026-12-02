"""A team's LangGraph agent made of a script, for the tests of a brain (D-150): `FakeAgent`, whose
`fake_graph` is LangChain's own `create_agent` over a fake chat model, so a test runs the path a
team's agent runs. LangChain is the tests' (the root's `dev` group, D-151), never the library's.

- **`FakeReply`** is one model call: its text, the tool calls it makes (`FakeCall`), the seconds
  it waits first, and whether it fails. A reply given as a `str` is its text alone.
- **The fake chat model** answers each model call with the next reply, across every run; once
  they run out, the last repeats. Streamed, a call waits its seconds, streams its text word by
  word at `words_per_s`, then gives one chunk per tool call with its arguments as JSON, after all
  the text, as real providers do at worst; not streamed (`streaming=False`), it gives its whole
  message at once. Shaped as ChatGroq's gpt-oss-120b streamed in the owner's example
  (`groq_shaped=True`, recorded 2026-12-02), a call first gives `REASONING_PIECES` empty pieces
  (its reasoning, which holds no text), then its text in tokens that carry the space before them
  ("Let", " me", ...), then one piece per tool call, then an empty piece with its finish reason;
  LangChain adds the last, empty piece (`chunk_position="last"`) to every streamed call.
- **`FakeTool`** is a tool's fixed answer and the seconds it takes (`after_s`); a tool given as a
  `str` answers at once. Each run of a tool is recorded (`FakeAgent.seen`), with its arguments.
- **`FakeAgent.inputs`** holds, for each model call in order, its messages as short texts
  (`human:...`, `ai:... calls=[...]`, `tool:... for=<call id>`).

Ported from the team's-agent branch (`plan-009-track-a`, adapters/fake_agent.py) into the tests,
with the tool's wait and the model that does not stream added.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.messages.tool import tool_call, tool_call_chunk
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field, JsonValue, create_model

Sleep = Callable[[float], Awaitable[None]]
# A text's pieces as streamed: each word with the space after it; ChatGroq's, with the space
# before it.
_PIECES = re.compile(r"\S+\s*|\s+")
_TOKENS = re.compile(r"\s*\S+|\s+")
# The empty pieces a ChatGroq call gave first, while its model reasoned.
REASONING_PIECES = 18


class _Script(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FakeCall(_Script):
    """One tool call: the tool's `name` and its `args`."""

    name: str
    args: Mapping[str, JsonValue] = Field(default_factory=dict)


class FakeReply(_Script):
    """One model call (the module's docstring)."""

    text: str = ""
    calls: tuple[FakeCall, ...] = ()
    after_s: float = Field(default=0.0, ge=0)
    fails: bool = False


class FakeTool(_Script):
    """A tool's fixed answer and the seconds it takes."""

    text: str
    after_s: float = Field(default=0.0, ge=0)


class FakeAgent:
    """A team's agent made of a script (the module's docstring): `replies`, one a model call;
    `tools`, each tool by name; `words_per_s`, how fast a reply streams; `streaming`, whether the
    model streams at all; `groq_shaped`, whether it streams as ChatGroq does; `sleep`, what it
    waits with."""

    def __init__(
        self,
        replies: Sequence[FakeReply | str],
        *,
        tools: Mapping[str, FakeTool | str] | None = None,
        words_per_s: float = 50.0,
        streaming: bool = True,
        groq_shaped: bool = False,
        sleep: Sleep | None = None,
    ) -> None:
        if not replies:
            raise ValueError("a FakeAgent needs at least one reply")
        self.replies = tuple(r if isinstance(r, FakeReply) else FakeReply(text=r) for r in replies)
        self.tools = {
            name: each if isinstance(each, FakeTool) else FakeTool(text=each)
            for name, each in (tools or {}).items()
        }
        self.words_per_s, self.streaming = words_per_s, streaming
        self.groq_shaped = groq_shaped
        self.sleep: Sleep = sleep or asyncio.sleep
        self._seen: list[FakeCall] = []
        self._inputs: list[tuple[str, ...]] = []
        self._taken = 0
        self._lock = threading.Lock()

    @property
    def seen(self) -> tuple[FakeCall, ...]:
        """Each run of a tool, with the arguments it got."""
        with self._lock:
            return tuple(self._seen)

    @property
    def inputs(self) -> tuple[tuple[str, ...], ...]:
        """For each model call, in order, its messages as short texts."""
        with self._lock:
            return tuple(self._inputs)

    def take(self, messages: Sequence[BaseMessage]) -> tuple[int, FakeReply]:
        """The next reply, the messages that asked for it recorded."""
        with self._lock:
            self._inputs.append(tuple(_short(each) for each in messages))
            number = self._taken
            self._taken += 1
        return number, self.replies[min(number, len(self.replies) - 1)]

    def saw(self, call: FakeCall) -> None:
        with self._lock:
            self._seen.append(call)


def _short(message: BaseMessage) -> str:
    text = f"{message.type}:{message.text}"
    calls = getattr(message, "tool_calls", None)
    if calls:
        text += f" calls={[each['id'] for each in calls]}"
    if message.type == "tool":
        text += f" for={getattr(message, 'tool_call_id', '')}"
    return text


def _call_id(number: int, at: int) -> str:
    return f"call-{number}-{at}"


def fake_chat_model(agent: FakeAgent) -> BaseChatModel:
    """The chat model that answers `agent`'s model calls (the module's docstring)."""

    def whole(number: int, reply: FakeReply) -> ChatResult:
        calls = [
            tool_call(name=each.name, args=dict(each.args), id=_call_id(number, at))
            for at, each in enumerate(reply.calls)
        ]
        message = AIMessage(content=reply.text, tool_calls=calls)
        return ChatResult(generations=[ChatGeneration(message=message)])

    class FakeChatModel(BaseChatModel):
        @property
        def _llm_type(self) -> str:
            return "t2v-test-fake"

        def bind_tools(self, tools: Any, *, tool_choice: str | None = None, **kwargs: Any) -> Any:
            return self

        def _generate(
            self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **_: Any
        ) -> ChatResult:
            number, reply = agent.take(messages)
            if reply.fails:
                raise RuntimeError("the fake model was told to fail")
            return whole(number, reply)

        async def _agenerate(
            self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **_: Any
        ) -> ChatResult:
            number, reply = agent.take(messages)
            if reply.after_s:
                await agent.sleep(reply.after_s)
            if reply.fails:
                raise RuntimeError("the fake model was told to fail")
            return whole(number, reply)

    if not agent.streaming:
        return FakeChatModel()

    class StreamingFakeChatModel(FakeChatModel):
        async def _astream(
            self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **_: Any
        ) -> AsyncIterator[ChatGenerationChunk]:
            number, reply = agent.take(messages)
            if reply.after_s:
                await agent.sleep(reply.after_s)
            if reply.fails:
                raise RuntimeError("the fake model was told to fail")
            groq = agent.groq_shaped
            for _empty in range(REASONING_PIECES if groq else 0):
                yield ChatGenerationChunk(message=AIMessageChunk(content=""))
            for piece in (_TOKENS if groq else _PIECES).findall(reply.text):
                await agent.sleep(1 / agent.words_per_s)
                yield ChatGenerationChunk(message=AIMessageChunk(content=piece))
            for at, each in enumerate(reply.calls):
                chunk = tool_call_chunk(
                    name=each.name,
                    args=json.dumps(dict(each.args)),
                    id=_call_id(number, at),
                    index=at,
                )
                yield ChatGenerationChunk(
                    message=AIMessageChunk(content="", tool_call_chunks=[chunk])
                )
            if groq:
                finish = "tool_calls" if reply.calls else "stop"
                done = AIMessageChunk(content="", response_metadata={"finish_reason": finish})
                yield ChatGenerationChunk(message=done)

    return StreamingFakeChatModel()


def fake_graph(agent: FakeAgent, **create: Any) -> Any:
    """`create_agent` over `agent`'s fake chat model and tools (the module's docstring); `create`,
    more of `create_agent`'s arguments (`checkpointer`, `middleware`, ...)."""
    tools = []
    for name, answer in agent.tools.items():
        names = sorted(
            {
                arg
                for reply in agent.replies
                for call in reply.calls
                if call.name == name
                for arg in call.args
            }
        )
        fields: dict[str, Any] = dict.fromkeys(names, (JsonValue, ...))
        tools.append(
            StructuredTool.from_function(
                coroutine=_tool(agent, name, answer),
                name=name,
                description=f"The {name} tool.",
                args_schema=create_model(f"{name}_args", **fields),
            )
        )
    return create_agent(fake_chat_model(agent), tools=tools, **create)


def _tool(agent: FakeAgent, name: str, answer: FakeTool) -> Callable[..., Awaitable[str]]:
    async def run(**args: JsonValue) -> str:
        if answer.after_s:
            await agent.sleep(answer.after_s)
        agent.saw(FakeCall(name=name, args=args))
        return answer.text

    return run
