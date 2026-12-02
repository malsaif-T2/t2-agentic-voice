"""The team-agent example's help desk (examples/team-agent, D-150), on a fake chat model, offline:
the voice agent says the graph's answer in a call; its tools are wired, the guides' search taking
its time through the sleep it is given, saying its own line first in the caller's language (the
run's `TeamAgent.LANGUAGE_KEY`), and none outside a call; each model call's prompt ends with the
turn's language in a call, an English question in a Saudi call answered in English, and is the
prompt alone outside one; and its approval step pauses the run
before `create_ticket`, with the request the team's `on_pause` reads, the write running only once
that pause is answered with an approval."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from t2_agentic_voice import TeamAgent
from t2_agentic_voice.evals import TextCall
from team_agent_example.app import ENGLISH_GREETING, SAUDI_GREETING, helpdesk_agent
from team_agent_example.approval import ticket_approval
from team_agent_example.helpdesk import (
    ANSWER_IN,
    GUIDES,
    PROMPT,
    SEARCH_S,
    SEARCHING,
    HelpDesk,
    build_helpdesk,
)

from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    fake_chat_model,
)


async def _at_once(seconds: float) -> None:
    await asyncio.sleep(0)


def _ours(graph: Any) -> Any:
    """The graph on a saver of the test's own, as the voice layer copies it onto its own."""
    return graph.copy(update={"checkpointer": InMemorySaver()})


CONFIG: dict[str, Any] = {"configurable": {"thread_id": "call-1"}}


def _user(words: str) -> dict[str, Any]:
    return {"messages": [{"role": "user", "content": words}]}


def _calls(name: str, **args: str) -> FakeReply:
    return FakeReply(calls=(FakeCall(name=name, args=args),))


def test_a_call_says_the_help_desks_answer_in_saudi_arabic_or_english() -> None:
    agent = FakeAgent(["Open the staff portal, then choose Forgot password."], sleep=_at_once)
    voice = helpdesk_agent(fake_chat_model(agent))
    assert voice.name == "team-agent-helpdesk" and isinstance(voice.brain, TeamAgent)
    assert [each.tag for each in voice.languages] == ["ar-SA", "en"]
    assert [each.greeting for each in voice.languages] == [SAUDI_GREETING, ENGLISH_GREETING]

    async def scene() -> list[str]:
        async with TextCall(voice, language="en") as call:
            turn = await call.user("How do I reset my password?")
            await call.advance(10.0)
            assert turn.fate == "answered"
            return [clause.text for clause in turn.clauses]

    assert asyncio.run(scene()) == ["Open the staff portal, then choose Forgot password."]
    [asked] = agent.inputs
    assert asked == (f"system:{PROMPT} {ANSWER_IN['en']}", "human:How do I reset my password?")


def test_an_english_question_in_a_saudi_call_is_asked_for_an_english_answer() -> None:
    agent = FakeAgent(
        ["أبشر، وش سؤالك؟", "Open the staff portal, then choose Forgot password."], sleep=_at_once
    )
    voice = helpdesk_agent(fake_chat_model(agent), sleep=_at_once)

    async def scene() -> None:
        async with TextCall(voice, language="ar-SA") as call:
            arabic = await call.user("هلا، عندي سؤال عن الطابعة")
            async with asyncio.timeout(10.0):  # their run takes the loop's real time too
                while not arabic.clauses:
                    await call.advance(0.0)
                    await asyncio.sleep(0.01)
            await call.advance(10.0)
            english = await call.user("How do I reset my password?")
            async with asyncio.timeout(10.0):
                while not english.clauses:
                    await call.advance(0.0)
                    await asyncio.sleep(0.01)
            await call.advance(10.0)

    asyncio.run(scene())
    first, second = (asked[0] for asked in agent.inputs)
    assert first == f"system:{PROMPT} {ANSWER_IN['ar-SA']}"
    assert second == f"system:{PROMPT} {ANSWER_IN['en']}"


def test_the_guides_search_takes_its_time_and_the_answer_reads_its_result() -> None:
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    agent = FakeAgent(
        [_calls("search_guides", question="reset my password"), "Open the staff portal."],
        sleep=_at_once,
    )
    graph = _ours(build_helpdesk(fake_chat_model(agent), sleep=sleep))
    asyncio.run(graph.ainvoke(_user("How do I reset my password?"), CONFIG))
    assert slept == [SEARCH_S] == [6.0]
    assert agent.inputs[0][0] == f"system:{PROMPT}"  # outside a call, the prompt alone
    assert f"tool:{GUIDES['password'].text} for=call-0-0" in agent.inputs[1]


@pytest.mark.parametrize(
    ("joined", "asked", "answer", "language"),
    [
        ("en", "How do I reset my password?", "Open the staff portal.", "en"),
        ("ar-SA", "كيف أغير كلمة المرور؟", "افتح بوابة الموظفين.", "ar-SA"),
        # an English question in a call that started in Arabic: the line follows its words
        ("ar-SA", "How do I reset my password for the portal?", "Open the staff portal.", "en"),
    ],
)
def test_the_search_says_its_own_line_in_the_callers_language_before_the_answer(
    joined: Any, asked: str, answer: str, language: str
) -> None:
    agent = FakeAgent([_calls("search_guides", question="password"), answer], sleep=_at_once)
    voice = helpdesk_agent(fake_chat_model(agent), sleep=_at_once)

    async def scene() -> list[tuple[str, str]]:
        async with TextCall(voice, language=joined) as call:
            turn = await call.user(asked)
            # their run takes the loop's real time too, so wait for its two clauses, the clock
            # still, then let the voice say them
            async with asyncio.timeout(10.0):
                while len(turn.clauses) < 2:
                    await call.advance(0.0)
                    await asyncio.sleep(0.01)
            await call.advance(10.0)
            assert turn.fate == "answered"
            return [(clause.text, clause.language) for clause in turn.clauses]

    assert asyncio.run(scene()) == [(SEARCHING[language], language), (answer, language)]


def test_outside_a_call_the_search_writes_no_line() -> None:
    agent = FakeAgent(
        [_calls("search_guides", question="vpn"), "Open the VPN app."], sleep=_at_once
    )
    graph = _ours(build_helpdesk(fake_chat_model(agent), sleep=_at_once))

    async def custom() -> list[Any]:
        return [
            part async for part in graph.astream(_user("The VPN?"), CONFIG, stream_mode="custom")
        ]

    assert asyncio.run(custom()) == []
    assert f"tool:{GUIDES['vpn'].text} for=call-0-0" in agent.inputs[1]


def test_the_ticket_status_is_read_by_its_number_in_any_digits() -> None:
    agent = FakeAgent([_calls("ticket_status", number="٤١٠١"), "It is open."], sleep=_at_once)
    graph = _ours(build_helpdesk(fake_chat_model(agent)))
    asyncio.run(graph.ainvoke(_user("Where is ticket 4101?"), CONFIG))
    status = "Ticket 4101, The laptop does not start: open; a technician calls you today."
    assert f"tool:{status} for=call-0-0" in agent.inputs[1]


def test_the_desk_finds_a_guide_by_its_words_in_either_language() -> None:
    desk = HelpDesk()
    assert desk.guide("كيف أغير كلمة المرور؟") == GUIDES["password"].text
    assert desk.guide("The VPN will not connect") == GUIDES["vpn"].text
    assert desk.guide("My chair is broken") == (
        "No guide matches. The guides cover: password, vpn, email, printer."
    )
    assert desk.status("9999") == "No ticket has the number 9999."
    assert desk.open("The printer jams") == "Ticket 4103 is open." and desk.opened == ["4103"]


def _paused_on_a_ticket(words: str, judged: str) -> tuple[FakeAgent, HelpDesk, Any, Any]:
    """The help desk asked to open a ticket, paused before the write, then answered with the
    `on_pause` hook's answer to the caller's `words`, the judge saying `judged`."""
    agent = FakeAgent(
        [_calls("create_ticket", summary="The printer jams"), "Done, it is open."],
        sleep=_at_once,
    )
    judge = FakeAgent([judged], streaming=False)
    desk = HelpDesk()
    graph = _ours(build_helpdesk(fake_chat_model(agent), desk=desk))
    on_pause = ticket_approval(fake_chat_model(judge))

    async def scene() -> tuple[Any, Any]:
        await graph.ainvoke(_user("Open a ticket, my printer jams."), CONFIG)
        paused = await graph.aget_state(CONFIG)
        assert desk.opened == []  # the write waits for the pause's answer
        [pause] = paused.interrupts
        voice = on_pause(pause.value)
        assert voice is not None
        assert voice.line == "I'll open a ticket about: The printer jams. Shall I go ahead?"
        await graph.ainvoke(Command(resume=voice.answer(words)), CONFIG)
        return paused, await graph.aget_state(CONFIG)

    paused, done = asyncio.run(scene())
    return agent, desk, paused, done


def test_the_approval_step_pauses_before_create_ticket_and_an_agreed_answer_runs_it_once() -> None:
    agent, desk, paused, done = _paused_on_a_ticket("yes please", "yes")
    [pause] = paused.interrupts
    [request] = pause.value["action_requests"]
    assert request["name"] == "create_ticket"
    assert request["args"] == {"summary": "The printer jams"}
    assert desk.opened == ["4103"] and not done.interrupts
    assert "tool:Ticket 4103 is open. for=call-0-0" in agent.inputs[-1]


def test_an_answer_the_judge_reads_as_no_rejects_it_with_the_callers_words() -> None:
    agent, desk, _, done = _paused_on_a_ticket("no, it is the scanner", "no")
    assert desk.opened == [] and not done.interrupts
    rejected = (
        "tool:User rejected the tool call for `create_ticket` with reason: no, it is the "
        "scanner for=call-0-0"
    )
    assert rejected in agent.inputs[-1]
