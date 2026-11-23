"""A call's setup from the agent its choice names (voice/call_setup_of.py, `ChosenCall.agent`,
D-141): the chosen agent in the runtime's place, its language the one it holds for the join's
tag (else the caller's locale, else its first), its greeting, its phrases and its talker on that
language, and no action jobs even on a runtime whose own agent has them; a choice with no agent
runs the runtime's own as before; and the join's warm-up reads the call's own language."""

from __future__ import annotations

import asyncio
from typing import Any

from t2_agentic_voice.agent.talker import TalkerCall
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.identity import Caller, Consent
from t2_agentic_voice.core.settings.session import SessionSettings
from t2_agentic_voice.core.tracing import Tracing
from t2_agentic_voice.domain.declaration import Language, VoiceAgent
from t2_agentic_voice.testing.llm_fakes import ScriptedLLM
from t2_agentic_voice.voice.call_setup_of import call_setup_of
from t2_agentic_voice.voice.calls import ChosenCall, VoiceCalls

from tests.t2_agentic_voice.fakes import FakePhrases, FakeSpeechToText, FakeTextToSpeech
from tests.t2_agentic_voice.voice.kit import client_offer, voice_calls

SAUDI = Language.saudi_arabic(greeting="هلا بك في المختبر.")
ENGLISH = Language.english(greeting="Welcome to the lab.")
RUNTIME = VoiceAgent(name="lab", languages=[SAUDI, ENGLISH], instructions="Made-up: the lab.")
TUTOR = VoiceAgent(
    name="lab-k3m9x2pq",
    languages=[
        Language.saudi_arabic(greeting="هلا، المعلم معك."),
        Language.english(greeting="Hi, the tutor here."),
    ],
    instructions="Made-up: teach fractions.",
)
QUIZ = VoiceAgent(
    name="lab-z7w2r8tn",
    languages=[Language.saudi_arabic(greeting="هلا، مقدم المسابقة معك.")],
    instructions="Made-up: ask quiz questions.",
)
CALLER, CONSENT = Caller(subject="made-up"), Consent(version=None, record_audio=False)


class _Factory:
    """A talker factory that keeps each call it built a talker for."""

    def __init__(self) -> None:
        self.calls: list[TalkerCall] = []

    def __call__(self, call: TalkerCall, clock: object) -> Any:
        self.calls.append(call)
        return object()


def _calls(settings: VoiceSettings, **given: Any) -> VoiceCalls:
    return VoiceCalls(
        agent=RUNTIME,
        settings=settings,
        stt=FakeSpeechToText(),
        tts=FakeTextToSpeech(),
        phrases=FakePhrases.of(RUNTIME),
        tracing=Tracing(),
        emit=lambda event: None,
        talker=_Factory(),
        chat=ScriptedLLM([]),
        **given,
    )


def _chosen(settings: VoiceSettings, agent: VoiceAgent | None) -> ChosenCall:
    phrases = FakePhrases.of(agent or RUNTIME)
    return ChosenCall(settings=settings, stt=FakeSpeechToText(), phrases=phrases, agent=agent)


def _setup(
    calls: VoiceCalls, chosen: ChosenCall, language: Language, caller: Caller = CALLER
) -> Any:
    setup, _ = call_setup_of(
        calls, chosen, call_id="call-7", caller=caller, consent=CONSENT, language=language
    )
    return setup


def test_a_chosen_agent_is_the_calls_own_with_its_language_and_no_action_jobs(
    settings: VoiceSettings,
) -> None:
    jobs = object()
    calls = _calls(settings, action_jobs=jobs)
    factory = _Factory()
    chosen = ChosenCall(
        settings=settings,
        stt=FakeSpeechToText(),
        phrases=FakePhrases.of(TUTOR),
        talker=factory,
        agent=TUTOR,
    )
    setup = _setup(calls, chosen, ENGLISH)  # the join's English, the runtime agent's
    assert setup.agent is TUTOR and setup.language is TUTOR.languages[1]
    assert setup.language.greeting == "Hi, the tutor here."
    assert setup.action_jobs is None and setup.phrases is chosen.phrases
    assert factory.calls == [TalkerCall(call_id="call-7", caller=CALLER, language="en")]
    saudi = _setup(calls, chosen, SAUDI)
    assert saudi.language is TUTOR.languages[0] and saudi.language.greeting == "هلا، المعلم معك."


def test_a_tag_the_chosen_agent_does_not_speak_gives_the_callers_locale_else_its_first(
    settings: VoiceSettings,
) -> None:
    calls = _calls(settings)
    moved = _setup(calls, _chosen(settings, QUIZ), ENGLISH)
    assert (moved.language.tag, moved.language.greeting) == ("ar-SA", "هلا، مقدم المسابقة معك.")
    msa_first = TUTOR.model_copy(
        update={"languages": (Language.arabic(greeting="مرحبا."), *TUTOR.languages[:1])}
    )
    located = Caller(subject="made-up", locale="ar-SA")
    by_locale = _setup(calls, _chosen(settings, msa_first), ENGLISH, located)
    assert by_locale.language.tag == "ar-SA"  # its exact tag first, not its first language


def test_a_choice_with_no_agent_runs_the_runtimes_own_as_before(settings: VoiceSettings) -> None:
    jobs = object()
    calls = _calls(settings, action_jobs=jobs)
    setup = _setup(calls, _chosen(settings, None), ENGLISH)
    assert setup.agent is RUNTIME and setup.language is ENGLISH
    assert setup.action_jobs is jobs
    plain, _ = call_setup_of(
        calls, None, call_id="call-8", caller=CALLER, consent=CONSENT, language=SAUDI
    )
    assert plain.agent is RUNTIME and plain.language is SAUDI and plain.action_jobs is jobs


def test_the_joins_warm_up_reads_the_calls_own_language(settings: VoiceSettings) -> None:
    """The join's warm requests check the voice in the call's language: a chosen agent's, which
    speaks no English, for a join in English."""
    echo = settings.model_copy(update={"session": SessionSettings(mode="echo")})  # no model
    built = voice_calls(echo, agent=RUNTIME)
    calls = built.calls
    calls._chosen = lambda call_id: _chosen(settings, QUIZ)
    warmed: list[str] = []

    class _Warmth:
        def joined(self, call_id: str, stt: object, language: str, **given: object) -> None:
            warmed.append(language)

        async def aclose(self) -> None:
            """Nothing to close."""

    calls._warmth = _Warmth()  # type: ignore[assignment]

    async def run() -> None:
        await calls.start()
        peer, _, offer = await client_offer()
        try:
            await calls.answer("call-1", offer, caller=CALLER, consent=CONSENT, language=ENGLISH)
        finally:
            await peer.close()
            await calls.aclose()

    asyncio.run(asyncio.wait_for(run(), timeout=60), loop_factory=asyncio.SelectorEventLoop)
    assert warmed == ["ar-SA"]
