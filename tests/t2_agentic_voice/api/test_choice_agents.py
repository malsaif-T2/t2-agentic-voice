"""A call's choice naming an agent (api/call_options.py's `CallChoice.agent`, api/choice_calls.py,
D-141): strict as its other ids, left out of the choice's JSON while None, so every choice of the
three groups dumps as it did; one the app did not put (never put, or removed; with nothing put
too) is refused as an id not offered (400 `invalid_request` with `NOT_OFFERED`), naming nothing
sent, nothing kept and no voice opened; one whose phrases are not ready within the bound is 400
with `AGENT_PREPARING`, the making going on, and the next choice finds them; an agent alone,
every group the server's own, is kept, and the runtime names it as what the call ran on; and the
route's adversarial bodies are refused as before, none repeating a value sent."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

import pytest
from pydantic import ValidationError
from t2_agentic_voice.adapters import phrase_cache
from t2_agentic_voice.api import agent_phrases
from t2_agentic_voice.api.call_options import CallChoice
from t2_agentic_voice.api.choices_route import AGENT_PREPARING, MAX_CHOICE_BYTES, NOT_OFFERED
from t2_agentic_voice.core.logging import FIELDS

from tests.leaks import holding, shown
from tests.t2_agentic_voice.api.agent_support import (
    NAME,
    OTHER,
    GatedPhrases,
    choose,
    harness,
    lab,
)
from tests.t2_agentic_voice.api.choice_support import Built
from tests.t2_agentic_voice.api.runtime_support import (
    PREFIX,
    joined,
    offered,
    post,
    serving,
)

pytestmark = pytest.mark.usefixtures("patched_stores")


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
    assert CallChoice().none() and not CallChoice(agent=NAME).none()


@pytest.mark.parametrize("agent", [7, "Lab-K3M9", "lab/../x", "a" * 41, ""])
def test_an_agent_that_is_not_an_offer_id_is_refused_strictly(agent: object) -> None:
    with pytest.raises(ValidationError):
        CallChoice.model_validate({"agent": agent})


@pytest.mark.parametrize("case", ["nothing put", "never put", "removed"])
def test_an_agent_the_app_did_not_put_is_not_offered_and_nothing_is_kept(
    case: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    built = Built()
    rig = harness(tmp_path, built)
    agents = rig.runtime.call_agents
    if case != "nothing put":
        agents.put(lab(OTHER))
    if case == "removed":
        agents.put(lab())
        assert agents.remove(NAME)

    async def scene() -> None:
        async with serving(rig.app()) as http:
            call_id, secret = await joined(http)
            for ids in ({"agent": NAME}, {"agent": NAME, "voice": "bayan", "stt": "scribe"}):
                refused = await choose(http, call_id, secret, **ids)
                assert refused.status_code == 400
                body = refused.json()
                assert (body["code"], body["message"]) == ("invalid_request", NOT_OFFERED)
                assert NAME not in refused.text
            assert (await offered(http, call_id, secret)).status_code == 200
            assert rig.built[-1]["chosen"](call_id) is None
            assert rig.runtime.call_choice(call_id) is None

    asyncio.run(scene())
    assert built.ttss == [] and built.stts == []  # no voice opened, nothing built
    refusals = [r for r in caplog.records if r.getMessage() == "call_choice_refused"]
    assert len(refusals) == 2 and "call_choice_made" not in caplog.text
    assert holding(NAME, shown(caplog=caplog)) == []


def test_an_agent_alone_is_kept_and_named_as_what_the_call_ran_on(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    rig = harness(tmp_path)
    tutor = lab()
    rig.runtime.call_agents.put(tutor)

    async def scene() -> None:
        async with serving(rig.app()) as http:
            call_id, secret = await joined(http)
            assert (await choose(http, call_id, secret, agent=NAME)).status_code == 204
            assert (await offered(http, call_id, secret)).status_code == 200
            taken = rig.built[-1]["chosen"](call_id)
            assert taken is not None and taken.agent is tutor
            assert taken.tts is None and taken.stt is rig.stt  # every group the server's own
            assert rig.runtime.call_choice(call_id) == CallChoice(agent=NAME)
            menu = json.loads((await http.get(PREFIX + "/choices")).text)
            assert set(menu["default"]) == {"stt", "model", "voice"}  # never an agent
            assert NAME not in json.dumps(menu)

    asyncio.run(scene())
    (made,) = [r for r in caplog.records if r.getMessage() == "call_choice_made"]
    assert getattr(made, FIELDS)["agent"] == NAME


def test_past_the_bound_a_choice_is_refused_as_preparing_and_the_next_finds_the_phrases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(phrase_cache, "PhraseCache", GatedPhrases)
    monkeypatch.setattr(agent_phrases, "PREPARE_WAIT_S", 0.05)  # 30 s in a call
    GatedPhrases.release, GatedPhrases.agents = None, []
    rig = harness(tmp_path)
    rig.runtime.call_agents.put(lab())

    async def scene() -> None:
        async with serving(rig.app()) as http:
            release = asyncio.Event()
            GatedPhrases.release = release
            call_id, secret = await joined(http)
            early = await choose(http, call_id, secret, agent=NAME)
            body = early.json()
            assert (early.status_code, body["code"]) == (400, "invalid_request")
            assert body["message"] == AGENT_PREPARING and NAME not in early.text
            assert "screen" not in AGENT_PREPARING and "page" not in AGENT_PREPARING
            assert rig.runtime.call_choice(call_id) is None
            release.set()
            await asyncio.sleep(0.01)  # the making went on, and ended
            assert (await choose(http, call_id, secret, agent=NAME)).status_code == 204
            assert GatedPhrases.agents.count(NAME) == 1  # made once, then found

    asyncio.run(scene())


def test_the_routes_adversarial_bodies_are_refused_and_repeat_nothing_sent(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    rig = harness(tmp_path)
    rig.runtime.call_agents.put(lab())

    async def scene() -> None:
        async with serving(rig.app()) as http:
            call_id, secret = await joined(http)
            other, other_secret = await joined(http)
            big = {"call_id": call_id, "offer_secret": secret, "agent": NAME, "pad": "x" * 1024}
            assert len(json.dumps(big)) > MAX_CHOICE_BYTES
            assert (await post(http, "/choices", big)).status_code == 413
            for name in ("lab/../../etc", "lab-k3m9x2pq/x", "LAB-K3M9X2PQ", "lab-made-up‮"):
                answer = await choose(http, call_id, secret, agent=name)
                assert (answer.status_code, answer.json()["code"]) == (400, "invalid_request")
                assert name not in answer.text
            extra = await choose(http, call_id, secret, agent=NAME, prompt="made-up-extra-7")
            assert extra.status_code == 400 and "made-up-extra-7" not in extra.text
            stolen = await choose(http, call_id, other_secret, agent=NAME)
            assert (stolen.status_code, stolen.json()["code"]) == (403, "forbidden")
            assert other_secret not in stolen.text and other not in stolen.text
            assert rig.runtime.call_choice(call_id) is None

    asyncio.run(scene())
    surfaces = shown(caplog=caplog)
    for value in ("lab/../../etc", "made-up-extra-7", "LAB-K3M9X2PQ"):
        assert holding(value, surfaces) == [], value
