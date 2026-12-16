"""What a reply of the talker's settles at the desk: a step it read out is not read out again; one
that was an order's own line (`ToolResult.say`) told no news, whatever its note held; and "stop"
alone cancels nothing that still runs."""

from __future__ import annotations

import asyncio

import pytest
from t2_agentic_voice import ToolError
from worker_desk_example.board import NEWS
from worker_desk_example.news import MOST_TRIES
from worker_desk_example.tools import statements
from worker_desk_example.worker import Ask, NeedsYes, Step

from tests.worker_desk_example.desk_support import Scene, in_a_loop, settle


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


@in_a_loop
async def test_news_on_the_note_of_an_orders_own_line_is_still_to_tell() -> None:
    scene = Scene([NeedsYes("send the form")])
    await scene.connect()
    scene.live.held = asyncio.Event()  # the call is busy with the person's turn
    await scene.worker.start("find a lamp")
    await scene.clock.advance(1)
    assert NEWS in scene.board("only black ones, please")
    scene.desk.only_said(scene.ctx("only black ones, please"))
    await scene.answered(await scene.ended("only black ones, please"), "Sure, only black ones.")
    assert len(scene.desk.bell.news.untold()) == 1


@in_a_loop
async def test_a_question_not_asked_yet_is_off_the_note_of_the_persons_turn() -> None:
    """A model that read it there asked it over whatever they had just said; a turn of ours asks
    it right after."""
    scene = Scene([Ask("Which city?")])
    await scene.desk.worker.start("book a hotel")
    await settle()
    note = scene.board("only two nights")
    assert "Which city?" not in note and "working on it" in note
    assert len(scene.desk.bell.news.untold()) == 1


@in_a_loop
async def test_stop_alone_cancels_nothing_that_still_runs() -> None:
    """A model heard "Stop." and cancelled the job, which the person could not take back."""
    scene = Scene([Step("Opening the shop", 30)])
    await scene.connect()
    await scene.worker.start("find a lamp")
    with pytest.raises(ToolError, match="pause_task"):
        await scene.desk.cancel(scene.ctx("Stop."), "current")
    await scene.worker.pause()
    await scene.desk.cancel(scene.ctx("Stop."), "current")  # said again, to the choice
    await scene.ended("Stop.")
    job = scene.worker.snapshot()
    assert job is not None and job.state == "stopped"


@in_a_loop
async def test_a_job_they_must_choose_about_is_kept_for_the_choice() -> None:
    """ "After it." alone does not say what is to come after."""
    scene = Scene([Step("Opening the shop", 30)])
    await scene.connect()
    await scene.worker.start("find a lamp")
    ctx = scene.ctx("what's the weather")
    with pytest.raises(ToolError, match="instead of it, or after it"):
        await scene.desk.start(ctx, "both", "Find the weather in Riyadh", "ask")
    await scene.answered(await scene.ended("what's the weather"), "Instead of it, or after it?")
    note = scene.board("After it.")
    assert "of a new job, \"what's the weather" in note and "choose_job" in note
    await scene.desk.choose(scene.ctx("After it."), "after")
    await scene.ended("After it.")
    asked = "what's the weather (The talker understood: Find the weather in Riyadh)"
    assert scene.desk.jobs.next_up == asked


@in_a_loop
async def test_words_are_sent_back_once_a_turn() -> None:
    scene = Scene([])
    await scene.connect()
    turns = scene.desk.turns
    assert turns.send_back("hello") and not turns.send_back("hello")
    await scene.answered(await scene.ended("hello"), "Hi.")
    assert turns.send_back("hello again")


@in_a_loop
async def test_a_question_the_bell_gave_up_on_is_back_on_the_persons_note() -> None:
    scene = Scene([Ask("Which city?")])
    await scene.worker.start("book a hotel")
    await settle()
    [item] = scene.desk.bell.news.untold()
    item.tries = MOST_TRIES
    note = scene.board("how is it going")
    assert "Which city?" in note and "working on it" not in note


@pytest.mark.parametrize(
    ("said", "left"),
    [
        ("Sure, only Lenovo then.", "Sure, only Lenovo then."),
        ("Sure, looking now. Which colour do you want?", "Sure, looking now."),
        ("أبشر، أدور لك الحين. وش اللون؟", "أبشر، أدور لك الحين."),  # ..., which colour?
        ("Which colour?", ""),
    ],
)
def test_an_orders_line_asks_nothing_of_its_own(said: str, left: str) -> None:
    assert statements(said) == left
