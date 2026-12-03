"""A write runs once after our restart (adapters/langgraph_ledger.py, adapters/langgraph_repair.py,
D-152). The ledger reads the run's stream at every depth: a tool that finished, a named write
that began, was called or finished keeps the thread; a step that only replays an earlier one is
not this run's. A cut run is then kept, its open calls closed and the new words sent alone, so
their agent never runs the write again for our replay: a submit inside a nested agent (R3), an
async write named in `writes`, a named step of a graph with no `messages` (R1), a named tool
inside a nested agent (R3), and a write inside a sub-agent run by a tool (R7), which the call's
closing result names (test_langgraph_inner_writes.py has the rest). A named step
still due at the root keeps the thread when its start never reached the ledger, but not one
left due by the run before, when the cut run saved nothing. With nothing finished or named, the
run still rolls back and joins the words. These tests run on real time and threads."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.types import Overwrite
from t2_agentic_voice import PauseVoice
from t2_agentic_voice.adapters import langgraph_call, langgraph_drive
from t2_agentic_voice.adapters.langgraph_ledger import RunLedger
from t2_agentic_voice.adapters.langgraph_threads import STOPPED
from t2_agentic_voice.domain.ports.brain import BrainPause, BrainText

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeCall,
    FakeReply,
    fake_chat_model,
    json_reply,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Effects,
    Gates,
    Turns,
    collect,
    cut,
    line_graph,
    opened,
    said,
    state_of,
    turn,
    until,
)
from tests.t2_agentic_voice.team_agent.replicas import (
    APPROVAL,
    ASK,
    job_graph,
    job_inputs,
    ticket_graph,
    ticket_inputs,
)
from tests.t2_agentic_voice.team_agent.write_replicas import supervisor_graph
from tests.t2_agentic_voice.team_agent.write_support import (
    Minded,
    by_words,
    repairs,
    until_answered,
    without_starts,
)

CREATE = FakeCall(name="create_ticket", args={"title": "printer"})
TOOL_RESULT = ToolMessage(content="found", tool_call_id="c-1", name="search")


def _updates(data: dict[str, Any], *ns: str) -> dict[str, Any]:
    return {"type": "updates", "ns": ns, "data": data}


@pytest.mark.parametrize(
    "update",
    [
        {"tools": {"messages": [TOOL_RESULT]}},
        {"tools": {"messages": TOOL_RESULT}},
        {"tools": [{"messages": [TOOL_RESULT]}]},
        {"tools": {"messages": [{"role": "tool", "tool_call_id": "c-1", "content": "x"}]}},
        {"tools": {"messages": Overwrite([TOOL_RESULT])}},
    ],
    ids=["list", "one", "list of mappings", "dict", "overwrite"],
)
def test_the_ledger_keeps_a_run_whose_tool_finished_at_any_depth(update: dict[str, Any]) -> None:
    for ns in ((), ("agent:1",), ("agent:1", "tools:2")):
        ledger = RunLedger()
        ledger.read(_updates(update, *ns))
        assert ledger.keeps, ns


def test_the_ledger_keeps_a_named_write_begun_called_or_finished() -> None:
    called = AIMessage(content="", tool_calls=[{"name": "send_email", "args": {}, "id": "c-2"}])
    openai_call = {"role": "assistant", "tool_calls": [{"function": {"name": "send_email"}}]}
    parts = [
        _updates({"model": {"messages": [called]}}, "mailer:1"),
        _updates({"model": {"messages": [openai_call]}}),
        _updates({"send_email": {"sent": True}}, "mailer:1"),
        {"type": "tasks", "ns": (), "data": {"id": "t", "name": "send_email", "input": {}}},
    ]
    for part in parts:
        ledger = RunLedger(["send_email"])
        ledger.read(part)
        assert ledger.keeps, part


def test_the_ledger_keeps_nothing_for_parts_that_show_no_write() -> None:
    called = AIMessage(content="", tool_calls=[{"name": "search", "args": {}, "id": "c-3"}])
    parts = [
        _updates({"__interrupt__": ({"value": "Which city?"},)}),
        _updates({"model": None}),
        _updates({"model": {"messages": [AIMessage(content="Hello.")]}}),
        _updates({"model": {"messages": [called]}}),
        _updates({"model": {"messages": [{"type": ["odd"]}, {"role": "user"}, "text"]}}),
        _updates({"tools": {"messages": [TOOL_RESULT]}, "__metadata__": {"cached": True}}),
        {"type": "tasks", "ns": (), "data": {"id": "t", "name": "search", "input": {}}},
        {"type": "tasks", "ns": (), "data": {"id": "t", "name": "send_email", "result": {}}},
        {"type": "messages", "ns": (), "data": (TOOL_RESULT, {})},
        {"type": "custom", "ns": (), "data": {"say": "One moment."}},
    ]
    ledger = RunLedger(["send_email"])
    for part in parts:
        ledger.read(part)
    assert not ledger.keeps


def _router() -> Minded:
    return Minded(
        by_words(
            {"yes": json_reply({"intent": "confirm"}), "printer": json_reply({"intent": "ticket"})},
            json_reply({"intent": "question"}),
        )
    )


def _operator(messages: Any) -> FakeReply | str:
    """R3's nested agent: drafts, submits on the caller's yes, then says it is done."""
    if messages[-1].type == "tool":
        return "Ok."
    name = "submit_ticket" if "yes" in messages[0].text.lower() else "draft_ticket"
    return FakeReply(calls=(FakeCall(name=name, args={"summary": "the printer"}),))


def _ticket_call(**options: Any) -> tuple[Any, Any]:
    ticket = ticket_graph(router=_router(), operator=Minded(_operator))
    return ticket, opened(ticket.graph, speak="final", inputs=ticket_inputs, **options)


def test_f1_a_submit_inside_a_nested_agent_cut_then_new_words_keeps_the_thread(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    ticket, call = _ticket_call()
    gates = ticket.gates

    async def scene() -> None:
        try:
            assert said(await collect(call, turn("my printer is broken"))) == ASK
            gates["operated"].shut()
            await cut(call, turn("yes"), lambda seen: gates["operated"].reached >= 2)
        finally:
            gates.open_all()
        await collect(call, turn("thanks", "yes"))

    asyncio.run(scene())
    assert ticket.effects.done == ["submitted T-MOCK-20261202-0001"]
    assert ticket.router.inputs[-1][-2:] == ("human:yes", "human:thanks")
    assert repairs(caplog) == ["team_agent_thread_kept"]


def test_f4_a_named_tool_inside_a_nested_agent_cut_before_it_wrote_runs_once() -> None:
    ticket, call = _ticket_call(writes=["submit_ticket"])
    gates = ticket.gates

    async def scene() -> None:
        try:
            await collect(call, turn("my printer is broken"))
            gates["submit"].shut()
            await cut(call, turn("yes"), lambda seen: gates["submit"].reached >= 1)
        finally:
            gates.open_all()
        await until(lambda: bool(ticket.effects.done))
        await collect(call, turn("thanks", "yes"))

    asyncio.run(scene())
    assert ticket.effects.done == ["submitted T-MOCK-20261202-0001"]
    assert ticket.router.inputs[-1][-2:] == ("human:yes", "human:thanks")


def _slow_first_write(effects: Effects) -> StructuredTool:
    async def create_ticket(title: str) -> str:
        effects.add("started")
        if effects.done.count("started") == 1:
            await asyncio.sleep(10)
        effects.add("wrote")
        return "created T-9"

    return StructuredTool.from_function(
        coroutine=create_ticket, name="create_ticket", description="Opens a ticket."
    )


def test_f2_a_named_async_write_cut_while_it_runs_starts_once() -> None:
    effects = Effects()
    agent = Minded(until_answered(CREATE, "Done."), words_per_s=1000)
    graph = create_agent(fake_chat_model(agent), tools=[_slow_first_write(effects)])
    call = opened(graph, writes=["create_ticket"])

    async def scene() -> str:
        await cut(call, turn("open a ticket"), lambda seen: "started" in effects.done)
        return said(await collect(call, turn("make it urgent", "open a ticket")))

    assert asyncio.run(scene()) == "Done."
    assert effects.done == ["started"]
    assert agent.inputs[-1] == (
        "human:open a ticket",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:make it urgent",
    )


def test_a_named_write_never_called_still_rolls_back_and_joins_the_words() -> None:
    effects = Effects()
    agent = Minded(
        by_words({"urgent": "Joined answer."}, "a long answer the caller cuts with more words"),
        words_per_s=40,
    )
    graph = create_agent(fake_chat_model(agent), tools=[_slow_first_write(effects)])
    call = opened(graph, writes=["create_ticket"])

    async def scene() -> str:
        spoke = lambda seen: any(isinstance(each, BrainText) for each in seen)  # noqa: E731
        await cut(call, turn("hello there"), spoke)
        return said(await collect(call, turn("make it urgent", "hello there")))

    assert asyncio.run(scene()) == "Joined answer."
    assert agent.inputs[-1] == ("human:hello there make it urgent",)


def test_f3_a_named_step_of_a_graph_with_no_messages_cut_before_it_wrote_runs_once() -> None:
    job = job_graph()
    heard: list[str] = []

    def answer(words: str) -> object:
        heard.append(words)
        return True

    def on_pause(value: Any) -> PauseVoice:
        return PauseVoice(line=value["message"], answer=answer)

    call = opened(job.graph, inputs=job_inputs, on_pause=on_pause, writes=["execute"])
    job.register(call._thread)
    gate = job.gates["execute"]

    async def scene() -> list[Any]:
        try:
            await collect(call, turn("order paper"))
            gate.shut()
            await cut(call, turn("yes"), lambda seen: gate.reached >= 1)
        finally:
            gate.open()
        await until(lambda: "sent" in job.effects.done)
        return await collect(call, turn("and pens", "yes"))

    again = asyncio.run(scene())
    assert job.effects.done.count("sent") == 1 and heard == ["yes"]
    assert again == [BrainPause(line=str(APPROVAL["message"]))]  # their agent asks again


def test_f5_a_write_inside_a_sub_agent_run_by_a_tool_runs_once() -> None:
    r7 = supervisor_graph()
    call = opened(r7.graph)
    booked = r7.gates["booked"]

    async def scene() -> None:
        try:
            booked.shut()
            await cut(call, turn("book a table for four"), lambda seen: booked.reached >= 1)
        finally:
            booked.open()
        await until(lambda: booked.passed >= 1)
        await collect(call, turn("at eight", "book a table for four"))

    asyncio.run(scene())
    assert r7.effects.done == ["booked"]
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        f'tool:{STOPPED}\nFinished inside it: book returned "Booked Najd for 4." for=call-0-0',
        "human:at eight",
    )


def test_a_named_step_still_due_keeps_the_thread_when_its_start_never_reached_us(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    effects, gates = Effects(), Gates(shut=["send"])

    def send(state: Turns) -> dict[str, list[str]]:
        gates.passing("send")
        effects.add("sent")
        return {"turns": ["sent"]}

    graph = line_graph(("prepare", lambda state: {"turns": ["prepared"]}), ("send", send))
    call = opened(graph, inputs=lambda heard: {"turns": [heard.words]}, writes=["send"])
    without_starts(call, "send")

    async def scene() -> list[str]:
        try:
            await cut(call, turn("send it"), lambda seen: gates["send"].reached >= 1)
        finally:
            gates.open_all()
        await until(lambda: "sent" in effects.done)
        await collect(call, turn("and more", "send it"))
        return list((await state_of(call)).values["turns"])

    turns = asyncio.run(scene())
    assert turns == ["send it", "prepared", "and more", "prepared", "sent"]
    assert repairs(caplog) == ["team_agent_thread_kept"]


def test_a_run_cut_before_it_saved_anything_never_keeps_the_step_due_before_it(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.INFO, logger="t2_agentic_voice")
    effects = Effects()

    def send(state: Turns) -> dict[str, list[str]]:
        effects.add("tried")
        if len(effects.done) == 1:
            raise RuntimeError("the mail server is down")
        return {"turns": ["sent"]}

    graph = line_graph(("prepare", lambda state: {"turns": ["prepared"]}), ("send", send))
    call = opened(graph, inputs=lambda heard: {"turns": [heard.words]}, writes=["send"])
    real, runs = langgraph_drive.drive, list[bool]()

    def drive(*args: Any, **options: Any) -> Any:  # the second run: cut before LangGraph starts
        runs.append(True)
        return asyncio.sleep(10) if len(runs) == 2 else real(*args, **options)

    monkeypatch.setattr(langgraph_call, "drive", drive)

    async def scene() -> list[str]:
        with pytest.raises(RuntimeError, match="is down"):
            await collect(call, turn("send it"))
        await cut(call, turn("and more"), lambda seen: len(runs) == 2)
        await collect(call, turn("and later", "and more"))
        return list((await state_of(call)).values["turns"])

    turns = asyncio.run(scene())
    assert turns == ["send it", "prepared", "and more and later", "prepared", "sent"]
    assert repairs(caplog) == ["team_agent_thread_kept", "team_agent_rolled_back"]
