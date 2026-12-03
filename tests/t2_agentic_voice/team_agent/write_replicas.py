"""Two design replicas of track A (plan 015, "Tests instead of measurement runs"): small graphs on
fake models that copy a design from LangChain's docs, for writes and pauses after a restart. Their
models are `Minded` (write_support.py), so a test sees what their agent was shown. Every write
is sync, as a team's usually is, and records what it did (`Effects`); its gates (`Gates`, each
open unless named shut) let a test hold it before or after the write.

- **R5, the approval middleware, one pause per call** (`approval_graph`): `create_agent` with
  `book` gated by LangChain's `HumanInTheLoopMiddleware` in `per_call` mode, so each call pauses
  alone with a `ToolApprovalRequest` and a `response_schema` of approve or reject, which
  LangGraph checks before the answer is saved. Its model calls `book` until its thread holds a
  result, then says it. Gates: book (before the write), booked (after it).
- **R7, a supervisor with sub-agents as tools** (`supervisor_graph`): a `create_agent`
  supervisor whose tool `booking` runs the booker, a `create_agent` sub-agent with the write
  `book`, by `.invoke` with no config, as LangChain's docs' supervisor does; each model calls
  its tool until its thread holds a result, then says the result. With `approval`, `book` first
  pauses inside the sub-agent with a mapping that holds a text `question` (`QUESTION`) and reads
  only `{"approved": True}` as a yes, as ag-ui's deepagents sub-agent does; a decline that
  carries the caller's words (`text`) is said back. Gates: book (before the write), booked
  (after the sub-agent returned).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.tools import StructuredTool
from langgraph.types import interrupt

from tests.t2_agentic_voice.team_agent.fake_agent import FakeCall, fake_chat_model
from tests.t2_agentic_voice.team_agent.langgraph_support import Effects, Gates
from tests.t2_agentic_voice.team_agent.write_support import Minded, until_answered

BOOK: Final = FakeCall(name="book", args={"restaurant": "Najd", "people": 4})
BOOKING: Final = FakeCall(name="booking", args={"request": "a table for four at Najd"})
QUESTION: Final = "Shall I book a table for four at Najd?"


def _tool(function: Callable[..., str]) -> StructuredTool:
    return StructuredTool.from_function(func=function, description=f"{function.__name__}.")


@dataclass
class Approved:
    """R5 (the module's docstring)."""

    graph: Any
    agent: Minded
    effects: Effects
    gates: Gates


def approval_graph(*, gates: Gates | None = None) -> Approved:
    """R5 (the module's docstring)."""
    effects, gates = Effects(), gates or Gates()

    def book(restaurant: str, people: int) -> str:
        gates.passing("book")
        effects.add("booked")
        gates.passing("booked")
        return f"Booked {restaurant} for {people}."

    agent = Minded(until_answered(BOOK), words_per_s=1000)
    approval = HumanInTheLoopMiddleware(
        interrupt_on={"book": {"allowed_decisions": ["approve", "reject"]}},
        interrupt_mode="per_call",
    )
    graph = create_agent(fake_chat_model(agent), tools=[_tool(book)], middleware=[approval])
    return Approved(graph, agent, effects, gates)


@dataclass
class Supervised:
    """R7 (the module's docstring): its models by role."""

    graph: Any
    supervisor: Minded
    booker: Minded
    effects: Effects
    gates: Gates


def _declined(answer: object) -> str:
    text = answer.get("text") if isinstance(answer, Mapping) else None
    return f"Not booked; the caller said: {text}" if text else "Not booked."


def supervisor_graph(*, approval: bool = False, gates: Gates | None = None) -> Supervised:
    """R7 (the module's docstring)."""
    effects, gates = Effects(), gates or Gates()
    supervisor = Minded(until_answered(BOOKING), words_per_s=1000)
    booker = Minded(until_answered(BOOK), words_per_s=1000)

    def book(restaurant: str, people: int) -> str:
        if approval:
            summary = f"A table for {people} at {restaurant}."
            answer = interrupt({"type": "approval", "summary": summary, "question": QUESTION})
            if answer != {"approved": True}:
                return _declined(answer)
        gates.passing("book")
        effects.add("booked")
        return f"Booked {restaurant} for {people}."

    sub_agent = create_agent(fake_chat_model(booker), tools=[_tool(book)], name="booker")

    def booking(request: str) -> str:
        done = sub_agent.invoke({"messages": [{"role": "user", "content": request}]})
        gates.passing("booked")
        return str(done["messages"][-1].text)

    graph = create_agent(fake_chat_model(supervisor), tools=[_tool(booking)])
    return Supervised(graph, supervisor, booker, effects, gates)
