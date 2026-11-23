"""What the tests of the agents an app registers share (api/call_agents.py, api/agent_phrases.py,
api/choice_calls.py; D-141): a runtime agent that runs the talker in Saudi Arabic, MSA and
English, the agents put beside it, a runtime of them on the fakes with the call choices on, a
phrase cache whose declaring waits until the test lets it go, and the `CallSetup` voice builds a
call on, from what the runtime handed its calls."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, ClassVar

import httpx
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.identity import Caller, Consent
from t2_agentic_voice.domain.declaration import Language, VoiceAgent
from t2_agentic_voice.voice.call_setup_of import call_setup_of
from t2_agentic_voice.voice.calls import VoiceCalls
from t2_agentic_voice.voice.session.io import CallSetup

from tests.t2_agentic_voice.api.choice_support import OPTIONS, Built, FakeChat, choice_settings
from tests.t2_agentic_voice.api.runtime_support import FakePhraseCache, Harness, post

NAME = "lab-k3m9x2pq"
OTHER = "lab-z7w2r8tn"
RUNTIME = VoiceAgent(
    name="lab",
    languages=[
        Language.saudi_arabic(greeting="هلا بك في المختبر."),
        Language.arabic(greeting="مرحبا بك في المختبر."),
        Language.english(greeting="Welcome to the lab."),
    ],
    instructions="Made-up instructions of the runtime's own agent.",
)


def lab(
    name: str = NAME,
    *,
    greeting: str = "Hi, the tutor here.",
    languages: list[Language] | None = None,
    **fields: Any,
) -> VoiceAgent:
    """An agent to put: English with `greeting` unless `languages` are given."""
    return VoiceAgent(
        name=name,
        languages=languages or [Language.english(greeting=greeting)],
        instructions=fields.pop("instructions", "Made-up instructions: teach fractions."),
        **fields,
    )


def harness(tmp_path: Path, built: Built | None = None, **given: Any) -> Harness:
    """A runtime of `RUNTIME` (unless given) on the fakes, its call choices on, with a chat
    model, so its calls run the talker."""
    given.setdefault("agent", RUNTIME)
    given.setdefault("chat", FakeChat("runtime-chat"))
    settings: VoiceSettings = given.pop("settings", None) or choice_settings(tmp_path)
    builders = (built or Built()).builders()
    return Harness(settings, call_options=OPTIONS, choice_builders=builders, **given)


async def choose(
    http: httpx.AsyncClient, call_id: str, secret: str, **ids: object
) -> httpx.Response:
    """`POST /choices` for the call, its ids beside its ID and secret."""
    return await post(http, "/choices", {"call_id": call_id, "offer_secret": secret, **ids})


def setup_of(rig: Harness, call_id: str, language: Language, caller: Caller) -> CallSetup:
    """The `CallSetup` voice builds the call `call_id` on (voice/call_setup_of.py), from what the
    runtime handed its calls, the call's `ChosenCall` taken as its offer would take it."""
    calls = VoiceCalls(**rig.built[-1])
    plain = Consent(version=None, record_audio=False)
    chosen = calls._chosen(call_id)
    setup, _ = call_setup_of(
        calls, chosen, call_id=call_id, caller=caller, consent=plain, language=language
    )
    return setup


class GatedPhrases(FakePhraseCache):
    """The fake phrase cache, its declaring waiting until the test sets `release` (None: at
    once); each agent it declared, in order, in `agents`."""

    release: ClassVar[asyncio.Event | None] = None
    agents: ClassVar[list[str]] = []

    async def declare(self, agent: VoiceAgent) -> int:
        GatedPhrases.agents.append(agent.name)
        if GatedPhrases.release is not None:
            await GatedPhrases.release.wait()
        return await super().declare(agent)
