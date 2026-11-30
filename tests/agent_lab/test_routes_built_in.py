"""The built-in flight agent through Agent Lab's routes (D-146; routes.py, built_in.py), served
with the fake registry: listed first, marked built in, with the model offer its calls use; read
as its read-only view (title, languages, greetings, its tools' names and descriptions, no
definition to export or copy); every change refused in our words (a save, a delete), the agent
left as it was; put with its register and prepared as a saved agent is; one the library refuses
logged by the field at fault and left out; and what it holds open closed as the app stops."""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

import pytest
from agent_lab.choices import GPT_OSS_MEDIUM
from agent_lab.starter import STARTER

from tests.agent_lab.built_in_support import SAAD, built
from tests.agent_lab.drafts import base
from tests.agent_lab.fakes import FakeCallAgents
from tests.agent_lab.lab_support import refusal, sent, serving
from tests.leaks import shown

BUILT_IN = (
    "This agent is built into Agent Lab: call it as it is; it is never changed, exported or "
    "deleted."
)


def test_the_list_shows_it_first_marked_built_in_with_its_model(tmp_path: Path) -> None:
    with built(tmp_path) as saad, serving(tmp_path / "var", built_in=(saad,)) as lab:
        made = sent(lab.client, "POST", "/api/agents", base())
        assert made.status_code == 201, made.text
        first, second = lab.client.get("/api/agents").json()["agents"]
    assert first == {
        "id": SAAD,
        "title": "Saad, the flight assistant",
        "languages": ["ar-SA", "en"],
        "tools": 2,
        "revision": 1,
        "saved_at": None,
        "state": "saved",
        "problems": [],
        "built_in": True,
        "model": GPT_OSS_MEDIUM,
    }
    assert second["id"] == made.json()["id"] and "built_in" not in second


def test_its_view_is_read_only_its_greetings_and_tools_and_no_definition(tmp_path: Path) -> None:
    with built(tmp_path) as saad, serving(tmp_path / "var", built_in=(saad,)) as lab:
        answer = lab.client.get(f"/api/agents/{SAAD}")
    assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
    view = answer.json()
    assert "definition" not in view and "has_token" not in view
    greetings = {language.tag: language.greeting for language in saad.agent.languages}
    assert view["greetings"] == greetings and set(greetings) == {"ar-SA", "en"}
    assert "Saad" in greetings["en"]
    assert [tool["name"] for tool in view["tools"]] == ["find_flights", "choose_flights"]
    assert [tool["description"] for tool in view["tools"]] == [
        tool.description for tool in saad.agent.tools
    ]
    assert (view["built_in"], view["model"], view["state"]) == (True, GPT_OSS_MEDIUM, "saved")


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_a_save_or_a_delete_of_it_is_refused_in_our_words(tmp_path: Path, method: str) -> None:
    with built(tmp_path) as saad, serving(tmp_path / "var", built_in=(saad,)) as lab:
        path = f"/api/agents/{SAAD}" + ("?revision=1" if method == "PUT" else "")
        answer = sent(lab.client, method, path, base())
        listed = lab.client.get("/api/agents").json()["agents"]
        held = lab.agents.get(SAAD)
    assert refusal(answer, 409, "built_in") == []
    assert answer.json()["message"] == BUILT_IN
    assert [agent["id"] for agent in listed] == [SAAD] and held is saad.agent


def test_it_is_put_with_its_register_and_prepared_as_a_saved_agent(tmp_path: Path) -> None:
    with built(tmp_path) as saad, serving(tmp_path / "var", built_in=(saad,)) as lab:
        own = sent(lab.client, "POST", f"/api/agents/{SAAD}/prepare", {"voice": None})
        picked = sent(lab.client, "POST", f"/api/agents/{SAAD}/prepare", {"voice": "orpheus-f"})
        assert lab.agents.get(SAAD) is saad.agent and lab.agents.register(SAAD) == "saudi"
        assert lab.agents.prepared == [(SAAD, None), (SAAD, "orpheus-f")]
    for answer in (own, picked):
        assert answer.status_code == 200 and answer.json() == {
            "state": "ready",
            "servers": {},
            "groups": {},
        }


def test_one_the_library_refuses_is_logged_and_left_out(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    refusing = FakeCallAgents(STARTER, call_choices=False)
    with (
        built(tmp_path) as saad,
        serving(tmp_path / "var", agents=refusing, built_in=(saad,)) as lab,
    ):
        listed = lab.client.get("/api/agents").json()["agents"]
        read = lab.client.get(f"/api/agents/{SAAD}")
    assert listed == [] and read.status_code == 404
    logged = shown(caplog=caplog)["log records"]
    assert "built_in_not_registered" in logged and "server.call_choices" in logged


class _Held:
    """A data source that says whether it was closed."""

    def __init__(self) -> None:
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


def test_what_it_holds_open_is_closed_as_the_app_stops(tmp_path: Path) -> None:
    held = _Held()
    with built(tmp_path) as saad:
        with serving(tmp_path / "var", built_in=(replace(saad, closing=(held,)),)):
            assert not held.closed
        assert held.closed
