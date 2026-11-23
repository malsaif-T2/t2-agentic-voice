"""A registered agent's fixed phrases on a voice (D-141; api/call_agents.py's `prepare`, and a
page's choice of the agent, api/choice_calls.py): `AgentPhrases`, the phrase sets of a runtime's
call choices, each a `PhraseCache` (adapters/phrase_cache.py, imported at use, as api/voices.py
imports it, so the runtime's tests swap it) declared with the agent on the voice's own
text-to-speech (the providers' own for the server's voice, None), under the runtime agent's
`phrases` folder. A file's key is the text sent, the model and the voice, so one folder serves
every agent: the presets' notices are made once a voice, and an edit makes only the texts it
changed (the files are never trimmed: TD-164). A set of its own per agent also keeps two agents
whose greetings are one text but whose `pronounce` differs from sharing one take in memory.

- **One task** per put of an agent (its name and revision) and voice, shielded: a second caller
  waits on the same one, and a client that goes away cancels nothing. One that failed is made
  again by the next caller, its failure logged by the error's kind or type alone.
- **At most `MOST_PREPARED`** sets are kept, the least recently chosen dropped past it; a dropped
  set comes back from its files in about 0.1 s. A put or a removal of a name drops its sets
  (`drop`); one still being made for an earlier put finishes, and is not kept.
- **A choice** (`snapshot`) waits for its set, its voice opened first (api/choice_voices.py), at
  most `PREPARE_WAIT_S`, inside the 120 s a join waits for its offer; past it the choice is
  refused (`agent_preparing`), the making going on, and the next choice finds the set. A set
  that cannot be made refuses it as a voice that cannot be opened (`voice_unavailable`).
- **`prepared`** is `prepare`'s: the voice opened, the set made or found, and the requests its
  making sent.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

from t2_agentic_voice.api.call_options import CallChoice
from t2_agentic_voice.api.choice_menu import settings_of
from t2_agentic_voice.api.choice_voices import _voice
from t2_agentic_voice.api.lockfile import agent_folder
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.voice.session.io import PhraseAudio

if TYPE_CHECKING:
    from t2_agentic_voice.api.call_agents import HeldAgent
    from t2_agentic_voice.api.choice_calls import CallChoices

# How long a choice waits for its agent's phrases on its voice, in seconds, and the most sets
# kept in memory.
PREPARE_WAIT_S: Final = 30.0
MOST_PREPARED: Final = 24

_log = get_logger(__name__)


@dataclass(frozen=True)
class Prepared:
    """An agent's phrase set on a voice, and the requests its making sent (0 when every phrase
    came from its file)."""

    phrases: PhraseAudio
    requests: int


@dataclass(frozen=True)
class AgentSnapshot:
    """A choice's agent as it was put when the choice was made, its revision and register, and
    its phrases on the chosen voice: what the call runs, whatever is put after."""

    held: HeldAgent
    phrases: PhraseAudio


class AgentPhrases:
    """The phrase sets of one runtime's call choices (the module's docstring)."""

    def __init__(self) -> None:
        self._sets: OrderedDict[tuple[HeldAgent, str | None], asyncio.Task[Prepared]] = (
            OrderedDict()
        )
        self._making: set[asyncio.Task[Prepared]] = set()

    def task(
        self, choices: CallChoices, held: HeldAgent, voice: str | None
    ) -> tuple[asyncio.Task[Prepared], bool]:
        """The task of `held`'s set on `voice` (None: the server's own), made unless one is kept
        that has not failed, now the most recently chosen; and whether its set was at hand."""
        key = (held, voice)
        task = self._sets.get(key)
        ready = task is not None and _made(task) is not None
        if task is None or (task.done() and not ready):
            name = f"t2v-phrases-{held.agent.name}"
            task = asyncio.create_task(_declared(choices, held, voice), name=name)
            self._making.add(task)
            task.add_done_callback(self._ended)
        self._sets[key] = task
        self._sets.move_to_end(key)
        while len(self._sets) > MOST_PREPARED:
            self._sets.popitem(last=False)
        return task, ready

    def drop(self, name: str) -> None:
        """Drop every set of the agent `name`."""
        for key in [key for key in self._sets if key[0].agent.name == name]:
            del self._sets[key]

    def __len__(self) -> int:
        return len(self._sets)

    async def aclose(self) -> None:
        """Stop every set still being made, kept or not, and keep none."""
        making, self._making = list(self._making), set()
        self._sets.clear()
        for task in making:
            task.cancel()
        await asyncio.gather(*making, return_exceptions=True)

    def _ended(self, task: asyncio.Task[Prepared]) -> None:
        """A set's making ended: its failure logged by its kind or type alone, never its text."""
        self._making.discard(task)
        if task.cancelled() or (error := task.exception()) is None:
            return
        failure = error.kind if isinstance(error, ProviderError) else type(error).__name__
        _log.warning("call_agent_unprepared", failure=failure)


async def prepared(choices: CallChoices, held: HeldAgent, voice: str | None) -> int:
    """`held`'s set on `voice` made or found, its voice opened first, and the requests its making
    sent: 0 when it was at hand (the module's docstring). A ProviderError by its kind alone when
    the voice cannot be opened (`server_error`) or a phrase cannot be made."""
    if voice is not None and await _voice(choices, voice) is None:
        raise ProviderError("server_error", True)
    task, ready = choices._phrases.task(choices, held, voice)
    failed = None
    try:
        made = await asyncio.shield(task)
    except ProviderError as error:  # raised below, outside, so nothing of it is chained
        failed = ProviderError(error.kind, error.retryable, error.retry_after_s)
    if failed is not None:
        raise failed
    return 0 if ready else made.requests


async def snapshot(
    choices: CallChoices, held: HeldAgent, voice: str | None
) -> AgentSnapshot | Literal["agent_preparing", "voice_unavailable"]:
    """A choice's agent and its set on `voice`, whose voice its choice opened, waited for at
    most `PREPARE_WAIT_S` (the module's docstring)."""
    task, _ = choices._phrases.task(choices, held, voice)
    done, _ = await asyncio.wait({task}, timeout=PREPARE_WAIT_S)
    if not done:
        return "agent_preparing"
    made = _made(task)
    return "voice_unavailable" if made is None else AgentSnapshot(held=held, phrases=made.phrases)


async def _declared(choices: CallChoices, held: HeldAgent, voice: str | None) -> Prepared:
    """`held`'s agent's phrases declared on `voice`'s text-to-speech (the module's docstring)."""
    from t2_agentic_voice.adapters.phrase_cache import PhraseCache  # at first use: a test swaps it

    parts = choices._parts
    if parts is None:  # cannot happen once the runtime started: no choice before
        raise ProviderError("server_error", True)
    settings, tts = choices._settings, parts.providers.tts
    if voice is not None:
        settings = settings_of(choices._settings, choices._options, CallChoice(voice=voice))
        tts = choices._speakers[voice]
    folder = agent_folder(choices._settings, parts.agent) / "phrases"
    cache = PhraseCache.from_settings(settings, tts, folder=folder)
    return Prepared(phrases=cache, requests=await cache.declare(held.agent))


def _made(task: asyncio.Task[Prepared]) -> Prepared | None:
    """What a finished making gave; None while it runs, or when it failed or stopped."""
    if not task.done() or task.cancelled() or task.exception() is not None:
        return None
    return task.result()
