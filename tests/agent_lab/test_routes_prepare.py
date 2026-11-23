"""Getting a saved agent ready on a voice, and the token route, at Agent Lab's routes (agent_lab/
routes.py, server.py; plan 012's G17): `prepare` 200 when ready, 202 while it goes on and then
200 on the same task, and its refusals (a voice not offered, an agent not saved or needing a fix,
the voice failing); a save prepares in the background and never waits for it; agents that no
longer build are listed as needing a fix with their field and not registered; and every token
is minted for a new caller of its own, with no code, its body parsed strictly."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from agent_lab.server import CALLER_PREFIX
from agent_lab.starter import STARTER
from t2_agentic_voice import Language, VoiceAgent
from t2_agentic_voice.server import AccessCodeGuard

from tests.agent_lab.drafts import PLANTED, base, example_draft
from tests.agent_lab.fakes import FakeCallAgents
from tests.agent_lab.lab_support import CONSENT, refusal, seeded, sent, serving


def _guard_counts_none() -> bool:
    """Whether the library's guard mints past its default count with `tokens_per_day=None`
    (D-141's open line; its stub counts the default 10)."""
    guard = AccessCodeGuard(tokens_per_day=None)
    for _ in range(11):
        guard.minted()
    return guard.before_mint() is None


def test_prepare_answers_ready_on_the_voice_asked(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        agent_id = sent(lab.client, "POST", "/api/agents", base()).json()["id"]
        for body in ({}, {"voice": None}, {"voice": "orpheus-f"}):
            answer = sent(lab.client, "POST", f"/api/agents/{agent_id}/prepare", body)
            assert (answer.status_code, answer.json()) == (200, {"state": "ready"})
            assert answer.headers["cache-control"] == "no-store"
        assert (agent_id, "orpheus-f") in lab.agents.prepared


def test_prepare_is_202_while_it_runs_then_200_on_the_same_task(tmp_path: Path) -> None:
    agents = FakeCallAgents(STARTER)
    with serving(tmp_path, agents=agents, prepare_answer_s=0.05) as lab:
        agents.holding = asyncio.Event()
        agent_id = sent(lab.client, "POST", "/api/agents", base()).json()["id"]
        assert agents.prepared == [(agent_id, None)]  # the save's, in the background
        path = f"/api/agents/{agent_id}/prepare"
        for _ in range(2):
            answer = sent(lab.client, "POST", path, {})
            assert (answer.status_code, answer.json()) == (202, {"state": "preparing"})
        assert agents.prepared == [(agent_id, None)]  # asked again, the same task
        lab.client.portal.call(agents.holding.set)  # type: ignore[union-attr]
        answer = sent(lab.client, "POST", path, {})
        assert (answer.status_code, answer.json()) == (200, {"state": "ready"})


def test_a_save_never_waits_for_its_prepare(tmp_path: Path) -> None:
    agents = FakeCallAgents(STARTER)
    agents.holding = asyncio.Event()  # every prepare waits until the lifespan ends
    with serving(tmp_path, agents=agents) as lab:
        made = sent(lab.client, "POST", "/api/agents", base(voice="telnyx-bayan-msa"))
        assert made.status_code == 201
        agent_id = made.json()["id"]
        saved = sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision=1", base())
        assert saved.status_code == 200
    assert agents.prepared == [(agent_id, "telnyx-bayan-msa"), (agent_id, None)]


def test_preparing_refusals(tmp_path: Path) -> None:
    agents = FakeCallAgents(STARTER, voices={"orpheus"})  # the voices this server can use
    with serving(tmp_path, agents=agents) as lab:
        agent_id = sent(lab.client, "POST", "/api/agents", base()).json()["id"]
        path = f"/api/agents/{agent_id}/prepare"
        (problem,) = refusal(
            sent(lab.client, "POST", path, {"voice": PLANTED}), 400, "invalid_request", PLANTED
        )
        assert problem["path"] == "voice"
        (problem,) = refusal(sent(lab.client, "POST", path, {"voice": 7}), 400, "invalid_request")
        assert problem["path"] == "voice"
        (problem,) = refusal(sent(lab.client, "POST", path, {"planted": 1}), 400, "invalid_request")
        assert problem["path"] == ""
        too_long = json.dumps({"voice": "orpheus", "pad": "x" * 256})
        answer = lab.client.post(
            path, content=too_long, headers={"content-type": "application/json"}
        )
        refusal(answer, 413, "too_large")
        refusal(sent(lab.client, "POST", "/api/agents/lab-nosuch00/prepare", {}), 404, "not_found")
        refusal(sent(lab.client, "POST", "/api/agents/LAB/prepare", {}), 404, "not_found")
        lab.agents.failing = True
        refusal(sent(lab.client, "POST", path, {"voice": "orpheus"}), 503, "voice_unavailable")
        lab.agents.failing = False  # offered by Agent Lab, refused by the library here
        (problem,) = refusal(
            sent(lab.client, "POST", path, {"voice": "orpheus-f"}), 400, "invalid_request"
        )
        assert problem["path"] == "voice"


def test_agents_that_no_longer_build_are_listed_as_needing_a_fix(tmp_path: Path) -> None:
    seeded(
        tmp_path,
        ("lab-valid000", json.dumps(base())),
        ("lab-UPPER000", json.dumps(example_draft("clinic"))),  # an id the library refuses
        ("lab-notjson0", "{not json"),
    )
    with serving(tmp_path) as lab:
        assert lab.agents.names() == ("lab-valid000",)
        listed = {each["id"]: each for each in lab.client.get("/api/agents").json()["agents"]}
        assert {key: each["state"] for key, each in listed.items()} == {
            "lab-valid000": "saved",
            "lab-UPPER000": "needs_fix",
            "lab-notjson0": "needs_fix",
        }
        assert [p["path"] for p in listed["lab-UPPER000"]["problems"]] == [""]
        assert listed["lab-UPPER000"]["title"] == "Family clinic"
        (problem,) = refusal(
            sent(lab.client, "POST", "/api/agents/lab-notjson0/prepare", {}), 409, "needs_fix"
        )
        assert problem["path"] == ""


def test_a_save_the_library_refuses_to_put_needs_a_fix(tmp_path: Path) -> None:
    english_only = VoiceAgent(
        name=STARTER.name, languages=[Language.english(greeting="Hi.")], instructions="Say hi."
    )
    with serving(tmp_path, agents=FakeCallAgents(english_only)) as lab:
        made = sent(lab.client, "POST", "/api/agents", base())  # it speaks Saudi Arabic too
        assert made.status_code == 201
        assert made.json()["state"] == "needs_fix"
        assert [p["path"] for p in made.json()["problems"]] == ["languages"]
        assert lab.agents.names() == ()
        agent_id = made.json()["id"]
        fixed = base(languages=["en"], greetings={"en": "Hi."})
        assert (
            sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision=1", fixed).json()["state"]
            == "saved"
        )
        assert lab.agents.names() == (agent_id,)


def test_every_token_names_a_new_caller_of_its_own_with_no_code(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        for _ in range(3):
            answer = sent(lab.client, "POST", "/token", {"consent": CONSENT})
            assert (answer.status_code, answer.json()) == (200, {"token": "made-up-token"})
        callers = [caller.subject for caller, _ in lab.minter.minted]
        assert len(set(callers)) == 3 and all(c.startswith(CALLER_PREFIX) for c in callers)
        for sneaked in ({"caller": {"subject": PLANTED}}, {"subject": PLANTED}):
            refused = sent(lab.client, "POST", "/token", {"consent": CONSENT, **sneaked})
            assert refused.status_code == 400 and PLANTED not in refused.text
        assert len(lab.minter.minted) == 3


@pytest.mark.skipif(not _guard_counts_none(), reason="the library's guard still counts 10 a day")
def test_tokens_are_minted_with_no_daily_count(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        for _ in range(25):
            assert sent(lab.client, "POST", "/token", {"consent": CONSENT}).status_code == 200
