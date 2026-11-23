"""A chosen voice's opening (api/choice_calls.py's "A voice", which says when one is opened, where
its phrases and its clause cache are kept, and what a choice of one that cannot be opened gets):
`_voice`, the voice a choice names, opened once per process, a second choice waiting for the same
opening; `_opened`, the opening itself, which keeps the voice's own text-to-speech, the one a
chosen agent's phrases are declared on (api/agent_phrases.py); and `_voices_of`, what a finished
opening gave. api/choice_calls.py gives `_voices_of` too, where it was.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from t2_agentic_voice.api.call_options import CallChoice
from t2_agentic_voice.api.choice_menu import settings_of
from t2_agentic_voice.api.lockfile import agent_folder
from t2_agentic_voice.api.voices import Voices, open_voices
from t2_agentic_voice.core.errors import ConfigurationError, ProviderError
from t2_agentic_voice.core.logging import get_logger

if TYPE_CHECKING:
    from t2_agentic_voice.api.choice_calls import CallChoices

_log = get_logger(__name__)


async def _voice(choices: CallChoices, voice_id: str) -> Voices | None:
    """The voice `voice_id` of `choices`, opened once (api/choice_calls.py's docstring); None
    when it cannot be."""
    task = choices._opening.get(voice_id)
    if task is None or (task.done() and _voices_of(task) is None):
        task = asyncio.create_task(_opened(choices, voice_id), name=f"t2v-voice-{voice_id}")
        choices._opening[voice_id] = task
    return await asyncio.shield(task)


async def _opened(choices: CallChoices, voice_id: str) -> Voices | None:
    """Open the voice `voice_id` of `choices`: its adapter, its phrases, its clause cache."""
    parts = choices._parts
    if parts is None:
        return None
    settings = settings_of(choices._settings, choices._options, CallChoice(voice=voice_id))
    folder = agent_folder(choices._settings, parts.agent) / "choices" / voice_id / "clauses"
    try:
        tts = choices._builders.tts(settings)
        choices._stack.push_async_callback(tts.aclose)
        voices = await open_voices(parts.agent, settings, tts, stack=choices._stack, clauses=folder)
    except (ProviderError, ConfigurationError, OSError) as error:
        failure = error.kind if isinstance(error, ProviderError) else type(error).__name__
        _log.warning("call_voice_unavailable", voice=voice_id, failure=failure)
        return None
    _log.info("call_voice_opened", voice=voice_id, phrase_requests=voices.phrase_requests)
    choices._speakers[voice_id] = tts  # its own, which a chosen agent's phrases are declared on
    return voices


def _voices_of(task: asyncio.Task[Voices | None]) -> Voices | None:
    """The voice a finished opening gave; None while it runs, or when it failed or stopped."""
    if not task.done() or task.cancelled() or task.exception() is not None:
        return None
    return task.result()
