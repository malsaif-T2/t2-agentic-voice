"""Their agent's pauses (D-150, D-152): which of a team's `interrupt()` the caller hears, and the
value the caller's next turn resumes it with. Nothing here holds LangGraph state, and LangGraph
is loaded by its literal name only to build a resume (D-151).

- **Said by the team.** When the team gives `on_pause(value)`, or `on_pause(value, context)` with
  the run's `PauseContext` (the turn's language, the caller, the call and the thread's values,
  D-154), it is asked first about every pause, one whose value is text included: a `PauseVoice`
  says its `line`, and its `answer(words)` gives the value their agent resumes with (whether the
  words agree is the team's own rule); its `after_stop` is kept with the pause
  (`Asked.after_stop`) for a stop said alone before the caller's next words (D-152). LangChain's
  `HumanInTheLoopMiddleware` is one: its value lists the tool calls to approve
  (`action_requests`, `review_configs`), or, per call, is one call's `ToolApprovalRequest`.
- **Said as it is.** A pause the team's `on_pause` gives no voice for (it is not given, it
  raises, or it gives anything but a `PauseVoice` with a line to say), whose value is text or a
  mapping with a text `question`, is said (`BrainPause(line=that text)`); the caller's words
  resume it as they are. Any other such pause cannot be said, as a pause with no value at all
  (a static interrupt) cannot.
- **Off the call's loop.** The team's `on_pause`, `answer` and `after_stop` are plain functions
  that may wait (a model that judges the words): each runs on a thread, so the caller's audio, a
  stop and every other call go on meanwhile; an `answer` or `after_stop` that gives an awaitable
  (an async function) is awaited on the loop. A cancel while it works lands at once; the
  thread's result is dropped.
- **One at a time.** When several pauses wait at once (two tools of one step, or a per-call
  approval of two calls), the first is said and answered alone, by its id, since LangGraph takes
  one value for several pauses only as a map of their ids; the others ask again as their agent
  goes on. A pause is answered once: a run that resumed one and was cut closes it
  (adapters/langgraph_repair.py).
"""

from __future__ import annotations

import asyncio
import importlib
import inspect
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import PauseContext, PauseVoice

log = get_logger(__name__)

# A team's hook that says a pause of theirs (`TeamAgent(on_pause=...)`), made one of two
# parameters when `TeamAgent` is made (adapters/langgraph_hooks.py's `with_context`).
type OnPause = Callable[[object, PauseContext], PauseVoice | None]


def _as_heard(words: str) -> object:
    return words


@dataclass(frozen=True)
class Asked:
    """A pause of theirs the caller is asked (the module's docstring): `line`, what is said;
    `answer`, the caller's words to the value their agent resumes with; `target`, the pause's
    id when several wait, else None; `after_stop`, the team's value for the caller's next words
    after a stop said alone, if they gave one (`PauseVoice.after_stop`)."""

    line: str
    answer: Callable[[str], object]
    target: str | None = None
    after_stop: Callable[[str], object] | None = None

    async def resume(self, words: str, *, after_stop: bool = False) -> Any:
        """LangGraph's `Command` that resumes the pause with the caller's `words`, the team's
        `answer`, or its `after_stop` when `after_stop` says so, worked out off the loop (the
        module's docstring); raises what it raises, and ValueError for an `after_stop` the team
        did not give."""
        hook = self.after_stop if after_stop else self.answer
        if hook is None:
            raise ValueError("the team gave no after_stop for this pause")
        value: object = words
        if hook is not _as_heard:
            value = await asyncio.to_thread(hook, words)
            if inspect.isawaitable(value):
                value = await value
        types = importlib.import_module("langgraph.types")
        return types.Command(resume=value if self.target is None else {self.target: value})


def _question(value: object) -> str | None:
    """The text of a pause said as it is, if it is one."""
    if isinstance(value, Mapping):
        value = value.get("question")
    return value if isinstance(value, str) and value.strip() else None


def _voiced(value: object, on_pause: OnPause | None, context: PauseContext) -> PauseVoice | None:
    """The team's way to say the pause `value`, if it gives one."""
    if on_pause is None:
        return None
    try:
        voice = on_pause(value, context)
    except Exception as error:  # the team's hook: it then gives no voice
        log.warning("team_agent_on_pause_failed", error_type=type(error).__name__)
        return None
    if not isinstance(voice, PauseVoice) or not callable(voice.answer):
        return None
    return voice if isinstance(voice.line, str) and voice.line.strip() else None


def asked_of(
    interrupts: Sequence[object], on_pause: OnPause | None, context: PauseContext
) -> Asked | None:
    """The pause the caller is asked, of the run's pending `interrupts` (LangGraph's
    `Interrupt`s, in order), the team's `on_pause` shown the run's `context`; None when there is
    no way to say it (the module's docstring)."""
    if not interrupts:
        return None
    first = interrupts[0]
    target = getattr(first, "id", None) if len(interrupts) > 1 else None
    target = target if isinstance(target, str) else None
    value = getattr(first, "value", None)
    voice = _voiced(value, on_pause, context)
    if voice is not None:
        return Asked(
            line=voice.line, answer=voice.answer, target=target, after_stop=voice.after_stop
        )
    text = _question(value)
    return None if text is None else Asked(line=text, answer=_as_heard, target=target)
