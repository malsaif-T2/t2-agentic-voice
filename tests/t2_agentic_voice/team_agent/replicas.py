"""The design replicas of three team agents (plan 015): small graphs on fake models that copy each
agent's design, never its code. Each builder gives its graph with what a test reads and turns:
its models' scripts and records, what its writes did (`Effects`, in order), and its gates
(`Gates`: each open unless named shut, so a test holds a step or a tool at one, or lets passes
through one at a time). Every step and tool is sync, as theirs are.

- **R1, a job-style graph** (`job_graph`): no `messages` and no reducers; a plain-object model
  (`PlainModel`), so nothing streams; a context registry by thread id that every step reads (a
  KeyError for a thread not registered, `Job.register`); `plan`, then one `act` step per planned
  action, each writing in `why` what the next step does; a code approval `{kind, message,
  action}` (`APPROVAL`) whose answer, when not a mapping, is read as a bool; `execute`, the write
  ("sent"); the answer kept in `state["answer"]`. Gates: plan, act, execute (before the write),
  sent (after it).
- **R2, a translator pipeline** (`stock_graph`): `messages`; a resolver that streams JSON every
  turn; plain-string progress (`WORKING_ON`); `analysis`, a sub-agent invoked in the step with its
  config, whose tool `execute_proposal` pauses with a fixed Arabic proposal (`PROPOSAL`), takes a
  bare string ("approved") and applies it ("applied"); `email`, which drafts the email, or, when
  the resolver says `"send": true`, calls a tool in the step's code that pauses with a mapping,
  takes `{"decision": ...}` or a string and sends ("email sent"); each step adds its own reply, so
  a run may add two; a reply's numbers in bidi isolates
  (`isolated`). Gates: analysis (after the sub-agent returned), applied, email sent.
- **R3, draft, validate, finalize** (`ticket_graph`, built in ticket_replica.py and exported
  here): `messages`; a START branch that raises
  unless the newest message is the caller's; every step reads `state["identity"]` (a KeyError
  without it: `ticket_inputs` sends it each turn, `ticket_seed` is what a seed writes, with
  `GREETING`); a router in JSON mode (whole, never streamed); a stub search;
  `ticket_operator`, a nested `create_agent` with `draft_ticket` and `submit_ticket` run by
  `.invoke` with no config; `respond`, a streamed draft kept in `state["reply"]`, never in
  `messages`; `validate`, a JSON check in a thread pool with the context copied, which may ask one
  repair or give `FALLBACK`; `finalize`, which adds the turn's one reply. Its approval is a text
  question (`ASK`); each submit makes a ticket T-MOCK-20261202-000N ("submitted <id>"). Gates:
  router, search, submit (before the write), operated (after the nested agent returned),
  respond.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, TypedDict

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import interrupt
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
from tests.t2_agentic_voice.team_agent.ticket_replica import (
    ASK,
    FALLBACK,
    GREETING,
    IDENTITY,
    Ticket,
    TicketState,
    ticket_graph,
    ticket_inputs,
    ticket_seed,
)

__all__ = [
    "APPROVAL",
    "ASK",
    "DRAFTED",
    "EMAIL_CHECK",
    "FALLBACK",
    "GREETING",
    "IDENTITY",
    "PROPOSAL",
    "WORKING_ON",
    "Job",
    "JobContext",
    "JobState",
    "PlainModel",
    "Stock",
    "StockState",
    "Ticket",
    "TicketState",
    "isolated",
    "job_graph",
    "job_inputs",
    "stock_graph",
    "ticket_graph",
    "ticket_inputs",
    "ticket_seed",
]

type Update = dict[str, Any]


def _tool(function: Callable[..., str]) -> StructuredTool:
    return StructuredTool.from_function(func=function, description=f"{function.__name__}.")


# ------------------------------------------------------------------ R1: a job-style graph

APPROVAL: Final = {
    "kind": "approval",
    "message": "Shall I press Send on the order form?",
    "action": {"type": "click", "target": "Send"},
}


class PlainModel:
    """A model that is no LangChain model (a raw SDK client): `complete(purpose, prompt)` gives
    the next reply scripted for `purpose`, the last one repeated, and records the prompt."""

    def __init__(self, replies: Mapping[str, Sequence[str]]) -> None:
        self._replies = {purpose: list(each) for purpose, each in replies.items()}
        self._prompts: list[tuple[str, str]] = []
        self._lock = threading.Lock()

    def complete(self, purpose: str, prompt: str) -> str:
        with self._lock:
            number = sum(each == purpose for each, _ in self._prompts)
            self._prompts.append((purpose, prompt))
            replies = self._replies[purpose]
            return replies[min(number, len(replies) - 1)]

    @property
    def prompts(self) -> tuple[tuple[str, str], ...]:
        with self._lock:
            return tuple(self._prompts)


class JobContext:
    """The live objects a job's steps use, registered by thread id: a browser that records each
    action it does."""

    def __init__(self, effects: Effects) -> None:
        self._effects = effects

    def do(self, action: str) -> None:
        self._effects.add(f"did {action}")


class JobState(TypedDict, total=False):
    """R1's state: no `messages` and no reducers."""

    task: str
    plan: list[str]
    done: int
    why: str
    approved: bool
    answer: str


@dataclass
class Job:
    """R1 (the module's docstring)."""

    graph: Any
    model: PlainModel
    effects: Effects
    gates: Gates
    contexts: dict[str, JobContext] = field(default_factory=dict)

    def register(self, thread_id: str) -> JobContext:
        """Register a context under `thread_id`, as the team's own setup does."""
        self.contexts[thread_id] = JobContext(self.effects)
        return self.contexts[thread_id]


def job_inputs(turn: TeamTurn) -> dict[str, object]:
    """R1's input of a turn: the task, and its last answer cleared, as a team that gives `answer`
    writes it, since `answer` is read at every run's end, a pause's included (its other keys stay
    as the last run left them)."""
    return {"task": turn.words, "answer": None}


def job_graph(
    *, model: PlainModel | None = None, write: bool = True, gates: Gates | None = None
) -> Job:
    """R1 (the module's docstring); `write`, whether the job ends with the approval and the
    write."""
    model = model or PlainModel(
        {"plan": ["open the form; fill in the order"], "answer": ["The order form is sent."]}
    )
    job = Job(graph=None, model=model, effects=Effects(), gates=gates or Gates())

    def context(config: RunnableConfig) -> JobContext:
        return job.contexts[config["configurable"]["thread_id"]]

    def plan(state: JobState, config: RunnableConfig) -> Update:
        context(config)
        job.gates.passing("plan")
        steps = [each.strip() for each in model.complete("plan", state["task"]).split(";")]
        return {"plan": steps, "done": 0, "why": f"Doing: {steps[0]}."}

    def act(state: JobState, config: RunnableConfig) -> Update:
        browser = context(config)
        job.gates.passing("act")
        done, steps = state["done"], state["plan"]
        browser.do(steps[done])
        after = f"Doing: {steps[done + 1]}." if done + 1 < len(steps) else "Checking the result."
        return {"done": done + 1, "why": after}

    def approve(state: JobState, config: RunnableConfig) -> Update:
        context(config)
        answer = interrupt(dict(APPROVAL))
        approved = bool(answer.get("approved")) if isinstance(answer, Mapping) else bool(answer)
        return {"approved": approved, "why": "Sending the form." if approved else "Wrapping up."}

    def execute(state: JobState, config: RunnableConfig) -> Update:
        context(config)
        job.gates.passing("execute")
        job.effects.add("sent")
        job.gates.passing("sent")
        return {"why": "Wrapping up."}

    def finish(state: JobState, config: RunnableConfig) -> Update:
        context(config)
        return {"answer": model.complete("answer", state["task"])}

    def after_act(state: JobState) -> str:
        if state["done"] < len(state["plan"]):
            return "act"
        return "approve" if write else "finish"

    builder: Any = StateGraph(JobState)
    steps = {"plan": plan, "act": act, "approve": approve, "execute": execute, "finish": finish}
    for name, step in steps.items():
        builder.add_node(name, step)
    builder.add_edge(START, "plan")
    builder.add_edge("plan", "act")
    builder.add_conditional_edges("act", after_act, ["act", "approve", "finish"])
    builder.add_conditional_edges(
        "approve", lambda state: "execute" if state["approved"] else "finish"
    )
    builder.add_edge("execute", "finish")
    builder.add_edge("finish", END)
    job.graph = builder.compile()
    return job


# ------------------------------------------------------------------ R2: a translator pipeline

PROPOSAL: Final = "راجع المقترح P-7 ووافق عليه أو ارفضه."
EMAIL_CHECK: Final = "Check the email to the buyer before it is sent."
DRAFTED: Final = "مسودة البريد للمشتري جاهزة."
WORKING_ON: Final = {"resolve": "أفهم طلبك…", "analysis": "أحلل المخزون…", "email": "أجهز البريد…"}


class StockState(MessagesState, total=False):
    """R2's state: `messages`, and what the resolver and the steps keep."""

    language: str
    steps: list[str]
    send: bool
    at: int


@dataclass
class Stock:
    """R2 (the module's docstring): its models by role."""

    graph: Any
    resolver: FakeAgent
    analyst: FakeAgent
    effects: Effects
    gates: Gates


def isolated(text: str) -> str:
    """`text` with every number wrapped in bidi isolates, as R2's presenter writes it."""
    return re.sub(r"\d+", lambda found: "\u2066" + found.group() + "\u2069", text)


def stock_graph(
    *,
    resolver: FakeAgent | None = None,
    analyst: FakeAgent | None = None,
    gates: Gates | None = None,
) -> Stock:
    """R2 (the module's docstring); its scripts by default say the stock in one analysis."""
    stock = Stock(
        None,
        resolver or FakeAgent([json_reply({"language": "Arabic", "steps": ["analysis"]})]),
        analyst
        or FakeAgent(
            [
                FakeReply(calls=(FakeCall(name="read_stock", args={"city": "Riyadh"}),)),
                "Stock in Riyadh is 12000 units.",
            ]
        ),
        Effects(),
        gates or Gates(),
    )

    def execute_proposal(proposal_id: str) -> str:
        decision = interrupt({"kind": "proposal", "message": PROPOSAL, "id": proposal_id})
        if decision != "approved":
            return f"proposal {proposal_id} not applied"
        stock.effects.add("applied")
        stock.gates.passing("applied")
        return f"proposal {proposal_id} applied"

    def send_email(to: str, subject: str) -> str:
        answer = interrupt({"kind": "email", "message": EMAIL_CHECK, "email": {"to": to}})
        decision = answer.get("decision") if isinstance(answer, Mapping) else answer
        if decision != "approved":
            return "email not sent"
        stock.effects.add("email sent")
        stock.gates.passing("email sent")
        return "email sent"

    def read_stock(city: str) -> str:
        return f"{city}: 12000"

    tools = [_tool(read_stock), _tool(execute_proposal)]
    sub_agent = create_agent(fake_chat_model(stock.analyst), tools=tools, name="analyst")
    mail = _tool(send_email)

    def resolve(state: StockState) -> Update:
        get_stream_writer()(WORKING_ON["resolve"])
        found = json.loads(json_chat_model(stock.resolver).invoke(state["messages"]).text)
        send = bool(found.get("send"))
        return {"language": found["language"], "steps": found["steps"], "send": send, "at": 0}

    def analysis(state: StockState, config: RunnableConfig) -> Update:
        get_stream_writer()(WORKING_ON["analysis"])
        asked = HumanMessage(content=state["messages"][-1].text)
        done = sub_agent.invoke({"messages": [asked]}, config)
        stock.gates.passing("analysis")
        reply = isolated(done["messages"][-1].text)
        return {"messages": [AIMessage(content=reply)], "at": state["at"] + 1}

    def email(state: StockState, config: RunnableConfig) -> Update:
        get_stream_writer()(WORKING_ON["email"])
        if not state.get("send"):
            return {"messages": [AIMessage(content=DRAFTED)], "at": state["at"] + 1}
        sent = mail.invoke({"to": "buyer@example.com", "subject": "Stock"}, config)
        reply = "تم إرسال البريد." if sent == "email sent" else "لم يُرسل البريد."
        return {"messages": [AIMessage(content=reply)], "at": state["at"] + 1}

    def next_step(state: StockState) -> str:
        steps, at = state["steps"], state["at"]
        return steps[at] if at < len(steps) else END

    builder: Any = StateGraph(StockState)
    for name, step in (("resolve", resolve), ("analysis", analysis), ("email", email)):
        builder.add_node(name, step)
        builder.add_conditional_edges(name, next_step, ["analysis", "email", END])
    builder.add_edge(START, "resolve")
    stock.graph = builder.compile()
    return stock
