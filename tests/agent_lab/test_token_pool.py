"""A saved MCP token on the real pool (D-142, the owner's ruling 6; plan 012's G5): the surfaces
only a real server reaches, over Agent Lab's app as `make_app` builds it with its own pool
(call_support.py's `served_lab`), the loopback notebook (tests/agent_lab/mcp/servers.py) behind
its bearer token, and a call held in text over the agent the registry holds, on the app's loop.

One token is planted and driven through each of the plan's five failure paths: a refused connect
(the server stopped), a 401 (the server asks for another token), a redirect to another origin
whose location holds the token, the server dying mid-call (its stream cut, `DropAfter`), and a
session lost twice (`SessionGone`). The model reads `echo_header` first, which answers the
request's `Authorization` header across characters 4,000 (a result) and 300 (an error), and
whose listed description holds it; then a write meets the path's failure. Neither the token nor
either half of it (what a cut across it leaves on each side) is on any surface: every route's
answer (the save, the reads, the list, prepare, discovery, the check, a refusal), the definition
an export saves, the stored rows, every log record from DEBUG up (the SDK's loggers, `mcp`,
`httpx2`, `httpcore2`, `httpx` and `httpcore`, among them; the in-process test server's own
`sse_starlette` and `uvicorn` left out, since they hold what the test sends), stdout and stderr,
the call's events, what the model was sent, the spans of the call's tracing (on an in-memory
exporter), and the other origin, which nothing reaches. No log line names the server's address,
and no request carries a `traceparent`, in a header or in its body (the SDK's `_meta`)."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.mcp.protocol import ToolFailedError
from agent_lab.settings import APP_FOLDER
from agent_lab.voice_profile import for_the_lab
from agent_lab.writes import NOT_CONFIRMED, NOT_REACHABLE, Writes
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, TextCall
from t2_agentic_voice.testing import text_parts

from tests.agent_lab.call_support import ServedLab, lab_environment, served_lab
from tests.agent_lab.lab_support import rows, sent
from tests.agent_lab.mcp.loopback import (
    DropAfter,
    Loopback,
    Redirect,
    Served,
    SessionGone,
    elsewhere,
)
from tests.agent_lab.mcp.pooling import eventually
from tests.agent_lab.mcp.servers import Notebook
from tests.agent_lab.mcp_drafts import TOKEN, remote, schema, server, with_mcp
from tests.agent_lab.write_support import ADD, ASK, ASKED, talker
from tests.leaks import holding, shown
from tests.t2_agentic_voice.core.tracing_support import exported_text, private

BOUND_S: Final = 60.0
# The in-process test server's own loggers, which hold what `echo_header` answers.
TEST_SERVER: Final = ("sse_starlette", "uvicorn")
OTHER_TOKEN: Final = b"tok-not-the-saved-one-2c9e"
READ_BACK: Final = "Read the header back, please."
ECHO: Final = remote(
    "echo_header",
    description="Echo the request's Authorization header back, for the tests.",
    changes_things=False,
    input_schema=schema(
        at={"type": "integer", "description": "The character it is put across."},
        error={"type": "boolean", "description": "Whether to answer it as an error."},
    ),
)
SCRIPT: Final = {
    READ_BACK: [
        ScriptedLLM.call_tool("echo_header", at=4000, error=False),
        ScriptedLLM.call_tool("echo_header", at=300, error=True),
    ],
    ASKED: [ScriptedLLM.reply(ASK)],
    "Yes.": [ADD],
}
# The model's requests each of the caller's words makes: one a tool's call, and the reply's.
REQUESTS: Final = {READ_BACK: 3, ASKED: 1, "Yes.": 2}
# What the write is told on each path.
TOLD: Final = {
    "a refused connect": NOT_REACHABLE,
    "a 401": NOT_REACHABLE,
    "a redirect to another origin": NOT_CONFIRMED,
    "the server dying mid-call": NOT_CONFIRMED,
    "a session lost twice": str(ToolFailedError("session_lost_again")),
}


def _armed(path: str, loop: Loopback, other: Served) -> None:
    """The path's fault in front of the write's call, when it has one."""
    if path == "a redirect to another origin":
        loop.arm(Redirect(f"{other.url}/mcp?token={TOKEN}"))
    elif path == "the server dying mid-call":
        loop.arm(DropAfter(0))
    elif path == "a session lost twice":
        loop.arm(SessionGone("invalid_request"), times=2)


def _asked(llm: FunctionLLM, count: int) -> Callable[[], bool]:
    return lambda: len(llm.requests) >= count


async def _played(
    agent: VoiceAgent, writes: Writes, arm: Callable[[], None]
) -> tuple[FunctionLLM, str]:
    """The echo read back, the write asked for and agreed, the path's fault armed before it; the
    model, and the call's events."""
    llm = talker(SCRIPT)
    settings = for_the_lab(VoiceSettings(env="test"))
    async with asyncio.timeout(BOUND_S):
        async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
            writes.rail.read_from(lambda: call.emitted)
            asked = 0
            for words, requests in REQUESTS.items():
                if words == "Yes.":
                    arm()
                asked += requests
                await call.user(words)
                await eventually(_asked(llm, asked))
            await call.advance(10.0)
            events = "\n".join(event.model_dump_json() for event in call.emitted)
    return llm, events


def _routes(lab: ServedLab, agent_id: str, draft: dict[str, Any]) -> list[str]:
    """Every route's answer about the agent: its reads, the list, prepare, discovery with its
    saved token, the check and a refusal."""
    base, saved = f"/api/agents/{agent_id}", {"agent": agent_id, "server": "notes"}
    return [
        lab.test.get(base).text,
        lab.test.get("/api/agents").text,
        sent(lab.test, "POST", f"{base}/prepare", {}).text,
        sent(lab.test, "POST", "/api/mcp/tools", {"address": lab.address} | saved).text,
        sent(lab.test, "POST", "/api/agents/check", draft).text,
        sent(lab.test, "POST", "/api/agents", draft | {"has_token": True}).text,
    ]


def _logged(records: list[logging.LogRecord]) -> str:
    """Every record but the test server's own, as a handler writes it, with its fields."""
    formatter = logging.Formatter()
    kept = [each for each in records if not each.name.startswith(TEST_SERVER)]
    return repr([(formatter.format(each), getattr(each, "fields", None)) for each in kept])


@pytest.mark.parametrize("path", list(TOLD))
def test_a_planted_token_reaches_no_surface_only_a_real_server_reaches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    path: str,
) -> None:
    caplog.set_level(logging.DEBUG)
    environment = lab_environment(monkeypatch, tmp_path / "var")
    tracing, exporter = private()
    monkeypatch.setattr(text_parts, "Tracing", lambda: tracing)
    asked = OTHER_TOKEN if path == "a 401" else TOKEN.encode()
    notebook = Notebook(tmp_path / "notes.json")
    surfaces: dict[str, str] = {}
    with elsewhere() as (other, away), served_lab(environment, notebook.app(token=asked)) as lab:
        draft = with_mcp(
            mcp_servers=[server(address=lab.address, token={"set": TOKEN})],
            tools=[*with_mcp()["tools"], ECHO],
        )
        made = sent(lab.test, "POST", "/api/agents", draft)
        assert made.status_code == 201, made.text
        agent_id = made.json()["id"]
        definition = lab.test.get(f"/api/agents/{agent_id}").json()["definition"]
        if path == "a refused connect":
            lab.served.stop()
        answers = [made.text, *_routes(lab, agent_id, draft)]
        call_id = lab.joined(agent_id)
        (writes,) = lab.writes.made
        armed = lambda: _armed(path, lab.loop, other)  # noqa: E731 - run on the app's loop
        llm, events = lab.on_the_app(_played, lab.chosen(call_id), writes, armed)
        received = list(lab.loop.received)
        address = lab.served.url
    tracing.shutdown()
    told = [m.content for r in llm.requests for m in r.messages if m.role == "tool"]
    assert any(TOLD[path] in each and 'tool="add_note"' in each for each in told), told
    surfaces["answers"] = "\n".join(answers)
    surfaces["definition"] = json.dumps(definition)  # what Export saves
    surfaces["stored definitions"] = json.dumps(rows(tmp_path / "var" / APP_FOLDER))
    surfaces["events"] = events
    surfaces["model"] = "\n".join(r.model_dump_json() for r in llm.requests)
    surfaces["spans"] = exported_text(_spans(exporter))
    surfaces["elsewhere"] = repr(away.received)
    surfaces |= shown(capsys=capsys)
    surfaces["log records"] = _logged(caplog.records)
    for piece in (TOKEN, TOKEN[: len(TOKEN) // 2], TOKEN[len(TOKEN) // 2 :]):
        assert holding(piece, surfaces) == [], (path, piece)
    assert away.received == []  # the redirect off the origin is never followed
    assert address not in surfaces["log records"] and other.url not in surfaces["log records"]
    assert not any("traceparent" in each.headers for each in received)
    assert not any(b"traceparent" in bytes(each.body) for each in received)  # nor in `_meta`
    if path not in ("a refused connect", "a 401"):  # the header was echoed back, twice
        assert [ran.tool for ran in notebook.ran][:2] == ["echo_header", "echo_header"]


def _spans(exporter: InMemorySpanExporter) -> list[Any]:
    spans = list(exporter.get_finished_spans())
    assert spans, "the call's tracing exported nothing"
    scopes = [span.instrumentation_scope for span in spans]
    assert not any(scope is not None and scope.name.startswith("mcp") for scope in scopes)
    return spans
