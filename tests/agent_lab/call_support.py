"""What Agent Lab's end-to-end call tests share (D-142): the app as `make_app` builds it, with the
settings loaded as the command loads them (settings.py) on the test's own folder and made-up keys
(`lab_environment`); its runtime the library's, on the library's own test fakes (its providers and
calls, its phrase cache and used-token store, tests/t2_agentic_voice/), each one built kept
(`Runtimes`); and the writes it makes kept (`KeptWrites`), so a call held in text can feed their
rail its own events."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from agent_lab.writes import Writes
from t2_agentic_voice import Providers, VoiceAgent, VoiceRuntime

from tests.agent_lab.lab_support import KEY
from tests.t2_agentic_voice.api.runtime_support import patch_stores
from tests.t2_agentic_voice.fakes import FakeCalls, FakeSpeechToText, FakeTextToSpeech

__all__ = ["KeptWrites", "Runtimes", "lab_environment"]


def lab_environment(monkeypatch: pytest.MonkeyPatch, var_dir: Path) -> pytest.MonkeyPatch:
    """Agent Lab's settings under `env` dev, on `var_dir`, with made-up keys, and the library's
    stores swapped for its fakes."""
    patch_stores(monkeypatch)
    for name, value in {
        "T2V_ENV": "dev",
        "T2V_JOIN__KEYS": f'{{"k1": "{KEY}"}}',
        "T2V_JOIN__CURRENT_KID": "k1",
        "T2V_GROQ__API_KEY": "gsk_made-up-groq-key-for-a-test-0123",
        "T2V_STORAGE__VAR_DIR": str(var_dir),
    }.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


class Runtimes:
    """`VoiceRuntime` as `make_app` builds it, on the library's test fakes, each one built and
    each calls factory's arguments kept."""

    def __init__(self) -> None:
        self.built: list[VoiceRuntime] = []
        self.calls: list[dict[str, Any]] = []
        self.fake = FakeCalls()

    def __call__(self, agent: VoiceAgent, **given: Any) -> VoiceRuntime:
        def calls(**kwargs: Any) -> FakeCalls:
            self.calls.append(kwargs)
            return self.fake

        providers = Providers(stt=FakeSpeechToText(), tts=FakeTextToSpeech())
        runtime = VoiceRuntime(agent, providers=providers, _calls=calls, **given)
        self.built.append(runtime)
        return runtime


class KeptWrites:
    """`Writes` as `make_app` makes them, each kept."""

    def __init__(self) -> None:
        self.made: list[Writes] = []

    def __call__(self, *args: Any, **kwargs: Any) -> Writes:
        self.made.append(Writes(*args, **kwargs))
        return self.made[-1]
