"""Document groups and the agents that tick them, at Agent Lab's routes (documents_routes.py,
routes.py's prepare, registry.py; plan 013, D-149), with the lifespan run on a scratch folder, a
made-up embedder and a parser in the test's process: how many saved agents tick a group; an agent
put again when a group it ticks is renamed or deleted, its search then naming the group as it is
or none; the prepare answer's state of each ticked group (`ready`, `indexing`, `empty`,
`missing`) beside its servers, the search warmed; an agent exported with its groups' ids and
names alone and imported where a group is missing, still registered and prepared; and no answer
or log line naming a document, its text or its name. Every group, document and text is made
up."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.knowledge.embed import WARM_TEXT, FakeEmbedder
from agent_lab.knowledge.tool import TOLD, TOLD_NONE_HELD
from t2_agentic_voice import Tool

from tests.agent_lab.drafts import base
from tests.agent_lab.knowledge.store_support import Gated, maker
from tests.agent_lab.lab_support import Lab, refusal, sent, serving
from tests.agent_lab.test_routes_documents import GROUP, listed, made, upload
from tests.leaks import holding, shown

MISSING: Final = {"id": "grp-gone0001", "name": "A made-up group deleted since"}


def _search(lab: Lab, agent_id: str) -> Tool:
    """The agent's search of documents, as the registry put it."""
    agent = lab.agents.get(agent_id)
    assert agent is not None
    search = agent.tools[-1]
    assert isinstance(search, Tool) and search.name == "search_documents"
    return search


def _ticking(lab: Lab, *groups: dict[str, Any]) -> str:
    """A saved agent that ticks `groups`; its id."""
    answer = sent(lab.client, "POST", "/api/agents", base(document_groups=list(groups)))
    assert answer.status_code == 201, answer.text
    agent_id: str = answer.json()["id"]
    return agent_id


def test_an_agent_is_put_again_when_a_group_it_ticks_changes(tmp_path: Path) -> None:
    with serving(tmp_path, knowledge=maker()) as lab:
        group = made(lab.client)
        agent_id = _ticking(lab, {"id": group["id"], "name": group["name"]})
        assert listed(lab.client)["groups"][0]["agents"] == 1
        assert _search(lab, agent_id).description == (
            f"{TOLD}\nThe groups:\n- {GROUP['name']}: {GROUP['description']}"
        )
        path = f"/api/groups/{group['id']}"
        renamed = {"name": "Made-up luggage", "description": "Its rules, again."}
        assert sent(lab.client, "PUT", path, renamed).json()["agents"] == 1
        assert _search(lab, agent_id).description.endswith("- Made-up luggage: Its rules, again.")
        assert lab.client.delete(path).status_code == 204
        assert _search(lab, agent_id).description == TOLD_NONE_HELD


def test_prepare_gives_each_ticked_groups_state_and_warms_the_search(tmp_path: Path) -> None:
    embedder, gated = FakeEmbedder(dimension=4), Gated()
    with serving(tmp_path, knowledge=maker(embedder=embedder, parser=gated)) as lab:
        ready, indexing, empty = (made(lab.client, name=n) for n in ("Ready", "On its way", "None"))
        upload(lab.client, ready["id"], "made-up.md")
        lab.client.portal.call(gated.release.set)  # type: ignore[union-attr]
        listed(lab.client, until="reading")
        lab.client.portal.call(gated.release.clear)  # type: ignore[union-attr]
        upload(lab.client, indexing["id"], "made-up.md")
        ticked = [{"id": g["id"], "name": g["name"]} for g in (ready, indexing, empty)]
        agent_id = _ticking(lab, *ticked, MISSING)
        answer = sent(lab.client, "POST", f"/api/agents/{agent_id}/prepare", {})
        assert (answer.status_code, answer.json()) == (
            200,
            {
                "state": "ready",
                "servers": {},
                "groups": {
                    ready["id"]: "ready",
                    indexing["id"]: "indexing",
                    empty["id"]: "empty",
                    MISSING["id"]: "missing",
                },
            },
        )
        assert ("query", WARM_TEXT) in embedder.asked
        lab.client.portal.call(gated.release.set)  # type: ignore[union-attr]


def test_an_agent_imported_where_a_group_is_missing_is_registered_and_prepared(
    tmp_path: Path,
) -> None:
    with serving(tmp_path, knowledge=maker()) as lab:
        agent_id = _ticking(lab, MISSING)
        detail = lab.client.get(f"/api/agents/{agent_id}").json()
        assert detail["definition"]["document_groups"] == [MISSING]  # ids and names alone
        assert lab.agents.get(agent_id) is not None
        assert _search(lab, agent_id).description == TOLD_NONE_HELD
        prepared = sent(lab.client, "POST", f"/api/agents/{agent_id}/prepare", {}).json()
        assert prepared["state"] == "ready" and prepared["groups"] == {MISSING["id"]: "missing"}


def test_no_answer_or_log_line_names_a_document_its_text_or_its_name(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    planted, words = "zq-planted-name", b"# zq planted heading\n\nzq planted words.\n"
    with serving(tmp_path, knowledge=maker()) as lab:
        group = made(lab.client)["id"]
        answers = [
            upload(lab.client, group, f"{planted}.md", words),
            upload(lab.client, group, f"{planted}.md", words),  # taken: 409
            upload(lab.client, group, f"{planted}.exe", words),  # refused at its name
            upload(lab.client, group, f"{planted}‮.md", words),
        ]
        listed(lab.client, until="reading")
        document = answers[0].json()["id"]
        lab.client.delete(f"/api/groups/{group}/documents/{document}")
    assert [each.status_code for each in answers] == [202, 409, 400, 400]
    for answer in answers[1:]:
        assert refusal(answer, answer.status_code, answer.json()["code"], planted) is not None
    surfaces = shown(caplog=caplog)
    for value in (planted, "zq planted words", "zq planted heading"):
        assert holding(value, surfaces) == [], value
