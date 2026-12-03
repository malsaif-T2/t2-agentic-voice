"""A brain made of a function (D-150; domain/ports/brain.py's `BrainFunction`): an async function
that takes a `TeamTurn` and yields the text to say, for a team's agent in any library. It keeps
no memory of the call: each run is the function's text, as it comes (`BrainText`). `as_brain`
gives a team's brain as a `Brain`: an object with `for_call` as it is, a function made one.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import aclosing

from t2_agentic_voice.domain.ports.brain import (
    Brain,
    BrainCall,
    BrainEvent,
    BrainFunction,
    BrainText,
    CallBrain,
    TeamTurn,
)


class _FunctionCall:
    """One call's brain of a `BrainFunction`: each run is the function's text, as it comes."""

    def __init__(self, function: BrainFunction) -> None:
        self._function = function

    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        async with aclosing(self._function(turn)) as pieces:  # type: ignore[type-var]
            async for piece in pieces:
                yield BrainText(text=piece)

    async def aclose(self) -> None:
        return None


class _FunctionBrain:
    """A `BrainFunction` as a `Brain` with no memory of the call."""

    def __init__(self, function: BrainFunction) -> None:
        self._function = function

    def for_call(self, call: BrainCall) -> CallBrain:
        del call  # a function keeps nothing of the call
        return _FunctionCall(self._function)


def function_brain(function: BrainFunction) -> Brain:
    """`function` as a brain (the module's docstring)."""
    return _FunctionBrain(function)


def as_brain(brain: Brain | BrainFunction | None) -> Brain:
    """A team's `brain` as a `Brain` (the module's docstring); ValueError for none."""
    if brain is None:
        raise ValueError("the agent has no brain")
    if callable(getattr(brain, "for_call", None)):
        return brain  # type: ignore[return-value]  # a Brain, read by shape
    return function_brain(brain)  # type: ignore[arg-type]  # a BrainFunction, checked when declared
