"""The person's orders over the whole path, in text (whole_call.py), where one is easily lost: the
same short answer to two questions; two jobs in one breath; a request said in two pieces; a "stop"
that cuts a reply; a request let go; the job that waits, dropped; and news of which a sentence was
held back, told once."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from t2_agentic_voice.events import UserTurnEnded
from worker_desk_example.words import WAYS, Words
from worker_desk_example.worker import Ask, Finish, Move, NeedsYes, Step

from tests.worker_desk_example.desk_support import in_a_loop
from tests.worker_desk_example.whole_call import CHOICE, DONE, Call, DeskCall

HOTEL = "find me a hotel in Jeddah"
RATE = "what is the dollar rate"
START: dict[str, Call | list[Call]] = {HOTEL: ("start_task", {"message": HOTEL})}
LONG = "It is looking at four hotels now and comparing the prices of each one for you."


def _given(words: Words, message: str, **more: Any) -> dict[str, Any]:
    """A tool's arguments in the way `words`: with `caller` it takes no message."""
    return more if words == "caller" else {"message": message, **more}


@pytest.mark.parametrize("words", WAYS)
@in_a_loop
async def test_the_same_answer_to_two_questions_answers_both(words: Words) -> None:
    moves: list[Move] = [
        Ask("How many adults?"),
        Ask("How many rooms?"),
        Finish("It is booked out."),
    ]
    orders = {
        HOTEL: ("start_task", _given(words, HOTEL)),
        "two": ("answer_question", _given(words, "two")),
    }
    async with DeskCall(moves, orders=orders, words=words) as call:
        await call.user(HOTEL)
        for _ in range(2):
            await call.advance(8)
            await call.user("two")
        await call.advance(20)
        assert call.worker._job is not None
        assert call.worker._job.log.count("The person answered: two") == 2
        assert call.state == "done"


@in_a_loop
async def test_a_no_to_each_of_two_steps_declines_both() -> None:
    moves: list[Move] = [NeedsYes("write to A"), NeedsYes("write to B"), Finish("Nothing sent.")]
    async with DeskCall(moves, orders={**START, "no": ("decline_step", {})}) as call:
        await call.user(HOTEL)
        for _ in range(2):
            await call.advance(12)
            await call.user("no")
        await call.advance(20)
        assert call.state == "done"


@in_a_loop
async def test_stop_works_again_after_the_pages_resume() -> None:
    orders = {**START, "stop": ("pause_task", {})}
    async with DeskCall([Step("Looking", 60)], orders=orders) as call:
        await call.user(HOTEL)
        await call.advance(5)
        await call.user("stop")
        await call.advance(6)
        assert call.state == "paused"
        await call.worker.resume()
        await call.advance(1)
        await call.user("stop")
        await call.advance(6)
        assert call.state == "paused"


@pytest.mark.parametrize("words", ["talker", "both"])
@in_a_loop
async def test_two_jobs_in_one_breath_are_both_done(words: Words) -> None:
    breath = "find a hotel in Jeddah and after that check the weather there"
    orders = {
        breath: [
            ("start_task", {"message": "Find a hotel in Jeddah"}),
            ("start_task", {"message": "Check the weather in Jeddah", "beside": "after"}),
        ]
    }
    jobs: list[list[Move]] = [
        [Step("a", 8), Finish("The hotel is Najd.")],
        [Step("b", 5), Finish("It is sunny.")],
    ]
    async with DeskCall(*jobs, orders=orders, words=words) as call:
        await call.user(breath)
        await call.advance(1)
        assert "Find a hotel" in call.job.goal and "weather in" in str(call.desk.jobs.next_up)
        await call.advance(60)
        assert "Check the weather in Jeddah" in call.job.goal and call.state == "done"
        assert call.told("The hotel is Najd.") == 1 and call.told("It is sunny.") == 1


@in_a_loop
async def test_two_jobs_in_one_breath_are_one_whole_one_when_the_words_go_as_heard() -> None:
    breath = "find a hotel in Jeddah and after that check the weather there"
    orders = {breath: [("start_task", {}), ("start_task", {"beside": "after"})]}
    async with DeskCall([Step("a", 8), Finish("Both.")], orders=orders, words="caller") as call:
        await call.user(breath)
        await call.advance(1)
        assert call.job.goal == breath and call.desk.jobs.next_up is None
        await call.advance(30)
        assert call.told("Both.") == 1


@pytest.mark.parametrize(
    ("words", "sent"),
    [
        ("caller", "find me a laptop and only Lenovo"),
        ("talker", "a Lenovo laptop"),
        ("both", "find me a laptop and only Lenovo (The talker understood: a Lenovo laptop)"),
    ],
)
@in_a_loop
async def test_a_request_in_two_pieces_reaches_the_worker_whole(words: Words, sent: str) -> None:
    """The second piece comes while the model thinks about the first: it reads both as one."""
    first, second = "find me a laptop", "and only Lenovo"
    orders = {
        first: ("start_task", _given(words, first)),
        f"{first} {second}": ("start_task", _given(words, "a Lenovo laptop")),
    }
    async with DeskCall([Step("Looking", 60)], orders=orders, words=words) as call:
        call.model.thinks_s = 2.5
        speaking = asyncio.ensure_future(call.user(first))
        while not any(isinstance(event, UserTurnEnded) for event in call.emitted):
            await asyncio.sleep(0)
        await call.desk.typed(second)
        await speaking
        await call.advance(12)
        assert call.job.goal == sent


@in_a_loop
async def test_a_request_already_passed_on_is_not_passed_on_again() -> None:
    """The first piece went to the worker before the second came: the second alone follows."""
    second = "and by the sea"
    orders = {
        **START,
        f"{HOTEL} {second}": ("change_task", {}),
        second: ("change_task", {}),
        HOTEL: ("start_task", {}),
    }
    async with DeskCall([Step("Looking", 60)], orders=orders, words="caller") as call:
        speaking = asyncio.ensure_future(call.user(HOTEL))
        while not call.desk.orders.kept or call.desk.orders.kept[0].status != "sent":
            await asyncio.sleep(0)
        await call.desk.typed(second)
        await speaking
        await call.advance(12)
        assert call.job.goal == f"{HOTEL}. {second}"


@pytest.mark.parametrize(("language", "stop"), [("en", "stop"), ("ar-SA", "وقف!")])
@in_a_loop
async def test_stop_said_over_a_reply_pauses_the_job_and_asks_once(
    language: Any, stop: str
) -> None:
    """The library takes such a stop for the voice alone and answers nothing, so the desk pauses
    the job and has the talker ask."""
    says = {"how is it going": LONG}
    carry_on: dict[str, Call | list[Call]] = {"carry on": ("resume_task", {})}
    async with DeskCall(
        [Step("Looking", 9), Finish("Found.")],
        orders={**START, **carry_on},
        says=says,
        language=language,
    ) as call:
        await call.worker.start(HOTEL)
        await call.advance(1)
        await call.user("how is it going")
        await call.advance(1)
        await call.user(stop, during="agent_speaking")
        assert call.state == "paused"
        await call.advance(30)
        assert call.state == "paused" and call.told("cancel it, or carry on?") == 1
        assert [order.tool for order in call.desk.orders.kept] == ["pause_task"]
        await call.user("carry on")
        await call.advance(30)
        assert call.state == "done" and call.told("Found.") == 1


@in_a_loop
async def test_the_pages_stop_talking_button_leaves_the_job_alone() -> None:
    async with DeskCall(
        [Step("Looking", 60)], orders=START, says={"how is it going": LONG}
    ) as call:
        await call.user(HOTEL)
        await call.advance(4)
        await call.user("how is it going")
        await call.advance(1)
        await call.stop()
        await call.user("thanks")
        await call.advance(5)
        assert call.state == "working" and call.told(CHOICE) == 0


@in_a_loop
async def test_a_request_the_person_let_go_never_comes_back() -> None:
    other = "forget this one and find me a car instead"
    orders = {
        **START,
        RATE: ("start_task", {"message": RATE}),
        other: ("start_task", {"message": other, "beside": "replace"}),
    }
    says = {"never mind": "Okay."}
    async with DeskCall([Step("a", 60)], [Step("b", 60)], orders=orders, says=says) as call:
        await call.user(HOTEL)
        for line in (RATE, "never mind", other):
            await call.advance(6)
            await call.user(line)
        await call.advance(6)
        assert call.job.goal == other


@pytest.mark.parametrize(("which", "state"), [("next", "working"), ("both", "stopped")])
@in_a_loop
async def test_the_job_that_waits_is_dropped_by_voice(which: str, state: str) -> None:
    drop = "forget the dollar one"
    orders = {
        **START,
        RATE: ("start_task", {"message": RATE, "beside": "after"}),
        drop: ("stop_task", {"which": which}),
    }
    jobs: list[list[Move]] = [
        [Step("a", 25), Finish("Hotel found.")],
        [Step("b", 1), Finish("3.75")],
    ]
    async with DeskCall(*jobs, orders=orders) as call:
        await call.user(HOTEL)
        await call.advance(4)
        await call.user(RATE)
        await call.advance(2)
        assert call.desk.jobs.next_up == RATE
        await call.user(drop)
        await call.advance(5)
        assert not call.desk.jobs.next_up
        assert (call.state, call.job.goal) == (state, HOTEL)
        await call.advance(60)
        assert call.told("3.75") == 0
        assert call.told("Hotel found.") == (1 if which == "next" else 0)


@in_a_loop
async def test_news_the_caller_heard_is_told_once_though_the_next_sentence_was_held_back() -> None:
    table = "The table for two is at eight on Thursday."
    async with DeskCall([NeedsYes("book the table", pays=True), Finish(table)], orders=START) as c:
        c.model.claims = {table: f"{table} I have booked your table."}
        c.model.stubborn = True  # it words it so every time
        await c.user(HOTEL)
        await c.advance(15)
        await c.worker.approve(1)
        await c.advance(60)
        assert len(c.app_turns) == 2  # the step, and the result
        assert c.desk.bell.news.untold() == () and c.told(DONE) == 1
