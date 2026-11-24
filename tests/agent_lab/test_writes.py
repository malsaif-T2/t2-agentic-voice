"""Agent Lab's write tools and their rail (agent_lab/writes.py, rail.py; D-142, the owner's
ruling 4), adversarial, on the fake pool (fake_pool.py) and the call's events as the runtime
gives them:

- **The rail**: a write the model calls on the caller's first words after the greeting is
  refused, and so is one with no reply of the agent's to a caller's turn ended, or no turn of
  the caller's after it; a reply cut by a later turn, or one a later turn began over, passes; a
  refusal starts it again, so a retry with no new turn is refused again; an ended call's events
  are dropped, and at most `MAX_CALLS` calls are kept.
- **The four fixed lines**, word for word, each for its case and nothing sent where none is:
  (a) the rail's refusal; (b) a write on a link already down, nothing changed; (c) a write whose
  end is not known (each of the outcome's four kinds), the tool then locked for the call, its
  later calls told (c) and never sent; (d) a second call while the same tool's first still runs,
  refused at once with nothing sent and nothing waiting; a tool that failed in the pool's words
  and not locked; a result the server marked an error passed on.
- **Bounds**: an MCP write sent within 20 s, its runner's timeout 21 s, so the pool's outcome
  answers first; a barge-in never cuts one; no claim phrases.
- **`caller_agreed`**, off by default: on, each write's schema gains it required and boolean; a
  write with it false (or missing true) is refused (a) with nothing sent and the rail started
  again; it never reaches the server, a server's own property of that name sent under its name.
- **The write line** names the writes, word for word as plan 012 gives it; a description ends
  with the write's sentence."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import pytest
from agent_lab.compose import UNLINKED
from agent_lab.definition import McpTool
from agent_lab.mcp.discover import DiscoveryError
from agent_lab.mcp.protocol import (
    EndUnknownError,
    LinkDownError,
    ServerRef,
    ToolFailedError,
    bounds,
)
from agent_lab.rail import MAX_CALLS, Rail
from agent_lab.writes import (
    AGREED,
    AGREED_TOLD,
    CALLER_AGREED,
    DESCRIPTION_END,
    NOT_CONFIRMED,
    NOT_REACHABLE,
    NOT_YET,
    STILL_RUNNING,
    Writes,
    agreed_schema,
    described,
    mcp_write,
    write_line,
)
from pydantic import JsonValue
from t2_agentic_voice import CallContext, Caller, Tool, ToolError
from t2_agentic_voice.events import AgentSpeechEnded, CallEnded, Event, UserTurnEnded

from tests.agent_lab.fake_pool import FakePool, FakeServer, NoTokens, answers, held, raising
from tests.agent_lab.mcp_drafts import DEMO, remote, schema

CALL = "call-1"
AT = datetime(2026, 11, 24, 10, 0, tzinfo=UTC)
NOTES = ServerRef(agent_id="lab-k3m9x2pq", key="notes", address=DEMO, tools=("add_note",))


def said(turn: int | None, text: str = "Shall I add it?", played: float = 1.0) -> Event:
    return AgentSpeechEnded(call_id=CALL, turn_id=turn, at=AT, text=text, played_fraction=played)


def heard(turn: int, words: str = "Yes.", played: str | None = None) -> Event:
    return UserTurnEnded(call_id=CALL, turn_id=turn, at=AT, heard=words, reply_played=played)


def ended() -> Event:
    report = {"call_id": CALL, "agent": "lab-k3m9x2pq", "started_at": AT, "ended_at": AT}
    return CallEnded.model_validate(
        {"call_id": CALL, "at": AT, "report": report | {"ended_by": "hangup"}}
    )


def _entry(**fields: Any) -> McpTool:
    return McpTool.model_validate(remote(**fields))


def _pool(**tools: Any) -> FakePool:
    return FakePool(NoTokens(), {DEMO: FakeServer(tools=dict(tools))})


async def _seen(rail: Rail, *events: Event) -> None:
    for event in events:
        await rail.observed(event)


async def _called(tool: Tool, **given: JsonValue) -> JsonValue:
    """`tool` called as the library's runner calls it: its arguments parsed by its parameters,
    given by field name, with the call's context (`call_id`, `CALL` unless given)."""
    call_id = str(given.pop("call_id", CALL))
    parsed = tool.parameters.model_validate(given)
    fields = {name: getattr(parsed, name) for name in type(parsed).model_fields}
    context = CallContext(caller=Caller(subject="lab-caller"), call_id=call_id, language="en")
    value: JsonValue = await tool.function(context, **fields)
    return value


async def _refused(tool: Tool, **given: JsonValue) -> str:
    with pytest.raises(ToolError) as refused:
        await _called(tool, **given)
    return refused.value.message


def _agreed() -> Sequence[Event]:
    """A reply to the caller's turn 0 that ended, and the caller's yes after it."""
    return (said(None, "Hello."), heard(0, "Add a note: milk."), said(0), heard(1))


def test_the_lines_are_the_plans_word_for_word() -> None:
    assert write_line(["add_note", "delete_note"]) == (
        "Some tools change things (add_note, delete_note): before using one, say in one short "
        "sentence what it will do and ask; use it once the caller clearly agrees, and never say "
        "it is done before its answer says so."
    )
    assert write_line([]) is None
    assert DESCRIPTION_END == (
        "It changes something for the caller: use it only after the caller agreed to exactly this."
    )
    assert NOT_YET == (
        "Not done yet, and nothing failed: say in one short sentence what it will do and ask the "
        "caller; use it once they agree."
    )
    assert NOT_REACHABLE == "Not done: that service is not reachable just now. Nothing was changed."
    assert NOT_CONFIRMED == (
        "It may or may not have gone through: tell the caller you could not confirm it."
    )
    assert STILL_RUNNING == (
        "Still working on the earlier request: wait for its answer before asking again."
    )
    assert AGREED_TOLD == (
        "true only when the caller clearly agreed to exactly this, after you asked"
    )
    assert described("Add a note") == f"Add a note. {DESCRIPTION_END}"
    assert described("Add a note.  ") == f"Add a note. {DESCRIPTION_END}"


def test_an_mcp_write_is_bound_as_a_write_and_finishes_over_a_barge_in() -> None:
    pool = _pool(add_note=answers({"id": 1}))
    tool = mcp_write(_entry(), server=NOTES, pool=pool, writes=Writes())
    assert tool.timeout_s == bounds(changes_things=True).runner_s == 21.0
    assert tool.on_interrupt == "finish" and tool.claims is None
    assert tool.description.endswith(DESCRIPTION_END)
    assert tool.tool_schema().parameters == _entry().input_schema
    assert AGREED not in str(tool.tool_schema().parameters) and not CALLER_AGREED


@pytest.mark.parametrize(
    ("events", "passes"),
    [
        ((said(None, "Hello."), heard(0, "Add a note: milk.")), False),  # the first words
        ((said(None, "Hello."), heard(0), said(0)), False),  # no turn after the reply
        ((said(None, "Hello."), heard(0), heard(1)), False),  # no reply to a turn ended
        ((said(None, "Hello."), heard(0), said(0), heard(1)), True),
        ((said(None, "Hello."), heard(0), heard(1), said(0, played=0.4)), True),  # cut by it
        ((said(None, "Hello."), heard(0), heard(1, played="Shall I"), said(0)), True),  # over it
        ((said(None, "Hello."), heard(0), heard(1, played="Other"), said(0)), False),
        ((said(None, "Hello."), heard(0), said(0), heard(1, words="  ")), False),  # none heard
    ],
)
def test_the_rail_reads_a_reply_ended_and_the_caller_after_it(
    events: Sequence[Event], passes: bool
) -> None:
    rail = Rail()
    asyncio.run(_seen(rail, *events))
    assert rail.passed(CALL, "add_note") is passes


def test_a_refusal_starts_the_rail_again_so_a_retry_with_no_new_turn_is_refused() -> None:
    rail = Rail()

    async def scene() -> list[bool]:
        await _seen(rail, said(None, "Hello."), heard(0), said(0), heard(1))
        found = [rail.passed(CALL, "add_note")]
        rail.refused(CALL, "add_note")
        found.append(rail.passed(CALL, "add_note"))
        found.append(rail.passed(CALL, "delete_note"))  # each tool's own
        await _seen(rail, said(1), heard(2))
        found.append(rail.passed(CALL, "add_note"))
        return found

    assert asyncio.run(scene()) == [True, False, True, True]


def test_an_ended_call_is_dropped_and_at_most_max_calls_are_kept() -> None:
    rail = Rail(max_calls=2)

    async def scene() -> None:
        await _seen(rail, *_agreed())
        assert rail.passed(CALL, "add_note") and len(rail) == 1
        await rail.observed(ended())
        assert len(rail) == 0 and not rail.passed(CALL, "add_note")
        for n in range(3):
            await rail.observed(heard(0).model_copy(update={"call_id": f"call-{n}"}))
        assert len(rail) == 2

    asyncio.run(scene())
    assert MAX_CALLS == 64


def test_each_fixed_line_for_its_case_and_nothing_sent_where_none_is() -> None:
    async def scene() -> None:
        pool = _pool(add_note=answers({"id": 7}))
        writes = Writes()
        tool = mcp_write(_entry(), server=NOTES, pool=pool, writes=writes)
        assert await _refused(tool, text="milk") == NOT_YET  # (a): only the greeting so far
        assert pool.ran == []
        await _seen(writes.rail, *_agreed())
        assert await _called(tool, text="milk") == {"id": 7}
        assert [(r.name, r.arguments, r.ending) for r in pool.ran] == [
            ("add_note", {"text": "milk"}, "ended")
        ]
        (made,) = writes.rail.ledger(CALL).made
        assert (made.tool, made.arguments) == ("add_note", {"text": "milk"})
        pool.servers[DEMO].up = False
        assert await _refused(tool, text="eggs") == NOT_REACHABLE  # (b)
        assert len(pool.ran) == 1 and "add_note" not in writes.rail.ledger(CALL).locked

    asyncio.run(scene())


@pytest.mark.parametrize(
    "kind", ["connection_closed", "request_timeout", "timed_out", "not_answered"]
)
def test_a_write_whose_end_is_not_known_is_told_so_and_locked_for_the_call(kind: Any) -> None:
    async def scene() -> None:
        pool = _pool(add_note=raising(EndUnknownError(kind)))
        writes = Writes()
        tool = mcp_write(_entry(), server=NOTES, pool=pool, writes=writes)
        await _seen(writes.rail, *_agreed())
        assert await _refused(tool, text="milk") == NOT_CONFIRMED  # (c)
        await _seen(writes.rail, said(1), heard(2))  # the caller asks again
        pool.servers[DEMO].tools["add_note"] = answers({"id": 1})
        assert await _refused(tool, text="milk") == NOT_CONFIRMED  # locked: never sent again
        assert len(pool.ran) == 1 and writes.rail.ledger(CALL).locked == {"add_note"}
        assert await _refused(tool, call_id="call-2", text="milk") == NOT_YET  # another call's

    asyncio.run(scene())


def test_a_link_down_before_the_call_says_nothing_was_changed() -> None:
    async def scene() -> None:
        pool = _pool(add_note=raising(LinkDownError("not_reachable")))
        writes = Writes()
        tool = mcp_write(_entry(), server=NOTES, pool=pool, writes=writes)
        await _seen(writes.rail, *_agreed())
        assert await _refused(tool, text="milk") == NOT_REACHABLE
        assert writes.rail.ledger(CALL).locked == set()

    asyncio.run(scene())


def test_a_tool_that_failed_is_told_in_the_pools_words_and_a_servers_error_passed_on() -> None:
    async def scene() -> None:
        pool = _pool(add_note=raising(ToolFailedError("session_lost_again")))
        writes = Writes()
        tool = mcp_write(_entry(), server=NOTES, pool=pool, writes=writes)
        await _seen(writes.rail, *_agreed())
        lost = await _refused(tool, text="milk")
        assert lost == str(ToolFailedError("session_lost_again"))
        pool.servers[DEMO].tools["add_note"] = raising(ToolError("A note needs some text."))
        assert await _refused(tool, text="") == "A note needs some text."
        assert writes.rail.ledger(CALL).locked == set() and writes.rail.ledger(CALL).made == []

    asyncio.run(scene())


def test_a_second_call_while_the_first_runs_is_refused_at_once_with_nothing_sent() -> None:
    async def scene() -> None:
        gate = asyncio.Event()
        pool = _pool(add_note=held(gate, {"id": 1}))
        writes = Writes()
        tool = mcp_write(_entry(), server=NOTES, pool=pool, writes=writes)
        await _seen(writes.rail, *_agreed())
        first = asyncio.ensure_future(_called(tool, text="milk"))
        await asyncio.sleep(0)
        await _seen(writes.rail, heard(2, "Yes, add it."))  # the caller speaks again meanwhile
        assert await _refused(tool, text="milk") == STILL_RUNNING  # (d), nothing waits
        assert [r.ending for r in pool.ran] == ["running"]
        gate.set()
        assert await first == {"id": 1}
        assert [r.ending for r in pool.ran] == ["ended"]
        assert writes.rail.ledger(CALL).running == set()

    asyncio.run(scene())


def test_the_switch_adds_caller_agreed_and_a_false_one_never_reaches_the_server() -> None:
    async def scene() -> None:
        pool = _pool(add_note=answers({"id": 1}))
        writes = Writes(caller_agreed=True)
        tool = mcp_write(_entry(), server=NOTES, pool=pool, writes=writes)
        shown = tool.tool_schema().parameters
        properties = shown["properties"]
        assert isinstance(properties, dict)
        assert properties[AGREED] == {"type": "boolean", "description": AGREED_TOLD}
        assert shown["required"] == ["text", AGREED]
        await _seen(writes.rail, *_agreed())
        assert await _refused(tool, text="milk", caller_agreed=False) == NOT_YET
        assert await _refused(tool, text="milk", caller_agreed=True) == NOT_YET  # no new turn
        await _seen(writes.rail, said(1), heard(2))
        assert await _refused(tool, text="milk", caller_agreed="yes") == NOT_YET
        await _seen(writes.rail, said(2), heard(3))
        assert await _called(tool, text="milk", caller_agreed=True) == {"id": 1}
        assert [r.arguments for r in pool.ran] == [{"text": "milk"}]

    asyncio.run(scene())


def test_a_servers_own_caller_agreed_is_shown_under_another_name_and_sent_as_its_own() -> None:
    own = schema(text={"type": "string"}, caller_agreed={"type": "string"})
    shown, renamed = agreed_schema(own)
    assert set(shown["properties"]) == {"text", "caller_agreed_2", AGREED}
    assert shown["properties"]["caller_agreed_2"] == {"type": "string"}
    assert shown["required"] == ["caller_agreed_2", "text", AGREED]
    assert renamed == {"caller_agreed_2": AGREED}
    assert own["properties"].keys() == {"text", "caller_agreed"}  # the snapshot untouched
    taken = schema(caller_agreed={}, caller_agreed_2={})
    assert agreed_schema(taken)[1] == {"caller_agreed_3": AGREED}

    async def scene() -> None:
        pool = _pool(add_note=answers({"id": 1}))
        writes = Writes(caller_agreed=True)
        tool = mcp_write(_entry(input_schema=own), server=NOTES, pool=pool, writes=writes)
        await _seen(writes.rail, *_agreed())
        given: dict[str, JsonValue] = {"text": "milk", "caller_agreed_2": "own", AGREED: True}
        assert await _called(tool, **given) == {"id": 1}
        assert [r.arguments for r in pool.ran] == [{"text": "milk", "caller_agreed": "own"}]

    asyncio.run(scene())


def test_a_write_cut_off_with_its_call_is_locked_as_one_whose_end_is_not_known() -> None:
    async def scene() -> None:
        pool = _pool(add_note=held(asyncio.Event(), {"id": 1}))
        writes = Writes()
        tool = mcp_write(_entry(), server=NOTES, pool=pool, writes=writes)
        await _seen(writes.rail, *_agreed())
        running = asyncio.ensure_future(_called(tool, text="milk"))
        await asyncio.sleep(0)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        assert [r.ending for r in pool.ran] == ["cancelled"]
        ledger = writes.rail.ledger(CALL)
        assert ledger.locked == {"add_note"} and ledger.running == set()

    asyncio.run(scene())


def test_an_agent_built_to_be_shown_says_its_server_is_not_reachable() -> None:
    """compose.py's `UNLINKED`, the pool of an agent built with none (the check route's preview,
    the scenario checks): its writes and connects reach nothing."""

    async def scene() -> None:
        writes = Writes()
        tool = mcp_write(_entry(), server=NOTES, pool=UNLINKED, writes=writes)
        await _seen(writes.rail, *_agreed())
        assert await _refused(tool, text="milk") == NOT_REACHABLE
        assert await UNLINKED.connect(NOTES) == "not_reachable"
        with pytest.raises(DiscoveryError) as refused:
            await UNLINKED.discover(DEMO)
        assert refused.value.kind == "not_reachable"
        await UNLINKED.keep([NOTES])
        await UNLINKED.aclose()

    asyncio.run(scene())
