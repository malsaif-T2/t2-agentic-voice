"""The public facades (D-021): each module of [package] facades imports, exports exactly the
names facade_names.py lists, and defines none of them itself (ARCH-FACADE checks the source);
and the package root exports exactly its own list."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
import t2_agentic_voice

from scripts.harness_config import load_config
from tests.t2_agentic_voice.facade_names import NAMES

ROOT = Path(__file__).resolve().parents[2]
# The package root's names, as facade_names.py holds the facades'. Status, status, NotFoundError and
# InvalidRequestError are in no row of the design's 5.1 (TD-034). VoiceSettings's groups (and
# TtsVoice, the value of its `tts.languages`) and StructuredLogger, which `get_logger` returns, are
# public because public signatures name them (D-032; test_public_types.py), beside VoiceSettings and
# get_logger. Plan 006 adds the talker's: the tools (`Tool`, `tool`, `from_caller` and `FromCaller`,
# `CallContext`, `ToolResult`, `ToolError`, `knowledge_tool`), the declaration's parts
# (`Vocabulary`, and `DeclaredTool`, the shape `VoiceAgent.tools` holds), `Card`, `render_prompt`,
# and the `llm` and `guard` groups' classes. Plan 007 adds the actions: `action`, `Action`, what it
# is told (`ActionContext`, `HeardConsent`, `RecordedAction`, `ConversationLine`), the words of its
# declaration (`Say`, `ReadBack`, `Claims`, `Spoken`), and `ActionRejected` and `ActionNotSent`.
# Plan 010 adds the key groups of the providers measured beside Groq (D-100), and the warm-up's
# group (TD-089); plan 011 a card's links (`CardLink`, D-126); plan 014 what a team's brain gets
# and gives (`TeamTurn`, `PauseVoice`, D-150), and the brain of a team's LangGraph agent
# (`TeamAgent`, D-151); plan 015 what a team's `on_pause` and `on_progress` are shown
# (`PauseContext`, D-154; `TeamProgress`, D-153); plan 020 an app's side of a call under way
# (`LiveCall`, `AppTurnEnd`) and what its agent's board is asked for (`BoardContext`).
ROOT_NAMES = {
    "TelnyxSettings",
    "NabrahSettings",
    "HumainSettings",
    "Action",
    "ActionContext",
    "ActionNotSent",
    "ActionRejected",
    "AppTurnEnd",
    "BoardContext",
    "CallContext",
    "Caller",
    "Card",
    "CardLink",
    "CardRow",
    "Claims",
    "CohereSettings",
    "ConfigurationError",
    "Consent",
    "ConversationLine",
    "DeclaredTool",
    "ElevenLabsSettings",
    "FromCaller",
    "GroqSettings",
    "GuardSettings",
    "HeardConsent",
    "InterruptionSettings",
    "InvalidRequestError",
    "InworldSettings",
    "JoinRejected",
    "JoinSettings",
    "Language",
    "PauseContext",
    "PauseVoice",
    "TeamAgent",
    "TeamProgress",
    "TeamTurn",
    "LimitSettings",
    "LiveCall",
    "LlmSettings",
    "LoggingSettings",
    "NoiseSettings",
    "NotFoundError",
    "OpenAISettings",
    "Phrases",
    "PrivacySettings",
    "ProviderError",
    "Providers",
    "ReadBack",
    "RecordedAction",
    "Say",
    "ServerSettings",
    "SessionSettings",
    "SonioxSettings",
    "SpeechmaticsSettings",
    "Spoken",
    "Status",
    "StorageSettings",
    "StructuredLogger",
    "SttSettings",
    "T2VoiceError",
    "Tool",
    "ToolError",
    "ToolResult",
    "TracingSettings",
    "TtsSettings",
    "TtsVoice",
    "TurnSettings",
    "WarmupSettings",
    "Vocabulary",
    "VoiceAgent",
    "VoiceRuntime",
    "VoiceSettings",
    "WordSettings",
    "Words",
    "action",
    "configure_logging",
    "from_caller",
    "get_logger",
    "knowledge_tool",
    "render_prompt",
    "status",
    "tool",
}


def test_every_facade_is_listed_here() -> None:
    assert set(load_config(ROOT).arch.facades) == set(NAMES)


@pytest.mark.parametrize("facade", sorted(NAMES))
def test_a_facade_re_exports_its_names_from_the_layers(facade: str) -> None:
    module = importlib.import_module(facade)
    assert set(module.__all__) == NAMES[facade]
    for name in module.__all__:
        home = getattr(module, name).__module__
        assert home.startswith("t2_agentic_voice.") and home != facade, (name, home)


def test_the_package_root_re_exports_its_names_from_the_layers() -> None:
    assert set(t2_agentic_voice.__all__) == ROOT_NAMES
    for name in t2_agentic_voice.__all__:
        home = getattr(t2_agentic_voice, name).__module__
        assert home.startswith("t2_agentic_voice.") and home not in NAMES, (name, home)
