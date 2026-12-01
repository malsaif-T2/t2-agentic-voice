"""`VoiceAgent.brain` (D-150; domain/brain_declaration.py): a `Brain` or an async function that
yields text, read by shape; a compiled graph given bare is refused with where it goes; a brain
stands alone, with no instructions and no tools; and an agent with one runs the talker. A refusal
is the declaration's ConfigurationError, with its FIX."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from t2_agentic_voice import Caller, ConfigurationError, Language, TeamTurn, VoiceAgent, tool
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.domain.ports.brain import BrainCall, BrainEvent, CallBrain

ENGLISH = Language.english(greeting="Hello.")


async def echo(turn: TeamTurn) -> AsyncIterator[str]:
    yield f"You said {turn.text}."


class _Call:
    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        del turn
        none: list[BrainEvent] = []  # an empty run
        for event in none:
            yield event

    async def aclose(self) -> None:
        return None


class _Brain:
    def for_call(self, call: BrainCall) -> CallBrain:
        del call
        return _Call()


class _Graph:
    """A stand-in for a compiled LangGraph graph: it streams, but is no brain."""

    def astream(self) -> None:
        return None


@tool(description="Look a thing up.")
async def look_up(thing: str) -> str:
    return thing


def _agent(**fields: object) -> VoiceAgent:
    return VoiceAgent(name="team", languages=[ENGLISH], **fields)  # type: ignore[arg-type]


def test_a_brain_object_and_an_async_function_are_taken_as_they_are() -> None:
    brain = _Brain()
    assert _agent(brain=brain).brain is brain
    assert _agent(brain=echo).brain is echo


def test_an_agent_with_a_brain_talks_and_runs_the_talker() -> None:
    agent = _agent(brain=echo)
    assert agent.talks and not agent.instructed
    settings = VoiceSettings(env="test")
    assert settings.session.mode_for(instructed=agent.talks) == "talker"
    assert not _agent().talks


@pytest.mark.parametrize("given", ["a text", 42, print])
def test_anything_else_is_refused_naming_what_a_brain_is(given: object) -> None:
    with pytest.raises(ConfigurationError, match="brain is a team's agent"):
        _agent(brain=given)


def test_a_bare_graph_is_refused_naming_teamagent() -> None:
    with pytest.raises(ConfigurationError, match=r"goes in TeamAgent\(graph\)"):
        _agent(brain=_Graph())


@pytest.mark.parametrize(
    "beside",
    [{"instructions": "Answer briefly."}, {"tools": [look_up]}],
    ids=["instructions", "tools"],
)
def test_a_brain_stands_alone(beside: dict[str, object]) -> None:
    with pytest.raises(ConfigurationError, match="declares no instructions and no tools"):
        _agent(brain=echo, **beside)


def test_a_team_turn_joins_the_cancelled_turns_words_oldest_first() -> None:
    turn = TeamTurn(
        words="Jeddah please",
        earlier=("A flight to Riyadh", "tomorrow"),
        language="en",
        call_id="call-1",
        caller=Caller(subject="someone"),
    )
    assert turn.text == "A flight to Riyadh tomorrow Jeddah please" and turn.restarted
    alone = turn.model_copy(update={"earlier": ()})
    assert alone.text == "Jeddah please" and not alone.restarted
