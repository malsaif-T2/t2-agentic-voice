"""Each call's speech-to-text, chat model and voice an app's page chose (`server.call_choices`;
api/call_options.py's offers, api/choice_menu.py's menu, api/choices_route.py's routes), and the
agent it chose among those the app put (api/call_agents.py, D-141): `CallChoices`, which the
runtime makes with the setting on, and `chosen_calls`, which hands voice the lookup of each
call's `ChosenCall` (voice/entry.py), the dev console's and the app's.

- **At the runtime's start** (`open`) the menu is built, off the loop, since it reads the keys'
  files, and nothing else: the start sends no request for a choice.
- **A choice** is kept for a joined call until its offer takes it (`take`, once); one that is
  the settings' own in every group and names no agent is kept as none, and the call runs as
  every other. At most `MOST_PENDING` choices wait for their offer; the oldest goes first past
  it. One whose offer came while its voice was opening is not kept (`already_offered`): that
  offer found none and runs on the server's own, so a choice kept then would name what the call
  never ran on.
- **An agent** a choice names is one the app put, else the choice is `not_offered`. The choice
  keeps it as it was put then, with its phrases on the chosen voice, waited for once the voice
  opened (api/agent_phrases.py: `agent_preparing` past its bound), so a put or a removal after
  the choice never changes its call.
- **A voice** is opened on its first choice (api/choice_voices.py), once per process, while that
  choice's request waits (its phrases declared on its own text-to-speech, under the agent's
  `phrases` folder, whose files are keyed by model and voice; its clause cache in
  `<agent>/choices/<id>/clauses`, since a clause cache indexes and trims its whole folder). A second
  choice of it waits for the same opening, which a client that goes away does not cancel. One that
  cannot be opened refuses the choice (`voice_unavailable`), logged by the error's kind or type,
  never its message; the next choice of it tries again.
- **The adapters** are built at the offer, with no IO, and kept for the later calls that choose
  them: one speech-to-text per offer; the runtime's chat model for a model of its provider (an
  adapter serves every model of its provider: the request names the model), else one per
  provider (under OpenAI a `ChatRoute`, so the library's own checks stay on Groq's gpt-oss-120b);
  one talker factory per combination, on that combination's settings (api/choice_menu.py's
  `settings_of`); a chosen agent's per put of it and combination, at most `MOST_BUILT`, the
  least recently taken dropped, on those settings held in its register (api/call_agents.py's
  `held_in`), with no action runner. A ConfigurationError while building (a key file removed
  since the menu was built) never fails the call: it runs on the server's own, logged as
  `call_choice_failed`.
- **What a call ran on** (`call_choice`): the choice its offer took, kept for the last
  `MOST_KEPT` calls, so an app's records name it after the call ends.
- **At the runtime's stop** (`aclose`) every agent's phrases still being made are stopped, and
  every voice opened and adapter built for a choice closed; the runtime's own never are.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Callable
from contextlib import AsyncExitStack
from dataclasses import replace
from typing import Final, Literal

from t2_agentic_voice.agent.talker import chat_talkers
from t2_agentic_voice.api.agent_phrases import AgentPhrases, AgentSnapshot, snapshot
from t2_agentic_voice.api.call_agents import CallAgents, HeldAgent, held_in
from t2_agentic_voice.api.call_options import CallChoice, CallOptions
from t2_agentic_voice.api.choice_menu import ChoiceMenu, check_options, menu_of, settings_of

# What a choice builds on is apart, each module within the size a module may have (ARCH-SIZE);
# its names are given here too, where they were.
from t2_agentic_voice.api.choice_parts import ChoiceBuilders as ChoiceBuilders
from t2_agentic_voice.api.choice_parts import ChoiceParts as ChoiceParts
from t2_agentic_voice.api.choice_parts import chosen_calls as chosen_calls

# A voice's opening is apart, each module within the size a module may have (ARCH-SIZE).
from t2_agentic_voice.api.choice_voices import _voice
from t2_agentic_voice.api.choice_voices import _voices_of as _voices_of
from t2_agentic_voice.api.providers import stt_model_of
from t2_agentic_voice.api.voices import Voices
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.core.events import CallId
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.chat_model import ChatModel
from t2_agentic_voice.domain.ports.speech_to_text import SpeechToText
from t2_agentic_voice.domain.ports.text_to_speech import TextToSpeech
from t2_agentic_voice.voice.entry import ChosenCall

# The most choices kept for calls not yet offered, the most calls whose choice is kept, and the
# most chosen agents' providers kept.
MOST_PENDING: Final = 100
MOST_KEPT: Final = 200
MOST_BUILT: Final = 64

# What `choose` says: kept (as none, too), not one the menu offers nor an agent put, a voice not
# opened, an agent's phrases not ready in time, or an offer that came while the voice opened.
Chosen = Literal["kept", "not_offered", "voice_unavailable", "agent_preparing", "already_offered"]
_Ids = tuple[str | None, str | None, str | None]

_log = get_logger(__name__)


class CallChoices:
    """An app's page's choices, call by call (the module's docstring), among `options` and the
    agents in `agents`, for a runtime run with `settings`; the offers are checked here (a
    ConfigurationError when one does not fit the settings), the menu built at the runtime's
    start (`open`)."""

    def __init__(
        self,
        settings: VoiceSettings,
        options: CallOptions,
        *,
        builders: ChoiceBuilders | None = None,
        agents: CallAgents | None = None,
    ) -> None:
        check_options(settings, options)
        self._settings, self._options, self._agents = settings, options, agents
        if agents is not None:
            agents._choices = self  # its puts drop what these built, its prepare opens their voices
        self._builders = builders or ChoiceBuilders()
        self.menu: ChoiceMenu | None = None
        self.running = False  # from the runtime's start (`open`) to its stop (`aclose`)
        self._parts: ChoiceParts | None = None
        self._pending: OrderedDict[CallId, tuple[CallChoice, AgentSnapshot | None]] = OrderedDict()
        self._kept: OrderedDict[CallId, CallChoice] = OrderedDict()
        self._opening: dict[str, asyncio.Task[Voices | None]] = {}
        self._speakers: dict[str, TextToSpeech] = {}  # each opened voice's own text-to-speech
        self._phrases = AgentPhrases()  # the chosen agents' phrases, by put and voice
        self._built: dict[_Ids, ChosenCall] = {}
        self._built_agents: OrderedDict[tuple[HeldAgent, _Ids], ChosenCall] = OrderedDict()
        self._stts: dict[str, SpeechToText] = {}
        self._chats: dict[str, ChatModel] = {}
        self._stack = AsyncExitStack()  # each opened voice's clause cache, then its adapter

    async def open(self, parts: ChoiceParts) -> None:
        """Build the menu, off the event loop, and keep `parts` for the choices' adapters."""
        self._parts = parts
        self.menu = await asyncio.to_thread(menu_of, self._settings, self._options)
        self.running = True
        _log.info(
            "call_choices_offered",
            stt=[offer.id for offer in self.menu.stt],
            models=[offer.id for offer in self.menu.models],
            voices=[offer.id for offer in self.menu.voices],
        )

    async def choose(
        self, call_id: CallId, choice: CallChoice, *, unoffered: Callable[[], bool]
    ) -> Chosen:
        """Keep `choice` for the joined call `call_id`, in place of any it had, a voice it names
        opened first, then its agent's phrases on that voice waited for (the module's
        docstring), while `unoffered` says its offer has not come; nothing new kept unless it
        says `kept`."""
        menu, agents = self.menu, self._agents
        held = None if choice.agent is None or agents is None else agents._held.get(choice.agent)
        if menu is None or not menu.allows(choice) or (choice.agent is not None and held is None):
            return "not_offered"
        choice = menu.normalized(choice)
        if choice.voice is not None and await _voice(self, choice.voice) is None:
            return "voice_unavailable"
        agent = None if held is None else await snapshot(self, held, choice.voice)
        if isinstance(agent, str):
            return agent
        if not unoffered():
            return "already_offered"
        self._pending.pop(call_id, None)
        if not choice.none():
            self._pending[call_id] = (choice, agent)
            while len(self._pending) > MOST_PENDING:
                self._pending.popitem(last=False)
        return "kept"

    def take(self, call_id: CallId) -> ChosenCall | None:
        """The call's `ChosenCall`, once, as voice answers its offer; None for a call with no
        choice, or one whose providers could not be built (it runs on the server's own)."""
        pending = self._pending.pop(call_id, None)
        parts = self._parts
        if pending is None or parts is None:
            return None
        choice, agent = pending
        try:
            chosen = self._built_for(choice, agent, parts)
        except ConfigurationError as error:
            _log.warning("call_choice_failed", call_id=call_id, error=type(error).__name__)
            return None
        self._kept[call_id] = choice
        while len(self._kept) > MOST_KEPT:
            self._kept.popitem(last=False)
        return chosen

    def call_choice(self, call_id: CallId) -> CallChoice | None:
        """The choice the call's offer took, its ids none of them the settings' own, and the
        agent it ran on; None for a call with none, one not yet offered, or one past the last
        MOST_KEPT."""
        return self._kept.get(call_id)

    def dropped(self, name: str) -> None:
        """Drop what was built and prepared for the agent `name` (api/call_agents.py's put and
        remove); a call that chose it already keeps what it chose."""
        for key in [key for key in self._built_agents if key[0].agent.name == name]:
            del self._built_agents[key]
        self._phrases.drop(name)

    async def aclose(self) -> None:
        """Stop the agents' phrases and the voices still being made or opened, close every voice
        opened and every adapter built for a choice."""
        self.running = False
        await self._phrases.aclose()
        opening, self._opening = list(self._opening.values()), {}
        for task in opening:
            task.cancel()
        await asyncio.gather(*opening, return_exceptions=True)
        await self._stack.aclose()
        adapters: list[SpeechToText | ChatModel] = [*self._stts.values(), *self._chats.values()]
        self._stts, self._chats, self._built, self._built_agents = {}, {}, {}, OrderedDict()
        for adapter in adapters:
            await adapter.aclose()

    def _built_for(
        self, choice: CallChoice, agent: AgentSnapshot | None, parts: ChoiceParts
    ) -> ChosenCall:
        """The call's `ChosenCall` for `choice` and its `agent`, built once per combination and
        kept (the module's docstring); a chosen agent's with the phrases its choice kept."""
        ids = (choice.stt, choice.model, choice.voice)
        if agent is None:
            if ids not in self._built:
                self._built[ids] = self._build(choice, parts)
            return self._built[ids]
        key = (agent.held, ids)
        chosen = self._built_agents.get(key) or self._build(choice, parts, agent.held)
        self._built_agents[key] = chosen
        self._built_agents.move_to_end(key)
        while len(self._built_agents) > MOST_BUILT:
            self._built_agents.popitem(last=False)
        return replace(chosen, phrases=agent.phrases)

    def _build(
        self, choice: CallChoice, parts: ChoiceParts, held: HeldAgent | None = None
    ) -> ChosenCall:
        """The call's providers for `choice` (the module's docstring), and `held`'s agent's
        talker in place of the runtime agent's, with no IO."""
        settings = settings_of(self._settings, self._options, choice)
        if held is not None:
            settings = held_in(settings, held.register)
        stt, stt_model = parts.providers.stt, None
        if choice.stt is not None:
            if choice.stt not in self._stts:
                self._stts[choice.stt] = self._builders.stt(settings)
            stt, stt_model = self._stts[choice.stt], stt_model_of(settings)
        chat = parts.providers.chat
        talker = None
        if parts.talker is not None:
            provider = settings.llm.provider
            if provider != self._settings.llm.provider:
                if provider not in self._chats:
                    self._chats[provider] = self._builders.chat(settings)
                chat = self._chats[provider]
            if held is None:
                talker = chat_talkers(parts.agent, settings, chat, parts.actions)
            else:  # a chosen agent declares no actions (api/call_agents.py)
                talker = chat_talkers(held.agent, settings, chat, None)
        voices = None
        if choice.voice is not None:
            voices = _voices_of(self._opening[choice.voice])
            if voices is None:  # cannot happen after `choose`; the server's own then
                raise ConfigurationError("The chosen voice is not open.")
        return ChosenCall(
            settings=settings,
            stt=stt,
            stt_model=stt_model,
            tts=None if voices is None else voices.tts,
            phrases=None if voices is None else voices.phrases,
            talker=talker,
            chat=chat if parts.talker is not None else None,
            agent=None if held is None else held.agent,
        )


def call_choices_of(
    settings: VoiceSettings,
    options: CallOptions | None,
    builders: ChoiceBuilders | None = None,
    agents: CallAgents | None = None,
) -> CallChoices | None:
    """The runtime's call choices under `server.call_choices`, the offers checked, of `agents`
    too; None with it off, `options` then ignored (logged once). A ConfigurationError when it is
    on with no options."""
    name = settings.env_name("server", "call_choices")
    if not settings.server.call_choices:
        if options is not None:
            _log.info("call_choices_off", setting=name)
        return None
    if options is None:
        raise ConfigurationError(
            "server.call_choices is on, but the runtime was given no call options. FIX: pass "
            f"call_options=CallOptions(...) to VoiceRuntime, or set {name}=false.",
            details={"setting": name},
        )
    return CallChoices(settings, options, builders=builders, agents=agents)
