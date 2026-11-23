"""The registry's half of the contract suite (plan 012's G6, ported from the friend's repository's
`tests/contract/`, one suite of shared cases over each implementation of a seam): the cases that
hold Agent Lab's fake registry (fakes.py's `FakeCallAgents`) and the library's
(`runtime.call_agents`, D-141) to one behaviour, so a seam Agent Lab is built against is proven
to behave as its fake before a call depends on it. test_contracts.py runs each case on each.

Each case gets a `Subject`: how that implementation makes the registry of a runtime whose own
agent is given (`make`, with the call choices on or off), and how that runtime runs (`running`):
the fake's is a flag; the library's is a `VoiceRuntime` on the library's own test fakes (its
providers, its calls, its phrase cache and used-token store, tests/t2_agentic_voice/), its
lifespan run. Every public method is covered: `put` (and each of its refusals), `remove`, `get`,
`names` and `prepare` (and its refusals). A case marked `checks` needs a registry that checks
what it is put; `INERT` says whether the library's is still the stub that checks nothing, so
the runner skips those there, with that reason, until the library checks them.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from agent_lab.choices import CALL_OPTIONS
from agent_lab.registry import CallAgents
from agent_lab.starter import STARTER
from pydantic import BaseModel
from t2_agentic_voice import (
    Claims,
    ConfigurationError,
    Language,
    Providers,
    ReadBack,
    Say,
    VoiceAgent,
    VoiceRuntime,
    VoiceSettings,
    action,
)

from tests.agent_lab.fakes import MOST_AGENTS, FakeCallAgents
from tests.leaks import holding, shown

PLANTED: Final = "lab-planted0"
ENGLISH: Final = Language.english(greeting="Hello from the contract.")
SAUDI: Final = Language.saudi_arabic(greeting="هلا من العقد.")
GROQ_KEY: Final = "gsk_made-up-groq-key-for-the-contract-0123"


@dataclass(frozen=True)
class Subject:
    """One implementation: its `name`, how it makes a registry (`make(runtime_agent, *,
    call_choices=True)`) and how that registry's runtime runs (`running(registry)`)."""

    name: str
    make: Callable[..., CallAgents]
    running: Callable[[CallAgents], AbstractAsyncContextManager[None]]


@dataclass(frozen=True)
class Case:
    """A shared case: its name, whether it needs a registry that checks what it is put, and
    what it runs on a subject."""

    name: str
    checks: bool
    run: Callable[[Subject], Coroutine[None, None, None]]


def agent(name: str = "lab-agent000", *languages: Language, instructed: bool = True) -> VoiceAgent:
    """An agent named `name` in `languages` (English by default), instructed unless not."""
    spoken = list(languages) or [ENGLISH]
    if not instructed:
        return VoiceAgent(name=name, languages=spoken)
    return VoiceAgent(name=name, languages=spoken, instructions="Answer in one short sentence.")


def _inert() -> bool:
    """Whether the library's registry still holds whatever it is put: it takes an agent that
    runs no talker on a runtime with the call choices off."""
    runtime = VoiceRuntime(STARTER, settings=VoiceSettings(env="dev"))
    try:
        runtime.call_agents.put(agent("probe", instructed=False))
    except ConfigurationError:
        return False
    return True


INERT: Final = _inert()


def fake() -> Subject:
    """The fake: running once `running` is entered."""

    def make(runtime_agent: VoiceAgent = STARTER, *, call_choices: bool = True) -> CallAgents:
        return FakeCallAgents(runtime_agent, call_choices=call_choices, running=False)

    @contextlib.asynccontextmanager
    async def running(agents: CallAgents) -> AsyncIterator[None]:
        assert isinstance(agents, FakeCallAgents)
        agents.running = True
        try:
            yield
        finally:
            agents.running = False

    return Subject("fake", make, running)


def library(folder: Path) -> Subject:
    """The library's registry, of a runtime on the library's test fakes under `folder` (the
    caller patches the phrase cache and the used-token store first)."""
    from tests.t2_agentic_voice.api.runtime_support import FakeIdentity
    from tests.t2_agentic_voice.fakes import FakeCalls, FakeSpeechToText, FakeTextToSpeech

    runtimes: dict[int, VoiceRuntime] = {}

    def make(runtime_agent: VoiceAgent = STARTER, *, call_choices: bool = True) -> CallAgents:
        settings = VoiceSettings.model_validate(
            {
                "env": "dev",
                "storage": {"var_dir": str(folder / f"runtime-{len(runtimes)}")},
                "server": {"call_choices": call_choices},
                "groq": {"api_key": GROQ_KEY},
            }
        )
        providers = Providers(stt=FakeSpeechToText(), tts=FakeTextToSpeech())
        runtime = VoiceRuntime(
            runtime_agent,
            settings=settings,
            identity=FakeIdentity(),
            providers=providers,
            call_options=CALL_OPTIONS,
            _calls=lambda **given: FakeCalls(),
        )
        runtime.router()  # the call choices made, as an app's mount makes them
        runtimes[id(runtime.call_agents)] = runtime
        return runtime.call_agents

    @contextlib.asynccontextmanager
    async def running(agents: CallAgents) -> AsyncIterator[None]:
        async with runtimes[id(agents)].lifespan(None):
            yield

    return Subject("library", make, running)


def _refused_naming_nothing(attempt: Callable[[], object]) -> None:
    """`attempt` refused with a ConfigurationError that gives its FIX and shows no value."""
    with pytest.raises(ConfigurationError) as refused:
        attempt()
    assert "FIX" in refused.value.message
    assert holding(PLANTED, shown(refused.value)) == []


async def _put_and_replace(subject: Subject) -> None:
    agents = subject.make()
    first, second = agent(), agent("lab-agent000", ENGLISH, SAUDI)
    assert agents.put(first) == 1 and agents.get("lab-agent000") is first
    assert agents.put(second, register="saudi") == 2 and agents.get("lab-agent000") is second
    assert agents.names() == ("lab-agent000",)


async def _names_in_the_order_first_put(subject: Subject) -> None:
    agents = subject.make()
    for name in ("lab-agent000", "lab-agent001", "lab-agent000"):
        agents.put(agent(name))
    assert agents.names() == ("lab-agent000", "lab-agent001")
    assert agents.get("lab-nosuch00") is None


async def _remove(subject: Subject) -> None:
    agents = subject.make()
    agents.put(agent())
    assert agents.remove("lab-agent000") is True and agents.remove("lab-agent000") is False
    assert agents.get("lab-agent000") is None and agents.names() == ()
    assert agents.put(agent()) >= 1  # put again after its removal


async def _prepare_a_name_not_held(subject: Subject) -> None:
    agents = subject.make()
    async with subject.running(agents):
        with pytest.raises(ConfigurationError) as refused:
            await agents.prepare(PLANTED)
    assert "FIX" in refused.value.message and holding(PLANTED, shown(refused.value)) == []


async def _prepare_on_the_servers_voice(subject: Subject) -> None:
    agents = subject.make()
    agents.put(agent())
    async with subject.running(agents):
        assert await agents.prepare("lab-agent000") >= 0
        assert await agents.prepare("lab-agent000", voice="orpheus") >= 0  # its own, by its id


async def _prepare_refusals(subject: Subject) -> None:
    agents = subject.make()
    agents.put(agent())
    with pytest.raises(ConfigurationError):  # the runtime not running
        await agents.prepare("lab-agent000")
    async with subject.running(agents):
        with pytest.raises(ConfigurationError):
            await agents.prepare("lab-agent000", voice="no-such-voice")


class _Draft(BaseModel):
    summary: str


class _Opened(BaseModel):
    id: str


async def _put_refusals(subject: Subject) -> None:
    async def done(draft: _Draft) -> _Opened:
        return _Opened(id="1")

    acting = action(
        name="open_request",
        description="Open a made-up request.",
        read_back=ReadBack({"en": ("Open {summary}.", "Send it?")}),
        done=Say(en="Done {id}."),
        claims=Claims({"en": ["I've opened"]}),
    )(done)
    with_action = VoiceAgent(
        name=PLANTED, languages=[ENGLISH], instructions="Open requests.", tools=[acting]
    )
    english_runtime = agent("agent-lab", ENGLISH)
    _refused_naming_nothing(lambda: subject.make(call_choices=False).put(agent(PLANTED)))
    _refused_naming_nothing(
        lambda: subject.make(agent("agent-lab", instructed=False)).put(agent(PLANTED))
    )
    agents = subject.make()
    _refused_naming_nothing(lambda: agents.put(agent(PLANTED, instructed=False)))
    _refused_naming_nothing(lambda: agents.put(with_action))
    _refused_naming_nothing(lambda: agents.put(agent(f"{PLANTED}-{'x' * 28}")))  # 41 long
    _refused_naming_nothing(lambda: agents.put(agent(STARTER.name)))
    _refused_naming_nothing(lambda: subject.make(english_runtime).put(agent(PLANTED, SAUDI)))
    assert agents.names() == ()


async def _the_most_agents(subject: Subject) -> None:
    agents = subject.make()
    for number in range(MOST_AGENTS):
        agents.put(agent(f"lab-{number:08d}"))
    _refused_naming_nothing(lambda: agents.put(agent(PLANTED)))
    assert agents.put(agent("lab-00000000")) == 2  # a replace is no new agent
    assert len(agents.names()) == MOST_AGENTS


CASES: Final = (
    Case("put, then replace", False, _put_and_replace),
    Case("names in the order first put", False, _names_in_the_order_first_put),
    Case("remove", False, _remove),
    Case("prepare a name not held", False, _prepare_a_name_not_held),
    Case("prepare on the server's own voice", False, _prepare_on_the_servers_voice),
    Case("prepare refusals", True, _prepare_refusals),
    Case("put refusals", True, _put_refusals),
    Case("the most agents", True, _the_most_agents),
)
