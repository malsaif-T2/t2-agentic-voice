"""The settings the team-agent example's server turns on (server.py's `load`, `TURNED_ON`): the
warm-up, Smart Turn on two threads, the held request at the detector's stop, the 0.1 s beat after
a waiting line, the call's language following the caller's (`stt.live_language` detected) and a
short turn holding the caller's last plain language (`words.hold_reply_language`), each unless
the environment or the file sets it, at Agent Lab's values; and "Yes, please." after the owner's
English questions in an Arabic call (HMadTi3_EItpaI0K, 2026-12-02) gets an English waiting line,
where the library's defaults gave it the Arabic one the owner heard. No key and no network."""

from __future__ import annotations

from pathlib import Path

import pytest
from agent_lab.voice_profile import for_the_lab
from t2_agentic_voice import VoiceSettings
from t2_agentic_voice.agent.language import reply_language
from t2_agentic_voice.core.conversation import Conversation, PastTurn, TalkerTurn
from t2_agentic_voice.domain.brain_lines import WAITING_LINES, WORKING
from t2_agentic_voice.voice.session.call_language import CallLanguage
from team_agent_example import server as started
from team_agent_example.app import helpdesk_agent

from tests.t2_agentic_voice.team_agent.fake_agent import FakeAgent, fake_chat_model

# The owner's three English questions before "Yes, please." in an Arabic call.
ENGLISH_TURNS = (
    "Hello, can you check how to set a new password?",
    "Okay, what is the steps to change my profile icon?",
    "Yes, I want to know what is the size limit for uploaded documents?",
)
YES_PLEASE = "Yes, please."


def _env_file(tmp_path: Path, *lines: str) -> Path:
    found = tmp_path / "team.env"
    found.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return found


def _profile(settings: VoiceSettings) -> tuple[object, ...]:
    return (
        settings.turns.smart_turn_threads,
        settings.turns.early_at_stop,
        settings.session.progress_beat_ms,
        settings.stt.live_language,
        settings.words.hold_reply_language,
    )


def test_each_setting_is_on_unless_set_at_agent_labs_values(tmp_path: Path) -> None:
    example = started.load(_env_file(tmp_path, "T2V_ENV=dev"))
    assert _profile(example) == (2, True, 100, "detected", True)
    assert example.stt.language_moves()
    library = VoiceSettings(env="test")
    assert _profile(library) == (1, False, None, "session", False)
    assert _profile(for_the_lab(library)) == _profile(example)
    # Left as the library has them: they act on the library's own talker, or stop a reply early.
    assert not example.session.early_over_reply and not example.session.model_progress_line
    assert (example.llm, example.guard, example.interruptions, example.tts) == (
        library.llm,
        library.guard,
        library.interruptions,
        library.tts,
    )


def test_a_value_set_in_the_environment_or_the_file_is_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("T2V_STT__LIVE_LANGUAGE", "session")
    monkeypatch.setenv("T2V_TURNS__SMART_TURN_THREADS", "1")
    env_file = _env_file(
        tmp_path,
        "T2V_ENV=dev",
        "T2V_WORDS__HOLD_REPLY_LANGUAGE=false",
        "T2V_SESSION__PROGRESS_BEAT_MS=400",
    )
    example = started.load(env_file)
    # each key set is kept, and the other key of its group still turned on
    assert _profile(example) == (1, True, 400, "session", False)
    assert not example.stt.language_moves()
    monkeypatch.setenv("T2V_TURNS__EARLY_AT_STOP", "false")
    assert not started.load(env_file).turns.early_at_stop


def _yes_please_line(settings: VoiceSettings) -> tuple[str, ...]:
    """The wordings of the working line said while the example's agent answers "Yes, please."
    after `ENGLISH_TURNS`, in a call that joined in Saudi Arabic, on the turn the session builds
    from `settings` (voice/session/talking.py's `_turn`) and in the tag the talker gives it
    (agent/team_talker.py's `reply_language`, the join's tag the call's)."""
    agent = helpdesk_agent(fake_chat_model(FakeAgent(["Sure."])))
    arabic = agent.languages[0]
    now = CallLanguage(arabic, agent.languages, moves=settings.stt.language_moves())
    for turn_id in range(len(ENGLISH_TURNS)):
        # Each question, of 1.2 s of voiced speech and more, heard in English by its request
        # naming none: under detected it moves the call; under session nothing moves.
        now.move("en", on=turn_id, told=True)
    past = tuple(
        PastTurn(turn_id=turn_id, words=words, fate="answered")
        for turn_id, words in enumerate(ENGLISH_TURNS)
    )
    turn = TalkerTurn(
        turn_id=len(past),
        words=YES_PLEASE,
        language=now.primary,  # its request names the call's language as it stands
        asked=now.asked_tag(YES_PLEASE),
        hold_language=settings.words.hold_reply_language and not now.moves,
        conversation=Conversation(turns=past),
    )
    tag = reply_language(turn, call=arabic.tag, spoken=now.spoken)
    [language] = [each for each in agent.languages if each.tag == tag]
    return tuple(language.progress[WORKING])


def test_yes_please_after_english_questions_gets_an_english_waiting_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    english, saudi = WAITING_LINES[WORKING]["en"], WAITING_LINES[WORKING]["ar-SA"]
    env_file = _env_file(tmp_path, "T2V_ENV=dev")
    # The example's: the call moved to English with the first question.
    assert _yes_please_line(started.load(env_file)) == english
    # The library's defaults: the call's Arabic, «خلني أشوف» among its wordings (the owner's).
    assert _yes_please_line(VoiceSettings(env="test")) == saudi
    # A call held in its join's language (session, the test console's pick for one call): the
    # short turn holds the caller's last plain language.
    monkeypatch.setenv("T2V_STT__LIVE_LANGUAGE", "session")
    assert _yes_please_line(started.load(env_file)) == english
