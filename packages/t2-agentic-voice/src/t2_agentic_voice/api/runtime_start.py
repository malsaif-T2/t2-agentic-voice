"""The runtime's start, inside its lifespan (api/runtime.py's "The lifespan", which says what is
opened, in what order, and how each part is closed): `start`, and what it runs off the loop, every
secret the settings name read (`_resolve_secrets`) and the platform detection the Groq SDK runs
before its first request (`_warm`, TD-012). It reads the observers' bounds through
api/observers.py, where a test patches them. api/runtime.py gives `_resolve_secrets` and `_warm`
too, where they were.
"""

from __future__ import annotations

import asyncio
import platform
from contextlib import AsyncExitStack
from typing import TYPE_CHECKING, Any

from t2_agentic_voice.agent.talker import chat_talkers
from t2_agentic_voice.api import observers
from t2_agentic_voice.api.actions import open_actions
from t2_agentic_voice.api.choice_calls import ChoiceParts, chosen_calls
from t2_agentic_voice.api.lockfile import LockFile, agent_folder
from t2_agentic_voice.api.providers import Providers, opened, stt_model_of
from t2_agentic_voice.api.router import Running
from t2_agentic_voice.api.voices import open_voices
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.tracing import Tracing

if TYPE_CHECKING:
    from t2_agentic_voice.api.runtime import VoiceRuntime

log = get_logger(__name__)


async def start(runtime: VoiceRuntime, stack: AsyncExitStack) -> None:
    """Start `runtime`, each part's close pushed on `stack` as it is opened."""
    from t2_agentic_voice.adapters.used_tokens import SqliteUsedTokens

    settings, agent = runtime._settings, runtime._agent
    lock = LockFile.take(settings.storage.var_dir)
    stack.callback(lock.release)
    await asyncio.to_thread(_resolve_secrets, settings)
    providers = runtime._providers or Providers.from_settings(settings)
    classifier = await opened(providers, agent, settings, stack)  # each turn's language
    tracing = Tracing.from_settings(settings, tracer_provider=runtime._tracer_provider)
    stack.push_async_callback(asyncio.to_thread, tracing.shutdown)
    await asyncio.to_thread(_warm)
    folder = agent_folder(settings, agent)
    voices = await open_voices(agent, settings, providers.tts, stack=stack)
    used_tokens = await SqliteUsedTokens.open(folder / "used_tokens.sqlite3")
    stack.push_async_callback(used_tokens.aclose)
    runtime._events = asyncio.Queue(observers.OBSERVER_QUEUE)
    observing = asyncio.create_task(observers._observe(runtime._observers, runtime._events))
    stack.push_async_callback(observers._drained, runtime._events, observing)
    actions = await open_actions(agent, settings, clock=runtime._clock, stack=stack)
    runtime._actions = actions
    talker = chat_talkers(agent, settings, providers.chat, actions)  # each call's talker
    talking: dict[str, Any] = {} if classifier is None else {"classifier": classifier}
    if talker is not None:
        talking |= {"talker": talker, "chat": providers.chat}
    parts = ChoiceParts(agent=agent, providers=providers, talker=talker, actions=actions)
    found = classifier is not None
    talking |= await chosen_calls(
        runtime._stts,
        runtime._choices,
        parts,
        classifier=found,
        stack=stack,
        noises=runtime._noises,
        settings=settings,
    )
    if runtime._providers is None:  # the settings' own: its model named in the usage (D-140)
        talking["stt_model"] = stt_model_of(settings)
    calls = runtime._calls(
        agent=agent,
        settings=settings,
        stt=providers.stt,
        tts=voices.tts,
        phrases=voices.phrases,
        tracing=tracing,
        emit=runtime._emit,
        clock=runtime._clock,
        action_jobs=actions,
        **talking,
    )
    stack.push_async_callback(calls.aclose)
    await calls.start()
    sweeping = asyncio.create_task(runtime._sweep(calls))
    stack.push_async_callback(observers._cancelled, sweeping)
    runtime._running = Running(calls=calls, used_tokens=used_tokens)
    log.info("runtime_started", agent=agent.name, phrase_requests=voices.phrase_requests)
    if not runtime._served:
        log.info(
            "router_mounted",
            cors="the app's own CORS middleware answers; server.allowed_origins applies "
            "under serve() alone",
        )


def _resolve_secrets(settings: VoiceSettings) -> None:
    """Read every secret the settings name, inline or in a file, so one that is short or cannot
    be read stops the start: a ConfigurationError naming its setting, never its value."""
    prefix = settings.prefix
    settings.groq.resolved_api_key(prefix)
    settings.join.resolved_keys(prefix)
    settings.server.resolved_turn_secret(prefix)


def _warm() -> None:
    """What the Groq SDK detects on a process's first request, in a thread, which the standard
    library then keeps: so the first call's first request does not pay it (TD-012)."""
    platform.system()
    platform.platform()
