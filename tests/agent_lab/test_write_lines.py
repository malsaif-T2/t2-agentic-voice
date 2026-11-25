"""The model's own progress line and Agent Lab's write tools (writes.py's `model_line=False`, the
lab's profile turning `session.model_progress_line` on), in whole calls held in text (the
library's `TextCall` on its virtual clock, a fake model that writes its own line in every call of
a tool its request offers one, as the lab's model does): a tool that changes things, an MCP
write or a mock one, is offered no line and its stock line is heard while it runs, since a line
of the model's own is said while the rail may still hold the write (plan 012's G22 heard "Saving
your note" so); a tool that reads, a mock one or an MCP one, is still offered the line, and a
slow read is heard with the model's own."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence

from agent_lab.compose import WORKING_WORDINGS, Wiring, compose
from agent_lab.definition_format import upgraded
from agent_lab.mock_tools import WORKING_AFTER_S
from agent_lab.voice_profile import for_the_lab
from agent_lab.writes import Writes
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.agent.tool_line import LINE
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep, TextCall
from t2_agentic_voice.ports import ChatRequest, ToolCallRequest, ToolSchema

from tests.agent_lab.drafts import mock
from tests.agent_lab.fake_pool import Answer, FakePool, FakeServer, NoTokens, answers, held
from tests.agent_lab.mcp_drafts import DEMO, with_mcp
from tests.agent_lab.write_support import ADD, ASK, ASKED, Script, talker

# The lines the fake model writes, by tool, wherever its request offers one.
LINES = {"add_note": "Saving your note.", "list_notes": "Let me check your notes."}
READ = "What notes do I have?"


def _takes(schema: ToolSchema) -> bool:
    """Whether a request offers `schema`'s tool the line."""
    properties = schema.parameters.get("properties")
    return isinstance(properties, Mapping) and LINE in properties


def _with_line(step: ScriptStep, offered: frozenset[str]) -> ScriptStep:
    """`step`, a call of a tool `offered` the line holding its line (`LINES`)."""
    if not isinstance(step, ToolCallRequest) or step.name not in offered:
        return step
    given = {**json.loads(step.arguments), LINE: LINES[step.name]}
    return step.model_copy(update={"arguments": json.dumps(given)})


def _lined(script: Script) -> FunctionLLM:
    """write_support.py's `talker`, writing its own line in each call of a tool offered one."""
    inner = talker(script)

    def answer(request: ChatRequest) -> Sequence[ScriptStep]:
        offered = frozenset(tool.name for tool in request.tools if _takes(tool))
        return [_with_line(step, offered) for step in inner.fn(request)]

    return FunctionLLM(answer)


def _called(llm: FunctionLLM, tool: str) -> list[object]:
    """The arguments of each call of `tool` the model's later requests hold, as it wrote them."""
    calls = [c for r in llm.requests for m in r.messages for c in m.tool_calls if c.name == tool]
    return [json.loads(call.arguments) for call in calls]


def _agent(writes: Writes, **tools: Answer) -> VoiceAgent:
    """`with_mcp()`'s agent with a mock write beside its mock read, MCP write and MCP read, its
    notes server's tools answering as `tools` say (at once by default)."""
    draft = with_mcp()
    draft["tools"] = [*draft["tools"], mock("book_slot", changes_things=True)]
    served = {"add_note": answers({"id": 1}), "list_notes": answers({"notes": []}), **tools}
    pool = FakePool(NoTokens(), {DEMO: FakeServer(tools=served)})
    wiring = Wiring(pool=pool, writes=writes)
    return compose(upgraded(draft), agent_id="lab-k3m9x2pq", revision=1, wiring=wiring)


def _heard(script: Script, gate: asyncio.Event, *said: str) -> tuple[FunctionLLM, list[str]]:
    """A call of `_agent` with the lab's profile in English: the caller's turns `said`, each
    heard out, the last held `WORKING_AFTER_S` and a second past its end while `gate` holds its
    tool, then let go; the model's requests, and the phrases the caller heard in the last turn."""
    writes = Writes()
    held_tools = {"add_note": held(gate, {"id": 1}), "list_notes": held(gate, {"notes": []})}
    agent = _agent(writes, **held_tools)
    llm = _lined(script)

    async def scene() -> list[str]:
        settings = for_the_lab(VoiceSettings(env="test"))
        async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
            writes.rail.read_from(lambda: call.emitted)
            for words in said[:-1]:
                await call.user(words)
                await call.advance(10.0)
            last = await call.user(said[-1])
            await call.advance(WORKING_AFTER_S + 1.0)
            gate.set()
            await call.advance(10.0)
            return [clause.text for clause in last.clauses if clause.phrase]

    return llm, asyncio.run(scene())


def test_with_the_lab_profile_a_write_tool_is_offered_no_line_and_a_read_tool_is() -> None:
    llm = _lined({})

    async def scene() -> None:
        settings = for_the_lab(VoiceSettings(env="test"))
        agent = _agent(Writes())
        async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
            await call.user("Hello.")
            await call.advance(10.0)

    asyncio.run(scene())
    offered = {tool.name: _takes(tool) for tool in llm.requests[0].tools}
    assert {"find_slots", "book_slot", "add_note", "list_notes"} <= set(offered)
    assert {name for name, takes in offered.items() if takes} == {"find_slots", "list_notes"}


def test_a_write_that_runs_past_its_lines_time_is_heard_with_the_stock_line() -> None:
    gate = asyncio.Event()
    script = {ASKED: [ScriptedLLM.reply(ASK)], "Yes.": [ADD]}
    llm, phrases = _heard(script, gate, ASKED, "Yes.")
    (phrase,) = phrases
    assert phrase in WORKING_WORDINGS["en"]  # the stock line, never "Saving your note."
    assert _called(llm, "add_note") == [{"text": "buy milk"}]  # no line written: none offered


def test_a_read_that_runs_past_its_lines_time_is_heard_with_the_models_own_line() -> None:
    gate = asyncio.Event()
    listed = [ScriptedLLM.call_tool("list_notes"), ScriptedLLM.reply("You have no notes yet.")]
    llm, phrases = _heard({READ: listed}, gate, READ)
    assert phrases == [LINES["list_notes"]]
    assert _called(llm, "list_notes") == [{LINE: LINES["list_notes"]}]
