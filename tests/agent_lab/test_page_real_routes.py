"""The page on the document routes' own answers (documents_routes.py, routes.py's prepare,
watch.py; plan 013, D-149), where the page's other tests answer from a fake of them
(documents_support.py): with the lifespan run on a scratch folder, a made-up embedder and a
parser in the test's process, the group the page makes and the file it uploads are sent as the
page sent them to the real routes, which take them; each answer the routes give back (the group
made, the upload, the groups listed once the document is indexed, the prepare answer of an agent
that ticks the group) equals the fake's; and the page, given those answers and the watch's line
of that agent's own search, shows the document ready, the group's light and the titles the
search found. Every group, document and text is made up."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from agent_lab.definition_fields import DOCUMENTS_TOOL
from agent_lab.documents_shapes import DOCUMENT_NAME_HEADER
from agent_lab.knowledge.embed import FakeEmbedder
from agent_lab.watch import Watch
from t2_agentic_voice import CallContext, Caller, Tool, ToolResult
from t2_agentic_voice.events import ToolFinished, ToolStarted

from tests.agent_lab import test_routes_documents as routes
from tests.agent_lab.documents_support import (
    ABOUT,
    POLICIES,
    document,
    group,
    listed,
    prepared,
    upload,
    uploaded,
)
from tests.agent_lab.drafts import base
from tests.agent_lab.knowledge.store_support import TEXT, maker
from tests.agent_lab.lab_support import Lab, sent, serving
from tests.agent_lab.page_support import (
    FIRST,
    answers,
    at,
    click,
    copied,
    page,
    press,
    requests,
    stored,
    typed,
    watched,
    whole,
)
from tests.browser import Step, descendants, text

NAME: Final = "سياسة الأمتعة.md"  # the baggage policy
CALL: Final = "c-1"
AT: Final = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
NEW_GROUP: Final[list[Step]] = [
    click("new-group"),
    *typed("group-name", POLICIES),
    *typed("group-description", ABOUT),
    click("group-save"),
]


def _as_the_page_sent(lab: Lab, folder: Path, steps: list[Step], path: str) -> dict[str, Any]:
    """The one request the page made to `path` after `steps`, the lab's groups listed as the
    real route lists them now."""
    given = answers() | {"GET groups": [200, lab.client.get("/api/groups").json()]}
    (request,) = requests(page(folder, steps, given), "POST", path)
    return request


def _searched(lab: Lab, agent_id: str) -> ToolResult:
    """What the search the registry put on the agent of `agent_id` gives back, run on the
    lab's loop."""
    agent = lab.agents.get(agent_id)
    assert agent is not None
    search = agent.tools[-1]
    assert isinstance(search, Tool) and search.name == DOCUMENTS_TOOL
    ctx = CallContext(caller=Caller(subject="made-up-subject"), call_id=CALL, language="en")
    portal = lab.client.portal
    assert portal is not None
    found: ToolResult = portal.call(search.function, ctx, "bag")
    return found


def _watched(found: ToolResult) -> dict[str, Any]:
    """The watch's answers for a call whose search gave `found`: its lines as watch.py makes
    them, each in a poll of its own."""
    asked = json.dumps({"query": "bag"})
    said = {"call_id": CALL, "turn_id": 1, "at": AT, "tool": DOCUMENTS_TOOL, "tool_call_id": "t-1"}
    result = json.dumps(found.data, ensure_ascii=False)
    watch = Watch()

    async def scene() -> None:
        await watch.observed(ToolStarted.model_validate(said | {"arguments": asked}))
        ended = said | {"arguments": asked, "ok": found.ok, "ms": 300.0, "result": result}
        await watch.observed(ToolFinished.model_validate(ended))

    asyncio.run(scene())
    secret = watch.mint()
    assert watch.claim(CALL, secret) == "claimed"
    read = watch.read(CALL, secret, 0)
    assert read is not None
    return watched(*[[line] for line in read.events])


def test_the_page_runs_on_the_real_routes_whose_answers_equal_its_fakes(tmp_path: Path) -> None:
    with serving(tmp_path / "lab", knowledge=maker(embedder=FakeEmbedder(dimension=4))) as lab:
        posted = _as_the_page_sent(lab, tmp_path / "new", NEW_GROUP, "/api/groups")
        made = lab.client.post(
            "/api/groups",
            content=json.dumps(posted["body"]),
            headers={"content-type": posted["type"]},
        )
        group_id = made.json()["id"]
        assert [made.status_code, made.json()] == [201, group(group_id)]

        path = f"/api/groups/{group_id}/documents"
        steps = upload(group_id, (NAME, len(TEXT)))
        file = _as_the_page_sent(lab, tmp_path / "upload", steps, path)
        headers = {"content-type": file["type"], DOCUMENT_NAME_HEADER: file["name"]}
        taken = lab.client.post(path, content=TEXT, headers=headers)
        doc_id = taken.json()["id"]
        assert [taken.status_code, taken.json()] == uploaded(doc_id)

        body = routes.listed(lab.client, until="reading")
        added_at = body["groups"][0]["documents"][0]["added_at"]
        held = document(doc_id, NAME, type="markdown", size=len(TEXT), added_at=added_at)
        assert [200, body] == listed(
            group(group_id, POLICIES, ABOUT, held, chunks=1), originals_bytes=len(TEXT)
        )

        ticks = [{"id": group_id, "name": POLICIES}]
        agent = sent(lab.client, "POST", "/api/agents", base(document_groups=ticks))
        agent_id = agent.json()["id"]
        ready = sent(lab.client, "POST", f"/api/agents/{agent_id}/prepare", {})
        assert [ready.status_code, ready.json()] == prepared({group_id: "ready"})
        found = _searched(lab, agent_id)

    data: Any = found.data
    titles = [passage["title"] for passage in data["passages"]]
    assert titles and titles[0].startswith(f"{POLICIES} › {NAME}")
    given = answers(stored(FIRST, copied("clinic") | {"document_groups": ticks})) | {
        "GET groups": [200, body],
        "POST prepare": [ready.status_code, ready.json()],
        **_watched(found),
    }
    steps = [press("button.agent-open", 0), click("call-button"), {"do": "open"}, whole()]
    (seen,) = page(tmp_path / "drawn", steps, given)["snapshots"]
    (mark,) = [
        e
        for e in descendants(at(seen, f"document-{doc_id}"))
        if "mark" in e["attrs"].get("class", "")
    ]
    assert (text(mark), mark["attrs"]["data-light"]) == ("Ready", "ready")
    lights = at(seen, "light-groups")["children"]
    assert [(text(li), li["attrs"]["data-light"]) for li in lights] == [
        (f"{POLICIES}: ready", "ready")
    ]
    (row,) = [e for e in at(seen, "captions")["children"] if "tool" in e["attrs"]["class"]]
    fold = row["children"][0]["children"][1]["children"]
    shown = fold[[text(part) for part in fold].index("Found") + 1]
    assert [text(li) for li in shown["children"]] == titles
