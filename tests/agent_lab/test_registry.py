"""The saved agents kept in step with the runtime's call agents (agent_lab/registry.py), on the
fake registry (fakes.py): every saved agent that builds is put at start with its register, and
one that does not, or a row that does not read, is not, the first kept as needing a fix at its
field; a save replaces the agent and prepares it in the background on its default voice, or the
server's own when that voice is no longer offered; a delete removes it; one prepare task an
agent's revision and voice, a failure logged by its kind alone; and every task ended as the
registry closes."""

from __future__ import annotations

import asyncio
import logging

import pytest
from agent_lab.definition_format import upgraded
from agent_lab.registry import NOT_PUT, Registry
from agent_lab.starter import STARTER
from agent_lab.store import StoredAgent
from t2_agentic_voice import Language, ProviderError, VoiceAgent

from tests.agent_lab.drafts import base, example_draft
from tests.agent_lab.fakes import FakeCallAgents
from tests.leaks import shown

SAVED_AT = "2026-11-23T10:00:00+00:00"


def _stored(agent_id: str, revision: int = 1, **fields: object) -> StoredAgent:
    return StoredAgent(agent_id, revision, SAVED_AT, "saved", upgraded(base(**fields)))


def test_every_saved_agent_that_builds_is_put_at_start() -> None:
    agents = FakeCallAgents(STARTER)
    registry = Registry(agents)
    msa = _stored("lab-msa00000", languages=["ar"], greetings={"ar": "مرحبًا."})
    english = _stored("lab-english0", 3, languages=["en"], greetings={"en": "Hi."})
    refused = StoredAgent("lab-UPPER000", 1, SAVED_AT, "saved", upgraded(example_draft("clinic")))
    unread = StoredAgent("lab-notjson0", 1, SAVED_AT, "needs_fix")
    newer = StoredAgent("lab-format02", 1, SAVED_AT, "newer")
    asyncio.run(registry.start([_stored("lab-saudi000"), msa, english, refused, unread, newer]))
    assert agents.names() == ("lab-saudi000", "lab-msa00000", "lab-english0")
    assert [agents.register(name) for name in agents.names()] == ["saudi", "msa", None]
    english_agent = agents.get("lab-english0")
    assert english_agent is not None and english_agent.version == "r3"
    assert all(registry.registered(name) for name in agents.names())
    assert not registry.registered("lab-UPPER000") and not registry.registered("lab-notjson0")
    (fault,) = registry.fault("lab-UPPER000")
    assert (fault.path, fault.message) == ("", NOT_PUT)
    assert registry.fault("lab-saudi000") == () and registry.fault("lab-notjson0") == ()
    assert agents.prepared == []  # nothing prepared at start


def test_a_save_replaces_the_agent_and_prepares_it_in_the_background() -> None:
    agents = FakeCallAgents(STARTER)

    async def scene() -> None:
        registry = Registry(agents)
        await registry.start([_stored("lab-agent000")])
        agents.holding = asyncio.Event()
        await registry.saved(_stored("lab-agent000", 2, voice="orpheus-f"))
        held = agents.get("lab-agent000")
        assert held is not None and held.version == "r2" and agents.revision("lab-agent000") == 2
        await asyncio.sleep(0)
        assert agents.prepared == [("lab-agent000", "orpheus-f")]  # waiting, never awaited
        await registry.saved(_stored("lab-agent000", 3, voice="retired-voice"))
        await asyncio.sleep(0)
        assert agents.prepared[-1] == ("lab-agent000", None)  # no longer offered: the server's
        agents.holding.set()
        await registry.aclose()

    asyncio.run(scene())


def test_a_delete_removes_it_and_its_fault() -> None:
    agents = FakeCallAgents(STARTER)
    registry = Registry(agents)
    clinic = upgraded(example_draft("clinic"))

    async def scene() -> None:
        await registry.start(
            [_stored("lab-agent000"), StoredAgent("lab-UPPER000", 1, SAVED_AT, "saved", clinic)]
        )
        await registry.removed("lab-agent000")
        await registry.removed("lab-UPPER000")
        await registry.removed("lab-nosuch00")

    asyncio.run(scene())
    assert agents.names() == () and not registry.registered("lab-agent000")
    assert registry.fault("lab-UPPER000") == ()


def test_a_put_the_library_refuses_is_kept_at_its_field() -> None:
    english = VoiceAgent(
        name=STARTER.name, languages=[Language.english(greeting="Hi.")], instructions="Say hi."
    )
    agents = FakeCallAgents(english)
    registry = Registry(agents)
    asyncio.run(
        registry.start(
            [
                _stored("lab-agent000"),
                _stored("lab-english0", languages=["en"], greetings={"en": "Hi."}),
            ]
        )
    )
    assert agents.names() == ("lab-english0",)
    assert [p.path for p in registry.fault("lab-agent000")] == ["languages"]
    off = Registry(FakeCallAgents(STARTER, call_choices=False))
    asyncio.run(off.start([_stored("lab-agent000")]))
    assert [p.path for p in off.fault("lab-agent000")] == [""]  # a server setting, not a field


def test_one_prepare_task_an_agents_revision_and_voice() -> None:
    agents = FakeCallAgents(STARTER)

    async def scene() -> None:
        registry = Registry(agents)
        await registry.start([_stored("lab-agent000")])
        agents.holding = asyncio.Event()
        first = registry.prepare("lab-agent000", "orpheus")
        assert registry.prepare("lab-agent000", "orpheus") is first
        other = registry.prepare("lab-agent000", None)
        assert other is not first
        agents.holding.set()
        assert await first == 0 and await other == 0
        again = registry.prepare("lab-agent000", "orpheus")
        assert again is not first and await again == 0  # the first done: a new one
        await registry.aclose()
        orpheus, own = ("lab-agent000", "orpheus"), ("lab-agent000", None)
        assert agents.prepared == [orpheus, own, orpheus]

    asyncio.run(scene())


def test_a_prepare_that_fails_is_logged_by_its_kind_alone(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    agents = FakeCallAgents(STARTER)
    agents.failing = True

    async def scene() -> None:
        registry = Registry(agents)
        await registry.saved(_stored("lab-agent000"))  # its background prepare fails, unread
        task = registry.prepare("lab-agent000", "orpheus")
        with pytest.raises(ProviderError):
            await task
        await asyncio.sleep(0)
        await registry.aclose()

    asyncio.run(scene())
    logged = shown(caplog=caplog)["log records"]
    assert "agent_not_prepared" in logged and "server_error" in logged


def test_closing_ends_every_task_still_running() -> None:
    agents = FakeCallAgents(STARTER)

    async def scene() -> None:
        registry = Registry(agents)
        agents.holding = asyncio.Event()
        await registry.saved(_stored("lab-agent000"))
        task = registry.prepare("lab-agent000", "orpheus")
        await asyncio.sleep(0)
        await registry.aclose()
        assert task.cancelled()

    asyncio.run(scene())
