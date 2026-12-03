"""Three design replicas for writes and pauses after a restart (plan 015, "Tests instead of
measurement runs"): small graphs on fake models that copy a design from LangChain's docs. Their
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
  carries the caller's words (`text`) is said back. A test may give the supervisor's own rule
  (`supervising`), and a second tool beside `booking` (`with_notify`), `notify` (`NOTIFY`), which
  waits at its gate and says "Noted.". With `texting`, the booker books, then texts the caller
  (`TEXT`), a tool that pauses to ask (`TEXTING`) and says "Texted." once answered, then says
  what it did. Gates: book (before the write), booked (after the sub-agent returned), notify.
- **R8, an agent step that shares the thread** (`shared_graph`), as langgraph-swarm's agents
  are: a root `StateGraph` over `messages` whose one step is a `create_agent` graph, `booker`,
  with the write `book`, `search` (`SEARCH`) and `notify` (`NOTIFY`, which pauses to ask
  `TEXTING` first when `asks`, then waits at its gate and says "Texted."), its model chosen by
  the test's rule, with the test's `middleware`. With `deeper`, the booker is one graph deeper:
  the root's step is a `StateGraph` over `messages` whose one step is the booker. With
  `beside`, a second agent step, `greeter`, says it at once, beside the booker. Gates: book
  (before the write), search, notify.
- **R9, a graph whose input has no messages** (`narrow_graph`), as agents-from-scratch's email
  assistant and data-enrichment are: `StateGraph(Requested, input_schema=Request)`, whose input
  is the caller's `request` alone, so LangGraph's start drops any `messages` an input carries. Its
  first step, `heard`, adds the request to its messages as the caller's; then its own model step
  and a tool step (`model` and `tools`, data-enrichment's shape: the model calls one tool at a
  time, chosen by the test's rule), or with `shared`, one agent step that shares its thread,
  `booker`, a `create_agent` sub-agent (agents-from-scratch's `response_agent`). Its tools are
  `book` (which first pauses to ask `QUESTION`, as text, when `asks`) and `search`. With
  `messages_in`, the same graph takes `messages` in its input (no `input_schema`). Gates: book
  (before the write), search.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, TypedDict

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt

from tests.t2_agentic_voice.team_agent.fake_agent import FakeCall, fake_chat_model
from tests.t2_agentic_voice.team_agent.langgraph_support import Effects, Gates
from tests.t2_agentic_voice.team_agent.write_support import Minded, Rule, one_by_one, until_answered

BOOK: Final = FakeCall(name="book", args={"restaurant": "Najd", "people": 4})
BOOKING: Final = FakeCall(name="booking", args={"request": "a table for four at Najd"})
NOTIFY: Final = FakeCall(name="notify", args={"note": "a table for four"})
SEARCH: Final = FakeCall(name="search", args={"restaurant": "Najd"})
TEXT: Final = FakeCall(name="text_caller", args={"note": "the booking"})
QUESTION: Final = "Shall I book a table for four at Najd?"
TEXTING: Final = "Shall I text you the booking?"
BOOKED_AND_TEXTED: Final = "Booked Najd for 4 and texted you."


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


def supervisor_graph(
    *,
    approval: bool = False,
    gates: Gates | None = None,
    supervising: Rule | None = None,
    with_notify: bool = False,
    texting: bool = False,
) -> Supervised:
    """R7 (the module's docstring)."""
    effects, gates = Effects(), gates or Gates()
    supervisor = Minded(supervising or until_answered(BOOKING), words_per_s=1000)
    booking_rule = one_by_one(((BOOK, "Booked"), (TEXT, "Texted")), BOOKED_AND_TEXTED)
    booker = Minded(booking_rule if texting else until_answered(BOOK), words_per_s=1000)

    def book(restaurant: str, people: int) -> str:
        if approval:
            summary = f"A table for {people} at {restaurant}."
            answer = interrupt({"type": "approval", "summary": summary, "question": QUESTION})
            if answer != {"approved": True}:
                return _declined(answer)
        gates.passing("book")
        effects.add("booked")
        return f"Booked {restaurant} for {people}."

    def text_caller(note: str) -> str:
        interrupt({"type": "texting", "question": TEXTING})
        effects.add("texted")
        return "Texted."

    booker_tools = [_tool(book), *([_tool(text_caller)] if texting else [])]
    sub_agent = create_agent(fake_chat_model(booker), tools=booker_tools, name="booker")

    def booking(request: str) -> str:
        done = sub_agent.invoke({"messages": [{"role": "user", "content": request}]})
        gates.passing("booked")
        return str(done["messages"][-1].text)

    def notify(note: str) -> str:
        gates.passing("notify")
        return "Noted."

    tools = [_tool(booking), *([_tool(notify)] if with_notify else [])]
    graph = create_agent(fake_chat_model(supervisor), tools=tools)
    return Supervised(graph, supervisor, booker, effects, gates)


@dataclass
class Shared:
    """R8 (the module's docstring)."""

    graph: Any
    agent: Minded
    effects: Effects
    gates: Gates


def _around(*steps: tuple[str, Any]) -> Any:
    """A `StateGraph` over `messages` whose `steps` all start at its start."""
    builder: Any = StateGraph(MessagesState)
    for name, step in steps:
        builder.add_node(name, step)
        builder.add_edge(START, name)
        builder.add_edge(name, END)
    return builder.compile()


def shared_graph(
    rule: Rule,
    *,
    gates: Gates | None = None,
    asks: bool = False,
    middleware: Sequence[Any] = (),
    deeper: bool = False,
    beside: str | None = None,
) -> Shared:
    """R8 (the module's docstring), its model's calls chosen by `rule`."""
    effects, gates = Effects(), gates or Gates()

    def book(restaurant: str, people: int) -> str:
        gates.passing("book")
        effects.add("booked")
        return f"Booked {restaurant} for {people}."

    def search(restaurant: str) -> str:
        gates.passing("search")
        return f"{restaurant} has tables."

    def notify(note: str) -> str:
        if asks:
            interrupt({"type": "texting", "question": TEXTING})
        gates.passing("notify")
        effects.add("texted")
        return "Texted."

    agent = Minded(rule, words_per_s=1000)
    tools = [_tool(book), _tool(search), _tool(notify)]
    model = fake_chat_model(agent)
    booker = create_agent(model, tools=tools, middleware=list(middleware), name="booker")
    step = ("outer", _around(("booker", booker))) if deeper else ("booker", booker)
    greeter = Minded(lambda messages: beside or "", words_per_s=1000)
    greeting = ("greeter", create_agent(fake_chat_model(greeter), tools=[], name="greeter"))
    return Shared(_around(step, *([greeting] if beside else [])), agent, effects, gates)


class Request(TypedDict):
    """R9's input: the caller's request, no `messages` (the module's docstring)."""

    request: str


class Requested(MessagesState):
    """R9's state: its messages and the caller's request."""

    request: str


@dataclass
class Narrow:
    """R9 (the module's docstring)."""

    graph: Any
    agent: Minded
    effects: Effects
    gates: Gates


def narrow_graph(
    rule: Rule,
    *,
    gates: Gates | None = None,
    asks: bool = False,
    shared: bool = False,
    messages_in: bool = False,
) -> Narrow:
    """R9 (the module's docstring), its model's calls chosen by `rule`."""
    effects, gates = Effects(), gates or Gates()

    def book(restaurant: str, people: int) -> str:
        if asks:
            interrupt(QUESTION)
        gates.passing("book")
        effects.add("booked")
        return f"Booked {restaurant} for {people}."

    def search(restaurant: str) -> str:
        gates.passing("search")
        return f"{restaurant} has tables."

    agent = Minded(rule, words_per_s=1000)
    model = fake_chat_model(agent)
    tools = [_tool(book), _tool(search)]

    def heard(state: Requested) -> dict[str, Any]:
        return {"messages": [HumanMessage(state["request"])]}

    async def think(state: Requested) -> dict[str, Any]:
        return {"messages": [await model.ainvoke(state["messages"])]}

    def route(state: Requested) -> str:
        last = state["messages"][-1]
        return "tools" if isinstance(last, AIMessage) and last.tool_calls else END

    builder: Any = StateGraph(Requested, **({} if messages_in else {"input_schema": Request}))
    builder.add_node("heard", heard)
    builder.add_edge(START, "heard")
    if shared:
        builder.add_node("booker", create_agent(model, tools=tools, name="booker"))
        builder.add_edge("heard", "booker")
        builder.add_edge("booker", END)
    else:
        builder.add_node("model", think)
        builder.add_node("tools", ToolNode(tools))
        builder.add_edge("heard", "model")
        builder.add_conditional_edges("model", route, ["tools", END])
        builder.add_edge("tools", "model")
    return Narrow(builder.compile(), agent, effects, gates)
