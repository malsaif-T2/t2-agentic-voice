"""`TeamAgent` refuses, in one line, a graph whose state has `messages` but whose input schema
lacks them, when the team gives no `inputs` (adapters/team_agent.py, D-152): our default input
is `{"messages": [...]}`, and LangGraph's start drops every key its input lacks, so the caller's
words would never reach their agent. With `inputs` it is taken, and its run hears the caller. A
graph whose input takes `messages`, and one whose input schema cannot be read, are taken without
`inputs`, as before. On R9 (`narrow_graph`), agents-from-scratch's and data-enrichment's
shape."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Final

import pytest
from t2_agentic_voice import ConfigurationError, TeamAgent, TeamTurn

from tests.t2_agentic_voice.team_agent.langgraph_support import collect, opened, said, turn
from tests.t2_agentic_voice.team_agent.write_replicas import Narrow, narrow_graph
from tests.t2_agentic_voice.team_agent.write_support import by_words

REFUSED: Final = (
    'a graph whose input has no "messages" needs TeamAgent(..., inputs=...) to shape its input'
)


def _request(given: TeamTurn) -> dict[str, object]:
    """The test team's `inputs`: the caller's words as R9's request."""
    return {"request": given.words}


def _r9(*, messages_in: bool = False) -> Narrow:
    """R9, whose model says "Hello." to anything."""
    return narrow_graph(by_words({}, "Hello."), messages_in=messages_in)


def test_a_graph_whose_input_lacks_messages_is_refused_without_inputs_in_one_line() -> None:
    with pytest.raises(ConfigurationError) as refused:
        TeamAgent(_r9().graph)
    assert str(refused.value) == REFUSED


def test_with_inputs_it_is_taken_and_its_run_hears_the_caller() -> None:
    r9 = _r9()
    call = opened(r9.graph, inputs=_request)
    assert said(asyncio.run(collect(call, turn("book a table for four")))) == "Hello."
    assert r9.agent.inputs[-1] == ("human:book a table for four",)


def test_a_graph_whose_input_takes_messages_is_taken_without_inputs() -> None:
    TeamAgent(_r9(messages_in=True).graph)


def test_a_graph_whose_input_schema_cannot_be_read_is_taken_without_inputs() -> None:
    unread = _r9().graph.copy(update={"builder": SimpleNamespace()})
    TeamAgent(unread)
