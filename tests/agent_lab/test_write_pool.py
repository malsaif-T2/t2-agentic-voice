"""Writes on the real pool (agent_lab/writes.py over pool.py's `Links`, D-142), on the loopback
server's notebook (tests/agent_lab/mcp/servers.py: the demo's tools beside the test-only ones),
in calls held in text (`TextCall`), the agent composed as a saved agent is: the halves of plan
012's G2 and G3 that the fake pool cannot show.

- **G2, a yes again while the write runs**: the caller says yes again while a 3 s write runs (its
  answer sent 3 s late, `Delay`; the server ran it at once) and the model calls it again: refused
  at once with line (d), nothing waiting, so the server runs it exactly once, 3 of 3; and so when
  the model's call comes once the write has ended (`late`), its request showing no call of it.
- **G2, a write past its bound**: its answer later than the SDK's read timeout (`Delay`): line
  (c), never the runner's generic failure, and the tool locked, so asked again nothing is sent.
  Its bounds are shortened (`SHORT`: 2 s for the call, so 1.5 s for the SDK and 3 s for the
  runner, as `bounds` relates them) and the call runs on the system clock, so the pool's outcome
  and the runner's timeout race as in a call.
- **G3's write path**: a cut-in while a 1.5 s write runs (the notebook's `wait`, attached as
  changing things): the cut-in's request goes out before the write ends, and the write's handler
  ends, never cancelled, 10 of 10; the milliseconds to the cut-in's request printed."""

from __future__ import annotations

import asyncio
import statistics
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.compose import Wiring, compose
from agent_lab.definition_format import upgraded
from agent_lab.demo_notes import Notes
from agent_lab.mcp.pool import Links
from agent_lab.mcp.protocol import Bounds
from agent_lab.voice_profile import for_the_lab
from agent_lab.writes import NOT_CONFIRMED, STILL_RUNNING, Writes
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, TextCall
from t2_agentic_voice.testing.text_call import ClockKind

from tests.agent_lab.drafts import mock
from tests.agent_lab.mcp.loopback import Delay
from tests.agent_lab.mcp.pooling import Saved, eventually
from tests.agent_lab.mcp.servers import Notebook, Waited, serving
from tests.agent_lab.mcp_drafts import remote, schema, server, with_mcp
from tests.agent_lab.write_support import ADD, ASK, ASKED, talker

BOUND_S: Final = 60.0
AGENT: Final = "lab-k3m9x2pq"
WRITE_S: Final = 3.0
SHORT: Final = Bounds(call_s=2.0, sdk_read_s=1.5, runner_s=3.0)
LATE_S: Final = 5.0
HELD_S: Final = 1.5
FAST: Final = 400.0
ANSWERED_S: Final = 1.5  # the model's time to answer the yes again, when the write ends first
# The notebook's `wait`, attached as a tool that changes things.
WAIT: Final = remote(
    "wait",
    description="Wait the seconds given, then answer done.",
    input_schema=schema(seconds={"type": "number", "description": "How long to wait."}),
)
CUT_INS: list[float] = []


def _agent(url: str, links: Links, writes: Writes) -> VoiceAgent:
    """`with_mcp()`'s agent, its server at `url`, the notebook's `wait` beside its tools."""
    reads = with_mcp()["tools"][2]
    draft = with_mcp(mcp_servers=[server(address=url)], tools=[mock(), remote(), reads, WAIT])
    wiring = Wiring(pool=links, writes=writes)
    return compose(upgraded(draft), agent_id=AGENT, revision=1, wiring=wiring)


def _results(llm: FunctionLLM, tool: str) -> list[str]:
    """Each result of `tool` the model was sent, in the order each first was."""
    found: list[str] = []
    for request in llm.requests:
        for message in request.messages:
            if message.role == "tool" and f'tool="{tool}"' in message.content:
                found.append(message.content)
    return list(dict.fromkeys(found))


def _running(waits: list[Waited]) -> int:
    started = sum(each.event == "start" for each in waits)
    return started - sum(each.event in ("cancel", "end") for each in waits)


def _scene(
    notebook: Notebook,
    url: str,
    llm: FunctionLLM,
    play: Callable[[TextCall, Writes], Any],
    *,
    clock: ClockKind = "virtual",
) -> None:
    """A call of the agent on a pool of its own, its rail fed the call's events, `play` run in
    it, the pool closed after."""

    async def scene() -> None:
        links, writes = Links(Saved()), Writes()
        settings = for_the_lab(VoiceSettings(env="test"))
        agent = _agent(url, links, writes)
        try:
            async with asyncio.timeout(BOUND_S):
                made = TextCall(
                    agent,
                    llm=llm,
                    settings=settings,
                    language="en",
                    clock=clock,
                    chars_per_second=FAST,
                )
                async with made as call:
                    writes.rail.read_from(lambda: call.emitted)
                    await play(call, writes)
        finally:
            await links.aclose()

    asyncio.run(scene())


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize("repeat", range(3))
def test_a_yes_again_while_a_loopback_write_runs_is_refused_and_it_runs_once(
    tmp_path: Path, repeat: int, late: bool
) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    again = "Yes, add it please."
    called = (ANSWERED_S, *ADD) if late else ADD
    llm = talker({ASKED: [ScriptedLLM.reply(ASK)], again: [called], "Yes.": [ADD]})

    async def play(call: TextCall, writes: Writes) -> None:
        await call.user(ASKED)
        await call.advance(10.0)
        await call.user("Yes.")
        ledger = writes.rail.ledger(call.emitted[0].call_id)
        await eventually(lambda: "add_note" in ledger.running)
        asked = len(llm.requests)
        await call.user(again, at="tool_running")
        if late:  # its request sent while the write runs, its answer once the write ended
            await eventually(lambda: len(llm.requests) > asked)
            await eventually(lambda: not ledger.running)
            await call.advance(ANSWERED_S)
        await eventually(lambda: any(STILL_RUNNING in each for each in _results(llm, "add_note")))
        assert late or ledger.running == {"add_note"}, "the write ended before the yes again was"
        await eventually(lambda: not ledger.running)
        await call.advance(10.0)
        await call.user("Is it saved?")  # the next request holds the write's own result
        await call.advance(10.0)

    with serving(notebook) as (url, _, loop):
        loop.arm(Delay(WRITE_S))  # the write runs at once, its answer sent 3 s late
        _scene(notebook, url, llm, play)
    assert [ran.tool for ran in notebook.ran] == ["add_note"] and len(loop.of("tools/call")) == 1
    assert Notes(tmp_path / "notes.json").texts == ["buy milk"]
    refused, ran = _results(llm, "add_note")
    assert STILL_RUNNING in refused and "Saved note 1." in ran


def test_a_write_past_its_bound_is_told_line_c_and_locked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("agent_lab.writes.bounds", lambda *, changes_things: SHORT)
    notebook = Notebook(tmp_path / "notes.json")
    again = "Try it again, please."
    llm = talker({ASKED: [ScriptedLLM.reply(ASK)], "Yes.": [ADD], again: [ADD]})
    locked: list[set[str]] = []

    async def play(call: TextCall, writes: Writes) -> None:
        await call.user(ASKED)
        await call.user("Yes.")  # on the system clock: once its reply is written whole
        await call.user(again)
        locked.append(set(writes.rail.ledger(call.emitted[0].call_id).locked))

    with serving(notebook) as (url, _, loop):
        loop.arm(Delay(LATE_S))
        _scene(notebook, url, llm, play, clock="system")
    assert len(loop.of("tools/call")) == 1  # the locked tool asked again sent nothing
    assert [ran.tool for ran in notebook.ran] == ["add_note"] and locked == [{"add_note"}]
    told = [m.content for r in llm.requests for m in r.messages if m.role == "tool"]
    assert told and all(NOT_CONFIRMED in each for each in told), told


@pytest.mark.parametrize("repeat", range(10))
def test_a_cut_in_over_a_loopback_write_is_answered_first_and_cancels_no_handler(
    tmp_path: Path, repeat: int
) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    cut_in = "Sorry, what time is it there?"
    wait = ScriptedLLM.call_tool("wait", seconds=HELD_S)
    llm = talker(
        {ASKED: [ScriptedLLM.reply(ASK)], "Yes.": [wait], cut_in: [ScriptedLLM.reply("Noon.")]}
    )

    async def play(call: TextCall, writes: Writes) -> None:
        await call.user(ASKED)
        await call.advance(10.0)
        await call.user("Yes.")
        await eventually(lambda: _running(notebook.waits) == 1)
        asked, began = len(llm.requests), time.perf_counter()
        await call.user(cut_in, at="tool_running")
        await eventually(lambda: len(llm.requests) > asked)
        CUT_INS.append((time.perf_counter() - began) * 1000)
        assert [each.event for each in notebook.waits] == ["start"], "the write ended first"
        await eventually(lambda: _running(notebook.waits) == 0)
        await call.advance(10.0)

    with serving(notebook) as (url, _, _):
        _scene(notebook, url, llm, play)
    assert [each.event for each in notebook.waits] == ["start", "end"]  # never cancelled
    assert [ran.tool for ran in notebook.ran] == ["wait"]
    median = statistics.median(CUT_INS)
    print(f"\ncut-in to its request: {CUT_INS[-1]:.0f} ms (p50 so far {median:.0f} ms)")
