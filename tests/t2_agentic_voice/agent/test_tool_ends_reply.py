"""A reply that a tool's result ends (`ToolResult.say`, plan 020; agent/turn.py): its words are
spoken with no second request, through the output guard as the model's own are; a result that
failed or has none, or words the request said itself, leave the reply as it ever was."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import Tool, ToolError, ToolResult, VoiceSettings
from t2_agentic_voice.agent.tool_calls import ending
from t2_agentic_voice.domain.ports.chat_model import ToolCallRequest
from t2_agentic_voice.testing.llm_fakes import ScriptedLLM
from t2_agentic_voice.testing.text_call import TextCall

from tests.t2_agentic_voice.testing.text_call_support import AGENT

LINE = "Sure, only blue ones then."


async def _order(what: str, say: str = "") -> ToolResult:
    """Pass an order on."""
    if what == "nothing":
        raise ToolError("no such order")
    return ToolResult(data={"status": "passed on"}, say=say or None)


AGENT_OF_ORDERS = AGENT.model_copy(
    update={"tools": (Tool.from_function(_order, name="order", description="Pass it on."),)}
)


def _said(*script: object) -> tuple[list[str], int]:
    """What the caller heard of one reply by the script, and how many requests it took."""

    async def scene() -> tuple[list[str], int]:
        llm = ScriptedLLM(list(script))  # type: ignore[arg-type]
        async with TextCall(AGENT_OF_ORDERS, llm=llm, language="en") as call:
            turn = await call.user("only blue ones")
            return list(turn.written), turn.model_requests

    return asyncio.run(scene())


def test_its_words_end_the_reply_with_no_second_request() -> None:
    said = _said(ScriptedLLM.call_tool("order", what="blue", say=LINE))
    assert said == ([LINE], 1)


def test_two_orders_in_one_breath_are_said_one_after_the_other_and_the_same_line_once() -> None:
    both = ScriptedLLM.call_tools(
        ("order", {"what": "blue", "say": LINE}),
        ("order", {"what": "two", "say": "And two of them."}),
        ("order", {"what": "three", "say": LINE}),
    )
    assert _said(both) == ([LINE, "And two of them."], 1)


@pytest.mark.parametrize("given", [{"what": "blue"}, {"what": "nothing", "say": LINE}])
def test_with_no_words_or_a_failure_the_model_is_asked(given: dict[str, str]) -> None:
    said = _said(ScriptedLLM.call_tool("order", **given), ScriptedLLM.reply("What colour?"))
    assert said == (["What colour?"], 2)


def test_a_number_no_one_gave_is_held_back_as_the_models_own_would_be() -> None:
    words, _ = _said(
        ScriptedLLM.call_tool("order", what="blue", say="Your order number is 4521887."),
        ScriptedLLM.reply("It is passed on."),
    )
    assert not any("4521887" in each for each in words)


def test_words_held_back_are_asked_for_again_with_no_tool_so_the_work_is_not_done_twice() -> None:
    llm = ScriptedLLM(
        [
            ScriptedLLM.call_tool("order", what="blue", say="Your order number is 4521887."),
            ScriptedLLM.reply("It is passed on."),
        ]
    )
    settings = VoiceSettings(env="test")
    guard = settings.guard.model_copy(update={"retry_ids": True})

    async def scene() -> None:
        held = settings.model_copy(update={"guard": guard})
        async with TextCall(AGENT_OF_ORDERS, llm=llm, settings=held, language="en") as call:
            turn = await call.user("only blue ones")
            turn.expect.said(contains="It is passed on.")
        first, second = llm.requests
        assert first.tools and not second.tools

    asyncio.run(scene())


def test_a_language_switch_beside_the_tool_leaves_its_words_the_last() -> None:
    switch = ToolCallRequest(id="a", name="switch_language", arguments="{}")
    order = ToolCallRequest(id="b", name="order", arguments="{}")
    moved, said = ToolResult(data={"language": "en"}), ToolResult(say=LINE)
    assert ending([switch, order], {"a": moved, "b": said}) == LINE
    assert ending([switch], {"a": moved}) is None
    assert ending([switch, order], {"a": ToolResult(ok=False), "b": said}) is None
