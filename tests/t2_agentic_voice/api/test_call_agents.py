"""The agents an app registers beside its runtime's own (api/call_agents.py, D-141): one registry
per runtime, made with it, empty, with no IO, and given by the `server` facade; each agent held
under its own name with its revision and its register, replaced, removed, read back and listed;
each one `put` cannot run refused with its FIX, naming the field or setting and never a value
(GP-19); and `prepare`, which has the agent's phrases at hand on a voice, sends nothing when its
files hold every phrase, makes one set for two callers, prepares the server's own voice named by
its id as the set a call uses, and refuses what it cannot prepare without repeating it."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from t2_agentic_voice import Language, VoiceAgent, VoiceRuntime
from t2_agentic_voice.actions.memory_outbox import MemoryOutbox
from t2_agentic_voice.adapters import phrase_cache, used_tokens
from t2_agentic_voice.api.call_agents import MOST_AGENTS
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.core.settings.session import SessionSettings
from t2_agentic_voice.server import CallAgents

from tests.leaks import holding, shown
from tests.t2_agentic_voice.actions.action_support import Backend, an_action
from tests.t2_agentic_voice.api.agent_support import (
    NAME,
    RUNTIME,
    GatedPhrases,
    choose,
    harness,
    lab,
)
from tests.t2_agentic_voice.api.choice_support import choice_settings
from tests.t2_agentic_voice.api.runtime_support import (
    AGENT,
    FakeIdentity,
    FakePhraseCache,
    FakeUsedTokens,
    joined,
    serving,
)
from tests.t2_agentic_voice.fakes import FakeClock, FakeTextToSpeech

# A name no refusal may repeat: each refused agent is put under it, or holds it.
SEEN = "lab-made-up-secret-name"


def _agents(tmp_path: Path, agent: VoiceAgent = RUNTIME, **settings: Any) -> CallAgents:
    return CallAgents(agent, choice_settings(tmp_path, **settings))


def test_each_runtime_has_one_empty_registry_made_with_it_and_no_io(tmp_path: Path) -> None:
    settings = choice_settings(tmp_path)
    runtime = VoiceRuntime(RUNTIME, settings=settings, identity=FakeIdentity())
    agents = runtime.call_agents
    assert isinstance(agents, CallAgents) and runtime.call_agents is agents
    assert agents.names() == () and agents.get(RUNTIME.name) is None
    other = VoiceRuntime(RUNTIME, settings=settings, identity=FakeIdentity())
    assert other.call_agents is not agents
    assert not settings.storage.var_dir.exists()  # nothing made on disk
    assert MOST_AGENTS == 200


def test_a_put_holds_the_agent_and_the_same_name_again_is_its_next_revision(
    tmp_path: Path,
) -> None:
    agents = _agents(tmp_path)
    first, second = lab(), lab(greeting="Hello again.")
    assert agents.put(first) == 1
    assert agents.get(NAME) is first
    assert agents.put(second, register="msa") == 2
    assert agents.get(NAME) is second and agents.names() == (NAME,)
    held = agents._held[NAME]  # kept with the agent and its revision
    assert (held.revision, held.register) == (2, "msa")
    assert agents.put(lab("lab-other01"), register="saudi") == 1
    assert agents.names() == (NAME, "lab-other01")


def test_a_removed_agent_is_gone_and_a_name_not_held_is_none(tmp_path: Path) -> None:
    agents = _agents(tmp_path)
    agents.put(lab())
    assert agents.remove(NAME) is True
    assert agents.remove(NAME) is False
    assert agents.get(NAME) is None and agents.names() == () and NAME not in agents._held
    assert agents.put(lab()) == 1  # a name new again


def _refused(agents: CallAgents, agent: VoiceAgent) -> ConfigurationError:
    with pytest.raises(ConfigurationError) as refused:
        agents.put(agent)
    assert "FIX:" in refused.value.message
    assert holding(SEEN, shown(refused.value)) == []
    assert holding(agent.name, shown(refused.value)) == []
    assert agent.name not in agents.names()
    return refused.value


def test_each_agent_put_cannot_run_is_refused_by_its_field_with_its_fix(tmp_path: Path) -> None:
    agents = _agents(tmp_path)
    action = an_action(Backend(outbox=MemoryOutbox(), clock=FakeClock()))
    cases: dict[str, VoiceAgent] = {
        "name": lab("a" + "b" * 40),  # 41 characters: no offer's id
        "instructions": VoiceAgent(name=SEEN, languages=[Language.english(greeting="Hi.")]),
        "tools": lab(SEEN, tools=[action], instructions="Made-up: open requests."),
        "languages": lab(SEEN, languages=[Language.saudi_arabic(greeting="هلا.")]),
    }
    narrow = _agents(tmp_path, RUNTIME.model_copy(update={"languages": RUNTIME.languages[2:]}))
    for field, agent in cases.items():
        put_on = narrow if field == "languages" else agents
        assert _refused(put_on, agent).details == {"field": field}, field
    assert _refused(agents, lab(RUNTIME.name)).details == {"field": "name"}  # the runtime's own
    with pytest.raises(ConfigurationError) as najdi:
        agents.put(lab(SEEN), register="najdi")  # type: ignore[arg-type]
    assert najdi.value.details == {"field": "register"} and "najdi" not in najdi.value.message
    assert SEEN not in agents.names()


def test_a_runtime_that_cannot_serve_a_chosen_agent_refuses_every_put(tmp_path: Path) -> None:
    off = _agents(tmp_path, on=False)
    assert _refused(off, lab(SEEN)).details == {"setting": "T2V_SERVER__CALL_CHOICES"}
    echo = _agents(tmp_path, AGENT)  # the runtime's own agent runs the echo
    assert _refused(echo, lab(SEEN)).details == {"setting": "T2V_SESSION__MODE"}
    held = _agents(tmp_path, session=SessionSettings(mode="echo"))
    assert _refused(held, lab(SEEN)).details == {"setting": "T2V_SESSION__MODE"}


def test_the_201st_agent_is_refused_and_a_replace_at_the_most_is_taken(tmp_path: Path) -> None:
    agents = _agents(tmp_path)
    for n in range(MOST_AGENTS):
        agents.put(lab(f"lab-{n:03d}"))
    assert _refused(agents, lab(SEEN)).details == {"field": "agents"}
    assert agents.put(lab("lab-000", greeting="Hello again.")) == 2  # a replace is no new one
    assert len(agents.names()) == MOST_AGENTS


@pytest.mark.usefixtures("patched_stores")
def test_prepare_refuses_a_name_not_held_a_voice_not_offered_and_a_runtime_not_running(
    tmp_path: Path,
) -> None:
    rig = harness(tmp_path)
    agents = rig.runtime.call_agents
    agents.put(lab())

    async def refused(name: str, voice: str | None) -> ConfigurationError:
        with pytest.raises(ConfigurationError) as error:
            await agents.prepare(name, voice=voice)
        assert holding("lab-zz9unknown", shown(error.value)) == []
        assert holding("klingon", shown(error.value)) == [] and "FIX:" in error.value.message
        return error.value

    async def scene() -> None:
        assert (await refused(NAME, None)).details == {"field": "runtime"}  # not started
        async with serving(rig.app()):
            assert (await refused("lab-zz9unknown", None)).details == {"field": "name"}
            assert (await refused(NAME, "klingon")).details == {"field": "voice"}
        assert (await refused(NAME, None)).details == {"field": "runtime"}  # stopped

    asyncio.run(scene())


def test_prepare_sends_nothing_when_its_files_hold_every_phrase(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real phrase cache, on the fakes' voice: the runtime's start makes the presets'
    notices; a new agent's first prepare makes its greeting alone; the same texts put again,
    a new revision, come from their files."""
    monkeypatch.setattr(used_tokens, "SqliteUsedTokens", FakeUsedTokens)
    tts = FakeTextToSpeech()
    rig = harness(tmp_path, tts=tts)
    agents = rig.runtime.call_agents

    async def scene() -> None:
        async with serving(rig.app()):
            started = len(tts.calls)
            agents.put(lab())
            assert await agents.prepare(NAME) == 1  # its greeting; every notice from its file
            assert len(tts.calls) == started + 1
            assert await agents.prepare(NAME) == 0  # at hand
            assert agents.put(lab()) == 2
            assert await agents.prepare(NAME) == 0  # a new revision, every phrase in its file
            assert len(tts.calls) == started + 1

    asyncio.run(scene())
    assert (tmp_path / "var" / RUNTIME.name / "phrases").is_dir()
    assert not (tmp_path / "var" / NAME).exists()  # a chosen agent keeps no folder of its own


@pytest.mark.usefixtures("patched_stores")
def test_a_second_caller_waits_on_the_first_and_the_servers_voice_by_its_id_is_the_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(phrase_cache, "PhraseCache", GatedPhrases)
    GatedPhrases.release, GatedPhrases.agents = None, []  # the runtime's start at once
    rig = harness(tmp_path)
    agents = rig.runtime.call_agents
    agents.put(lab())

    async def scene() -> None:
        async with serving(rig.app()) as http:
            GatedPhrases.agents.clear()  # the runtime's own, at its start
            release = asyncio.Event()
            GatedPhrases.release = release
            first = asyncio.create_task(agents.prepare(NAME, voice="orpheus"))
            second = asyncio.create_task(agents.prepare(NAME))
            await asyncio.sleep(0.05)
            assert not first.done() and not second.done()
            release.set()
            assert list(await asyncio.gather(first, second)) == [0, 0]
            assert GatedPhrases.agents == [NAME]  # one set for both, the server's own voice
            prepared = FakePhraseCache.built[-1]
            call_id, secret = await joined(http)
            assert (await choose(http, call_id, secret, agent=NAME)).status_code == 204
            assert rig.built[-1]["chosen"](call_id).phrases is prepared  # the set the call uses
            assert GatedPhrases.agents == [NAME]

    asyncio.run(scene())
