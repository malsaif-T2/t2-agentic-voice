"""A cut-in while an MCP read runs (agent_lab/mcp/tools.py's `read_tool` on the pool, D-142; plan
012's G3), on the loopback server's `wait` tool, which keeps its start, cancel and end: the call
runs in the caller's task, so cancelling that task cancels the tool on the server, and the link
keeps its session; and over `TextCall` with a scripted model, the caller speaking while an 8 s
read runs, 10 of 10: the cut-in's own request goes out before the tool ends, the read is
cancelled, and 200 ms after the cut-in no handler is still running on the server. The
milliseconds from the cut-in to its request are printed, never asserted."""

from __future__ import annotations

import asyncio
import json
import statistics
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.compose import compose
from agent_lab.definition import McpTool
from agent_lab.definition_format import upgraded
from agent_lab.mcp.pool import Links
from agent_lab.mcp.protocol import ServerRef
from agent_lab.mcp.tools import read_tool
from agent_lab.voice_profile import for_the_lab
from t2_agentic_voice import Tool, VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import ScriptedLLM, TextCall

from tests.agent_lab.drafts import base
from tests.agent_lab.mcp.pooling import Saved, eventually
from tests.agent_lab.mcp.servers import Notebook, Waited, serving

BOUND_S: Final = 60.0
REPEATS: Final = 10
AFTER_S: Final = 0.2
AGENT: Final = "lab-k3m9x2pq"
_WAIT: Final = {
    "kind": "mcp",
    "server": "notes",
    "remote_name": "wait",
    "name": "wait",
    "description": "Wait the seconds given, then answer done.",
    "changes_things": False,
    "input_schema": {
        "type": "object",
        "properties": {"seconds": {"type": "number", "description": "How long to wait."}},
        "required": ["seconds"],
    },
}


def _run(scene: Callable[[], Awaitable[None]]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(BOUND_S):
            await scene()

    asyncio.run(bounded())


def _running(waits: list[Waited]) -> int:
    """The `wait` handlers started and not yet cancelled or ended."""
    started = sum(each.event == "start" for each in waits)
    return started - sum(each.event in ("cancel", "end") for each in waits)


def _agent(tool: Tool) -> VoiceAgent:
    made = compose(upgraded(base()), agent_id=AGENT, revision=1)
    held = {name: getattr(made, name) for name in VoiceAgent.model_fields}
    return VoiceAgent(**held | {"tools": [tool]})


def test_a_call_cancelled_in_its_task_is_cancelled_on_the_server(tmp_path: Path) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    with serving(notebook) as (url, _, loop):
        ref = ServerRef(AGENT, "notes", url)

        async def scene() -> None:
            links = Links(Saved())
            calling = asyncio.create_task(links.call(ref, "wait", {"seconds": 8}, bound_s=15.0))
            await eventually(lambda: _running(notebook.waits) == 1)
            calling.cancel()
            with pytest.raises(asyncio.CancelledError):
                await calling
            await asyncio.sleep(AFTER_S)
            assert _running(notebook.waits) == 0
            assert await links.call(ref, "list_notes", {}, bound_s=15.0) == {
                "text": "There are no notes yet."
            }
            await links.aclose()

        _run(scene)
    assert [each.event for each in notebook.waits] == ["start", "cancel"]
    assert len(loop.of("initialize")) == 1 and len(loop.of("notifications/cancelled")) == 1


def test_a_cut_in_over_a_slow_read_is_answered_before_it_ends(tmp_path: Path) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    asked_ms: list[float] = []
    with serving(notebook) as (url, _, loop):
        ref = ServerRef(AGENT, "notes", url)
        settings = for_the_lab(VoiceSettings(env="test"))

        async def once(links: Links) -> None:
            tool = read_tool(McpTool.model_validate_json(json.dumps(_WAIT)), server=ref, pool=links)
            llm = ScriptedLLM(
                [ScriptedLLM.call_tool("wait", seconds=8), ScriptedLLM.reply("Sure, I left it.")]
            )
            async with TextCall(_agent(tool), llm=llm, settings=settings, language="en") as call:
                first = await call.user("Look it up for me, please.")
                await eventually(lambda: _running(notebook.waits) == 1)
                began = asyncio.get_running_loop().time()
                second = await call.user("Never mind, leave it.", at="tool_running")
                asked_ms.append((asyncio.get_running_loop().time() - began) * 1000)
                assert len(llm.requests) == 2  # the cut-in's own, with the tool still running
                assert not any(each.event == "end" for each in notebook.waits)
                first.expect.cancelled("wait")
                second.expect.said(contains="left it")
                await asyncio.sleep(AFTER_S)
                assert _running(notebook.waits) == 0
                assert call.violations == ()

        async def scene() -> None:
            links = Links(Saved())
            for _ in range(REPEATS):
                await once(links)
            await links.aclose()

        _run(scene)
    events: list[Any] = [each.event for each in notebook.waits]
    assert events == ["start", "cancel"] * REPEATS and len(loop.of("initialize")) == 1
    print(
        f"\ncut-in to its request over {REPEATS}: p50 {statistics.median(asked_ms):.0f} ms, "
        f"most {max(asked_ms):.0f} ms"
    )
