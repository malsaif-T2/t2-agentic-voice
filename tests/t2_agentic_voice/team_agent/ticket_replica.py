"""R3 of the design replicas (tests/t2_agentic_voice/team_agent/replicas.py, which re-exports it):
a support agent's draft, validate, finalize design, on fake models.

`ticket_graph` builds it: `messages`; a START branch that raises unless the newest message is the
caller's; every step reads `state["identity"]` (a KeyError without it: `ticket_inputs` sends it
each turn, `ticket_seed` is what a seed writes, with `GREETING`); a router in JSON mode (whole,
never streamed); a stub search; `ticket_operator`, a nested `create_agent` with `draft_ticket` and
`submit_ticket` run by `.invoke` with no config; `respond`, a streamed draft kept in
`state["reply"]`, never in `messages`; `validate`, a JSON check in a thread pool with the context
copied, which may ask one repair or give `FALLBACK`; `finalize`, which adds the turn's one reply.
Its approval is a text question (`ASK`); each submit makes a ticket T-MOCK-20261202-000N
("submitted <id>"). Gates: router, search, submit (before the write), operated (after the nested
agent returned), respond.
"""

from __future__ import annotations

import contextvars
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Final

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, MessagesState, StateGraph
from t2_agentic_voice.domain.ports.brain import TeamTurn

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    json_chat_model,
    json_reply,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import Effects, Gates

_JSON_MODE: Final = {"type": "json_object"}
type Update = dict[str, Any]


def _tool(function: Callable[..., str]) -> StructuredTool:
    return StructuredTool.from_function(func=function, description=f"{function.__name__}.")


IDENTITY: Final = {"email": "caller@example.com", "product": "help desk", "language": "ar"}
GREETING: Final = "أهلاً، كيف أقدر أساعدك؟"
ASK: Final = "هذا ملخص طلبك: الطابعة لا تطبع. أرفع الطلب؟"
FALLBACK: Final = "عذراً، ما قدرت أجهز الرد. ممكن تعيد طلبك؟"
_ROUTES: Final = {"question": "search", "ticket": "ticket_operator", "confirm": "ticket_operator"}


class TicketState(MessagesState, total=False):
    """R3's state: `messages`, the caller's identity, and the turn's keys finalize clears."""

    identity: dict[str, str]
    intent: str | None
    found: str | None
    ticket: str | None
    reply: str | None
    verdict: str | None
    repaired: int


@dataclass
class Ticket:
    """R3 (the module's docstring): its models by role."""

    graph: Any
    router: FakeAgent
    operator: FakeAgent
    responder: FakeAgent
    validator: FakeAgent
    effects: Effects
    gates: Gates


def ticket_inputs(turn: TeamTurn) -> dict[str, object]:
    """R3's input of a turn, as the team sends it with no seed: the words and the identity."""
    return {"messages": [{"role": "user", "content": turn.words}], "identity": dict(IDENTITY)}


def ticket_seed() -> dict[str, object]:
    """What seeds R3's thread: the identity and the greeting."""
    return {"messages": [AIMessage(content=GREETING)], "identity": dict(IDENTITY)}


def _calls(name: str) -> FakeReply:
    return FakeReply(calls=(FakeCall(name=name, args={"summary": "the printer"}),))


def _with_identity(step: Callable[[TicketState], Update]) -> Callable[[TicketState], Update]:
    def run(state: TicketState) -> Update:
        state["identity"]  # every step of theirs needs the caller's identity
        return step(state)

    return run


def ticket_graph(
    *,
    router: FakeAgent | None = None,
    operator: FakeAgent | None = None,
    responder: FakeAgent | None = None,
    validator: FakeAgent | None = None,
    gates: Gates | None = None,
) -> Ticket:
    """R3 (the module's docstring); its scripts by default ask, then submit, then close."""
    ticket = Ticket(
        None,
        router or FakeAgent([json_reply({"intent": each}) for each in ("ticket", "confirm")]),
        operator or FakeAgent([_calls("draft_ticket"), "Drafted.", _calls("submit_ticket"), "Ok."]),
        responder or FakeAgent([ASK, "تم رفع الطلب T-MOCK-20261202-0001."]),
        validator or FakeAgent([json_reply({"verdict": "pass"})]),
        Effects(),
        gates or Gates(),
    )

    def submit_ticket(summary: str) -> str:
        ticket.gates.passing("submit")
        made = sum(each.startswith("submitted") for each in ticket.effects.done) + 1
        ticket.effects.add(f"submitted T-MOCK-20261202-{made:04d}")
        return f"T-MOCK-20261202-{made:04d}"

    def draft_ticket(summary: str) -> str:
        return f"draft: {summary}"

    tools = [_tool(draft_ticket), _tool(submit_ticket)]
    nested = create_agent(fake_chat_model(ticket.operator), tools=tools, name="ticket_operator")

    def entry(state: TicketState) -> str:
        if not state["messages"] or state["messages"][-1].type != "human":
            raise ValueError("a turn starts with the caller's message")
        return "router"

    def router_step(state: TicketState) -> Update:
        ticket.gates.passing("router")
        model = json_chat_model(ticket.router).bind(response_format=_JSON_MODE)
        return {"intent": json.loads(model.invoke(state["messages"]).text)["intent"]}

    def search(state: TicketState) -> Update:
        ticket.gates.passing("search")
        return {"found": "Reset the printer from its Settings page."}

    def operate(state: TicketState) -> Update:
        done = nested.invoke({"messages": [HumanMessage(content=state["messages"][-1].text)]})
        ticket.gates.passing("operated")
        return {"ticket": done["messages"][-1].text}

    def respond(state: TicketState) -> Update:
        ticket.gates.passing("respond")
        facts = HumanMessage(content=f"facts: {state.get('found')} {state.get('ticket')}")
        return {"reply": json_chat_model(ticket.responder).invoke([*state["messages"], facts]).text}

    def check(state: TicketState) -> str:
        model = json_chat_model(ticket.validator).bind(response_format=_JSON_MODE)
        said = model.invoke([AIMessage(content=state.get("reply") or "")]).text
        return str(json.loads(said)["verdict"])

    def validate(state: TicketState) -> Update:
        with ThreadPoolExecutor(max_workers=1) as pool:
            verdict = pool.submit(contextvars.copy_context().run, check, state).result()
        if verdict == "repair" and not state.get("repaired"):
            return {"verdict": "repair", "repaired": 1}
        if verdict == "fallback":
            return {"verdict": "fallback", "reply": FALLBACK}
        return {"verdict": "pass"}

    def finalize(state: TicketState) -> Update:
        said = AIMessage(content=state.get("reply") or "")
        cleared = dict.fromkeys(("intent", "found", "ticket", "reply", "verdict"))
        return {**cleared, "messages": [said], "repaired": 0}

    steps = {
        "router": router_step,
        "search": search,
        "ticket_operator": operate,
        "respond": respond,
        "validate": validate,
        "finalize": finalize,
    }
    builder: Any = StateGraph(TicketState)
    for name, step in steps.items():
        builder.add_node(name, _with_identity(step))
    builder.add_conditional_edges(START, entry, ["router"])
    builder.add_conditional_edges(
        "router",
        lambda state: _ROUTES.get(state["intent"], "respond"),
        ["search", "ticket_operator", "respond"],
    )
    builder.add_edge("search", "respond")
    builder.add_edge("ticket_operator", "respond")
    builder.add_edge("respond", "validate")
    builder.add_conditional_edges(
        "validate",
        lambda state: "respond" if state["verdict"] == "repair" else "finalize",
        ["respond", "finalize"],
    )
    builder.add_edge("finalize", END)
    ticket.graph = builder.compile()
    return ticket
