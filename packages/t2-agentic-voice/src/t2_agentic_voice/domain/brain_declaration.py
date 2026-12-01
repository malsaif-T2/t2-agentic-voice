"""What `VoiceAgent.brain` takes (D-150; domain/ports/brain.py): a `Brain` (an object with a
`for_call`, as `TeamAgent` is) or a `BrainFunction` (an async function that takes a `TeamTurn` and
yields text), read by shape so that the declaration never imports a team's library. A brain is
the whole of the agent's mind: the agent declares no `instructions` and no `tools` beside it,
which live in their agent.
"""

from __future__ import annotations

import inspect
from collections.abc import Mapping

from t2_agentic_voice.domain.ports.brain import Brain, BrainFunction

_WHAT = (
    "brain is a team's agent: a TeamAgent(graph) for a LangGraph agent, or an async function "
    "that takes a TeamTurn and yields the text to say"
)


def a_brain(value: object) -> Brain | BrainFunction | None:
    """`value` as a brain, or None; a ValueError naming what a brain is, for anything else (a
    compiled graph given bare among them: it goes in `TeamAgent`)."""
    if value is None:
        return None
    if callable(getattr(value, "for_call", None)):
        return value  # type: ignore[return-value]  # a Brain, read by shape
    if inspect.isasyncgenfunction(value) or inspect.isasyncgenfunction(
        getattr(value, "__call__", None)  # noqa: B004  # an object whose call is one
    ):
        return value  # type: ignore[return-value]  # a BrainFunction
    if callable(getattr(value, "astream", None)):
        raise ValueError(f"{_WHAT}; a compiled graph goes in TeamAgent(graph)")
    raise ValueError(_WHAT)


def brain_alone(brain: object, fields: Mapping[str, object]) -> None:
    """A ValueError when `brain` is given beside the talker's own `instructions` or `tools`
    (`fields`, the declaration's values so far)."""
    if brain is None:
        return
    if fields.get("instructions") is not None or fields.get("tools"):
        raise ValueError(
            "an agent with a brain declares no instructions and no tools: their prompt and their "
            "tools live in their agent"
        )
