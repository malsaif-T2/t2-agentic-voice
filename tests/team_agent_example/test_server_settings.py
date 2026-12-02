"""The settings the team-agent example's server turns on (server.py's `load`, `TURNED_ON`): the
warm-up, Smart Turn on two threads, the held request at the detector's stop, the 0.1 s beat after
a waiting line and a short turn holding the caller's last plain language
(`words.hold_reply_language`), each unless the environment or the file sets it, at Agent Lab's
values, with `stt.live_language` left at the library's session; and the owner's HMadTi3_EItpaI0K
call of 2026-12-02 (three English questions in an Arabic call, then "Yes, please." and short
Saudi turns approving a ticket), each short turn's waiting line in the caller's own language,
where the library's defaults gave "Yes, please." the Arabic line the owner heard and `detected`
gives the last «إي نعم.» an English one. No key and no network."""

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

# The owner's HMadTi3_EItpaI0K call as heard, each turn with whether it is long enough to be
# detected (1.2 s of voiced speech or more): the three English questions are, and the short
# turns after them are not (the last three sent 0.75 s to 1.26 s of audio, pauses included).
OWNER_TURNS: tuple[tuple[str, bool], ...] = (
    ("Hello, can you check, uh, uh, can you check how to set a new password?", True),
    ("Okay, what is the steps to change my profile icon?", True),
    ("Yes, I want to know what is the size limit for uploaded documents?", True),
    ("Yes, please.", False),
    ("بسم الله، ها.", False),
    ("إي نعم، نصور.", False),
    ("إي نعم.", False),
)
YES_PLEASE, LAST_YES = 3, 6  # "Yes, please." and «إي نعم.», the last turn approving the ticket


def _env_file(tmp_path: Path, *lines: str) -> Path:
    found = tmp_path / "team.env"
    found.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return found


def _profile(settings: VoiceSettings) -> tuple[object, ...]:
    return (
        settings.turns.smart_turn_threads,
        settings.turns.early_at_stop,
        settings.session.progress_beat_ms,
        settings.words.hold_reply_language,
    )


def test_each_setting_is_on_unless_set_at_agent_labs_values(tmp_path: Path) -> None:
    example = started.load(_env_file(tmp_path, "T2V_ENV=dev"))
    assert _profile(example) == (2, True, 100, True)
    library = VoiceSettings(env="test")
    assert _profile(library) == (1, False, None, False)
    lab = for_the_lab(library)
    assert _profile(lab) == _profile(example)
    # the shorter wait after Smart Turn's "unfinished" is the example's own (the owner's word)
    assert (example.turns.smart_turn_stop_ms, library.turns.smart_turn_stop_ms) == (2000, 3000)
    # Agent Lab's `detected` is left out: it would turn the hold off (server.py's docstring).
    assert lab.stt.live_language == "detected"
    assert example.stt == library.stt and not example.stt.language_moves()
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
    monkeypatch.setenv("T2V_STT__LIVE_LANGUAGE", "detected")
    monkeypatch.setenv("T2V_TURNS__SMART_TURN_THREADS", "1")
    env_file = _env_file(
        tmp_path,
        "T2V_ENV=dev",
        "T2V_WORDS__HOLD_REPLY_LANGUAGE=false",
        "T2V_SESSION__PROGRESS_BEAT_MS=400",
        "T2V_TURNS__SMART_TURN_STOP_MS=3000",
    )
    example = started.load(env_file)
    assert example.turns.smart_turn_stop_ms == 3000
    # each key set is kept, and the other key of its group still turned on
    assert _profile(example) == (1, True, 400, False)
    assert example.stt.live_language == "detected" and example.stt.language_moves()
    monkeypatch.setenv("T2V_TURNS__EARLY_AT_STOP", "false")
    assert not started.load(env_file).turns.early_at_stop


def _working_lines(settings: VoiceSettings) -> list[tuple[str, ...]]:
    """The wordings of the working line said while the example's agent answers each of
    `OWNER_TURNS`, in a call that joined in Saudi Arabic, on the turn the session builds from
    `settings` (voice/session/talking.py's `_turn`: a short turn's request names the call's
    language as it stands, and Scribe's transcript takes the language named) and in the tag the
    talker gives it (agent/team_talker.py's `reply_language`, the join's tag the call's)."""
    agent = helpdesk_agent(fake_chat_model(FakeAgent(["Sure."])))
    arabic = agent.languages[0]
    now = CallLanguage(arabic, agent.languages, moves=settings.stt.language_moves())
    past: list[PastTurn] = []
    lines: list[tuple[str, ...]] = []
    for turn_id, (words, detected) in enumerate(OWNER_TURNS):
        # A long English question: its request naming none hears English, which moves the call
        # under detected; under session it is heard in the call's language, its script English.
        moved = now.move("en", on=turn_id, told=True) if detected else None
        turn = TalkerTurn(
            turn_id=turn_id,
            words=words,
            language="en" if moved is not None else now.primary,
            asked=now.asked_tag(words),
            hold_language=settings.words.hold_reply_language and not now.moves,
            conversation=Conversation(turns=tuple(past)),
        )
        tag = reply_language(turn, call=arabic.tag, spoken=now.spoken)
        [language] = [each for each in agent.languages if each.tag == tag]
        lines.append(tuple(language.progress[WORKING]))
        past.append(PastTurn(turn_id=turn_id, words=words, fate="answered"))
    return lines


def test_each_short_turn_of_the_owners_call_gets_the_callers_own_language(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    english, saudi = WAITING_LINES[WORKING]["en"], WAITING_LINES[WORKING]["ar-SA"]
    env_file = _env_file(tmp_path, "T2V_ENV=dev")
    # The example's: "Yes, please." holds the English questions' language, «إي نعم.» the Saudi
    # turns' before it.
    example = [english] * 4 + [saudi] * 3
    assert _working_lines(started.load(env_file)) == example
    # The library's defaults: "Yes, please." the call's Arabic, «خلني أشوف» among its wordings
    # (the owner's).
    assert _working_lines(VoiceSettings(env="test")) == [english] * 3 + [saudi] * 4
    # Under detected the hold rests: the call moved with the first question, and the last
    # «إي نعم.», too short to move it back, is heard as English.
    monkeypatch.setenv("T2V_STT__LIVE_LANGUAGE", "detected")
    detected = _working_lines(started.load(env_file))
    assert detected[YES_PLEASE] == english and detected[LAST_YES] == english
