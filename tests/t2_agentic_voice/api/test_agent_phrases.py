"""A registered agent's phrases on a voice (api/agent_phrases.py, D-141): a phrase that cannot be
made fails `prepare` with a ProviderError by its kind alone, logged by its kind, refuses a choice
as a voice that cannot be opened, and is made again by the next caller; a caller that goes away
cancels nothing; a set still being made for an earlier put finishes and is not kept; and the
runtime's stop stops every set still being made."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import pytest
from t2_agentic_voice.adapters import phrase_cache
from t2_agentic_voice.api.choices_route import VOICE_UNAVAILABLE
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.logging import FIELDS

from tests.leaks import holding, shown
from tests.t2_agentic_voice.api.agent_support import NAME, GatedPhrases, choose, harness, lab
from tests.t2_agentic_voice.api.runtime_support import FakePhraseCache, joined, serving

pytestmark = pytest.mark.usefixtures("patched_stores")

SECRET = "made-up-provider-text-4471"


def test_a_phrase_that_cannot_be_made_fails_by_its_kind_alone_and_is_made_again(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    rig = harness(tmp_path)
    agents = rig.runtime.call_agents
    agents.put(lab())

    async def scene() -> None:
        async with serving(rig.app()) as http:
            FakePhraseCache.failure = ProviderError("rate_limited", True, details={"x": SECRET})
            with pytest.raises(ProviderError) as failed:
                await agents.prepare(NAME)
            assert (failed.value.kind, failed.value.details) == ("rate_limited", {})
            assert holding(SECRET, shown(failed.value)) == []
            call_id, secret = await joined(http)
            refused = await choose(http, call_id, secret, agent=NAME)
            assert (refused.status_code, refused.json()["message"]) == (400, VOICE_UNAVAILABLE)
            FakePhraseCache.failure = None
            assert await agents.prepare(NAME) == 0  # made again, now it can be
            assert (await choose(http, call_id, secret, agent=NAME)).status_code == 204

    asyncio.run(scene())
    lines = [r for r in caplog.records if r.getMessage() == "call_agent_unprepared"]
    assert [getattr(line, FIELDS) for line in lines] == [{"failure": "rate_limited"}] * 2
    assert holding(SECRET, shown(caplog=caplog)) == []


def test_a_caller_that_goes_away_cancels_nothing_and_an_earlier_puts_set_is_not_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(phrase_cache, "PhraseCache", GatedPhrases)
    GatedPhrases.release, GatedPhrases.agents = None, []  # the runtime's start at once
    rig = harness(tmp_path)
    agents = rig.runtime.call_agents
    agents.put(lab())

    async def scene() -> None:
        async with serving(rig.app()):
            choices = rig.runtime._choices
            assert choices is not None
            GatedPhrases.agents.clear()
            release = asyncio.Event()
            GatedPhrases.release = release
            gone = asyncio.create_task(agents.prepare(NAME))
            await asyncio.sleep(0.02)
            gone.cancel()  # its caller went away
            (making,) = choices._phrases._making
            assert agents.put(lab(greeting="Hi, edited.")) == 2  # while the first is made
            assert len(choices._phrases) == 0  # the earlier put's set is no longer kept
            release.set()
            await asyncio.wait({making}, timeout=5)
            assert making.done() and not making.cancelled()  # it finished, cancelled by none
            assert len(choices._phrases) == 0  # and is not kept
            assert await agents.prepare(NAME) == 0  # the new put's own set
            assert GatedPhrases.agents == [NAME, NAME] and len(choices._phrases) == 1

    asyncio.run(scene())


def test_the_runtimes_stop_stops_every_set_still_being_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(phrase_cache, "PhraseCache", GatedPhrases)
    GatedPhrases.release, GatedPhrases.agents = None, []
    rig = harness(tmp_path)
    rig.runtime.call_agents.put(lab())

    async def scene() -> asyncio.Task[int]:
        async with serving(rig.app()):
            GatedPhrases.release = asyncio.Event()  # never set
            waiting = asyncio.create_task(rig.runtime.call_agents.prepare(NAME))
            await asyncio.sleep(0.02)
        await asyncio.wait({waiting}, timeout=5)
        return waiting

    waiting = asyncio.run(asyncio.wait_for(scene(), timeout=30))
    assert waiting.done() and waiting.cancelled()  # its set stopped with the runtime
