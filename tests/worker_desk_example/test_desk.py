"""The desk on a scripted job, a fake clock and a fake call (desk_support.py): the note the talker
reads; when the talker speaks up by itself and what counts as told; an order sent at the turn's end
or dropped when the person went on; an answer to the question that was open as they began; a job
beside a job; what a button or typed words settle."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import AppTurnEnd, ToolError
from worker_desk_example.board import MOST, NOTHING, PROGRESS, status
from worker_desk_example.shapes import RefusedError
from worker_desk_example.worker import Ask, Finish, NeedsYes, Step

from tests.worker_desk_example.desk_support import ERROR_LINE, Scene, in_a_loop, settle

LONG = [Step(f"Reading page {n}", 30) for n in range(1, 8)]


def _changes(scene: Scene) -> list[str]:
    """The changes the worker was sent, as it was sent them."""
    return [event.text for event in scene.worker.events if event.kind == "changed"]


def _waits(scene: Scene) -> str | None:
    """The job that waits for the one under way."""
    return scene.desk.jobs.next_up


# The note


@in_a_loop
async def test_the_note_says_what_is_known_and_that_the_outcome_is_not() -> None:
    scene = Scene([Step("Opening the shop", 2), Step("Comparing prices", 30)])
    assert "No job yet." in scene.board("hello")
    await scene.desk.typed("find a lamp like https://shop.example/lamp under 200")
    await scene.clock.advance(4)
    note = scene.board("how is it going")
    assert '"find a lamp like https://shop.example/lamp under 200". working on it.' in note
    # How far it is, only for the one who asks: on the note, the talker says it in every reply.
    assert "Comparing prices" not in note and "NOT TOLD YET" not in note
    asked = status(scene.worker.snapshot())
    assert "Last done: Opening the shop. Now: Comparing prices." in asked
    assert "No result yet" in asked
    assert "They already gave: https://shop.example/lamp" in note


@in_a_loop
async def test_the_note_keeps_its_size_and_its_end() -> None:
    scene = Scene([Ask("which one " * 60, options=("long choice " * 20,) * 5)])
    scene.desk.jobs.next_up = "another " * 80
    for n in range(4):
        scene.desk.chat.said("person", "typed", f"https://example.com/{n}/" + "x" * 300)
    await scene.desk.worker.start("a request " * 200)
    await settle()
    note = scene.board("hm")
    assert len(note) <= MOST
    assert "NOT TOLD YET: Ask them now question 1" in note.splitlines()[-1]


# Speaking up, and what was told


@in_a_loop
async def test_a_question_rings_at_once_and_is_told_once_heard() -> None:
    scene = Scene([Ask("Which city?")])
    await scene.connect()
    await scene.desk.worker.start("book a hotel")
    await settle()
    [(urgent, note)] = scene.live.rung
    assert urgent and 'Ask them now question 1: "Which city?"' in note
    after = scene.board("hm")
    assert "NOT TOLD YET" not in after and "OPEN, told already: question 1" in after
    await scene.pass_time(60)
    assert len(scene.live.rung) == 1


@in_a_loop
async def test_a_result_is_told_once_and_never_again() -> None:
    scene = Scene([Finish("The lamp is 150 riyals.")])
    await scene.connect()
    await scene.desk.worker.start("find a lamp")
    await settle()
    [(urgent, note)] = scene.live.rung
    assert not urgent and "is done. The lamp is 150 riyals." in note
    assert "Its end was told. The lamp is 150 riyals." in scene.board("thanks")
    await scene.pass_time(90)
    assert len(scene.live.rung) == 1


@pytest.mark.parametrize(
    ("end", "told"),
    [
        (AppTurnEnd(how="cut", played=0.7, text="The lamp"), True),
        (AppTurnEnd(how="cut", played=0.2, text="The"), False),
        (AppTurnEnd(how="failed"), False),
        (AppTurnEnd(how="silent"), False),
        (AppTurnEnd(how="dropped"), False),
    ],
)
@in_a_loop
async def test_only_what_was_heard_is_told(end: AppTurnEnd, told: bool) -> None:
    scene = Scene([Finish("150 riyals.")])
    scene.live.ends = [end]
    await scene.connect()
    await scene.desk.worker.start("find a lamp")
    await settle()
    assert ("NOT TOLD YET" not in scene.board("hm")) is told
    await scene.pass_time(10)
    assert len(scene.live.rung) == (1 if told else 2)


@in_a_loop
async def test_news_that_never_gets_told_stops_ringing_and_waits_for_the_person() -> None:
    scene = Scene([Finish("150 riyals.")])
    scene.live.ends = [AppTurnEnd(how="failed")] * 9
    await scene.connect()
    await scene.desk.worker.start("find a lamp")
    await scene.pass_time(120)
    assert len(scene.live.rung) == 3
    assert "NOT TOLD YET" in scene.board("so?")


@in_a_loop
async def test_the_persons_own_turn_tells_the_news_when_its_reply_was_heard() -> None:
    scene = Scene([Finish("150 riyals.")])
    await scene.connect()
    scene.live.held = asyncio.Event()  # they are speaking: our turn waits
    await scene.desk.worker.start("find a lamp")
    await settle()
    assert "NOT TOLD YET" in scene.board("so?")
    turn = await scene.ended("so?")
    await scene.answered(turn, ERROR_LINE)  # the model failed: nothing was told
    assert "NOT TOLD YET" in scene.board("hello?")
    turn = await scene.ended("hello?")
    await scene.answered(turn, "It is", played=0.2)
    assert "NOT TOLD YET" in scene.board("what?")
    turn = await scene.ended("what?")
    await scene.answered(turn, "The lamp is 150 riyals.")
    assert "NOT TOLD YET" not in scene.board("thanks")


@in_a_loop
async def test_quiet_work_gets_a_short_line_after_ten_twenty_then_forty_seconds() -> None:
    scene = Scene(LONG)
    await scene.connect()
    await scene.desk.worker.start("compare all")
    rung: list[float] = []
    began = scene.clock.now()
    for _ in range(300):
        before = len(scene.live.rung)
        await scene.pass_time(0.5)
        if len(scene.live.rung) > before:
            rung.append(scene.clock.now() - began)
            assert scene.live.rung[-1] == (False, scene.live.rung[-1][1])
            assert scene.live.rung[-1][1].endswith(PROGRESS)
            scene.desk.bell.talker_spoke()
    assert rung[:3] == pytest.approx([10, 30, 70], abs=1.0)


@in_a_loop
async def test_a_turn_of_ours_with_nothing_to_tell_says_so() -> None:
    scene = Scene(LONG)
    await scene.connect()
    await scene.desk.worker.start("compare all")
    assert scene.board(app=True).endswith(NOTHING)


@in_a_loop
async def test_a_call_that_joins_later_is_told_what_it_missed() -> None:
    scene = Scene([Finish("150 riyals.")])
    await scene.desk.worker.start("find a lamp")
    await settle()
    assert scene.live.rung == []
    await scene.connect()
    await scene.pass_time(4)
    assert len(scene.live.rung) == 1


# Orders


@in_a_loop
async def test_an_order_goes_when_the_turn_has_ended_on_its_words() -> None:
    scene = Scene(LONG)
    await scene.connect()
    await scene.desk.worker.start("find a laptop")
    given = await scene.desk.change(scene.ctx("only lenovo"), "both", "Lenovo only")
    assert given == {
        "status": "Passed on. The job goes on with it; what it had asked before is dropped."
    }
    assert _changes(scene) == []  # the person may still go on
    await scene.ended("Only Lenovo.")
    assert _changes(scene) == ["only lenovo (The talker understood: Lenovo only)"]


@in_a_loop
async def test_an_order_on_half_a_turn_is_dropped_and_the_whole_one_goes() -> None:
    scene = Scene(LONG)
    await scene.connect()
    await scene.desk.worker.start("find a laptop")
    await scene.desk.change(scene.ctx("only lenovo"), "caller", "")
    await scene.desk.change(scene.ctx("only lenovo under three thousand"), "caller", "")
    await scene.ended("only lenovo under three thousand")
    assert _changes(scene) == ["only lenovo under three thousand"]
    assert [order.status for order in scene.desk.orders.kept] == ["dropped", "sent"]


@in_a_loop
async def test_an_order_after_the_turns_end_goes_at_once_and_only_once() -> None:
    scene = Scene(LONG)
    await scene.connect()
    await scene.desk.worker.start("find a laptop")
    await scene.ended("only lenovo")
    for _ in range(2):
        await scene.desk.change(scene.ctx("only lenovo"), "caller", "")
    assert _changes(scene) == ["only lenovo"]


@in_a_loop
async def test_an_order_that_comes_too_late_is_told() -> None:
    scene = Scene([Step("Looking", 2), Finish("Found it.")])
    await scene.connect()
    await scene.desk.worker.start("find a laptop")
    await settle()
    await scene.desk.change(scene.ctx("only lenovo"), "caller", "")
    scene.live.held = asyncio.Event()
    await scene.clock.advance(3)  # the job ends while they still speak
    await scene.ended("only lenovo")
    assert scene.desk.orders.kept[-1].status == "refused"
    assert 'change_task ("only lenovo") was not possible' in scene.board("hm")


@in_a_loop
async def test_the_calls_end_drops_an_order_whose_turn_never_ended() -> None:
    scene = Scene(LONG)
    await scene.connect()
    await scene.desk.worker.start("find a laptop")
    await scene.desk.cancel(scene.ctx("cancel it"), "current")
    scene.desk.orders.drop()
    await scene.ended("cancel it")
    job = scene.worker.snapshot()
    assert job is not None and job.state == "working"


# Questions and steps


@in_a_loop
async def test_an_answer_begun_before_the_question_is_refused() -> None:
    scene = Scene([Ask("Which city?"), Ask("What name?"), Finish("Booked.")])
    await scene.connect()
    await scene.desk.worker.start("book a hotel")
    await scene.clock.advance(5)
    scene.board("Jeddah")  # they answer the first as the card settles it
    await scene.desk.answer_button(1, "Riyadh")
    await settle()
    with pytest.raises(ToolError, match='question 2: "What name\\?"'):
        await scene.desk.answer(scene.ctx("Jeddah"), "caller", "")
    await scene.answered(await scene.ended("Jeddah"))
    await scene.clock.advance(5)
    scene.board("Sara Ahmed")
    await scene.desk.answer(scene.ctx("Sara Ahmed"), "talker", "Sara Ahmed")
    await scene.ended("Sara Ahmed")
    assert "The person answered: Sara Ahmed" in scene.worker.events[-2].text


@in_a_loop
async def test_a_button_settles_a_question_in_the_call_too() -> None:
    scene = Scene([NeedsYes("send the form"), Finish("Sent.")])
    await scene.connect()
    scene.live.held = asyncio.Event()
    await scene.desk.worker.start("fill the form")
    await settle()
    assert "Call approve_step" in scene.board("hm")
    await scene.worker.approve(1)
    await settle()
    assert scene.live.withdrawn == 1
    assert "step 1" not in scene.board("what?")


@in_a_loop
async def test_a_spoken_yes_approves_the_step_it_heard_and_withdraws_nothing() -> None:
    scene = Scene([NeedsYes("send the form"), Finish("Sent.")])
    await scene.connect()
    await scene.desk.worker.start("fill the form")
    await settle()
    assert scene.desk.step_to_approve().text == "send the form"
    await scene.desk.approve_spoken(1)
    await settle()
    assert scene.live.withdrawn == 0
    with pytest.raises(RefusedError):
        await scene.desk.approve_spoken(1)


@in_a_loop
async def test_a_step_that_spends_money_takes_the_button_alone() -> None:
    scene = Scene([NeedsYes("order the lamp for 150 riyals", pays=True)])
    await scene.desk.worker.start("buy a lamp")
    await settle()
    with pytest.raises(ToolError, match="Approve button"):
        scene.desk.step_to_approve()
    assert "only the Approve button" in scene.board("hm")


# A job beside a job


@in_a_loop
async def test_a_job_beside_one_cancels_nothing_until_the_person_chose() -> None:
    scene = Scene(LONG, [Finish("It is 3.75.")])
    await scene.connect()
    await scene.desk.worker.start("compare laptops")
    asked = scene.ctx("what is the dollar rate")
    with pytest.raises(ToolError, match="Nothing was changed"):
        await scene.desk.start(asked, "caller", "", "ask")
    await scene.ended("what is the dollar rate")
    job = scene.worker.snapshot()
    assert job is not None and job.state == "working" and _waits(scene) is None
    await scene.desk.start(scene.ctx("after it"), "caller", "", "after")
    await scene.ended("after it")
    assert _waits(scene) == "what is the dollar rate. after it"
    assert 'Starts after it: "what is the dollar rate' in scene.board("ok")
    with pytest.raises(ToolError, match="already waits"):
        await scene.desk.start(scene.ctx("and the weather after"), "caller", "", "after")
    await scene.worker.stop()
    await settle()
    job = scene.worker.snapshot()
    assert job is not None and job.goal.startswith("what is the dollar rate")
    assert _waits(scene) is None


@in_a_loop
async def test_a_job_instead_of_one_cancels_it_and_keeps_the_one_that_waits() -> None:
    scene = Scene(LONG, LONG)
    await scene.connect()
    await scene.desk.worker.start("compare laptops")
    scene.desk.jobs.next_up = "the weather"
    await scene.desk.start(scene.ctx("do hotels instead"), "talker", "Find hotels", "replace")
    await scene.ended("do hotels instead")
    job = scene.worker.snapshot()
    assert job is not None and (job.goal, job.state) == ("Find hotels", "working")
    assert _waits(scene) == "the weather"


# Typed words


@in_a_loop
async def test_typed_words_go_where_the_page_says() -> None:
    scene = Scene([Ask("Which city?"), *LONG])
    desk = scene.desk
    assert desk.typed_to() == "new"
    await desk.typed("book a hotel")
    await settle()
    assert desk.typed_to() == "answer"
    await desk.typed("Jeddah", question=1)
    await settle()
    assert desk.typed_to() == "change"
    await desk.typed("by the sea")
    kinds = [event.kind for event in scene.worker.events]
    assert kinds == ["started", "question", "closed", "step", "changed"]
    await scene.connect()
    assert desk.typed_to() == "call"
    await desk.typed("and cheap")
    await settle()
    assert scene.live.words == ["and cheap"] and scene.worker.events[-1].kind == "changed"
    await scene.ended("and cheap", typed=True)
    assert [line.how for line in desk.chat.lines] == ["typed"] * 4


@in_a_loop
async def test_words_typed_under_the_old_question_do_not_answer_the_new_one() -> None:
    scene = Scene([Ask("Which city?"), Ask("What name?")])
    await scene.connect()
    await scene.desk.worker.start("book a hotel")
    await settle()
    await scene.desk.answer_button(1, "Riyadh")
    await scene.clock.advance(30)
    await scene.desk.typed("Jeddah", question=1)
    with pytest.raises(ToolError, match="question 2"):
        await scene.desk.answer(scene.ctx("Jeddah"), "caller", "")


@in_a_loop
async def test_a_clean_start_forgets_the_job_and_the_chat() -> None:
    scene = Scene(LONG)
    await scene.desk.typed("compare laptops")
    await settle()
    await scene.desk.start_over()
    assert "No job yet." in scene.board("hello") and not scene.desk.chat.lines
    await scene.desk.aclose()


@pytest.mark.parametrize(("played", "left"), [(1.0, 0), (0.1, 1)])
@in_a_loop
async def test_a_step_read_out_in_the_reply_it_opened_under_is_not_read_out_again(
    played: float, left: int
) -> None:
    """The step opened after the reply's note was read, so that note did not have it."""
    scene = Scene([Step("Opening the form", 2), NeedsYes("send the form")])
    await scene.connect()
    scene.live.held = asyncio.Event()  # the call is busy with the person's turn
    await scene.worker.start("fill in the form")
    scene.board("any news")
    turn = await scene.ended("any news")
    await scene.clock.advance(4)
    scene.desk.step_to_approve()  # approve_step, called in the same reply
    await scene.answered(turn, "The job is ready to send the form.", played)
    assert len(scene.desk.bell.news.untold()) == left
