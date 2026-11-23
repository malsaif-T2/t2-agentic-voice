"""The boundary-valid drafts and the check's time at Agent Lab's routes (agent_lab/routes.py; plan
012's G13 and G15): each of the 12 boundary-valid drafts accepted by the check route, a create, a
save over its revision and an import of its file escaped as \\uXXXX, and put on the fake
registry; after a restart every saved agent is listed and put again, with nothing sent again;
and 50 checks of the maximal draft through the check route, p50 and p95 printed."""

from __future__ import annotations

import json
import statistics
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.agent_lab.drafts import BOUNDARY, Draft, base, example_draft, maximal_arabic
from tests.agent_lab.lab_support import sent, serving

JSON = {"content-type": "application/json"}


@pytest.mark.parametrize(("name", "make"), BOUNDARY, ids=[name for name, _ in BOUNDARY])
def test_each_boundary_draft_is_checked_created_saved_imported_and_put(
    tmp_path: Path, name: str, make: Callable[[], Draft]
) -> None:
    with serving(tmp_path) as lab:
        checked = sent(lab.client, "POST", "/api/agents/check", make())
        assert checked.json()["ok"] is True, (name, checked.text)
        made = sent(lab.client, "POST", "/api/agents", make())
        assert made.status_code == 201, (name, made.text)
        agent_id = made.json()["id"]
        saved = sent(lab.client, "PUT", f"/api/agents/{agent_id}?revision=1", make())
        assert (saved.status_code, saved.json()["state"]) == (200, "saved"), name
        escaped = json.dumps(make(), ensure_ascii=True).encode()
        imported = lab.client.post("/api/agents", content=escaped, headers=JSON)
        assert imported.status_code == 201, (name, imported.text)
        assert lab.agents.names() == (agent_id, imported.json()["id"])
        assert lab.agents.revision(agent_id) == 2


def test_50_checks_of_the_maximal_draft_through_the_route(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = json.dumps(maximal_arabic(), ensure_ascii=False).encode()
    times = []
    with serving(tmp_path) as lab:
        for _ in range(50):
            started = time.perf_counter()
            answer = lab.client.post("/api/agents/check", content=body, headers=JSON)
            times.append((time.perf_counter() - started) * 1000)
            assert answer.json()["ok"] is True
    p50, p95 = statistics.median(times), statistics.quantiles(times, n=20)[-1]
    with capsys.disabled():
        print(f"\nthe check route on the maximal draft: p50 {p50:.1f} ms, p95 {p95:.1f} ms over 50")
    assert p95 < 2000


def test_after_a_restart_every_saved_agent_is_listed_and_put_again(tmp_path: Path) -> None:
    with serving(tmp_path) as lab:
        ids = [
            sent(lab.client, "POST", "/api/agents", each).json()["id"]
            for each in (base(), example_draft("helper"))
        ]
        sent(lab.client, "PUT", f"/api/agents/{ids[0]}?revision=1", base(title="Edited"))
        listed = lab.client.get("/api/agents").json()
    with serving(tmp_path) as again:
        assert again.agents.names() == tuple(ids) and again.agents.prepared == []
        assert again.client.get("/api/agents").json() == listed
        held = again.agents.get(ids[0])
        assert held is not None and held.version == "r2"
