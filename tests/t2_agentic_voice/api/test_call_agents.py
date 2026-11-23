"""The agents an app registers beside its runtime's own (api/call_agents.py, D-141): one registry
per runtime, made with it, empty, with no IO, and given by the `server` facade; each agent held
under its own name with its revision and its register, replaced, removed, read back and listed;
and `prepare`, which sends nothing and refuses a name not held without repeating it."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from t2_agentic_voice import Language, VoiceAgent, VoiceRuntime
from t2_agentic_voice.api.call_agents import MOST_AGENTS
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.server import CallAgents

from tests.t2_agentic_voice.api.runtime_support import AGENT, FakeIdentity, dev_settings

NAME = "lab-k3m9x2pq"


def _agent(name: str = NAME, greeting: str = "Hi, how can I help?") -> VoiceAgent:
    return VoiceAgent(
        name=name, languages=[Language.english(greeting=greeting)], instructions="Be brief."
    )


def _agents(tmp_path: Path) -> CallAgents:
    return CallAgents(AGENT, dev_settings(tmp_path))


def test_each_runtime_has_one_empty_registry_made_with_it_and_no_io(tmp_path: Path) -> None:
    settings = dev_settings(tmp_path)
    runtime = VoiceRuntime(AGENT, settings=settings, identity=FakeIdentity())
    agents = runtime.call_agents
    assert isinstance(agents, CallAgents) and runtime.call_agents is agents
    assert agents.names() == () and agents.get(AGENT.name) is None
    other = VoiceRuntime(AGENT, settings=settings, identity=FakeIdentity())
    assert other.call_agents is not agents
    assert not settings.storage.var_dir.exists()  # nothing made on disk
    assert MOST_AGENTS == 200


def test_a_put_holds_the_agent_and_the_same_name_again_is_its_next_revision(
    tmp_path: Path,
) -> None:
    agents = _agents(tmp_path)
    first, second = _agent(), _agent(greeting="Hello again.")
    assert agents.put(first) == 1
    assert agents.get(NAME) is first
    assert agents.put(second, register="msa") == 2
    assert agents.get(NAME) is second and agents.names() == (NAME,)
    assert agents._held[NAME].register == "msa"  # kept with the agent and its revision
    assert agents.put(_agent("lab-other01"), register="saudi") == 1
    assert agents.names() == (NAME, "lab-other01")


def test_a_removed_agent_is_gone_and_a_name_not_held_is_none(tmp_path: Path) -> None:
    agents = _agents(tmp_path)
    agents.put(_agent())
    assert agents.remove(NAME) is True
    assert agents.remove(NAME) is False
    assert agents.get(NAME) is None and agents.names() == ()
    assert agents.put(_agent()) == 1  # a name new again


def test_prepare_sends_nothing_and_refuses_a_name_not_held_without_naming_it(
    tmp_path: Path,
) -> None:
    agents = _agents(tmp_path)
    agents.put(_agent())
    assert asyncio.run(agents.prepare(NAME)) == 0
    assert asyncio.run(agents.prepare(NAME, voice="orpheus")) == 0
    with pytest.raises(ConfigurationError) as refused:
        asyncio.run(agents.prepare("lab-zz9unknown"))
    assert refused.value.details == {"field": "name"}
    assert "lab-zz9unknown" not in refused.value.message and "FIX:" in refused.value.message
