"""The calls of agents a page chose (api/choice_calls.py, voice/call_setup_of.py, D-141): two
pending calls of two agents each get their own agent's `CallSetup`, greeting and tools; a put
after a choice leaves that call's agent as chosen, the next call's the new one; a chosen agent's
call on a runtime whose own agent has actions has no action jobs; a caller's pick of English
stays English with a chosen agent that speaks it, and is the chosen agent's first language
otherwise; and the providers and phrases kept for chosen agents are dropped by name on a put and
a removal, and stay within their bounds."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
from t2_agentic_voice.actions.memory_outbox import MemoryOutbox
from t2_agentic_voice.actions.tools import tool
from t2_agentic_voice.agent.talker import ChatTalker
from t2_agentic_voice.api import agent_phrases, choice_calls
from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.domain.declaration import Language

from tests.t2_agentic_voice.actions.action_support import Backend, an_action
from tests.t2_agentic_voice.api.agent_support import (
    NAME,
    OTHER,
    choose,
    harness,
    lab,
    setup_of,
)
from tests.t2_agentic_voice.api.runtime_support import Harness, joined, offered, serving
from tests.t2_agentic_voice.api.test_runtime_actions import _agent as acting_agent
from tests.t2_agentic_voice.fakes import FakeClock

pytestmark = pytest.mark.usefixtures("patched_stores")

CALLER = Caller(subject="caller-1")


@tool(description="Look up a made-up fraction.")
def fraction(name: str) -> dict[str, str]:
    return {"fraction": name}


@tool(description="Ask a made-up quiz question.")
def question(level: int) -> dict[str, int]:
    return {"level": level}


async def _chosen_call(http: httpx.AsyncClient, **ids: object) -> str:
    """A joined call that chose `ids`, offered; its ID."""
    call_id, secret = await joined(http, language="en")
    assert (await choose(http, call_id, secret, **ids)).status_code == 204
    assert (await offered(http, call_id, secret)).status_code == 200
    return call_id


def _language(rig: Harness, call_id: str) -> Language:
    """The language the join resolved for the call against the runtime's own agent."""
    return rig.calls.offers[call_id][3]


def test_two_calls_of_two_agents_each_get_their_own_setup_greeting_and_tools(
    tmp_path: Path,
) -> None:
    rig = harness(tmp_path)
    tutor = lab(greeting="Hi, the tutor here.", tools=[fraction])
    host = lab(OTHER, greeting="Hi, the quiz host here.", tools=[question])
    rig.runtime.call_agents.put(tutor)
    rig.runtime.call_agents.put(host, register="msa")

    async def scene() -> None:
        async with serving(rig.app()) as http:
            first = await _chosen_call(http, agent=NAME)
            second = await _chosen_call(http, agent=OTHER, voice="bayan")
            one = setup_of(rig, first, _language(rig, first), CALLER)
            two = setup_of(rig, second, _language(rig, second), CALLER)
            assert (one.agent, two.agent) == (tutor, host)
            assert one.language.greeting == "Hi, the tutor here."
            assert two.language.greeting == "Hi, the quiz host here."
            mine, theirs = one.talker, two.talker
            assert isinstance(mine, ChatTalker) and isinstance(theirs, ChatTalker)
            assert (mine.agent, theirs.agent) == (tutor, host)
            names = [{each.name for each in t.runner.tools} for t in (mine, theirs)]
            assert "fraction" in names[0] and "question" not in names[0]
            assert "question" in names[1] and "fraction" not in names[1]
            assert one.settings.words.fixed_register is None  # put with none: the runtime's
            assert two.settings.words.fixed_register == "msa"
            assert two.settings.tts.provider == "telnyx" and one.settings is rig.settings
            ran = rig.runtime.call_choice(second)
            assert ran is not None and ran.agent == OTHER

    asyncio.run(scene())
    assert rig.settings.words.fixed_register is None  # the runtime's own untouched


def test_a_put_after_the_choice_leaves_that_call_as_chosen(tmp_path: Path) -> None:
    rig = harness(tmp_path)
    agents = rig.runtime.call_agents
    agents.put(lab(greeting="Hi, before."))

    async def scene() -> None:
        async with serving(rig.app()) as http:
            call_id, secret = await joined(http, language="en")
            assert (await choose(http, call_id, secret, agent=NAME)).status_code == 204
            assert agents.put(lab(greeting="Hi, after.")) == 2  # between the choice and the offer
            assert (await offered(http, call_id, secret)).status_code == 200
            before = setup_of(rig, call_id, _language(rig, call_id), CALLER)
            assert before.language.greeting == "Hi, before."
            later = await _chosen_call(http, agent=NAME)
            after = setup_of(rig, later, _language(rig, later), CALLER)
            assert after.language.greeting == "Hi, after."
            removed, secret = await joined(http, language="en")
            assert (await choose(http, removed, secret, agent=NAME)).status_code == 204
            assert agents.remove(NAME)  # a removal after the choice, as an edit
            assert (await offered(http, removed, secret)).status_code == 200
            gone = setup_of(rig, removed, _language(rig, removed), CALLER)
            assert gone.language.greeting == "Hi, after."

    asyncio.run(scene())


def test_a_chosen_agents_call_has_no_action_jobs_on_a_runtime_whose_agent_has_actions(
    tmp_path: Path,
) -> None:
    acting = acting_agent(an_action(Backend(outbox=MemoryOutbox(), clock=FakeClock())))
    rig = harness(tmp_path, agent=acting)
    rig.runtime.call_agents.put(lab())

    async def scene() -> None:
        async with serving(rig.app()) as http:
            assert rig.built[-1]["action_jobs"] is not None  # the runtime's own calls have them
            call_id = await _chosen_call(http, agent=NAME)
            setup = setup_of(rig, call_id, _language(rig, call_id), CALLER)
            assert setup.action_jobs is None and setup.agent.name == NAME
            talker = setup.talker
            assert isinstance(talker, ChatTalker) and talker.actions is None
            own, secret = await joined(http, language="en")
            assert (await offered(http, own, secret)).status_code == 200
            assert setup_of(rig, own, _language(rig, own), CALLER).action_jobs is not None

    asyncio.run(scene())


def test_an_english_pick_stays_english_with_an_agent_that_speaks_it_else_its_first(
    tmp_path: Path,
) -> None:
    rig = harness(tmp_path)
    both = lab(
        languages=[
            Language.saudi_arabic(greeting="هلا، المعلم معك."),
            Language.english(greeting="Hi, the tutor here."),
        ]
    )
    saudi = lab(OTHER, languages=[Language.saudi_arabic(greeting="هلا، مقدم المسابقة معك.")])
    rig.runtime.call_agents.put(both)
    rig.runtime.call_agents.put(saudi)

    async def scene() -> None:
        async with serving(rig.app()) as http:
            first = await _chosen_call(http, agent=NAME)
            assert _language(rig, first).tag == "en"  # the join's, the runtime agent's
            kept = setup_of(rig, first, _language(rig, first), CALLER)
            assert (kept.language.tag, kept.language.greeting) == ("en", "Hi, the tutor here.")
            assert isinstance(kept.talker, ChatTalker) and kept.talker.call.language == "en"
            second = await _chosen_call(http, agent=OTHER)
            moved = setup_of(rig, second, _language(rig, second), CALLER)
            assert moved.language.tag == "ar-SA"  # its first: it speaks no English
            assert moved.language.greeting == "هلا، مقدم المسابقة معك."

    asyncio.run(scene())


def test_the_caches_drop_a_names_entries_on_put_and_remove_and_keep_their_bounds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(choice_calls, "MOST_BUILT", 2)  # 64 in a runtime
    monkeypatch.setattr(agent_phrases, "MOST_PREPARED", 2)  # 24 in a runtime
    rig = harness(tmp_path)
    agents = rig.runtime.call_agents
    names = [NAME, OTHER, "lab-third01"]
    for name in names:
        agents.put(lab(name))

    async def scene() -> None:
        async with serving(rig.app()) as http:
            choices = rig.runtime._choices
            assert choices is not None
            for name in names[:2]:
                rig.built[-1]["chosen"](await _chosen_call(http, agent=name))
            held = {key[0].agent.name for key in choices._built_agents}
            assert held == {NAME, OTHER} and len(choices._phrases) == 2
            agents.put(lab(NAME, greeting="Hi, edited."))  # a put drops that name's
            assert {key[0].agent.name for key in choices._built_agents} == {OTHER}
            assert {key[0].agent.name for key in choices._phrases._sets} == {OTHER}
            agents.remove(OTHER)  # a removal too
            assert not choices._built_agents and len(choices._phrases) == 0
            agents.put(lab(OTHER))
            for name in names:
                rig.built[-1]["chosen"](await _chosen_call(http, agent=name))
                assert len(choices._built_agents) <= 2 and len(choices._phrases) <= 2
            kept = [key[0].agent.name for key in choices._built_agents]
            assert kept == names[1:]  # the least recently taken dropped

    asyncio.run(scene())
