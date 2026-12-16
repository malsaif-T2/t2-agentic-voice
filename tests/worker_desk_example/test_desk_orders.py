"""The desk's bookkeeping of orders on a scripted job, a fake clock and a fake call
(desk_support.py): what is the same order given again and what is another; a stop that cut a reply,
in whichever order its events come; a paused job's question; which unheard words go with an order;
a new job let go; and the job that waits, dropped, by voice and on the page."""

from __future__ import annotations

import pytest
from t2_agentic_voice import AppTurnEnd, ToolError
from worker_desk_example.board import NEWS
from worker_desk_example.orders import STOPPED
from worker_desk_example.shapes import RefusedError, Snapshot
from worker_desk_example.words import only_stop
from worker_desk_example.worker import Ask, Finish, NeedsYes, Step

from tests.worker_desk_example.desk_support import Scene, in_a_loop, settle

LONG = [Step(f"Reading page {n}", 30) for n in range(1, 8)]


def _job(scene: Scene) -> Snapshot:
    job = scene.worker.snapshot()
    assert job is not None
    return job


async def _under_way(*moves: Ask | Finish | NeedsYes | Step) -> Scene:
    """A call with a job under way, its first news told."""
    scene = Scene(moves or LONG, LONG)
    await scene.connect()
    await scene.worker.start("find a laptop")
    await settle()
    return scene


@in_a_loop
async def test_an_order_worded_anew_on_another_reading_of_the_turn_goes_once() -> None:
    scene = await _under_way()
    for message in ("Lenovo only", "Only Lenovo laptops"):
        scene.board("only lenovo")
        await scene.desk.change(scene.ctx("only lenovo"), "talker", message)
    await scene.ended("only lenovo")
    scene.board("only lenovo")
    await scene.desk.change(scene.ctx("only lenovo"), "talker", "Lenovo, please")
    assert _job(scene).goal == "find a laptop. Only Lenovo laptops"


@in_a_loop
async def test_two_changes_in_one_reading_both_go() -> None:
    scene = await _under_way()
    scene.board("only lenovo and under three thousand")
    for message in ("Lenovo only", "Under 3000"):
        ctx = scene.ctx("only lenovo and under three thousand")
        await scene.desk.change(ctx, "talker", message)
    await scene.ended("only lenovo and under three thousand")
    assert _job(scene).goal == "find a laptop. Lenovo only. Under 3000"


@in_a_loop
async def test_a_third_job_is_never_put_in_the_place_of_the_one_that_waits() -> None:
    scene = Scene(LONG)
    await scene.connect()
    heard = "a hotel, then the weather, then the news"
    for message, beside in (("A hotel", "ask"), ("The weather", "after"), ("The news", "after")):
        await scene.desk.start(scene.ctx(heard), "talker", message, beside)  # type: ignore[arg-type]
    await scene.ended(heard)
    assert (_job(scene).goal, scene.desk.jobs.next_up) == ("A hotel", "The weather")
    assert 'start_task ("The news") was not possible' in scene.live.rung[-1][1]


@pytest.mark.parametrize("told_first", ["cut", "turn"])
@in_a_loop
async def test_a_stop_that_cut_a_reply_pauses_the_job_whichever_event_comes_first(
    told_first: str,
) -> None:
    scene = await _under_way()
    answered = await scene.ended("how is it going")
    if told_first == "cut":
        await scene.cut(answered, by="stop", played=0.4)
        assert _job(scene).state == "working"  # its words are still to come
        await scene.ended("stop")
    else:
        await scene.ended("stop")
        assert _job(scene).state == "working"
        await scene.cut(answered, by="stop", played=0.4)
    assert _job(scene).state == "paused"
    [(urgent, note)] = scene.live.rung
    assert urgent and note.endswith(f"NOT TOLD YET: {STOPPED}")
    await scene.pass_time(60)
    assert len(scene.live.rung) == 1


@in_a_loop
async def test_a_stop_with_more_to_say_or_the_button_pauses_nothing() -> None:
    scene = await _under_way()
    answered = await scene.ended("how is it going")
    await scene.cut(answered, by="stop", played=0.4)
    again = await scene.ended("stop, how many shops?")  # the talker's to answer
    await scene.cut(again, by="button", played=0.4)
    await scene.ended("wait")  # in silence: the talker's too, with its own tool
    scene.board("wait")
    assert _job(scene).state == "working"


@in_a_loop
async def test_a_stop_over_a_read_back_is_left_to_the_talker() -> None:
    scene = await _under_way(NeedsYes("send the form"), Finish("Sent."))
    await scene.cut(99, by="stop", played=0.4)
    await scene.ended("stop")
    assert _job(scene).state == "waiting"


@in_a_loop
async def test_a_paused_job_asks_nothing_until_it_goes_on() -> None:
    scene = Scene([Ask("Which city?")])
    scene.live.ends = [AppTurnEnd(how="cut", played=0.2, text="Which")]
    await scene.connect()
    await scene.worker.start("book a hotel")
    await settle()
    await scene.cut(0, by="stop", played=0.2)
    await scene.ended("stop")
    await scene.pass_time(30)
    assert [note.endswith(STOPPED) for _, note in scene.live.rung] == [False, True]
    assert NEWS not in scene.board("hm")
    await scene.worker.resume()
    await scene.pass_time(10)
    assert 'Ask them now question 1: "Which city?"' in scene.live.rung[-1][1]


@in_a_loop
async def test_what_the_paused_job_asked_is_not_told_once_it_went_on() -> None:
    scene = await _under_way()
    scene.live.ends = [AppTurnEnd(how="dropped")] * 9
    await scene.cut(99, by="stop", played=0.4)
    await scene.ended("stop")
    assert STOPPED in scene.board("hm")
    await scene.worker.resume()
    assert NEWS not in scene.board("hm")


@pytest.mark.parametrize(
    ("by", "goal"),
    [("", "find a laptop. in black and cheap"), ("button", "find a laptop. and cheap")],
)
@in_a_loop
async def test_only_words_their_own_words_went_on_from_go_with_them(by: str, goal: str) -> None:
    """As the library joins them: not those whose reply the button stopped."""
    scene = await _under_way()
    first = await scene.ended("in black")
    await scene.cut(first, by=by)
    await scene.desk.change(scene.ctx("and cheap"), "caller", "")
    await scene.ended("and cheap")
    assert _job(scene).goal == goal


@in_a_loop
async def test_words_whose_reply_was_heard_or_that_went_already_are_not_sent_again() -> None:
    scene = await _under_way()
    await scene.cut(await scene.ended("how long is it"))
    await scene.answered(await scene.ended("well"), "It does not say.")  # both answered
    await scene.desk.change(scene.ctx("in black"), "caller", "")
    await scene.cut(await scene.ended("in black"))  # passed on, its reply never heard
    await scene.desk.change(scene.ctx("and cheap"), "caller", "")
    await scene.ended("and cheap")
    assert _job(scene).goal == "find a laptop. in black. and cheap"


@in_a_loop
async def test_a_new_job_let_go_is_not_put_before_a_later_one() -> None:
    scene = await _under_way()
    with pytest.raises(ToolError):
        await scene.desk.start(scene.ctx("the dollar rate"), "caller", "", "ask")
    for heard in ("the dollar rate", "never mind"):
        scene.board(heard)
        await scene.answered(await scene.ended(heard))
    await scene.desk.start(scene.ctx("find a car instead"), "caller", "", "replace")
    await scene.ended("find a car instead")
    assert _job(scene).goal == "find a car instead"


@in_a_loop
async def test_the_job_that_waits_is_dropped_only_while_it_waits() -> None:
    scene = await _under_way()
    with pytest.raises(ToolError, match="No job waits"):
        await scene.desk.cancel(scene.ctx("forget the next one"), "next")
    scene.desk.jobs.next_up = "the dollar rate"
    await scene.desk.cancel(scene.ctx("forget the next one"), "next")
    await scene.worker.stop()  # it began before their turn was over
    await settle()
    await scene.ended("forget the next one")
    assert _job(scene).goal == "the dollar rate"
    assert "drop_next was not possible: no job waits any more" in scene.live.rung[-1][1]
    with pytest.raises(RefusedError):
        await scene.desk.jobs.drop_next()


@pytest.mark.parametrize(
    ("heard", "only"),
    [
        ("Stop!", True),
        ("wait please", True),
        ("وقف!", True),  # waggif, stop
        ("لحظة", True),  # lahtha, a moment
        ("stop looking at hotels", False),
        ("", False),
    ],
)
def test_a_stop_alone_is_told_from_one_with_more(heard: str, only: bool) -> None:
    assert only_stop(heard) is only
