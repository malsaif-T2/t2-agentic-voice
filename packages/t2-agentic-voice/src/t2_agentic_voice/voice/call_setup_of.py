"""One call's setup, as voice/calls.py's `_pipeline` builds each call's pipeline on it
(`call_setup_of`): the `CallSetup` the call's session runs on, with the runtime's agent, settings,
providers and phrases, or each one the call's `ChosenCall` (voice/entry.py) names in their place,
and the text-to-speech the call speaks through.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from t2_agentic_voice.core.events import CallId
from t2_agentic_voice.core.identity import Caller, Consent
from t2_agentic_voice.domain.declaration import Language
from t2_agentic_voice.domain.ports.text_to_speech import TextToSpeech
from t2_agentic_voice.voice.entry import ChosenCall
from t2_agentic_voice.voice.session.io import CallSetup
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
    `language`, and its text-to-speech: `calls`' own parts, or each one `chosen` names."""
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
        agent=calls._agent,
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
        action_jobs=calls._action_jobs,
        stt_model=chosen.stt_model if chosen and chosen.stt_model else calls._stt_model,
    )
    return setup, tts
