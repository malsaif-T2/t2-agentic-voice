"""Their agent's pauses (D-150): which of a team's `interrupt()` the caller hears, and the value
the caller's next turn resumes it with. Nothing here holds LangGraph state, and LangGraph is
loaded by its literal name only to build a resume (D-151).

- **Said as it is.** A pause whose value is text, or a mapping with a text `question`, is said
  (`BrainPause(line=that text)`); the caller's words resume it as they are.
- **Said by the team.** Any other pause goes to the team's `on_pause(value)`: a `PauseVoice`
  says its `line`, and its `answer(words)` gives the value their agent resumes with (whether the
  words agree is the team's own rule). LangChain's `HumanInTheLoopMiddleware` is one: its value
  lists the tool calls to approve (`action_requests`, `review_configs`), or, per call, is one
  call's `ToolApprovalRequest`. `on_pause` raising, or giving anything but a `PauseVoice` with a
  line to say, is no way to say it, as is a pause with no value at all (a static interrupt).
- **Off the call's loop.** The team's `on_pause` and `answer` are plain functions that may wait
  (a model that judges the words): each runs on a thread, so the caller's audio, a stop and
  every other call go on meanwhile; an `answer` that gives an awaitable (an async function) is
  awaited on the loop. A cancel while it works lands at once; the thread's result is dropped.
- **One at a time.** When several pauses wait at once (two tools of one step, or a per-call
  approval of two calls), the first is said and answered alone, by its id, since LangGraph takes
  one value for several pauses only as a map of their ids; the others ask again as their agent
  goes on. A fork back to the paused checkpoint gives the pauses new ids, so a pause answered
  again after one is answered by its value alone (`Asked.anew`): the first to ask takes it.
"""

from __future__ import annotations

import asyncio
import importlib
import inspect
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import PauseVoice

log = get_logger(__name__)

# A team's hook that says a pause of theirs (`TeamAgent(on_pause=...)`).
type OnPause = Callable[[object], PauseVoice | None]


def _as_heard(words: str) -> object:
    return words


@dataclass(frozen=True)
class Asked:
    """A pause of theirs the caller is asked (the module's docstring): `line`, what is said;
    `answer`, the caller's words to the value their agent resumes with; `target`, the pause's
    id when several wait, else None."""

    line: str
    answer: Callable[[str], object]
    target: str | None = None

    async def resume(self, words: str) -> Any:
        """LangGraph's `Command` that resumes the pause with the caller's `words`, the team's
        `answer` worked out off the loop (the module's docstring); raises what it raises."""
        value: object = words
        if self.answer is not _as_heard:
            value = await asyncio.to_thread(self.answer, words)
            if inspect.isawaitable(value):
                value = await value
        types = importlib.import_module("langgraph.types")
        return types.Command(resume=value if self.target is None else {self.target: value})

    def anew(self) -> Asked:
        """The same pause after a fork back, its id no longer known (the module's docstring)."""
        return replace(self, target=None)


def _question(value: object) -> str | None:
    """The text of a pause said as it is, if it is one."""
    if isinstance(value, Mapping):
        value = value.get("question")
    return value if isinstance(value, str) and value.strip() else None


def _voiced(value: object, on_pause: OnPause | None) -> PauseVoice | None:
    """The team's way to say the pause `value`, if it gives one."""
    if on_pause is None:
        return None
    try:
        voice = on_pause(value)
    except Exception as error:  # the team's hook: their pause is then not said
        log.warning("team_agent_on_pause_failed", error_type=type(error).__name__)
        return None
    if not isinstance(voice, PauseVoice) or not callable(voice.answer):
        return None
    return voice if isinstance(voice.line, str) and voice.line.strip() else None


def asked_of(interrupts: Sequence[object], on_pause: OnPause | None) -> Asked | None:
    """The pause the caller is asked, of the run's pending `interrupts` (LangGraph's
    `Interrupt`s, in order); None when there is no way to say it (the module's docstring)."""
    if not interrupts:
        return None
    first = interrupts[0]
    target = getattr(first, "id", None) if len(interrupts) > 1 else None
    target = target if isinstance(target, str) else None
    value = getattr(first, "value", None)
    text = _question(value)
    if text is not None:
        return Asked(line=text, answer=_as_heard, target=target)
    voice = _voiced(value, on_pause)
    if voice is None:
        return None
    return Asked(line=voice.line, answer=voice.answer, target=target)
