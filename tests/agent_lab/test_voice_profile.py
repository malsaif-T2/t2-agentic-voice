"""Agent Lab's voice profile (agent_lab/voice_profile.py's `for_the_lab`, through settings.py's
`load`): each setting the flight line proved set unless the environment sets it, its values the
flight app's own (its `turned_on.py`, `voice_settings.py`, `app_voice.py` and
`caller_register.py`, read here so a change on either line fails until the other follows,
TD-167); the switch note (`llm.switch_note`) set too, a lead's ruling on G12's switched turns
that the flight line does not take, and the model's own progress line
(`session.model_progress_line`), the owner's notes after their calls of 2026-11-25, which the
flight line leaves off too, its stock lines kept by `lab-check --model-progress-line off`;
speech-to-text's language mode detected (`stt.live_language`, D-103), the owner's pick after
their try 5, which the flight line leaves at session;
gpt-oss-120b at effort high, the most a request writes
raised to 2,048 tokens (D-145, the owner's ruling), the effort left to a model the environment
names; the runtime's folder nested once; and what Agent Lab leaves as the library has it."""

from __future__ import annotations

from pathlib import Path

import pytest
from agent_lab import voice_profile
from agent_lab.checks.run_args import call_settings
from agent_lab.settings import load
from agent_lab.voice_profile import (
    APP_FOLDER,
    DIALECT,
    GPT_OSS,
    SESSION_SET,
    STT_SET,
    TURNED_ON,
    for_the_lab,
)
from flight_voice import app_voice, caller_register, turned_on
from flight_voice.voice_settings import GUARD_ON, REQUESTS_PER_TURN, for_the_app
from t2_agentic_voice import TtsSettings, VoiceSettings


@pytest.fixture
def dev(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """`env` dev in the environment, and the join key tokens are signed with named; the
    session's var dir is tests/conftest.py's."""
    monkeypatch.setenv("T2V_ENV", "dev")
    monkeypatch.setenv("T2V_JOIN__CURRENT_KID", "k1")
    return monkeypatch


def _lab(env: str = "test") -> VoiceSettings:
    return for_the_lab(VoiceSettings.model_validate({"env": env}))


def test_each_setting_of_the_profile_is_set() -> None:
    lab = _lab()
    assert lab.warmup.at_start and lab.warmup.at_join and lab.warmup.after_cancel
    assert lab.turns.smart_turn_threads == 2 and lab.turns.early_at_stop
    assert lab.session.progress_beat_ms == 100 and lab.session.early_over_reply
    assert lab.llm.reply_line_always and lab.words.hold_reply_language and lab.tts.voice_by_script
    # A lead's ruling on G12's switched turns, the owner's to reverse (GP-18).
    assert lab.llm.switch_note and not VoiceSettings(env="test").llm.switch_note
    # The owner's notes after their calls of 2026-11-25; plan 012's G22 measures it.
    assert lab.session.model_progress_line
    assert not VoiceSettings(env="test").session.model_progress_line
    # Raised from the library's 400 ms: a whole take on Orpheus is 0.45 to 0.70 s warm (try 4).
    assert (
        lab.session.model_progress_grace_ms
        == 1000
        > VoiceSettings(env="test").session.model_progress_grace_ms
    )
    # The owner's pick after try 5 (2026-11-26): a call's language moves with the caller's.
    assert lab.stt.live_language == "detected" and lab.stt.language_moves()
    assert VoiceSettings(env="test").stt.live_language == "session"
    guard = lab.guard
    assert guard.plain_speech and guard.drop_stage_notes and guard.question_stop_drops_calls
    assert guard.retry_ids and guard.retry_claims and guard.retries_per_turn == 2
    # Raised from the library's 3 (the owner's answer to open question 6, 2026-11-23).
    assert guard.min_id_digits == 5 > VoiceSettings(env="test").guard.min_id_digits
    assert lab.llm.retry_rejected and lab.llm.max_requests_per_turn == 4
    # The owner's ruling of 2026-11-25 (D-145): high, not the library's medium, its reasoning room.
    library = VoiceSettings(env="test").llm
    assert (library.reasoning_effort, library.max_output_tokens) == ("medium", 1024)
    assert (lab.llm.reasoning_effort, lab.llm.max_output_tokens) == ("high", 2048)
    assert lab.llm.max_output_tokens / 350 < lab.llm.timeout_s  # Groq's slowest tenth, in time
    assert lab.interruptions.answer_yes_over_question
    assert lab.words.send == VoiceSettings(env="test").words.send  # the library's, no send words
    assert lab.tts.spoken_numbers == "by_register" and lab.tts.provider == "groq"
    assert lab.tts.languages == TtsSettings(provider="groq").languages
    assert lab.words.saudi_first and lab.words.dialect == DIALECT and len(DIALECT) == 9
    assert lab.server.call_choices


def test_what_the_profile_leaves_as_the_library_has_it() -> None:
    lab, library = _lab(), VoiceSettings(env="test")
    assert lab.words.fixed_register is None  # each agent's register is held per call
    assert not lab.guard.day_month_apart
    assert not lab.privacy.record_audio
    assert lab.turns.max_silence_ms == library.turns.max_silence_ms == 3000
    assert lab.turns.read_back_silence_ms is None
    assert not lab.interruptions.yes_over_read_back
    assert not lab.stt.streaming and not lab.tts.stream_replies
    assert lab.llm.vary_first_line and lab.llm.model == library.llm.model
    assert lab.limits == library.limits
    assert not lab.server.dev_page and lab.server.dev_caller is None


def test_the_values_are_the_flight_apps_own() -> None:
    """The flight app's four modules hold the values Agent Lab copied (TD-167)."""
    assert dict(TURNED_ON) == turned_on.TURNED_ON
    assert DIALECT == caller_register.DIALECT
    assert voice_profile.TTS_PROVIDER == app_voice.TTS_PROVIDER
    assert voice_profile.SPOKEN_NUMBERS == app_voice.SPOKEN_NUMBERS
    assert voice_profile.VOICE_BY_SCRIPT == app_voice.VOICE_BY_SCRIPT
    assert set(voice_profile.GUARD_ON) == set(GUARD_ON) - {"day_month_apart"}
    assert voice_profile.LLM_SET["max_requests_per_turn"] == REQUESTS_PER_TURN
    flight, lab = for_the_app(VoiceSettings(env="test"), agent="lean"), _lab()
    assert lab.warmup == flight.warmup
    # The model's own progress line is the lab's alone (`SESSION_SET`), the flight line's off.
    assert lab.session == flight.session.model_copy(update=dict(SESSION_SET))
    assert not flight.session.model_progress_line
    assert lab.turns == flight.turns
    # Speech-to-text's language mode is the lab's alone (`STT_SET`), the flight line's session.
    assert lab.stt == flight.stt.model_copy(update=dict(STT_SET))
    assert flight.stt.live_language == "session"
    assert lab.guard == flight.guard.model_copy(
        update={"day_month_apart": False, "min_id_digits": 5}
    )
    assert lab.llm == flight.llm.model_copy(
        update={"switch_note": True, "reasoning_effort": "high", "max_output_tokens": 2048}
    )
    assert (lab.words.saudi_first, lab.words.dialect) == (
        flight.words.saudi_first,
        flight.words.dialect,
    )
    assert lab.words.hold_reply_language == flight.words.hold_reply_language
    assert lab.tts == flight.tts
    assert caller_register.REGISTER_WORDS["saudi_first"] is True


def test_the_test_console_is_served_under_dev_alone() -> None:
    assert _lab("dev").server.dev_page
    assert not _lab("staging").server.dev_page
    off = VoiceSettings.model_validate({"env": "dev", "server": {"dev_page": False}})
    assert not for_the_lab(off).server.dev_page


def test_each_set_in_the_environment_is_kept(dev: pytest.MonkeyPatch) -> None:
    for name, value in {
        "T2V_WARMUP__AT_JOIN": "false",
        "T2V_SESSION__PROGRESS_BEAT_MS": "400",
        "T2V_SESSION__MODEL_PROGRESS_LINE": "false",
        "T2V_STT__LIVE_LANGUAGE": "session",
        "T2V_GUARD__RETRY_IDS": "false",
        "T2V_GUARD__RETRIES_PER_TURN": "1",
        "T2V_LLM__MAX_REQUESTS_PER_TURN": "3",
        "T2V_LLM__SWITCH_NOTE": "false",
        "T2V_INTERRUPTIONS__ANSWER_YES_OVER_QUESTION": "false",
        "T2V_WORDS__SAUDI_FIRST": "false",
        "T2V_TTS__SPOKEN_NUMBERS": "as_written",
        "T2V_SERVER__CALL_CHOICES": "false",
        "T2V_SERVER__DEV_PAGE": "false",
    }.items():
        dev.setenv(name, value)
    voice = load().voice
    assert not voice.warmup.at_join and voice.warmup.at_start and voice.warmup.after_cancel
    assert voice.session.progress_beat_ms == 400 and voice.session.early_over_reply
    assert not voice.session.model_progress_line
    assert voice.stt.live_language == "session" and not voice.stt.language_moves()
    assert not voice.guard.retry_ids and voice.guard.retries_per_turn == 1
    assert voice.guard.retry_claims
    assert voice.llm.max_requests_per_turn == 3 and voice.llm.retry_rejected
    assert not voice.llm.switch_note and voice.llm.reply_line_always
    assert not voice.interruptions.answer_yes_over_question
    assert not voice.words.saudi_first and voice.words.dialect == DIALECT
    assert voice.tts.spoken_numbers == "as_written" and voice.tts.provider == "groq"
    assert not voice.server.call_choices and not voice.server.dev_page


def test_a_provider_set_keeps_its_own_voices(dev: pytest.MonkeyPatch) -> None:
    dev.setenv("T2V_TTS__PROVIDER", "elevenlabs")
    tts = load().voice.tts
    assert tts.provider == "elevenlabs"
    assert tts.languages == TtsSettings(provider="elevenlabs").languages
    assert tts.voice_by_script and tts.spoken_numbers == "by_register"


def test_an_effort_or_a_model_the_environment_sets_is_kept(dev: pytest.MonkeyPatch) -> None:
    dev.setenv("T2V_LLM__REASONING_EFFORT", "medium")
    assert load().voice.llm.reasoning_effort == "medium"
    # Another gpt-oss model, its effort unset, keeps the library's: high is gpt-oss-120b's alone.
    other = for_the_lab(
        VoiceSettings.model_validate({"env": "test", "llm": {"model": "openai/gpt-oss-20b"}})
    ).llm
    assert (other.reasoning_effort, other.max_output_tokens) == ("medium", 2048)
    # The checks play as the lab runs: high on gpt-oss-120b unless given, the library's else.
    assert call_settings("openai/gpt-oss-120b", None).llm.reasoning_effort == "high"
    assert call_settings("openai/gpt-oss-120b", "low").llm.reasoning_effort == "low"
    assert call_settings("openai/gpt-oss-20b", None).llm.reasoning_effort == "medium"
    # The checks play with the model's own progress line as the lab runs it, or with the stock
    # lines alone, the other arm of plan 012's G22.
    assert for_the_lab(call_settings(GPT_OSS, None)).session.model_progress_line
    stock = for_the_lab(call_settings(GPT_OSS, None, model_lines=False)).session
    assert not stock.model_progress_line and stock.progress_beat_ms == 100
    # A model that takes no high keeps its own effort; the larger room is set all the same.
    openai = {"provider": "openai", "model": "gpt-5.5", "reasoning_effort": "none"}
    llm = for_the_lab(VoiceSettings.model_validate({"env": "test", "llm": openai})).llm
    assert (llm.model, llm.reasoning_effort, llm.max_output_tokens) == ("gpt-5.5", "none", 2048)


def test_a_group_the_environment_sets_whole_is_left_as_it_is() -> None:
    given = VoiceSettings.model_validate({"env": "test", "warmup": TURNED_ON["warmup"]})
    assert for_the_lab(given).warmup == given.warmup


def test_the_runtimes_folder_is_nested_once(dev: pytest.MonkeyPatch, tmp_path: Path) -> None:
    dev.setenv("T2V_STORAGE__VAR_DIR", str(tmp_path))
    assert load().voice.storage.var_dir == tmp_path / APP_FOLDER == tmp_path / "agent-lab"
