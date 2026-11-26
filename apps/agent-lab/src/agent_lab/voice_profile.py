"""The library's settings as Agent Lab runs every agent (`for_the_lab`, D-142): the voice profile
the flight line proved, copied with each value's reason (the app imports no other app; the
copies are TD-167's), each set only where the environment does not set it, as the flight app's
`for_the_app` does. Settings are one per server, so every saved agent shares this profile; its
Arabic register alone is set per agent, when it is put (compose.py's `register_of`).

- **Its folder** under `<storage.var_dir>/agent-lab` (`APP_FOLDER`), whatever else is set: the
  runtime's lock allows one process a folder, and the flight line may run beside it on one
  `.env`.
- **How soon a call answers** (`TURNED_ON`): the warm-up at start, at each join and after a
  cancel (D-119); Smart Turn on two threads, about 40 ms a pause against 60 ms on one (D-119);
  the held transcript started at the detector's stop, a turn said over a reply too, about 225 ms
  off every turn (D-120); 0.1 s after a progress line's speech before the answer (D-118).
- **Each reply in the caller's language** (D-139): the language line at the end of every request
  (`llm.reply_line_always`), a short turn kept in the language of the caller's last plain turn
  (`words.hold_reply_language`), and an Arabic clause of an English reply said in the Arabic
  voice (`tts.voice_by_script`). And a switched turn's note (`llm.switch_note`, `LLM_SET`), which
  the flight line leaves off: G12's examples replay of plan 012 answered the clinic's and the
  order desk's English follow-ups to an Arabic call in Arabic 3 of 3 in every run, the end line
  there; sent 5 times each, the clinic's request was answered in Arabic 5 of 5 as built and the
  two 0 of 10 with the note at the end of the caller's own message. A lead's ruling under GP-18,
  which the owner may reverse.
- **A call's language follows the caller** (`stt.live_language` detected, D-103, `STT_SET`),
  which the flight line leaves at session: each turn of 1.2 s of voiced speech or more is also
  sent naming no language, and a question or request heard in the agent's other language moves
  the call, its later turns named in that language (and the library's `switch_language` tool
  given to an agent of two languages). The owner's pick after their try 5 of 2026-11-26: under
  session every request named the join's language, and English turns of an Arabic call were
  heard as Arabic words (3 in one call, about 28 s lost). Run H's detected arm moved a call
  right 174 times and never wrongly, its 20 misses short Arabic turns in an English call (D-115's
  amendment); a long turn waits for the slower of its two answers (p50 0.80 s, p95 1.46 s,
  against 0.72 s and 1.10 s for one request naming none). Checked live on Scribe and Whisper
  (plan 012, 2026-11-26). A turn begun over a reply, or within 0.3 s after one, is detected as
  any turn (D-103's amendment, the owner's next ask: "I want a seamless language-switch"), so an
  English question said over an Arabic reply stops it and is answered in English, in the voice's
  English speaker. A text play (`lab-check`) never detects, so there a short turn after a
  switched follow-up keeps the call's first language.
  `words.hold_reply_language` holds a short turn's language only in a call that never moves, so
  it rests unless the environment, or the test console for one call, sets session.
- **The output guard** (`GUARD_ON`, `GUARD_SET`): junk clauses, leaked reasoning and calls after a
  question stop dropped (D-111, D-131); a number the model made up or a claim before its tool's
  result asked again, twice a turn, before the error notice (D-136, D-124); `guard.min_id_digits`
  raised from the library's 3 to 5, so a year, a price or a temperature the model knows is said
  while a longer number it made up (a phone number, a booking code) still needs evidence (the
  owner's answer to plan 012's open question 6, 2026-11-23); `guard.day_month_apart` left off
  (an unknown agent's IDs may look like "12-10", D-134).
- **The model** (`LLM_SET`): a malformed tool call the provider refused sent once more (D-132);
  4 requests a turn, so a read can be followed by another within the turn. And gpt-oss-120b at
  effort high, not the library's medium (`EFFORT`, D-145, the owner's ruling of 2026-11-25): at
  medium it wrote the caller's yes after its own question and acted on it in the same request
  (18 of 225 resent requests), at high 0 of 225, for about 0.5 s more to the first words of an
  ask and 1 s on a write's turn (the lab's suite replayed). Its reasoning counts toward the most
  a request may write, so that is raised from 1,024 tokens to 2,048 (at 1,024, 18 of 475
  recorded requests at high wrote nothing); Groq writes 2,048 tokens in 5.8 s at its slowest
  tenth, about 350 a second, under the library's 8 s timeout, though a slow request's other
  waits can take it past. Set only while the model is gpt-oss-120b: another model keeps the
  library's effort.
- **The model's own progress line** (`session.model_progress_line`, `SESSION_SET`), which the
  flight line leaves off: each call of a tool that reads carries one short sentence of the
  agent's own for the caller while it runs, in the reply's language and register (a write tool
  keeps the stock line: writes.py), said in place of the stock «لحظة من فضلك.» or "One moment."
  when the guard passes them and their sound is ready in time, and every progress line shown as
  its own small message on the lab's pages (captions.js) and kept out of the model's history.
  The owner's notes after their calls of 2026-11-25 asked for lines made with the context of the
  tool or the conversation, and for the line not merged into the reply's caption; plan 012's G22
  measures it against the stock lines on the lab's suite, and a target it misses goes to the
  owner before the lab keeps it on. Its sound may come up to 1 s past its time
  (`model_progress_grace_ms`, the library's 400 ms): the owner's try 4 heard only stock lines,
  each of the 9 own lines late, since a live call's tool call lands after the line is due and a
  whole take on Orpheus takes 0.45 to 0.70 s warm (0.52 s at the median in Saudi Arabic, 0.59 s
  in English, 2026-11-26).
- **A yes said over the end of a question** answered as the caller's turn (D-116), with the
  library's yes words and no send words (`interruptions.answer_yes_over_question`).
- **A Saudi caller** read as Saudi first, the flight app's nine forms added (`words.saudi_first`,
  `words.dialect`, D-123); `words.fixed_register` is left unset, since each agent's own register is
  held per call.
- **The voice** (`TTS_PROVIDER`): Groq's Orpheus, by the owner's ruling of 2026-11-18 for the
  flight line, every other voice a menu pick; numbers, times and amounts said in the caller's
  register (`tts.spoken_numbers` `by_register`, D-107).
- **The menus** (`server.call_choices`, choices.py, D-140) on, and under `env` dev alone the test
  console (`server.dev_page`), which the library refuses off dev.

Left as the library has them: the two-step interruptions, the 600 ms hold and the 3 s fallback
end of turn, `vary_first_line`, the phrase and clause caches, the model, gpt-oss-120b; and off:
streaming speech-to-text and replies, the yes over a read-back, recording audio, the actions a
day (Agent Lab's agents declare none).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from pydantic import BaseModel
from t2_agentic_voice import StorageSettings, TtsSettings, VoiceSettings

__all__ = [
    "APP_FOLDER",
    "DIALECT",
    "EFFORT",
    "GUARD_ON",
    "GUARD_SET",
    "INTERRUPTIONS_SET",
    "LLM_SET",
    "SESSION_SET",
    "SPOKEN_NUMBERS",
    "STT_SET",
    "TTS_PROVIDER",
    "TURNED_ON",
    "VOICE_BY_SCRIPT",
    "WORDS_SET",
    "for_the_lab",
]

# The app's own folder under the library's `storage.var_dir`.
APP_FOLDER: Final = "agent-lab"
# Each group's settings turned on for how soon a call answers, by name (the module's docstring).
TURNED_ON: Final[Mapping[str, Mapping[str, object]]] = {
    "warmup": {"at_start": True, "at_join": True, "after_cancel": True},
    "turns": {"smart_turn_threads": 2, "early_at_stop": True},
    "session": {"progress_beat_ms": 100, "early_over_reply": True},
}
# The session's settings the flight line leaves as the library has them (the module's docstring).
SESSION_SET: Final[Mapping[str, object]] = {
    "model_progress_line": True,
    "model_progress_grace_ms": 1000,
}
# The guard's settings turned on, and its other values set.
GUARD_ON: Final = (
    "question_stop_drops_calls",
    "drop_stage_notes",
    "plain_speech",
    "retry_claims",
    "retry_ids",
)
GUARD_SET: Final[Mapping[str, object]] = {"retries_per_turn": 2, "min_id_digits": 5}
LLM_SET: Final[Mapping[str, object]] = {
    "max_requests_per_turn": 4,
    "retry_rejected": True,
    "reply_line_always": True,
    "switch_note": True,
    "max_output_tokens": 2048,
}
# gpt-oss-120b's effort on the profile (D-145), set only while the model is that one.
GPT_OSS: Final = "openai/gpt-oss-120b"
EFFORT: Final = "high"
INTERRUPTIONS_SET: Final[Mapping[str, object]] = {"answer_yes_over_question": True}
# Speech-to-text's language mode, which the flight line leaves at session (the module's docstring).
STT_SET: Final[Mapping[str, object]] = {"live_language": "detected"}
# The Saudi forms the flight app adds to the library's list, each a word or a phrase heard as its
# words in a row.
DIALECT: Final = (
    "ودي",  # wuddi, I would like
    "الجاي",  # al-jay, next («الأسبوع الجاي», next week)
    "بكرة",  # bukra, tomorrow
    "نبي",  # nabi, we want
    "تبغى",  # tabgha, you want
    "حقت",  # haggat, of (belonging to)
    "خلها",  # khallha, leave it, make it
    "طويل العمر",  # taweel al-omr, sir (long of life)
    "شوف",  # shoof, look, see
)
WORDS_SET: Final[Mapping[str, object]] = {
    "saudi_first": True,
    "dialect": DIALECT,
    "hold_reply_language": True,
}
TTS_PROVIDER: Final = "groq"
SPOKEN_NUMBERS: Final = "by_register"
VOICE_BY_SCRIPT: Final = True


def for_the_lab(voice: VoiceSettings) -> VoiceSettings:
    """`voice` as Agent Lab runs every agent (the module's docstring): its folder nested, and
    each setting of the profile the environment does not set; every other setting as it was."""
    storage = StorageSettings.model_validate(
        voice.storage.model_dump() | {"var_dir": voice.storage.var_dir / APP_FOLDER}
    )
    update: dict[str, object] = {"storage": storage}
    wanted: dict[str, Mapping[str, object]] = {
        **TURNED_ON,
        "session": {**TURNED_ON["session"], **SESSION_SET},
        "guard": {**dict.fromkeys(GUARD_ON, True), **GUARD_SET},
        "llm": _llm(voice),
        "interruptions": INTERRUPTIONS_SET,
        "stt": STT_SET,
        "words": WORDS_SET,
        "server": _server(voice),
    }
    for name, values in wanted.items():
        group = _unset(getattr(voice, name), values)
        if group is not None:
            update[name] = group
    update["tts"] = _tts(voice.tts)
    return voice.model_copy(update=update)


def _llm(voice: VoiceSettings) -> Mapping[str, object]:
    """The model's settings of the profile: `LLM_SET`, and effort high while the model is
    gpt-oss-120b (a model the environment names keeps its own effort, as it may take no high)."""
    return {**LLM_SET, "reasoning_effort": EFFORT} if voice.llm.model == GPT_OSS else LLM_SET


def _server(voice: VoiceSettings) -> Mapping[str, object]:
    """The server's settings of the profile: the menus, and the test console under dev alone."""
    return {"call_choices": True} | ({"dev_page": True} if voice.env == "dev" else {})


def _unset[G: BaseModel](group: G, values: Mapping[str, object]) -> G | None:
    """`group` with each of `values` the environment did not set, None when it set them all."""
    unset = {key: value for key, value in values.items() if key not in group.model_fields_set}
    if not unset:
        return None
    return type(group).model_validate(group.model_dump() | unset)


def _tts(tts: TtsSettings) -> TtsSettings:
    """`tts` as the profile speaks: Orpheus, numbers by register and the voice by script, each
    unless set; a provider set by the environment keeps its own voices, and a voice map set keeps
    itself (as the flight app's `app_tts`)."""
    wanted = {
        "spoken_numbers": SPOKEN_NUMBERS,
        "voice_by_script": VOICE_BY_SCRIPT,
        "provider": TTS_PROVIDER,
    }
    update = {key: value for key, value in wanted.items() if key not in tts.model_fields_set}
    if not update:
        return tts
    data = tts.model_dump() | update
    # The settings fill an unset voice map with the provider's own, so a map that is the old
    # provider's default gives way to the new one's, never its voices kept.
    if "provider" in update and tts.languages == TtsSettings(provider=tts.provider).languages:
        del data["languages"]
    return TtsSettings.model_validate(data)
