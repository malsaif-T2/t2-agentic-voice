"""The library's settings as the example serves them (`load`): the voice profile Agent Lab runs
every agent on (agent_lab's voice_profile.py gives each value's reason; an example imports no app,
so they are copied here), each only where the environment or the `.env` file does not set it, and
what a talker in front of a slow worker needs beside it:

- **The second look** (`turns.second_look`, plan 018): a pause taken for unfinished is looked at
  again by its words, so a whole order does not wait out the silence.
- **A yes over the read-back** (`interruptions.yes_over_read_back`): a quick yes to a waiting step
  is not asked again.
- **Longer calls** (`limits`): a person watches a job for minutes without a word; and more approved
  steps a day than the callers of a help desk need.
- Nearfield is on by the library's own default, and is left so.

Its folder is `<storage.var_dir>/worker-desk`, since the runtime's lock allows one process a
folder."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Final

from pydantic import BaseModel
from t2_agentic_voice import StorageSettings, TtsSettings, VoiceSettings

APP_FOLDER: Final = "worker-desk"
GPT_OSS: Final = "openai/gpt-oss-120b"
# Each group's settings turned on, by name (the module's docstring).
TURNED_ON: Final[Mapping[str, Mapping[str, object]]] = {
    "warmup": {"at_start": True, "at_join": True, "after_cancel": True},
    "turns": {"smart_turn_threads": 2, "early_at_stop": True, "second_look": True},
    "session": {"progress_beat_ms": 100, "early_over_reply": True},
    "guard": {
        "question_stop_drops_calls": True,
        "drop_stage_notes": True,
        "plain_speech": True,
        "retry_claims": True,
        "retry_ids": True,
        "retries_per_turn": 2,
        "min_id_digits": 5,
    },
    "llm": {
        "max_requests_per_turn": 4,
        "retry_rejected": True,
        "reply_line_always": True,
        "switch_note": True,
        "max_output_tokens": 2048,
    },
    "interruptions": {"answer_yes_over_question": True, "yes_over_read_back": True},
    "stt": {"live_language": "detected"},
    "words": {
        "saudi_first": True,
        # wuddi, al-jay, bukra, nabi, tabgha, haggat, khallha, taweel al-omr, shoof: I would like,
        # next, tomorrow, we want, you want, of, leave it, sir, look
        "dialect": (
            "ودي",
            "الجاي",
            "بكرة",
            "نبي",
            "تبغى",
            "حقت",
            "خلها",
            "طويل العمر",
            "شوف",
        ),
        "hold_reply_language": True,
    },
    "limits": {"idle_s": 900.0, "max_call_s": 3600.0, "actions_per_caller_per_day": 500},
}
_VOICE: Final[Mapping[str, object]] = {
    "spoken_numbers": "by_register",
    "voice_by_script": True,
    "provider": "groq",
}


def load(env_file: Path | None = None) -> VoiceSettings:
    """The settings from the environment and the `.env` file given, with the profile on."""
    return with_profile(VoiceSettings.from_env(env_file=env_file))


def with_profile(voice: VoiceSettings) -> VoiceSettings:
    """`voice` as the example serves it (the module's docstring)."""
    storage = StorageSettings.model_validate(
        voice.storage.model_dump() | {"var_dir": voice.storage.var_dir / APP_FOLDER}
    )
    update: dict[str, object] = {"storage": storage, "tts": _tts(voice.tts)}
    for name, values in TURNED_ON.items():
        # Effort high, as Agent Lab holds it (D-145), while the model is the one it was set for.
        high = name == "llm" and voice.llm.model == GPT_OSS
        wanted = {**values, "reasoning_effort": "high"} if high else values
        update[name] = _unset(getattr(voice, name), wanted)
    return voice.model_copy(update=update)


def _unset[G: BaseModel](group: G, values: Mapping[str, object]) -> G:
    """`group` with each of `values` that the environment did not set."""
    unset = {key: value for key, value in values.items() if key not in group.model_fields_set}
    return type(group).model_validate(group.model_dump() | unset) if unset else group


def _tts(tts: TtsSettings) -> TtsSettings:
    """The voice of the profile, Groq's Orpheus; a provider the environment set keeps its own
    voices, and a map of voices it set is kept."""
    unset = {key: value for key, value in _VOICE.items() if key not in tts.model_fields_set}
    if not unset:
        return tts
    data = tts.model_dump() | unset
    if "provider" in unset and tts.languages == TtsSettings(provider=tts.provider).languages:
        del data["languages"]  # the old provider's own voices give way to the new one's
    return TtsSettings.model_validate(data)
