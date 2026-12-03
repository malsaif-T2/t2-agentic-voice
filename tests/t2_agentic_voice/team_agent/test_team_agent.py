"""`TeamAgent` (adapters/team_agent.py, D-150 to D-154): made, it checks that LangGraph is
installed and new enough, refuses what it cannot copy onto our saver (a hosted agent) and a graph
with no messages that gives no `inputs`, speaks "steps", or speaks "final" with no `answer`; it
refuses an unknown `speak`, `speak_nodes` with anything but streaming, `answer` with anything but
"final", a hook that is no function, an async `answer` or `on_progress`, and `writes` that is not
a list of names, each in one line; `answer` alone makes it speak "final"; its speaking steps
default to `model` for a `create_agent` agent and to every step otherwise; the talker reads its
`timeout_s`; importing the library imports no LangGraph; and a `TextCall` of a `VoiceAgent` with
it as its brain says their agent's answer, and its question, which the caller's next words
answer."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from importlib import metadata
from pathlib import Path
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.pregel.remote import RemoteGraph
from langgraph.types import interrupt
from t2_agentic_voice import (
    ConfigurationError,
    Language,
    PauseVoice,
    TeamAgent,
    TeamTurn,
    VoiceAgent,
)
from t2_agentic_voice.adapters.langgraph_stream import SpeakMode
from t2_agentic_voice.evals import TextCall

from tests.isolation import child_shell
from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
    fake_graph,
)
from tests.t2_agentic_voice.team_agent.langgraph_support import Turns, line_graph

ROOT = Path(__file__).resolve().parents[3]


def _graph() -> Any:
    return fake_graph(FakeAgent(["Hello."]))


def _turns(state: Turns) -> dict[str, list[str]]:
    return {"turns": ["answered"]}


@pytest.mark.parametrize(
    ("found", "message"),
    [
        ("1.2.9", "TeamAgent needs langgraph 1.2.16 or newer; you have 1.2.9"),
        ("0.6.4", "TeamAgent needs langgraph 1.2.16 or newer; you have 0.6.4"),
        (None, "TeamAgent needs langgraph 1.2.16 or newer; it is not installed"),
    ],
)
def test_an_old_or_missing_langgraph_is_refused_in_one_line(
    monkeypatch: pytest.MonkeyPatch, found: str | None, message: str
) -> None:
    def version(name: str) -> str:
        assert name == "langgraph"
        if found is None:
            raise metadata.PackageNotFoundError(name)
        return found

    monkeypatch.setattr(metadata, "version", version)
    with pytest.raises(ConfigurationError) as refused:
        TeamAgent(_graph())
    assert str(refused.value) == message


@pytest.mark.parametrize("found", ["1.2.16", "1.2.22", "1.10.0", "2.0.0rc1"])
def test_langgraph_at_the_floor_or_newer_is_taken(
    monkeypatch: pytest.MonkeyPatch, found: str
) -> None:
    monkeypatch.setattr(metadata, "version", lambda name: found)
    assert TeamAgent(_graph()).timeout_s == 90.0


def test_a_hosted_agent_or_any_other_object_is_refused() -> None:
    hosted = RemoteGraph("agent", url="http://127.0.0.1:9")

    class CopiesBadly:
        def copy(self, update: dict[str, Any]) -> object:
            return object()

    for each in (hosted, object(), CopiesBadly()):
        with pytest.raises(ConfigurationError, match=r"hosted agent \(RemoteGraph\)"):
            TeamAgent(each)


def test_a_graph_with_no_messages_needs_inputs_and_speaks_its_stream() -> None:
    graph = line_graph(("answer", _turns))
    with pytest.raises(ConfigurationError, match="needs TeamAgent"):
        TeamAgent(graph)
    with pytest.raises(ConfigurationError, match="needs TeamAgent"):
        TeamAgent(graph, speak="final", inputs=lambda turn: {"turns": [turn.words]})
    TeamAgent(graph, inputs=lambda turn: {"turns": [turn.words]})


def test_what_it_speaks_and_waits_is_checked() -> None:
    with pytest.raises(ConfigurationError, match='"stream" or "final"'):
        TeamAgent(_graph(), speak="all")  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError, match="timeout_s"):
        TeamAgent(_graph(), timeout_s=0)


def test_the_speaking_steps_default_to_model_for_create_agent_else_every_step() -> None:
    def on_pause(value: object) -> PauseVoice:
        return PauseVoice(line="Approve?", answer=lambda words: words)

    agent = TeamAgent(_graph(), on_pause=on_pause, timeout_s=30.0)
    assert agent._plan.speak_nodes == frozenset({"model"})
    assert agent.on_pause is on_pause and agent.timeout_s == 30.0
    named = TeamAgent(_graph(), speak_nodes=["model", "draft"])
    assert named._plan.speak_nodes == frozenset({"model", "draft"})
    every = TeamAgent(line_graph(("answer", _turns)), inputs=lambda turn: {"turns": []})
    assert every._plan.speak_nodes is None and not every._plan.messages


def _messages_graph() -> Any:
    """A hand-built graph with `messages` and no `model` step."""
    builder: Any = StateGraph(MessagesState)
    builder.add_node("answer", lambda state: {"messages": [AIMessage(content="Done.")]})
    builder.add_edge(START, "answer")
    builder.add_edge("answer", END)
    return builder.compile()


def _shaped(turn: TeamTurn) -> dict[str, list[str]]:
    return {"turns": [turn.words]}


def _answer(values: Mapping[str, object]) -> str | None:
    return None


async def _async_answer(values: Mapping[str, object]) -> str | None:
    return None


def test_how_it_speaks_is_checked_in_one_line() -> None:
    graph, plain = _messages_graph(), line_graph(("answer", _turns))
    refused: list[tuple[str, Callable[[], object]]] = [
        ('"steps", "stream" or "final"', lambda: TeamAgent(graph, speak="all")),  # type: ignore[arg-type]
        ("speak_nodes", lambda: TeamAgent(graph, speak="steps", speak_nodes=["answer"])),
        ("speak_nodes", lambda: TeamAgent(graph, speak="final", speak_nodes=["answer"])),
        ("speak_nodes", lambda: TeamAgent(graph, answer=_answer, speak_nodes=["answer"])),
        ('goes with speak="final"', lambda: TeamAgent(graph, speak="stream", answer=_answer)),
        ('goes with speak="final"', lambda: TeamAgent(graph, speak="steps", answer=_answer)),
        ("inputs=...", lambda: TeamAgent(plain, answer=_answer)),
        ("step by step", lambda: TeamAgent(plain, speak="steps", inputs=_shaped)),
        ("answer=...", lambda: TeamAgent(plain, speak="final", inputs=_shaped)),
    ]
    for match, build in refused:
        with pytest.raises(ConfigurationError, match=re.escape(match)) as error:
            build()
        assert len(str(error.value).splitlines()) == 1
    speaks: tuple[SpeakMode, ...] = ("steps", "stream", "final")
    for speak in speaks:
        assert TeamAgent(graph, speak=speak)._plan.speak == speak
    assert TeamAgent(graph, answer=_answer)._plan.speak == "final"
    assert TeamAgent(plain, answer=_answer, inputs=_shaped)._plan.speak == "final"
    assert TeamAgent(plain, inputs=_shaped)._plan.speak == "stream"


def test_every_hook_is_a_function_and_answer_and_on_progress_plain_ones() -> None:
    graph = _graph()
    for name in ("answer", "inputs", "on_pause", "on_progress", "on_start", "on_end"):
        with pytest.raises(ConfigurationError, match=f"TeamAgent's {name} is a function"):
            TeamAgent(graph, **{name: "not a function"})  # type: ignore[arg-type]

    async def progress(event: object, turn: object) -> str | None:
        return None

    class Later:
        async def __call__(self, event: object, turn: object) -> str | None:
            return None

    hooks: tuple[tuple[str, Any], ...] = (
        ("answer", _async_answer),
        ("on_progress", progress),
        ("on_progress", Later()),
    )
    for name, hook in hooks:
        with pytest.raises(ConfigurationError, match=f"TeamAgent's {name} is a plain function"):
            TeamAgent(graph, speak="final", **{name: hook})


@pytest.mark.parametrize("writes", ["send_email", ["send_email", ""], ["send_email", 3], [" "], 7])
def test_writes_that_are_not_a_list_of_names_are_refused(writes: Any) -> None:
    with pytest.raises(ConfigurationError) as refused:
        TeamAgent(_graph(), writes=writes)
    assert str(refused.value) == (
        'TeamAgent\'s writes names steps or tools, such as writes=["send_email"]'
    )


def test_named_writes_are_kept_as_names() -> None:
    agent = TeamAgent(_graph(), writes=("send_email", "execute", "send_email"))
    assert agent._plan.writes == frozenset({"send_email", "execute"})
    assert TeamAgent(_graph())._plan.writes == frozenset()


_CHILD = """
import json, sys
import t2_agentic_voice
from t2_agentic_voice import TeamAgent
loaded = sorted(m for m in ("langgraph", "langchain", "langchain_core") if m in sys.modules)
print(json.dumps(loaded))
"""


def test_importing_the_library_imports_no_langgraph() -> None:
    done = subprocess.run(
        [sys.executable, "-c", _CHILD],
        cwd=ROOT,
        env=child_shell(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=120,
    )
    assert json.loads(done.stdout) == []


def test_a_text_call_says_their_agents_answer() -> None:
    async def at_once(seconds: float) -> None:
        await asyncio.sleep(0)

    agent = FakeAgent(["Open Settings, then press Reset."], sleep=at_once)
    voice = VoiceAgent(
        name="team",
        languages=[Language.english(greeting="Hello.")],
        brain=TeamAgent(fake_graph(agent)),
    )

    async def scene() -> list[str]:
        async with TextCall(voice, language="en") as call:
            turn = await call.user("How do I reset my password?")
            await call.advance(10.0)
            assert turn.fate == "answered"
            return [clause.text for clause in turn.clauses]

    assert asyncio.run(scene()) == ["Open Settings, then press Reset."]  # whole sentences (D-077)
    assert agent.inputs == (("human:How do I reset my password?",),)


def test_a_text_call_says_their_agents_question_and_the_next_words_answer_it() -> None:
    async def at_once(seconds: float) -> None:
        await asyncio.sleep(0)

    @tool
    async def weather(day: str) -> str:
        """The weather on `day`, in the city the caller names."""
        city = interrupt("Which city?")
        return f"Sunny in {city} on {day}"

    agent = FakeAgent(
        [FakeReply(calls=(FakeCall(name="weather", args={"day": "Friday"}),)), "Sunny there."],
        sleep=at_once,
    )
    voice = VoiceAgent(
        name="team",
        languages=[Language.english(greeting="Hello.")],
        brain=TeamAgent(create_agent(fake_chat_model(agent), tools=[weather])),
    )

    async def scene() -> list[list[str]]:
        heard = []
        async with TextCall(voice, language="en") as call:
            for words in ("What is the weather on Friday?", "Riyadh"):
                turn = await call.user(words)
                await call.advance(10.0)
                assert turn.fate == "answered"
                heard.append([clause.text for clause in turn.clauses])
        return heard

    assert asyncio.run(scene()) == [["Which city?"], ["Sunny there."]]
    assert "tool:Sunny in Riyadh on Friday for=call-0-0" in agent.inputs[-1]
