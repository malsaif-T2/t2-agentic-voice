"""An attached MCP tool that reads, made a library `Tool` (agent_lab/mcp/tools.py's `read_tool`,
D-142), over schemas as a server lists them, through the bridge (agent_lab/bridge.py): property
names the library could not take as fields (`user-id`, `_private`, `model_config`, `json`) passed
under their own names, an optional one left out not sent, a missing required one and an extra one
refused by name; its bounds (15 s, the runner's 16 s, the working line at 1.5 s, cancelled by a
barge-in); each outcome of the pool told in our words; and, over `TextCall` with a scripted model,
its answer framed as data and a missing argument told to the model by its name. The pool here is
a stand-in that calls the tests' notebook in process (protocol.py's `Pool`); the real pool's own
tests are its own."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.compose import compose
from agent_lab.definition import McpTool
from agent_lab.definition_format import upgraded
from agent_lab.mcp.discover import Discovered, Found, found
from agent_lab.mcp.protocol import (
    EndUnknownError,
    LinkDownError,
    LinkState,
    McpCallError,
    ServerRef,
    ToolFailedError,
)
from agent_lab.mcp.results import answer_of
from agent_lab.mcp.tools import read_tool
from agent_lab.voice_profile import for_the_lab
from mcp import Client
from pydantic import JsonValue, ValidationError
from t2_agentic_voice import Tool, ToolError, VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import ScriptedLLM, TextCall

from tests.agent_lab.drafts import base
from tests.agent_lab.mcp.servers import ODD, Notebook

BOUND_S: Final = 20.0
_REF: Final = ServerRef("lab-k3m9x2pq", "notes", "http://127.0.0.1:7864/mcp")


class _InProcess:
    """A pool whose calls run on `server` in process, each answer read by results.py, or which
    raises `failing` when one is given; every call kept."""

    def __init__(self, server: Any, *, failing: BaseException | None = None) -> None:
        self.server, self.failing = server, failing
        self.calls: list[tuple[ServerRef, str, dict[str, JsonValue], float]] = []

    async def keep(self, servers: Collection[ServerRef]) -> None:
        return None

    async def connect(self, server: ServerRef) -> LinkState:
        return "connected"

    async def call(
        self, server: ServerRef, name: str, arguments: Mapping[str, JsonValue], *, bound_s: float
    ) -> JsonValue:
        self.calls.append((server, name, dict(arguments), bound_s))
        if self.failing is not None:
            raise self.failing
        async with Client(self.server, cache=None) as client:
            result = await client.call_tool(name, dict(arguments))
        return answer_of(result, token=None)

    async def discover(
        self,
        address: str,
        *,
        token: str | None = None,
        saved: tuple[str, str] | None = None,
        taken: Collection[str] = (),
    ) -> Discovered:
        raise NotImplementedError("discovery is not this stand-in's")

    async def aclose(self) -> None:
        return None


def _found(notebook: Notebook) -> dict[str, Found]:
    async def listed() -> dict[str, Found]:
        async with asyncio.timeout(BOUND_S), Client(notebook.server(), cache=None) as client:
            tools = (await client.list_tools()).tools
        return {tool.name: found(tool, taken=(), token=None) for tool in tools}

    return asyncio.run(listed())


def _attached(seen: Found) -> McpTool:
    """`seen` attached as the page attaches a tool marked Reads."""
    entry: dict[str, Any] = {"kind": "mcp", "server": "notes", "remote_name": seen.remote_name}
    entry["name"] = seen.name
    entry |= {"description": seen.description or "A tool the tests read.", "changes_things": False}
    return McpTool.model_validate_json(json.dumps(entry | {"input_schema": seen.input_schema}))


def _read(tmp_path: Path, remote: str, pool: _InProcess) -> Tool:
    """The notebook's tool `remote`, as discovered and attached, a read tool on `pool`."""
    seen = _found(Notebook(tmp_path / "notes.json"))[remote]
    return read_tool(_attached(seen), server=_REF, pool=pool)


def _called(tool: Tool, given: Mapping[str, Any]) -> Any:
    """`tool` run as the library's runner runs it: `given` read by its parameters, then its
    function called with each field by its field name."""
    made = tool.parameters.model_validate(dict(given))
    fields = {name: getattr(made, name) for name in type(made).model_fields}
    return asyncio.run(asyncio.wait_for(tool.function(**fields), BOUND_S))


def test_odd_names_pass_under_their_own_names(tmp_path: Path) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    seen = _found(notebook)[ODD]
    pool = _InProcess(notebook.server())
    tool = read_tool(_attached(seen), server=_REF, pool=pool)
    given = {"user-id": "u-17", "_private": 3, "model_config": "kept", "json": True}
    assert _called(tool, given) == given
    assert _called(tool, {"user-id": "u-18"}) == {"user-id": "u-18"}
    assert [(name, sent, bound) for _, name, sent, bound in pool.calls] == [
        (ODD, given, 15.0),
        (ODD, {"user-id": "u-18"}, 15.0),
    ]
    assert [ran.arguments for ran in notebook.ran] == [given, {"user-id": "u-18"}]
    assert tool.name == "odd_names-tool" and tool.tool_schema().parameters == seen.input_schema


def test_a_missing_required_argument_and_an_extra_one_are_refused_by_name(tmp_path: Path) -> None:
    tool = _read(tmp_path, ODD, _InProcess(None))
    with pytest.raises(ValidationError) as refused:
        tool.parameters.model_validate({"_private": 1, "other": 2})
    assert {(each["type"], each["loc"]) for each in refused.value.errors()} == {
        ("missing", ("user-id",)),
        ("extra_forbidden", ("other",)),
    }


def test_a_read_tools_bounds(tmp_path: Path) -> None:
    tool = _read(tmp_path, "list_notes", _InProcess(None))
    assert (tool.timeout_s, tool.progress, tool.progress_after_s) == (16.0, "working", 1.5)
    assert tool.on_interrupt == "cancel"


@pytest.mark.parametrize(
    ("failing", "said"),
    [
        (EndUnknownError("request_timeout", -32001), "The tool's server did not answer in time."),
        (EndUnknownError("timed_out"), "The tool's server did not answer in time."),
        (LinkDownError("not_reachable"), "The tool's server is not reachable just now."),
        (LinkDownError("needs_token", 401), "The tool's server is not reachable just now."),
        (EndUnknownError("connection_closed", -32000), "The tool failed."),
        (EndUnknownError("not_answered", -32600), "The tool failed."),
        (ToolFailedError("session_lost_again", -32600), "The tool failed."),
        (ToolFailedError("output_invalid"), "The tool failed."),
        (ToolError("There is no note with that number."), "There is no note with that number."),
    ],
)
def test_each_outcome_of_the_pool_is_told_in_our_words(
    tmp_path: Path, failing: McpCallError | ToolError, said: str
) -> None:
    tool = _read(tmp_path, "list_notes", _InProcess(None, failing=failing))
    with pytest.raises(ToolError) as told:
        _called(tool, {})
    assert told.value.message == said
    if not isinstance(failing, ToolError):
        assert told.value.__cause__ is None and told.value.__context__ is None


def _agent(*tools: Tool) -> VoiceAgent:
    made = compose(upgraded(base()), agent_id="lab-k3m9x2pq", revision=1)
    held = {name: getattr(made, name) for name in VoiceAgent.model_fields}
    return VoiceAgent(**held | {"tools": list(tools)})


async def _told(agent: VoiceAgent, llm: ScriptedLLM) -> Any:
    settings = for_the_lab(VoiceSettings(env="test"))
    async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
        await call.user("What notes do I have?")
        await call.advance(10.0)
        assert call.violations == ()
    (result,) = [m.content for m in llm.requests[1].messages if m.role == "tool"]
    return json.loads(result.split(">", 1)[1].rsplit("<", 1)[0])


def test_a_call_reads_the_answer_framed_as_data(tmp_path: Path) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    seen = _found(notebook)
    pool = _InProcess(notebook.server())
    asyncio.run(pool.call(_REF, "add_note", {"text": "buy milk"}, bound_s=15.0))
    listing = read_tool(_attached(seen["list_notes"]), server=_REF, pool=pool)
    reading = read_tool(_attached(seen["read_note"]), server=_REF, pool=pool)
    llm = ScriptedLLM(
        [ScriptedLLM.call_tool("list_notes"), ScriptedLLM.reply("You have one note: buy milk.")]
    )
    assert asyncio.run(_told(_agent(listing, reading), llm)) == {"text": "1. buy milk"}
    asked = ScriptedLLM([ScriptedLLM.call_tool("read_note"), ScriptedLLM.reply("Which one?")])
    refused = json.dumps(asyncio.run(_told(_agent(listing, reading), asked)))
    assert "number" in refused and "invalid arguments" in refused
    assert [name for _, name, _, _ in pool.calls] == ["add_note", "list_notes"]
