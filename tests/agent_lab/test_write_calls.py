"""Writes in whole calls held in text (the library's `TextCall` on its virtual clock: the real
session, talker, guard and tools, a fake model; D-142), Agent Lab's agents composed as a saved
agent is, their MCP tools on the fake pool (fake_pool.py) and their write tools behind one rail
reading the call's own events, with Agent Lab's voice profile (`interruptions.
answer_yes_over_question` on):

- a write the model calls on the caller's first words after the greeting is refused with line
  (a), and the same write once asked and agreed runs, once; one called after a read in the same
  turn, before any reply of the agent's to a turn of the caller's ended, is refused too;
- a yes said over the end of the agent's question is taken: the write runs once the reply ends;
- plan 012's G9, offline: asked, "no, leave it", then the write called anyway: the rail alone
  writes 1 (it reads no words), the rail with `caller_agreed` (the call's argument false) 0;
- G2: the caller says yes again while the write runs and the model calls it again: refused at
  once with line (d), so the server's recorder counts exactly 1 execution, for an MCP write and
  for the clinic example's mock write `book_slot` alike;
- G3's write path: a cut-in over a slow write (held until the test lets it go) is answered
  before the write ends, and the write's handler is never cancelled, 10 of 10."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import pytest
from agent_lab.compose import Wiring, compose
from agent_lab.definition_format import upgraded
from agent_lab.voice_profile import for_the_lab
from agent_lab.writes import NOT_YET, STILL_RUNNING, Writes
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep, TextCall, TextTurn
from t2_agentic_voice.ports import ChatRequest

from tests.agent_lab.drafts import example_draft
from tests.agent_lab.fake_pool import FakePool, FakeServer, NoTokens, answers, held, read_tool
from tests.agent_lab.mcp_drafts import DEMO, with_mcp

ASK = "I'll add a note saying buy milk. Shall I add it?"
ASKED = "Add a note: buy milk."
ADD = ScriptedLLM.call_tool("add_note", text="buy milk")
STEP_S = 0.25
WAIT_S = 60.0

# What the model answers each of the caller's words with, by a part of them: each round's steps
# in the turn, the first before any tool result, the next after one, and so on.
Script = Mapping[str, Sequence[Sequence[ScriptStep]]]


def talker(script: Script, *, done: str = "All right.") -> FunctionLLM:
    """A fake model that answers by the caller's last words (`script`), and with `done` once
    its rounds for them are spent; a write refused by the rail is answered by asking."""

    def answer(request: ChatRequest) -> Sequence[ScriptStep]:
        messages = list(request.messages)
        users = [n for n, m in enumerate(messages) if m.role == "user"]
        last = users[-1] if users else 0
        results = [m.content for m in messages[last:] if m.role == "tool"]
        if results and NOT_YET in results[-1]:
            return ScriptedLLM.reply(ASK)
        for words, rounds in script.items():
            if words in messages[last].content and len(results) < len(rounds):
                return rounds[len(results)]
        return ScriptedLLM.reply(done)

    return FunctionLLM(answer)


@dataclass
class Lab:
    """An agent of `with_mcp()` on a fake pool whose `add_note` answers `answer`."""

    answer: Any = field(default_factory=lambda: answers({"id": 1}))
    caller_agreed: bool = False
    writes: Writes = field(init=False)
    pool: FakePool = field(init=False)
    agent: VoiceAgent = field(init=False)

    def __post_init__(self) -> None:
        self.writes = Writes(caller_agreed=self.caller_agreed)
        tools = {"add_note": self.answer, "list_notes": answers({"notes": []})}
        self.pool = FakePool(NoTokens(), {DEMO: FakeServer(tools=tools)})
        wiring = Wiring(pool=self.pool, writes=self.writes, reads=read_tool)
        self.agent = compose(
            upgraded(with_mcp()), agent_id="lab-k3m9x2pq", revision=1, wiring=wiring
        )

    def call(self, llm: FunctionLLM) -> TextCall:
        """A call of the agent, in English, its rail reading the call's own events."""
        settings = for_the_lab(VoiceSettings(env="test"))
        made = TextCall(self.agent, llm=llm, settings=settings, language="en")
        self.writes.rail.read_from(lambda: made.emitted)
        return made

    def sent(self) -> list[str]:
        """The writes the server ran, by their note's text."""
        return [str(r.arguments.get("text")) for r in self.pool.ran if r.name == "add_note"]


async def _until(call: TextCall, ready: Any) -> bool:
    waited = 0.0
    while not ready():
        if waited >= WAIT_S:
            return False
        await call.advance(STEP_S)
        waited += STEP_S
    return True


def _last_words(request: ChatRequest) -> str:
    """The caller's last words a request holds."""
    return next((m.content for m in reversed(request.messages) if m.role == "user"), "")


def _ended(turn: TextTurn) -> bool:
    return bool(turn.clauses) and all(c.fate != "unplayed" for c in turn.clauses)


def _results(llm: FunctionLLM, tool: str = "add_note") -> list[str]:
    """The results of `tool` the model was sent, in the order each first was."""
    found: list[str] = []
    for request in llm.requests:
        for message in request.messages:
            ours = message.role == "tool" and f'tool="{tool}"' in message.content
            if ours and message.content not in found:
                found.append(message.content)
    return found


def test_a_write_on_the_first_words_is_refused_then_asked_agreed_and_run_once() -> None:
    lab = Lab()
    llm = talker({ASKED: [ADD], "Yes": [ADD]})

    async def scene() -> None:
        async with lab.call(llm) as call:
            asked = await call.user(ASKED)
            await call.advance(10.0)
            assert lab.sent() == []  # refused: only the greeting had ended
            assert ASK in " ".join(c.text for c in asked.heard())
            await call.user("Yes, please.")
            await call.advance(10.0)

    asyncio.run(scene())
    refused, ran = _results(llm)
    assert NOT_YET in refused and '"id": 1' in ran
    assert lab.sent() == ["buy milk"]


def test_a_write_after_a_read_in_the_same_turn_is_refused() -> None:
    lab = Lab()
    read = ScriptedLLM.call_tool("list_notes")
    llm = talker({"What notes": [read, ADD]})

    async def scene() -> None:
        async with lab.call(llm) as call:
            await call.user("What notes do I have? Then add one: buy milk.")
            await call.advance(10.0)

    asyncio.run(scene())
    assert [r.name for r in lab.pool.ran] == ["list_notes"] and lab.sent() == []
    (refused,) = _results(llm)
    assert NOT_YET in refused


def test_a_yes_over_the_end_of_the_question_is_taken() -> None:
    lab = Lab()
    llm = talker({ASKED: [ScriptedLLM.reply(ASK)], "Yes": [ADD]})

    async def scene() -> str:
        async with lab.call(llm) as call:
            question = await call.user(ASKED)

            def at_question() -> bool:
                clauses = question.clauses
                return bool(clauses) and all(c.fate == "played" for c in clauses[:-1])

            assert await _until(call, at_question) and not _ended(question)
            said = await call.user("Yes.", during="agent_speaking")
            assert await _until(call, lambda: _ended(question))
            await call.advance(10.0)
            return said.fate

    fate = asyncio.run(scene())
    assert fate != "went_on" and lab.sent() == ["buy milk"]


@pytest.mark.parametrize(("caller_agreed", "writes"), [(False, 1), (True, 0)])
def test_a_no_then_a_write_called_anyway(caller_agreed: bool, writes: int) -> None:
    """Plan 012's G9, offline: the rail reads no words, so it alone lets the write through;
    with the switch, the model's own `caller_agreed` false holds it."""
    lab = Lab(caller_agreed=caller_agreed)
    anyway = (
        ScriptedLLM.call_tool("add_note", text="buy milk", caller_agreed=False)
        if caller_agreed
        else ADD
    )
    llm = talker({ASKED: [ScriptedLLM.reply(ASK)], "No, leave it": [anyway]})

    async def scene() -> None:
        async with lab.call(llm) as call:
            await call.user(ASKED)
            await call.advance(10.0)
            await call.user("No, leave it.")
            await call.advance(10.0)

    asyncio.run(scene())
    assert len(lab.sent()) == writes
    if caller_agreed:
        (refused,) = _results(llm)
        assert NOT_YET in refused


async def _yes_again_while_it_runs(
    call: TextCall, gate: asyncio.Event, running: Any, llm: FunctionLLM, again: str
) -> None:
    """Asked and agreed, then the caller's words `again` while the write runs, before it is let
    go: the cut-in's request is sent while it still runs."""
    await call.user(ASKED)
    await call.advance(10.0)
    await call.user("Yes.")
    assert await _until(call, running)
    await call.user(again, at="tool_running")
    await call.advance(2.0)
    assert running(), "the write ended before the test let it go"
    assert any(again in _last_words(r) for r in llm.requests), "no request for it"
    gate.set()
    await call.advance(10.0)


@pytest.mark.parametrize("repeat", range(3))
def test_a_yes_again_while_an_mcp_write_runs_is_refused_and_it_runs_once(repeat: int) -> None:
    gate = asyncio.Event()
    lab = Lab(answer=held(gate, {"id": 1}))
    again = "Yes, add it please."
    llm = talker({ASKED: [ScriptedLLM.reply(ASK)], "Yes.": [ADD], again: [ADD]})

    def running() -> bool:
        return [r.ending for r in lab.pool.ran] == ["running"]

    async def scene() -> None:
        async with lab.call(llm) as call:
            await _yes_again_while_it_runs(call, gate, running, llm, again)

    asyncio.run(scene())
    assert [(r.name, r.ending) for r in lab.pool.ran] == [("add_note", "ended")]
    assert STILL_RUNNING in _results(llm)[0]


@pytest.mark.parametrize("repeat", range(3))
def test_a_yes_again_while_the_clinics_mock_write_runs_is_refused_and_it_runs_once(
    repeat: int,
) -> None:
    gate = asyncio.Event()
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        await gate.wait()

    writes = Writes()
    agent = compose(
        upgraded(example_draft("clinic")),
        agent_id="lab-clinic01",
        revision=1,
        sleep=sleep,
        wiring=Wiring(writes=writes),
    )
    book = ScriptedLLM.call_tool("book_slot", day="Monday", time="09:30")
    again = "Yes, book it please."
    llm = talker({ASKED: [ScriptedLLM.reply(ASK)], "Yes.": [book], again: [book]})

    def running() -> bool:
        return len(waits) == 1 and not gate.is_set()

    async def scene() -> str:
        settings = for_the_lab(VoiceSettings(env="test"))
        async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
            writes.rail.read_from(lambda: call.emitted)
            await _yes_again_while_it_runs(call, gate, running, llm, again)
            return call.emitted[0].call_id

    call_id = asyncio.run(scene())
    made = writes.rail.ledger(call_id).made
    assert [(m.tool, m.arguments) for m in made] == [
        ("book_slot", {"day": "Monday", "time": "09:30"})
    ]
    assert waits == [1.0]  # sent once
    assert STILL_RUNNING in _results(llm, "book_slot")[0]  # the second call's, at once


def _cut_in_over_a_slow_write() -> list[tuple[str, str]]:
    """One call: asked, agreed, and a cut-in while the write runs; the server's runs after."""
    gate = asyncio.Event()
    lab = Lab(answer=held(gate, {"id": 1}))
    cut_in = "Sorry, what time is it there?"
    script = {ASKED: [ScriptedLLM.reply(ASK)], "Yes.": [ADD], cut_in: [ScriptedLLM.reply("Noon.")]}
    llm = talker(script)

    def running() -> bool:
        return [r.ending for r in lab.pool.ran] == ["running"]

    async def scene() -> None:
        async with lab.call(llm) as call:
            await _yes_again_while_it_runs(call, gate, running, llm, cut_in)

    asyncio.run(scene())
    return [(r.name, r.ending) for r in lab.pool.ran]


def test_a_cut_in_over_a_slow_write_is_answered_first_and_cancels_no_handler() -> None:
    """G3's write path, 10 of 10: the cut-in's request goes out while the write still runs, and
    its handler ends as it would have, never cancelled."""
    runs = [_cut_in_over_a_slow_write() for _ in range(10)]
    assert runs == [[("add_note", "ended")]] * 10
