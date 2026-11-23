"""What a call's choices build on (api/choice_calls.py's docstring says how each is used): how a
choice's adapters are built (`ChoiceBuilders`), what the runtime's start opened that a choice
builds on (`ChoiceParts`), and `chosen_calls`, which hands voice the lookup of each call's
`ChosenCall`, the dev console's and the app's. api/choice_calls.py gives each of these names
too, where they were.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from t2_agentic_voice.actions.action_runner import ActionRunner
from t2_agentic_voice.api.providers import Providers
from t2_agentic_voice.api.stt_calls import CallStts
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.events import CallId
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.ports.chat_model import ChatModel
from t2_agentic_voice.domain.ports.speech_to_text import SpeechToText
from t2_agentic_voice.domain.ports.text_to_speech import TextToSpeech
from t2_agentic_voice.voice.entry import ChosenCall
from t2_agentic_voice.voice.talkers import TalkerFactory

if TYPE_CHECKING:
    from t2_agentic_voice.api.choice_calls import CallChoices


@dataclass(frozen=True, kw_only=True)
class ChoiceBuilders:
    """How a choice's adapters are built from its settings, with no IO: `Providers`' own unless
    a test gives fakes."""

    stt: Callable[[VoiceSettings], SpeechToText] = field(default=Providers.speech_to_text)
    tts: Callable[[VoiceSettings], TextToSpeech] = field(default=Providers.text_to_speech)
    chat: Callable[[VoiceSettings], ChatModel] = field(default=Providers.chat_model)


@dataclass(frozen=True, kw_only=True)
class ChoiceParts:
    """What the runtime's start opened that a choice builds on: the agent, the runtime's
    providers, its talker factory (None for an echo agent) and its action runner."""

    agent: VoiceAgent
    providers: Providers
    talker: TalkerFactory | None = None
    actions: ActionRunner | None = None


async def chosen_calls(
    stts: CallStts | None,
    choices: CallChoices | None,
    parts: ChoiceParts,
    *,
    classifier: bool,
    stack: AsyncExitStack,
) -> dict[str, Any]:
    """What voice's calls are given for the choices: `chosen`, the lookup of each call's
    `ChosenCall`, the dev console's (`stts`, with its menu built: `classifier`, whether the
    runtime loaded one) and an app's page's (`choices`), each opened and its close pushed on
    `stack`; nothing when neither is made (today's calls, as before: GP-18). A call both chose
    for runs on the app's choice, both taken, so none is left over."""
    if stts is None and choices is None:
        return {}
    if stts is not None:
        await stts.open(classifier=classifier)
        stack.push_async_callback(stts.aclose)
    if choices is not None:
        await choices.open(parts)
        stack.push_async_callback(choices.aclose)

    def chosen(call_id: CallId) -> ChosenCall | None:
        dev = stts.take(call_id) if stts is not None else None
        app = choices.take(call_id) if choices is not None else None
        return app or dev

    return {"chosen": chosen}
