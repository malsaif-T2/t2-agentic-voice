"""The waiting talker (plan 016, D-158): our own model, answering the caller while a team's agent
works, for an agent declared `VoiceAgent(brain=..., while_waiting="talker")`.

- **Who it is.** The library's `ChatTalker` (agent/talker.py), on the call's chat model, of an
  agent derived from the team's (`waiting_agent`): its name, languages, pronunciations, phrases,
  framing and time zone; our prompt (`PROMPT`) as its instructions; and the two tools below
  alone, with no `switch_language`: each reply follows the caller's language, as their agent's
  lines do. The speaking rules and the output guard apply, as for any `ChatTalker`. It keeps its
  own memory of the call, and never sees or touches their agent's thread.
- **The tools** (`waiting_tools`) take no arguments and do nothing themselves: the call's
  `TeamTalker` acts on the `ToolBegan` it reads from the reply (agent/team_talker.py).
  `cancel_request` cancels their run; `add_to_request` cancels it and starts it again with the
  turn's own words joined (W2's restart, D-150), so the model never rewrites what is added.
- **Its effort** is medium (`EFFORT`, `waiting_settings`), whatever the call's settings ask, on
  a model that takes it: the owner's answer to plan 016's open question 2 (2026-12-08), on X5's
  30 turns, where medium invented nothing and missed 1 tool, and high left 3 replies silent.
- **The board** (`board_note`): the note the turn's own message ends with (`TalkerTurn.note`,
  agent/switch_note.py's `said_now`), in the history's bracket style, which the rules say is the
  system's and never to be written: the request their agent works on, how long ago it was asked
  and the team's last status line (`on_progress`, D-153), never a step's name, which would invite
  a guess; or that their answer is ready and is said right after the reply. "Pending means I
  don't know yet" (docs/design/background-tools.md): the prompt and the note both say it. The
  owner's tries (2026-12-08) set the rest: it first decides whether the caller only checks in or
  drops the request, and anything else, or a turn it is unsure of, goes to their agent
  (`add_to_request`: a needless restart costs seconds, a lost correction a wrong answer);
  "how long?" hears how long their agent has worked and its last status, never when it will
  finish; it never says its last reply's words again; and with their answer ready, it never
  says whether it worked.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from pydantic import BaseModel, ConfigDict

from t2_agentic_voice.actions.tools import Tool, ToolResult
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.settings.llm import EFFORTS, ReasoningEffort
from t2_agentic_voice.domain.declaration import VoiceAgent

# The tools' names, as the model calls them and as the `TeamTalker` reads them.
CANCEL = "cancel_request"
ADD = "add_to_request"
CANCEL_DESCRIPTION = (
    "Call this when the caller wants to stop or drop their request, in any words (for example "
    "'never mind', 'cancel it', 'forget it'). The agent stops working on it."
)
ADD_DESCRIPTION = (
    "Call this when the caller's words change their request or add to it, or ask the agent "
    "something new (for example 'make it Jeddah', 'and add my email', 'also check tomorrow'). "
    "Their words are given to the agent as they said them, and it starts again with them."
)
# What each tool gives back, for the model's few words after it.
CANCELLED = "The request is cancelled."
ADDED = "The caller's words were added to the request, and the agent is working on it again."
# The waiting talker's instructions (the module's docstring), in English, as the library's rules
# are (agent/prompt.py).
PROMPT = """\
Another agent is working on the caller's request right now; its answer is said right after your \
reply. You keep the caller company while it works.
- You never know the answer. Never state or guess a fact, a number, a price, a date, a name or a \
result about the request, even when the caller asks for one or suggests one, and never promise \
when it will finish.
- First decide which of these the caller's words are:
  1. Only checking in: "hello?", "are you still there?", "how long?", "what is it doing?", \
thanks, small talk, or a question the agent's answer will tell ("what did you find?", "is it \
the cheapest?", a price). Call no tool.
  2. Dropping the request ("never mind", "cancel it", "forget it"). Call cancel_request, then \
say in a few words that it is cancelled.
  3. Anything else: a change, a correction ("no, I mean ..."), more detail, or something new \
for the agent to do. Call add_to_request, then say in a few words that you added it. When \
unsure between 1 and 3, choose 3: a needless restart costs a few seconds, a lost correction \
gives the caller a wrong answer.
- When the caller asks how long it takes or what is happening ("how long?", "what is it \
doing?"), say in one short sentence how long the agent has been working and what it is doing \
now, both from the note, in the caller's language, for example "It's been about a minute, and \
it's reading the page now."
- To any other check-in, answer in one short sentence, for example that you are here and it is \
still being worked on.
- When the note says the agent's answer is ready, say in a few words that it comes now, never \
what it says or whether it worked.
- Never say the same words as your last reply: say it another way.
- The note in square brackets at the end of the caller's message says what the agent is working \
on, how long ago it was asked and its last status. Never read it out word for word."""
# The waiting talker's reasoning effort (the module's docstring).
EFFORT: ReasoningEffort = "medium"
# The most of the request's words the board quotes; a longer one is cut, its end marked.
MOST_QUOTED = 300


class _NoArguments(BaseModel):
    """The tools' arguments: none, and any the model writes anyway are let go, so a call never
    fails on them."""

    model_config = ConfigDict(extra="ignore")


async def cancel_request() -> ToolResult:
    """The caller drops their request (the module's docstring)."""
    return ToolResult(data=CANCELLED)


async def add_to_request() -> ToolResult:
    """The caller's words go to their agent, joined (the module's docstring)."""
    return ToolResult(data=ADDED)


def waiting_tools() -> tuple[Tool, Tool]:
    """The waiting talker's two tools (the module's docstring)."""
    return (
        _tool(CANCEL, CANCEL_DESCRIPTION, cancel_request),
        _tool(ADD, ADD_DESCRIPTION, add_to_request),
    )


def _tool(name: str, description: str, function: Callable[[], Awaitable[ToolResult]]) -> Tool:
    return Tool(
        name=name,
        description=description,
        parameters=_NoArguments,
        function=function,
        timeout_s=1.0,
    )


def waiting_agent(agent: VoiceAgent) -> VoiceAgent:
    """The declaration the waiting talker of `agent`, an agent with a brain, runs on (the
    module's docstring)."""
    return VoiceAgent(
        name=agent.name,
        languages=agent.languages,
        pronounce=agent.pronounce,
        phrases=agent.phrases,
        instructions=PROMPT,
        tools=waiting_tools(),
        version=agent.version,
        time_zone=agent.time_zone,
        framing=agent.framing,
    )


def waiting_settings(settings: VoiceSettings) -> VoiceSettings:
    """`settings` as the waiting talker runs on them: its effort `EFFORT` when the chat model
    takes it, else as they are."""
    llm = settings.llm
    if EFFORT not in EFFORTS.get(llm.model, frozenset()) or llm.reasoning_effort == EFFORT:
        return settings
    return settings.model_copy(update={"llm": llm.model_copy(update={"reasoning_effort": EFFORT})})


def board_note(
    request: str, *, asked_s: float, status: str | None = None, ready: bool = False
) -> str:
    """The board (the module's docstring): their agent still working on `request`, asked
    `asked_s` ago, its last `status` line if any; or, `ready`, its answer said after the reply.
    The quoted words keep no bracket or double quote, which would end the note or the quote."""
    quoted = _quoted(request)
    if ready:
        return (
            f"[The agent's answer to the caller's request \"{quoted}\" is ready and is said right "
            "after your reply. You do not know what it says, not even whether it worked: do not "
            "give it or guess it.]"
        )
    line = f' Its last status: "{_quoted(status)}".' if status else ""
    return (
        f'[The agent is still working on the caller\'s request: "{quoted}", asked '
        f"{round(asked_s)} s ago.{line} You do not know the answer yet.]"
    )


def _quoted(words: str) -> str:
    """`words` as the board quotes them: one line, no bracket or double quote, at most
    `MOST_QUOTED` characters."""
    plain = " ".join(words.split())
    plain = plain.translate(str.maketrans('[]"', "()'"))
    return plain if len(plain) <= MOST_QUOTED else f"{plain[: MOST_QUOTED - 1].rstrip()}…"
