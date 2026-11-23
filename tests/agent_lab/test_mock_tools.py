"""A mock tool made a library `Tool` (agent_lab/mock_tools.py) through the schema bridge
(agent_lab/bridge.py): the bridge takes any property name as an alias, required as the schema
says, any other field refused, its schema the one given, the arguments given back by their own
names; the tool's bounds (its timeout the delay plus 5 s, the `working` line at 1.5 s); its
answer, JSON data or a text whose `{name}` is filled from the arguments by a pattern alone, every
other brace kept; and, over `TextCall` with a fake model, the reply framed as data and used, and a
missing argument told to the model by its name."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from agent_lab.bridge import arguments, parameters
from agent_lab.compose import compose
from agent_lab.definition import MockTool, schema_of
from agent_lab.definition_format import upgraded
from agent_lab.mock_tools import TIMEOUT_AFTER_S, WORKING, WORKING_AFTER_S, filled, mock_tool
from agent_lab.voice_profile import for_the_lab
from pydantic import ValidationError
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import ScriptedLLM, TextCall

from tests.agent_lab.drafts import base, mock

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "user-id": {"type": "string"},
        "_private": {"type": "integer"},
        "model_config": {"type": "string"},
        "f0": {"type": "boolean"},
    },
    "required": ["user-id"],
    "additionalProperties": False,
}


def _mock(**fields: Any) -> MockTool:
    return MockTool.model_validate_json(json.dumps(mock(**fields)))


def test_the_bridge_takes_any_name_as_an_alias() -> None:
    model = parameters(SCHEMA)
    made = model.model_validate({"user-id": "u1", "_private": 3, "f0": True})
    given = {name: getattr(made, name) for name in type(made).model_fields}
    assert arguments(model, given) == {"user-id": "u1", "_private": 3, "f0": True}
    assert model.model_json_schema() == SCHEMA
    with pytest.raises(ValidationError) as refused:
        model.model_validate({"_private": 3, "other": 1})
    assert {(e["type"], e["loc"]) for e in refused.value.errors()} == {
        ("missing", ("user-id",)),
        ("extra_forbidden", ("other",)),
    }


def test_a_mock_tool_is_a_library_tool_with_its_bounds() -> None:
    tool = mock_tool(_mock(delay_s=2.5))
    assert (tool.name, tool.description) == ("find_slots", _mock().description)
    assert tool.tool_schema().parameters == schema_of(_mock())
    assert tool.timeout_s == 2.5 + TIMEOUT_AFTER_S == 7.5
    assert (tool.progress, tool.progress_after_s) == (WORKING, WORKING_AFTER_S) == ("working", 1.5)
    assert tool.on_interrupt == "cancel"
    assert mock_tool(_mock(delay_s=0)).timeout_s == 5.0


def test_the_answer_waits_the_delay_then_gives_the_reply() -> None:
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    async def answered(tool: MockTool, **given: Any) -> Any:
        return await mock_tool(tool, sleep=sleep).function(**given)

    json_reply = _mock(reply='{"open_times": ["09:30"]}', delay_s=1)
    assert asyncio.run(answered(json_reply, f0="Monday")) == {"open_times": ["09:30"]}
    assert waited == [1.0]
    text = _mock(reply="Free on {day}; {other} and {0} stay, as does {{day}}.", delay_s=0)
    assert asyncio.run(answered(text, f0="Monday")) == {
        "text": "Free on Monday; {other} and {0} stay, as does {Monday}."
    }
    assert waited == [1.0]  # no delay, no wait


def test_a_text_reply_fills_only_its_parameters_names() -> None:
    assert filled("{a} {ab} {b}", {"a": 1, "ab": True}) == "1 true {b}"
    assert filled("{n} is {n}", {"n": "x"}) == "x is x"
    assert filled("{a.b} {a}", {"a.b": "dot", "a": None}) == "dot null"
    assert filled("{a}", {}) == "{a}"


def _agent(**fields: Any) -> VoiceAgent:
    tool = mock(
        "check_order",
        description="Look up where an order is and when it arrives, by its number.",
        parameters=[{"name": "order_id", "type": "string", "description": "The order number."}],
        **fields,
    )
    return compose(upgraded(base(tools=[tool])), agent_id="lab-k3m9x2pq", revision=1)


async def _called(agent: VoiceAgent, llm: ScriptedLLM) -> tuple[str, Any]:
    settings = for_the_lab(VoiceSettings(env="test"))
    async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
        turn = await call.user("Where is my order A12345?")
        await call.advance(10.0)
        violations = call.violations
    said = " ".join(clause.text for clause in turn.heard())
    assert violations == ()
    (result,) = [m.content for m in llm.requests[1].messages if m.role == "tool"]
    assert 'tool="check_order"' in result
    return said, json.loads(result.split(">", 1)[1].rsplit("<", 1)[0])


def test_a_call_uses_the_reply_framed_as_data() -> None:
    llm = ScriptedLLM(
        [
            ScriptedLLM.call_tool("check_order", order_id="A12345"),
            ScriptedLLM.reply("Order A12345 arrives tomorrow."),
        ]
    )
    reply = "Order {order_id} left yesterday and arrives tomorrow."
    said, data = asyncio.run(_called(_agent(reply=reply, delay_s=0), llm))
    assert data == {"text": "Order A12345 left yesterday and arrives tomorrow."}
    assert "A12345 arrives tomorrow" in said


def test_a_missing_argument_is_told_to_the_model_by_its_name() -> None:
    llm = ScriptedLLM(
        [ScriptedLLM.call_tool("check_order"), ScriptedLLM.reply("What is the order number?")]
    )
    _, data = asyncio.run(_called(_agent(delay_s=0), llm))
    assert "order_id" in json.dumps(data) and "invalid arguments" in json.dumps(data)
