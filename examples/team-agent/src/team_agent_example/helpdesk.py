"""The team's own agent: a help desk built with LangChain's `create_agent`, as a team builds one
with no thought of voice (D-150). `build_helpdesk` takes the chat model, so the example's runtime
gives it gpt-oss-120b on Groq (app.py) and a test gives it a fake.

- **Three tools.** `search_guides` looks a how-to up in the desk's guides (`GUIDES`), a slow
  search that takes `SEARCH_S` seconds, waited with the `sleep` given; `ticket_status` reads a
  ticket's state; `create_ticket` opens one, the desk's one write. The desk (`HelpDesk`) is made
  up, held in memory.
- **The search's own line.** As it starts, `search_guides` tells the caller it is searching
  (`SEARCHING`), in the language the voice layer puts in the run's config
  (`TeamAgent.LANGUAGE_KEY`), through LangGraph's stream writer, so the caller hears it at once
  instead of the search's silence. It is the one part written with a voice in mind; outside a
  call the key is missing and the line is not written.
- **Its own approval step.** `create_ticket` runs only after a person's decision: LangChain's
  `HumanInTheLoopMiddleware` pauses the run before it, and the voice layer speaks that pause
  through the team's `on_pause` (approval.py).
- **No checkpointer.** The graph is compiled with none: in a call the voice layer runs its own
  copy of it on a saver of its own, one thread a call, deleted at hang-up.
- **The prompt is written for the ear**: short plain sentences, no markdown, the caller's
  language, no second greeting, and no confirmation of its own before `create_ticket`, whose
  approval step asks the caller. The voice layer adds no prompt to it; writing for a listener is
  the team's job.
- **The turn's language.** In a call, each model call's prompt ends with the language the
  caller spoke this turn (`ANSWER_IN`), read from the run's config like the search's line, so
  an English question in a call that began in Arabic is answered in English. Outside a call it
  is `PROMPT` alone.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Final

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelRequest, dynamic_prompt
from langchain.chat_models import BaseChatModel
from langchain.tools import tool
from langgraph.config import get_config, get_stream_writer
from langgraph.graph.state import CompiledStateGraph
from t2_agentic_voice import TeamAgent

# What the search waits with: asyncio.sleep, or a test's.
type Sleep = Callable[[float], Awaitable[None]]

# How long the guides' search takes: a slow backend, so a caller's correction lands during it.
SEARCH_S: Final = 6.0
# The tool that writes, which the approval step guards.
CREATE_TICKET: Final = "create_ticket"
# What the search says as it starts, by the turn's language in the run's config. Saudi:
# "khalni adawwir lak fil-adilla", let me look in the guides for you.
SEARCHING: Final = {
    "en": "Let me check the guides.",
    "ar-SA": "خلني أدور لك في الأدلة.",
    "ar": "سأبحث لك في الأدلة.",
}
# What each model call's prompt ends with in a call, by the turn's language (the docstring).
ANSWER_IN: Final = {
    "en": "The caller spoke English this turn, so answer in English.",
    "ar-SA": "The caller spoke Arabic this turn, so answer in Saudi Arabic.",
    "ar": "The caller spoke Arabic this turn, so answer in Modern Standard Arabic.",
}


@dataclass(frozen=True)
class Guide:
    """One guide: the words that find it, in English and Arabic, and its steps."""

    words: tuple[str, ...]
    text: str


GUIDES: Final = {
    "password": Guide(
        ("password", "كلمة المرور", "كلمة السر", "باسورد", "الباسورد"),
        "To reset your password, open the staff portal, choose Forgot password, enter your work "
        "email, then follow the link in the email you get within five minutes.",
    ),
    "vpn": Guide(
        ("vpn", "في بي ان", "الشبكة الخاصة"),
        "To connect the VPN, open the VPN app, choose the Riyadh office, sign in with your work "
        "account, then approve the request on your phone.",
    ),
    "email": Guide(
        ("email", "mail", "ايميل", "إيميل", "الإيميل", "البريد"),
        "To set up work email on your phone, install Outlook, sign in with your work email, "
        "then allow the company profile when your phone asks.",
    ),
    "printer": Guide(
        ("printer", "print", "طابعة", "الطابعة", "طباعة"),
        "To add a printer, open Settings, choose Printers, press Add, then pick the printer "
        "whose name matches the label on it.",
    ),
}


@dataclass
class Ticket:
    """One ticket: what it is about and its state."""

    summary: str
    state: str


class HelpDesk:
    """The example's made-up help desk: two tickets to start with, and each ticket opened."""

    def __init__(self) -> None:
        self.tickets: dict[str, Ticket] = {
            "4101": Ticket("The laptop does not start", "open; a technician calls you today"),
            "4102": Ticket("No access to the shared drive", "closed; access was given on Sunday"),
        }
        self.opened: list[str] = []

    def guide(self, question: str) -> str:
        """The guide whose words `question` holds, or the topics there are."""
        asked = question.casefold()
        for each in GUIDES.values():
            if any(word in asked for word in each.words):
                return each.text
        return f"No guide matches. The guides cover: {', '.join(GUIDES)}."

    def status(self, number: str) -> str:
        """The state of the ticket `number` (its digits in any script), or that there is none."""
        digits = "".join(str(int(each)) for each in number if each.isdigit())
        ticket = self.tickets.get(digits)
        if ticket is None:
            return f"No ticket has the number {digits or number}."
        return f"Ticket {digits}, {ticket.summary}: {ticket.state}."

    def open(self, summary: str) -> str:
        """A new ticket about `summary`, and its number."""
        number = str(4101 + len(self.tickets))
        self.tickets[number] = Ticket(summary, "open; a technician will call you")
        self.opened.append(number)
        return f"Ticket {number} is open."


# Their system prompt, for a listener: the team writes it, the voice layer adds nothing to it.
PROMPT: Final = (
    "You are a company's help desk, on a phone call. The caller only hears you, so speak in "
    "short plain sentences: no lists, no markdown, no links, no emoji. Answer in the caller's "
    "language: Saudi Arabic when they speak Arabic, English when they speak English. The call "
    "has already greeted the caller, so never greet them again. For a how-to question, call "
    "search_guides, which tells the caller it is looking, then give the steps in your own words, "
    "two or three at a time. Give only what a guide says; when no guide matches, say so and offer "
    "to open a ticket. For a ticket's state, ask for its number "
    "if the caller has not given it, then call ticket_status. To open a ticket, ask what the "
    "problem is only if the caller has not said it, then call create_ticket at once with a "
    "one-line summary you write in the caller's language. Never ask the caller to confirm the "
    "ticket or its summary yourself: the call asks them before it opens. Say a ticket's number "
    "only once a tool gave it, with a space between its digits, such as 4 1 0 3."
)


def _language() -> str:
    """The turn's language in a call (the run's `TeamAgent.LANGUAGE_KEY`), "" outside one."""
    return str(get_config()["configurable"].get(TeamAgent.LANGUAGE_KEY, ""))


@dynamic_prompt
def _prompt(request: ModelRequest) -> str:
    """`PROMPT`, then in a call the turn's language (the module's docstring)."""
    answer = ANSWER_IN.get(_language())
    return PROMPT if answer is None else f"{PROMPT} {answer}"


def build_helpdesk(
    model: BaseChatModel, *, desk: HelpDesk | None = None, sleep: Sleep = asyncio.sleep
) -> CompiledStateGraph[Any, Any, Any, Any]:
    """The help desk's agent on `model`, its tools on `desk` (a new one when None), its search
    waiting with `sleep` (the module's docstring)."""
    helpdesk = HelpDesk() if desk is None else desk

    @tool
    async def search_guides(question: str) -> str:
        """Search the help desk's guides for how to do something: a password, the VPN, work
        email on a phone, a printer. Takes a few seconds."""
        line = SEARCHING.get(_language())
        if line is not None:
            get_stream_writer()({"say": line})
        await sleep(SEARCH_S)
        return helpdesk.guide(question)

    @tool
    async def ticket_status(number: str) -> str:
        """The state of a ticket, by its number."""
        return helpdesk.status(number)

    @tool
    async def create_ticket(summary: str) -> str:
        """Open a ticket about the caller's problem, given a one-line summary; the caller
        confirms first."""
        return helpdesk.open(summary)

    return create_agent(
        model,
        tools=[search_guides, ticket_status, create_ticket],
        middleware=[_prompt, HumanInTheLoopMiddleware(interrupt_on={CREATE_TICKET: True})],
    )
