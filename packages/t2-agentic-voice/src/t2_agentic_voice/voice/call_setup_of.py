"""One call's setup, as voice/calls.py's `_pipeline` builds each call's pipeline on it
(`call_setup_of`): the `CallSetup` the call's session runs on, with the runtime's agent, settings,
providers and phrases, or each one the call's `ChosenCall` (voice/entry.py) names in their place,
and the text-to-speech the call speaks through, which also makes a progress line's take ahead of
its time when the model writes its own (`session.model_progress_line`: own_line.py's `TakesOf`).

A call whose choice names an agent (`ChosenCall.agent`, an agent the app registered:
api/call_agents.py, D-141) runs it in the place of the runtime's: its languages, its interruption
words, `ask_on_uncertain_overlaps`, its vocabulary and its name in the report are its own, since
the session reads each from `setup.agent`; its call has no action jobs, even on a runtime whose
own agent has actions (a chosen agent declares none); and the call's language is the chosen
agent's for the join's tag (`agent.call_language(<the join's tag>, locale=caller.locale)`), so
its greeting is the one played: the join resolved the caller's pick against the runtime's agent,
which speaks every language a chosen agent may (api/call_agents.py's `put`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from t2_agentic_voice.core.events import CallId
from t2_agentic_voice.core.identity import Caller, Consent
from t2_agentic_voice.domain.declaration import Language
from t2_agentic_voice.domain.ports.text_to_speech import TextToSpeech
from t2_agentic_voice.voice.entry import ChosenCall
from t2_agentic_voice.voice.session.io import CallSetup
from t2_agentic_voice.voice.session.own_line import TakesOf
from t2_agentic_voice.voice.talkers import talker_for

if TYPE_CHECKING:
    from t2_agentic_voice.voice.calls import VoiceCalls


def call_setup_of(
    calls: VoiceCalls,
    chosen: ChosenCall | None,
    *,
    call_id: CallId,
    caller: Caller,
    consent: Consent,
    language: Language,
) -> tuple[CallSetup, TextToSpeech]:
    """The setup of the call `call_id` of `calls`, for `caller` with `consent`, held in
    `language` (the join's, the chosen agent's for its tag when `chosen` names one), and its
    text-to-speech: `calls`' own parts, or each one `chosen` names (the module's docstring)."""
    agent = calls._agent if chosen is None or chosen.agent is None else chosen.agent
    jobs = calls._action_jobs if agent is calls._agent else None  # a chosen agent has no actions
    if agent is not calls._agent:
        language = agent.call_language(language.tag, locale=caller.locale)
    settings = calls._settings if chosen is None else chosen.settings
    tts = chosen.tts if chosen and chosen.tts else calls._tts
    phrases = chosen.phrases if chosen and chosen.phrases else calls._phrases
    factory = calls._talker
    if factory is not None and chosen and chosen.talker:
        factory = chosen.talker
    chat = chosen.chat if chosen and chosen.chat else calls._chat
    setup = CallSetup(
        call_id=call_id,
        caller=caller,
        consent=consent,
        agent=agent,
        language=language,
        settings=settings,
        phrases=phrases,
        max_chars=tts.max_chars,
        tracing=calls._tracing,
        emit=calls._emit,
        clock=calls._clock,
        talker=talker_for(
            factory, call_id=call_id, caller=caller, language=language, clock=calls._clock
        ),
        overlap_model=chat if calls._talker is not None else None,
        action_jobs=jobs,
        stt_model=chosen.stt_model if chosen and chosen.stt_model else calls._stt_model,
        speech=TakesOf(tts),
    )
    return setup, tts
