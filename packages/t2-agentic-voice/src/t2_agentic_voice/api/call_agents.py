"""The agents an app registers for its runtime's calls while it runs, beside the runtime's own
(D-141): `CallAgents`, one per runtime (`VoiceRuntime.call_agents`), made with it, empty, with no
IO; provisional until a second team uses it. A page's choice names one (`CallChoice.agent`,
api/choice_calls.py), so two calls of one server may run two agents at once.

- **Put** (`put`): an agent is held under its own `name`, with its revision (1 when the name is
  new, one more at each replace) and the Arabic register its calls are held in, `"saudi"` or
  `"msa"`, whatever the caller speaks (applied to the call's settings as `words.fixed_register`,
  D-125; None keeps the runtime's). It is checked when put; each refusal is a ConfigurationError
  that names the field or the setting with its FIX, never a value (GP-19):
  - `server.call_choices` off, or a runtime agent whose calls do not run the talker: a chosen
    agent is a page's choice, and its talker runs in the place of the runtime agent's;
  - a name that is not also an offer id (`[a-z][a-z0-9-]{0,39}`, the agent name rule within
    `OfferId`, since a page's choice names it), or is the runtime agent's;
  - an agent that does not run the talker (no `instructions` and no brain), or declares an
    `Action`: an agent with actions is served as a runtime's own, since each action needs its
    runner and its outbox in an agent folder, reconciled at the runtime's start;
  - a language the runtime's own agent does not speak: the classifier of each turn's language is
    loaded for the runtime agent's languages at the start, `tts.languages` gives each of them a
    voice, and a call's language is the join's tag, which the runtime agent resolves, held to
    the chosen agent's (voice/call_setup_of.py). So an app whose agents speak several languages
    gives its runtime's own agent all of them;
  - a register that is neither, or a 201st agent (`MOST_AGENTS`).
  A put or a removal drops what the call choices built and prepared for that name, so the next
  call of it runs on what was put last, while a call that chose it already keeps what it chose.
- **Prepare** (`prepare`): the agent's fixed phrases (domain/fixed_phrases.py) at hand on a voice
  the menu offers, or the server's own (api/agent_phrases.py), before a call chooses it.
- **While it is empty** nothing a call does changes: a choice that names an agent is refused as
  an id not offered (api/choices_route.py's `NOT_OFFERED`), and no route lists agents.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from t2_agentic_voice.actions.action import Action
from t2_agentic_voice.api.call_options import CallChoice
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.errors import ConfigurationError
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.text.arabic_numbers import Register

if TYPE_CHECKING:
    from t2_agentic_voice.api.choice_calls import CallChoices

# The most agents one runtime holds.
MOST_AGENTS: Final = 200
# A name a chosen agent may have: the agent name rule (domain/declaration.py's `AGENT_NAME`)
# within an offer's id (api/call_options.py's `OfferId`), since a page's choice names it.
CHOSEN_NAME: Final = re.compile(r"[a-z][a-z0-9-]{0,39}")
_NOT_HELD = "No agent of that name is registered. FIX: put it with runtime.call_agents.put(agent)"


@dataclass(frozen=True, eq=False)
class HeldAgent:
    """An agent as it was put: its revision and the register its calls are held in. One per put,
    told apart by its identity, so what was built for it is never another put's."""

    agent: VoiceAgent
    revision: int
    register: Register | None


class CallAgents:
    """The agents an app registers for the calls of the runtime whose own agent is `agent` and
    whose settings are `settings`, by name (the module's docstring). The runtime's call choices
    join it as its router is built (api/choice_calls.py), so a put drops what they built for an
    agent and `prepare` reaches their voices."""

    def __init__(self, agent: VoiceAgent, settings: VoiceSettings) -> None:
        self._agent, self._settings = agent, settings
        self._held: dict[str, HeldAgent] = {}
        self._choices: CallChoices | None = None  # set by the call choices, as they are made

    def put(self, agent: VoiceAgent, *, register: Register | None = None) -> int:
        """Register `agent` under its own `name`, or replace the one of that name, and return its
        revision: 1 for a name not held, one more than the replaced one's otherwise. `register`
        (`"saudi"` or `"msa"`) is the Arabic the agent's calls are held in, whatever the caller
        speaks; None keeps the runtime's settings. Checked first (the module's docstring): a
        ConfigurationError naming the field or setting with its FIX, nothing put."""
        self._check(agent)
        if register not in (None, "saudi", "msa"):  # copied onto settings unvalidated: held_in
            fix = 'give "saudi", "msa", or None for the runtime\'s settings'
            raise _refused("register", "its register is neither Saudi nor MSA", fix)
        held = self._held.get(agent.name)
        if held is None and len(self._held) >= MOST_AGENTS:
            raise _refused(
                "agents", f"the runtime holds {MOST_AGENTS} agents, the most it holds", "remove one"
            )
        revision = 1 if held is None else held.revision + 1
        self._held[agent.name] = HeldAgent(agent=agent, revision=revision, register=register)
        self._dropped(agent.name)
        return revision

    def remove(self, name: str) -> bool:
        """Drop the agent of `name`, and what the call choices built and prepared for it; say
        whether one was held."""
        held = self._held.pop(name, None)
        if held is not None:
            self._dropped(name)
        return held is not None

    def get(self, name: str) -> VoiceAgent | None:
        """The agent of `name` as it was last put; None for a name not held."""
        held = self._held.get(name)
        return None if held is None else held.agent

    def names(self) -> tuple[str, ...]:
        """The names held, in the order each was first put."""
        return tuple(self._held)

    async def prepare(self, name: str, *, voice: str | None = None) -> int:
        """Have the fixed phrases of the agent of `name` at hand on `voice` (an offer's id; None,
        or the id of the menu's default, for the server's own), the voice opened first as a
        choice opens it, and return the requests sent: those of the making it started or waited
        on, 0 when the phrases were at hand or every phrase came from its file
        (api/agent_phrases.py). A ConfigurationError, naming no value, for a name not held, a
        voice the menu does not offer, or a runtime not running; a ProviderError by its kind
        alone when a phrase cannot be made or the voice cannot be opened."""
        held = self._held.get(name)
        if held is None:
            raise ConfigurationError(f"{_NOT_HELD} first.", details={"field": "name"})
        choices = self._choices
        menu = None if choices is None else choices.menu
        if choices is None or menu is None or not choices.running:
            raise ConfigurationError(
                "The runtime is not running, so no voice is open to prepare on. FIX: prepare an "
                "agent once the runtime's lifespan has started.",
                details={"field": "runtime"},
            )
        if voice is not None and voice not in {offer.id for offer in menu.voices}:
            raise ConfigurationError(
                "This server offers no such voice. FIX: give a voice's id GET choices lists, or "
                "None for the server's own.",
                details={"field": "voice"},
            )
        from t2_agentic_voice.api.agent_phrases import prepared

        return await prepared(choices, held, menu.normalized(CallChoice(voice=voice)).voice)

    def _check(self, agent: VoiceAgent) -> None:
        """Refuse an agent the runtime cannot run as a call's choice (the module's docstring)."""
        settings, own = self._settings, self._agent
        if not settings.server.call_choices:
            name = settings.env_name("server", "call_choices")
            raise ConfigurationError(
                f"{name} is off, so no call can choose an agent. FIX: set {name}=true and give "
                "the runtime call_options=CallOptions(...).",
                details={"setting": name},
            )
        mode = settings.env_name("session", "mode")
        if not own.talks or settings.session.mode_for(instructed=True) != "talker":
            raise ConfigurationError(
                "The runtime's own agent does not run the talker, so no chosen agent can. FIX: "
                f"give the runtime an agent with instructions or a brain, and leave {mode} unset "
                "or talker.",
                details={"setting": mode},
            )
        if not CHOSEN_NAME.fullmatch(agent.name):
            fix = "give it a name a page's choice can send: a lowercase word of up to 40"
            raise _refused("name", "its name is not one a choice names", f"{fix} characters")
        if agent.name == own.name:
            raise _refused("name", "it has the runtime agent's name", "give it a name of its own")
        if not agent.talks:
            fix = "give it its instructions, or a brain"
            raise _refused("instructions", "it runs no talker, which a chosen agent runs", fix)
        if any(isinstance(tool, Action) for tool in agent.tools):
            fix = "serve an agent with actions as a runtime's own agent"
            raise _refused("tools", "it declares an action, which a chosen agent may not", fix)
        spoken = {language.tag for language in own.languages}
        if any(language.tag not in spoken for language in agent.languages):
            fix = "give it only the runtime agent's languages, or give the runtime's agent it too"
            raise _refused("languages", "it speaks a language the runtime's agent does not", fix)

    def _dropped(self, name: str) -> None:
        """What the call choices built and prepared for `name`, dropped."""
        if self._choices is not None:
            self._choices.dropped(name)


def held_in(settings: VoiceSettings, register: Register | None) -> VoiceSettings:
    """`settings` with the call held in `register` (`words.fixed_register`), as they are with
    None; the runtime's own are never changed."""
    if register is None:
        return settings
    words = settings.words.model_copy(update={"fixed_register": register})
    return settings.model_copy(update={"words": words})


def _refused(field: str, why: str, fix: str) -> ConfigurationError:
    """The ConfigurationError of an agent `put` refuses: why, by its `field`, and the FIX."""
    return ConfigurationError(
        f"The agent cannot be put: {why}. FIX: {fix}.", details={"field": field}
    )
