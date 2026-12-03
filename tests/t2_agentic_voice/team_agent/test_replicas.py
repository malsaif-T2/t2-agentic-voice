"""The design replicas R1 to R3 (replicas.py) and the shared helpers, pinned to what they do on
LangGraph 1.2.22 and through `TeamAgent` today, in the ways no later change of plan 015 moves:

- R1 reads its context by thread id (a KeyError without one, through `TeamAgent` too), acts once
  per planned step with what the next step does in `why`, pauses with its code approval, sends
  once and keeps its answer in its state, where nothing says it;
- R2 streams its resolver's JSON at the root and writes plain-string progress, runs its
  sub-agent in an inner namespace, adds a reply per step with its numbers in bidi isolates,
  pauses in its sub-agent's tool and in a tool its step calls, and applies and sends once each;
- R3 refuses a turn with no identity, and a seed its START branch would run on unless written as
  `finalize`; its router and check come whole in JSON mode and its drafts stream, but only
  finalize's one reply enters the thread; through `TeamAgent` under "final" it asks its text
  question and submits once on the caller's yes; a repair asks a second draft, a fallback says
  `FALLBACK`;
- a gate holds a sync step until it opens or lets a pass through, and a run read by `collect`
  leaves out its keep-alives unless asked."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from t2_agentic_voice import PauseVoice
from t2_agentic_voice.domain.ports.brain import (
    BrainEvent,
    BrainPause,
    BrainProgress,
    BrainText,
    TeamTurn,
)

from tests.t2_agentic_voice.team_agent.fake_agent import FakeAgent, FakeCall, FakeReply, json_reply
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    Gates,
    collect,
    opened,
    said,
    texts_of,
    turn,
)
from tests.t2_agentic_voice.team_agent.replicas import (
    APPROVAL,
    ASK,
    DRAFTED,
    EMAIL_CHECK,
    FALLBACK,
    GREETING,
    PROPOSAL,
    WORKING_ON,
    isolated,
    job_graph,
    job_inputs,
    stock_graph,
    ticket_graph,
    ticket_inputs,
    ticket_seed,
)

MODES = ["messages", "custom", "updates", "tasks"]


def _parts(graph: Any, given: Any, thread: str) -> list[dict[str, Any]]:
    config = {"configurable": {"thread_id": thread}}
    return list(graph.stream(given, config, stream_mode=MODES, subgraphs=True, version="v2"))


def _saved(graph: Any) -> Any:
    return graph.copy(update={"checkpointer": InMemorySaver()})


def test_r1_reads_its_context_by_thread_and_keeps_its_answer_in_its_state() -> None:
    job = job_graph()
    graph = _saved(job.graph)
    with pytest.raises(KeyError):
        graph.invoke({"task": "order paper"}, {"configurable": {"thread_id": "t-1"}})
    job.register("t-1")
    parts = _parts(graph, {"task": "order paper"}, "t-1")
    starts = [p["data"] for p in parts if p["type"] == "tasks" and "input" in p["data"]]
    acts = [each["input"]["why"] for each in starts if each["name"] == "act"]
    assert acts == ["Doing: open the form.", "Doing: fill in the order."]
    assert [p["type"] for p in parts if p["type"] in ("messages", "custom")] == []
    (pause,) = graph.get_state({"configurable": {"thread_id": "t-1"}}).interrupts
    assert pause.value == APPROVAL
    _parts(graph, Command(resume="yes"), "t-1")  # a string is read as a bool
    values = graph.get_state({"configurable": {"thread_id": "t-1"}}).values
    assert values["answer"] == "The order form is sent." and "messages" not in values
    assert job.effects.done == ["did open the form", "did fill in the order", "sent"]


def test_r1_through_team_agent_fails_unregistered_and_asks_through_on_pause() -> None:
    job = job_graph()
    call = opened(job.graph, inputs=job_inputs)
    with pytest.raises(KeyError):
        asyncio.run(collect(call, turn("order paper")))

    def on_pause(value: Any) -> PauseVoice:
        return PauseVoice(line=value["message"], answer=lambda words: words.startswith("yes"))

    job = job_graph()
    call = opened(job.graph, inputs=job_inputs, on_pause=on_pause)
    job.register(call._thread)

    async def scene() -> tuple[list[BrainEvent], list[BrainEvent]]:
        return await collect(call, turn("order paper")), await collect(call, turn("yes send it"))

    asked, answered = asyncio.run(scene())
    assert asked == [BrainPause(line=str(APPROVAL["message"]))] and answered == []
    assert job.effects.done.count("sent") == 1


def test_r2_streams_its_resolver_and_adds_a_reply_per_step_with_isolated_numbers() -> None:
    resolver = FakeAgent([json_reply({"language": "Arabic", "steps": ["analysis", "email"]})])
    stock = stock_graph(resolver=resolver)
    graph = _saved(stock.graph)
    parts = _parts(graph, {"messages": [{"role": "user", "content": "stock?"}]}, "t-2")
    root = [p for p in parts if p["type"] == "messages" and not p["ns"]]
    streamed = "".join(
        p["data"][0].text for p in root if p["data"][1]["langgraph_node"] == "resolve"
    )
    assert json.loads(streamed) == {"language": "Arabic", "steps": ["analysis", "email"]}
    custom = [p["data"] for p in parts if p["type"] == "custom"]
    assert custom == [WORKING_ON["resolve"], WORKING_ON["analysis"], WORKING_ON["email"]]
    inner = {p["ns"][0].split(":")[0] for p in parts if p["ns"]}
    assert inner == {"analysis"}
    texts = [
        m.text for m in graph.get_state({"configurable": {"thread_id": "t-2"}}).values["messages"]
    ]
    assert texts == ["stock?", isolated("Stock in Riyadh is 12000 units."), DRAFTED]
    assert "\u206612000\u2069" in texts[1]


def test_r2_pauses_in_its_sub_agents_tool_and_in_a_tool_its_step_calls() -> None:
    resolver = FakeAgent(
        [
            json_reply({"language": "Arabic", "steps": ["analysis"]}),
            json_reply({"language": "Arabic", "steps": ["email"], "send": True}),
        ]
    )
    analyst = FakeAgent(
        [
            FakeReply(calls=(FakeCall(name="execute_proposal", args={"proposal_id": "P-7"}),)),
            "Applied P-7.",
        ]
    )
    stock = stock_graph(resolver=resolver, analyst=analyst)
    values: list[object] = []

    def on_pause(value: Any) -> PauseVoice:
        values.append(value)
        if value["kind"] == "proposal":
            return PauseVoice(line="Apply P-7?", answer=lambda words: "approved")
        return PauseVoice(line="Send it?", answer=lambda words: {"decision": "approved"})

    call = opened(stock.graph, speak="final", on_pause=on_pause)

    async def scene() -> list[list[BrainEvent]]:
        return [
            await collect(call, turn(words)) for words in ("apply P-7", "yes", "mail it", "yes")
        ]

    heard = asyncio.run(scene())
    assert [heard[0], heard[2]] == [[BrainPause(line="Apply P-7?")], [BrainPause(line="Send it?")]]
    assert said(heard[1]) == isolated("Applied P-7.") and said(heard[3]) == "تم إرسال البريد."
    assert [each["message"] for each in values] == [PROPOSAL, EMAIL_CHECK]  # type: ignore[index]
    assert stock.effects.done == ["applied", "email sent"]


def test_r3_needs_its_identity_and_a_seed_written_as_finalize() -> None:
    ticket = ticket_graph()
    graph = _saved(ticket.graph)
    words = {"messages": [{"role": "user", "content": "my printer is broken"}]}
    with pytest.raises(KeyError):
        graph.invoke(words, {"configurable": {"thread_id": "t-3"}})
    with pytest.raises(ValueError, match="starts with the caller's message"):
        graph.update_state({"configurable": {"thread_id": "t-4"}}, ticket_seed())
    seeded = {"configurable": {"thread_id": "t-5"}}
    graph.update_state(seeded, ticket_seed(), as_node="finalize")
    assert graph.get_state(seeded).next == ()
    graph.invoke(words, seeded)
    assert ticket.router.inputs[0] == (f"ai:{GREETING}", "human:my printer is broken")


def test_r3_routes_and_checks_whole_streams_drafts_and_keeps_one_reply() -> None:
    ticket = ticket_graph()
    graph = _saved(ticket.graph)
    parts = _parts(graph, ticket_inputs(turn("my printer is broken")), "t-6")
    root = [p["data"] for p in parts if p["type"] == "messages" and not p["ns"]]
    whole = [(meta["langgraph_node"], m.text) for m, meta in root if m.type == "ai"]
    assert whole == [
        ("router", '{"intent": "ticket"}'),
        ("validate", '{"verdict": "pass"}'),
        ("finalize", ASK),
    ]
    drafts = "".join(m.text for m, meta in root if meta["langgraph_node"] == "respond")
    assert drafts == ASK
    assert {p["ns"][0].split(":")[0] for p in parts if p["ns"]} == {"ticket_operator"}
    texts = [
        m.text for m in graph.get_state({"configurable": {"thread_id": "t-6"}}).values["messages"]
    ]
    assert texts == ["my printer is broken", ASK]


def test_r3_through_team_agent_asks_its_question_and_submits_once_on_a_yes() -> None:
    ticket = ticket_graph()
    call = opened(ticket.graph, speak="final", inputs=ticket_inputs)

    async def scene() -> tuple[list[str], list[str]]:
        heard = [
            said(await collect(call, turn(words))) for words in ("my printer is broken", "ايه")
        ]
        return heard, await texts_of(call)

    heard, texts = asyncio.run(scene())
    assert heard == [ASK, "تم رفع الطلب T-MOCK-20261202-0001."]
    assert texts == [
        "human:my printer is broken",
        f"ai:{ASK}",
        "human:ايه",
        "ai:تم رفع الطلب T-MOCK-20261202-0001.",
    ]
    assert ticket.effects.done == ["submitted T-MOCK-20261202-0001"]


@pytest.mark.parametrize("verdicts", [("repair", "pass"), ("fallback",)])
def test_r3_repairs_once_or_falls_back(verdicts: tuple[str, ...]) -> None:
    validator = FakeAgent([json_reply({"verdict": each}) for each in verdicts])
    ticket = ticket_graph(
        router=FakeAgent([json_reply({"intent": "question"})]),
        responder=FakeAgent(["First draft.", "Second draft."]),
        validator=validator,
    )
    call = opened(ticket.graph, speak="final", inputs=ticket_inputs)
    answer = said(asyncio.run(collect(call, turn("how do I reset it?"))))
    assert answer == ("Second draft." if verdicts[0] == "repair" else FALLBACK)
    assert len(ticket.responder.inputs) == len(verdicts)


def test_a_gate_holds_a_sync_step_until_it_opens_or_lets_one_by() -> None:
    gates = Gates(shut=["act"])
    job = job_graph(gates=gates)
    call = opened(job.graph, inputs=job_inputs)
    job.register(call._thread)

    async def scene() -> list[list[str]]:
        reading = asyncio.create_task(collect(call, turn("order paper")))
        await gates["act"].arrived()
        held = job.effects.done
        gates["act"].let_through()
        await gates["act"].arrived(2)
        once = job.effects.done
        gates["act"].open()
        await reading
        return [held, once]

    held, once = asyncio.run(scene())
    assert held == [] and once == ["did open the form"]
    assert gates["act"].passed == 2 and gates["plan"].reached == 1


class _Talking:
    """A call's brain whose run says a word, a keep-alive, then another word."""

    async def run(self, given: TeamTurn) -> AsyncIterator[BrainEvent]:
        for event in (BrainText(text="One "), BrainProgress(), BrainText(text="two.")):
            yield event


def test_a_run_read_by_the_helpers_leaves_out_its_keep_alives_unless_asked() -> None:
    brain = _Talking()
    assert asyncio.run(collect(brain, turn("hi"))) == [
        BrainText(text="One "),
        BrainText(text="two."),
    ]
    kept = asyncio.run(collect(brain, turn("hi"), keep_alive=True))
    assert kept[1] == BrainProgress() and said(kept) == "One two."
