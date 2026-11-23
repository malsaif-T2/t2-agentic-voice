"""A call's choice naming an agent (api/call_options.py's `CallChoice.agent`, D-141): strict as its
other ids, left out of the choice's JSON while None, so every choice of the three groups dumps as
it did; a page's choice that names one is refused as an id not offered is (400 `invalid_request`
with `NOT_OFFERED`, naming nothing sent), whether or not the app registered it, nothing kept and
no voice opened; and a kept choice's `ChosenCall` runs the runtime's own agent."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from t2_agentic_voice import Language, VoiceAgent
from t2_agentic_voice.api.call_options import CallChoice
from t2_agentic_voice.api.choices_route import NOT_OFFERED
from t2_agentic_voice.core.config import VoiceSettings

from tests.t2_agentic_voice.api.choice_support import OPTIONS, Built, choice_settings
from tests.t2_agentic_voice.api.runtime_support import (
    PREFIX,
    Harness,
    joined,
    offered,
    post,
    serving,
)

pytestmark = pytest.mark.usefixtures("patched_stores")

NAME = "lab-k3m9x2pq"


def _harness(settings: VoiceSettings, built: Built) -> Harness:
    return Harness(settings, call_options=OPTIONS, choice_builders=built.builders())


async def _choose(
    http: httpx.AsyncClient, call_id: str, secret: str, **ids: object
) -> httpx.Response:
    return await post(http, "/choices", {"call_id": call_id, "offer_secret": secret, **ids})


def _lookup(harness: Harness) -> Any:
    return harness.built[-1]["chosen"]


def test_a_choice_with_no_agent_dumps_as_it_did_and_one_with_an_agent_names_it() -> None:
    three = CallChoice(stt="scribe", model="gpt-5.5", voice="bayan")
    assert three.model_dump() == {"stt": "scribe", "model": "gpt-5.5", "voice": "bayan"}
    assert CallChoice().model_dump_json() == '{"stt":null,"model":null,"voice":null}'
    named = CallChoice(voice="bayan", agent=NAME)
    assert named.model_dump(mode="json") == {
        "stt": None,
        "model": None,
        "voice": "bayan",
        "agent": NAME,
    }
    assert CallChoice.model_validate_json(named.model_dump_json()) == named


@pytest.mark.parametrize("agent", [7, "Lab-K3M9", "lab/../x", "a" * 41, ""])
def test_an_agent_that_is_not_an_offer_id_is_refused_strictly(agent: object) -> None:
    with pytest.raises(ValidationError):
        CallChoice.model_validate({"agent": agent})


@pytest.mark.parametrize("registered", [False, True])
def test_a_choice_naming_an_agent_is_refused_as_not_offered_and_nothing_is_kept(
    registered: bool, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    built = Built()
    harness = _harness(choice_settings(tmp_path), built)
    if registered:
        agent = VoiceAgent(name=NAME, languages=[Language.english(greeting="Hi.")])
        assert harness.runtime.call_agents.put(agent) == 1

    async def scene() -> None:
        async with serving(harness.app()) as http:
            call_id, secret = await joined(http)
            for ids in ({"agent": NAME}, {"agent": NAME, "voice": "bayan", "stt": "scribe"}):
                refused = await _choose(http, call_id, secret, **ids)
                assert refused.status_code == 400
                body = refused.json()
                assert (body["code"], body["message"]) == ("invalid_request", NOT_OFFERED)
                assert NAME not in refused.text
            assert (await offered(http, call_id, secret)).status_code == 200
            assert _lookup(harness)(call_id) is None
            assert harness.runtime.call_choice(call_id) is None

    asyncio.run(scene())
    assert built.ttss == [] and built.stts == []  # no voice opened, nothing built
    refusals = [r for r in caplog.records if r.getMessage() == "call_choice_refused"]
    assert len(refusals) == 2 and "call_choice_made" not in caplog.text
    assert NAME not in caplog.text


def test_a_kept_choices_call_runs_the_runtimes_own_agent(tmp_path: Path) -> None:
    harness = _harness(choice_settings(tmp_path), Built())

    async def scene() -> None:
        async with serving(harness.app()) as http:
            call_id, secret = await joined(http)
            assert (await _choose(http, call_id, secret, stt="scribe")).status_code == 204
            taken = _lookup(harness)(call_id)
            assert taken is not None and taken.agent is None
            menu = json.loads((await http.get(PREFIX + "/choices")).text)
            assert set(menu["default"]) == {"stt", "model", "voice"}

    asyncio.run(scene())
