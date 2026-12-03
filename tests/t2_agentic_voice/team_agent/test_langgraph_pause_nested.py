"""Their pauses after a restart, and pauses inside a sub-agent (adapters/langgraph_pause.py,
adapters/langgraph_repair.py, D-152). A run that resumed a pause and was cut closes the pause and
never answers it again, so the approved write runs once: in a sub-agent's tool (R2), in a tool a
step calls (R2), in a job's approval (R1), and in an approval of one call (R5). A team's
`on_pause` decides every pause, one with a text `question` too, so a pause inside a sub-agent
(R7) is said in the team's words and resumed once with the team's value; when it gives no voice,
the text is said as it is. After a stop said alone, the team's `after_stop` makes the value the
pause is resumed with, once, from the caller's next words, and no new turn follows; a cut of
that run is closed, its result naming what the sub-agent's tool returned. Without it, or when
it raises, the stop closes the pause and the words go as a new turn. Words cut while
`after_stop` or the close works, before their run began, still come after the stop: the next
words join them and go the same way. These tests run on real time and threads."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from typing import Any

import pytest
from t2_agentic_voice import PauseContext, PauseVoice
from t2_agentic_voice.adapters import langgraph_repair, langgraph_threads
from t2_agentic_voice.adapters.langgraph_threads import STOPPED
from t2_agentic_voice.domain.ports.brain import BrainPause

from tests.t2_agentic_voice.team_agent.fake_agent import FakeAgent, FakeCall, FakeReply, json_reply
from tests.t2_agentic_voice.team_agent.langgraph_support import (
    collect,
    cut,
    opened,
    said,
    turn,
    until,
)
from tests.t2_agentic_voice.team_agent.replicas import (
    APPROVAL,
    isolated,
    job_graph,
    job_inputs,
    stock_graph,
)
from tests.t2_agentic_voice.team_agent.write_replicas import (
    QUESTION,
    approval_graph,
    supervisor_graph,
)
from tests.t2_agentic_voice.team_agent.write_support import Minded

APPLY = FakeCall(name="execute_proposal", args={"proposal_id": "P-7"})


def _analyst(messages: Any) -> FakeReply | str:
    """R2's sub-agent: asks to apply P-7 for each new request, then says it is applied."""
    return "Applied P-7." if messages[-1].type == "tool" else FakeReply(calls=(APPLY,))


def _approving(heard: list[str], line: str, value: object) -> Callable[..., PauseVoice]:
    """A team's `on_pause` of two parameters that says `line` and answers `value`."""

    def answer(words: str) -> object:
        heard.append(words)
        return value

    def on_pause(pause: object, context: PauseContext) -> PauseVoice:
        return PauseVoice(line=line, answer=answer)

    return on_pause


def test_r2s_pause_in_a_sub_agents_tool_is_said_and_resumed_once() -> None:
    stock = stock_graph(analyst=Minded(_analyst))
    heard: list[str] = []
    call = opened(stock.graph, speak="final", on_pause=_approving(heard, "Apply P-7?", "approved"))

    async def scene() -> tuple[list[Any], str]:
        asked = await collect(call, turn("apply P-7"))
        return asked, said(await collect(call, turn("yes")))

    asked, answer = asyncio.run(scene())
    assert asked == [BrainPause(line="Apply P-7?")] and answer == isolated("Applied P-7.")
    assert heard == ["yes"] and stock.effects.done == ["applied"]


def test_f6_a_resumed_pause_in_a_sub_agent_cut_after_the_write_is_closed() -> None:
    stock = stock_graph(analyst=Minded(_analyst))
    heard: list[str] = []
    call = opened(stock.graph, speak="final", on_pause=_approving(heard, "Apply P-7?", "approved"))
    held = stock.gates["analysis"]

    async def scene() -> list[Any]:
        try:
            await collect(call, turn("apply P-7"))
            held.shut()
            await cut(call, turn("yes"), lambda seen: held.reached >= 1)
        finally:
            held.open()
        return await collect(call, turn("and the report", "yes"))

    again = asyncio.run(scene())
    assert heard == ["yes"] and stock.effects.done == ["applied"]
    assert stock.resolver.inputs[-1] == ("human:apply P-7", "human:and the report")
    assert again == [BrainPause(line="Apply P-7?")]  # their agent asks again


def test_f7_a_resumed_pause_in_a_tool_a_step_calls_cut_after_the_write_is_closed() -> None:
    resolver = FakeAgent(
        [
            json_reply({"language": "Arabic", "steps": ["email"], "send": True}),
            json_reply({"language": "Arabic", "steps": ["analysis"]}),
        ]
    )
    stock = stock_graph(resolver=resolver)
    heard: list[str] = []
    on_pause = _approving(heard, "Send it?", {"decision": "approved"})
    call = opened(stock.graph, speak="final", on_pause=on_pause, writes=["email"])
    held = stock.gates["email sent"]

    async def scene() -> None:
        try:
            assert await collect(call, turn("mail it")) == [BrainPause(line="Send it?")]
            held.shut()
            await cut(call, turn("yes"), lambda seen: held.reached >= 1)
        finally:
            held.open()
        await collect(call, turn("and the report", "yes"))

    asyncio.run(scene())
    assert heard == ["yes"] and stock.effects.done == ["email sent"]
    assert resolver.inputs[-1] == ("human:mail it", "human:and the report")


def test_f8_a_resumed_approval_cut_after_the_write_is_closed_and_asked_again() -> None:
    job = job_graph()
    heard: list[str] = []
    on_pause = _approving(heard, str(APPROVAL["message"]), True)
    call = opened(job.graph, inputs=job_inputs, on_pause=on_pause)
    job.register(call._thread)
    held = job.gates["sent"]

    async def scene() -> list[Any]:
        try:
            await collect(call, turn("order paper"))
            held.shut()
            await cut(call, turn("yes"), lambda seen: held.reached >= 1)
        finally:
            held.open()
        await until(lambda: held.passed >= 1)
        return await collect(call, turn("and pens", "yes"))

    again = asyncio.run(scene())
    assert job.effects.done.count("sent") == 1 and heard == ["yes"]
    assert again == [BrainPause(line=str(APPROVAL["message"]))]


def _per_call(heard: list[str]) -> Callable[[Any], PauseVoice]:
    """The team's `on_pause` for an approval of one call (`ToolApprovalRequest`)."""

    def on_pause(value: Any) -> PauseVoice:
        def answer(words: str) -> object:
            heard.append(words)
            return {"type": "approve" if words.startswith("yes") else "reject"}

        return PauseVoice(line=f"Shall I book {value['args']['restaurant']}?", answer=answer)

    return on_pause


def test_r5_an_approval_of_one_call_is_said_and_answered_once_even_when_cut() -> None:
    r5 = approval_graph()
    heard: list[str] = []
    call = opened(r5.graph, on_pause=_per_call(heard))
    held = r5.gates["booked"]

    async def scene() -> list[Any]:
        try:
            asked = await collect(call, turn("book Najd"))
            held.shut()
            await cut(call, turn("yes"), lambda seen: held.reached >= 1)
        finally:
            held.open()
        await collect(call, turn("for five", "yes"))
        return asked

    assert asyncio.run(scene()) == [BrainPause(line="Shall I book Najd?")]
    assert heard == ["yes"] and r5.effects.done == ["booked"]
    assert r5.agent.inputs[-1] == (
        "human:book Najd",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:yes for five",
    )


def _deciding(
    asked: list[object], after_stop: Callable[[str], object] | None = None
) -> Callable[[object], PauseVoice]:
    """The team's `on_pause` for R7's approval: its question, and `{"approved": ...}` from the
    caller's words (ag-ui's deepagents sub-agent reads only `{"approved": True}` as a yes)."""

    def on_pause(value: Any) -> PauseVoice:
        asked.append(value)
        return PauseVoice(
            line=value["question"],
            answer=lambda words: {"approved": words.lower().startswith("yes")},
            after_stop=after_stop,
        )

    return on_pause


def test_on_pause_decides_a_pause_with_a_text_question_inside_a_sub_agent() -> None:
    r7 = supervisor_graph(approval=True)
    asked: list[object] = []
    call = opened(r7.graph, on_pause=_deciding(asked))

    async def scene() -> tuple[list[Any], str]:
        paused = await collect(call, turn("book a table for four"))
        return paused, said(await collect(call, turn("Yes, approve it.")))

    paused, answer = asyncio.run(scene())
    assert paused == [BrainPause(line=QUESTION)] and len(asked) == 1
    assert answer == "Booked Najd for 4." and r7.effects.done == ["booked"]


def test_a_text_pause_the_teams_on_pause_gives_no_voice_for_is_said_as_it_is() -> None:
    r7 = supervisor_graph(approval=True)
    asked: list[object] = []
    call = opened(r7.graph, on_pause=lambda value: asked.append(value))

    async def scene() -> tuple[list[Any], str]:
        paused = await collect(call, turn("book a table for four"))
        return paused, said(await collect(call, turn("yes")))

    assert asyncio.run(scene()) == ([BrainPause(line=QUESTION)], "Not booked.")
    assert len(asked) == 1 and r7.effects.done == []  # the words as they are: no approval


def _declining(stops: list[str]) -> Callable[[str], object]:
    """The team's `after_stop`: a decline that carries the caller's words."""

    def after_stop(words: str) -> object:
        stops.append(words)
        return {"approved": False, "text": words}

    return after_stop


def test_f9_after_a_stop_the_teams_value_resumes_the_pause_once_with_no_new_turn() -> None:
    r7 = supervisor_graph(approval=True)
    stops: list[str] = []
    call = opened(r7.graph, on_pause=_deciding([], _declining(stops)))

    async def scene() -> str:
        await collect(call, turn("book a table for four"))
        return said(await collect(call, turn("make it eight thirty", after_stop=True)))

    resumed = "Not booked; the caller said: make it eight thirty"
    assert asyncio.run(scene()) == resumed and stops == ["make it eight thirty"]
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        f"tool:{resumed} for=call-0-0",
    )
    assert r7.effects.done == []


def test_f9_a_cut_of_the_run_the_teams_value_resumed_is_closed() -> None:
    r7 = supervisor_graph(approval=True)
    stops: list[str] = []
    call = opened(r7.graph, on_pause=_deciding([], _declining(stops)))
    held = r7.gates["booked"]

    async def scene() -> None:
        await collect(call, turn("book a table for four"))
        try:
            held.shut()
            stopped = turn("make it eight thirty", after_stop=True)
            await cut(call, stopped, lambda seen: held.reached >= 1)
        finally:
            held.open()
        await until(lambda: held.passed >= 1)
        await collect(call, turn("never mind", "make it eight thirty"))

    asyncio.run(scene())
    assert stops == ["make it eight thirty"]
    declined = 'book returned "Not booked; the caller said: make it eight thirty"'
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED}\nFinished inside it: {declined} for=call-0-0",
        "human:never mind",
    )


@pytest.mark.parametrize("after_stop", [None, "raises"], ids=["none", "raises"])
def test_without_a_working_after_stop_a_stop_closes_the_pause(after_stop: str | None) -> None:
    def broken(words: str) -> object:
        raise ValueError("the team's hook broke")

    r7 = supervisor_graph(approval=True)
    call = opened(r7.graph, on_pause=_deciding([], broken if after_stop else None))

    async def scene() -> None:
        await collect(call, turn("book a table for four"))
        await collect(call, turn("something else", after_stop=True))

    asyncio.run(scene())
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:something else",
    )
    assert r7.effects.done == []


async def _stop_cut_then_more(call: Any, entered: Callable[[], bool]) -> str:
    """R7 asks; a stop, then words cut once `entered` says so, before their run began; then
    more words, which join them."""
    await collect(call, turn("book a table for four"))
    stopped = asyncio.create_task(collect(call, turn("make it eight thirty", after_stop=True)))
    await until(entered)
    stopped.cancel()
    await asyncio.gather(stopped, return_exceptions=True)
    return said(await collect(call, turn("for six", "make it eight thirty")))


def test_a_cut_while_after_stop_works_still_counts_the_stop() -> None:
    r7 = supervisor_graph(approval=True)
    stops: list[str] = []
    release, declining = threading.Event(), _declining(stops)

    def held(words: str) -> object:
        made = declining(words)
        release.wait(5)
        return made

    call = opened(r7.graph, on_pause=_deciding([], held))

    async def scene() -> str:
        try:
            return await _stop_cut_then_more(call, lambda: bool(stops))
        finally:
            release.set()

    resumed = "Not booked; the caller said: make it eight thirty for six"
    assert asyncio.run(scene()) == resumed
    assert stops == ["make it eight thirty", "make it eight thirty for six"]
    assert r7.supervisor.inputs[-1][-1] == f"tool:{resumed} for=call-0-0"


def test_a_cut_while_a_stop_closes_the_pause_still_closes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r7 = supervisor_graph(approval=True)
    call = opened(r7.graph, on_pause=_deciding([]))
    real, reached = langgraph_threads.closing, list[bool]()

    async def closing(*args: Any, **options: Any) -> Any:  # the stop's close: held, then cut
        reached.append(True)
        if len(reached) == 1:
            await asyncio.sleep(10)
        return await real(*args, **options)

    monkeypatch.setattr(langgraph_repair, "closing", closing)
    asyncio.run(_stop_cut_then_more(call, lambda: bool(reached)))
    assert r7.supervisor.inputs[-1] == (
        "human:book a table for four",
        "ai: calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        "human:make it eight thirty for six",
    )
    assert r7.effects.done == []
