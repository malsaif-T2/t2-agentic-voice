"""The pretend web agent on a script and a fake clock: its steps in their time, its question and its
step that needs a yes, each taken by its number alone, a change in the middle, pause and stop; and
the same job from a chat model's JSON, read strictly, asked again when it is no move."""

from __future__ import annotations

import json

import pytest
from t2_agentic_voice import ProviderError
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM
from t2_agentic_voice.ports import ChatEvent
from worker_desk_example.model_player import ModelPlayer, _read
from worker_desk_example.shapes import RefusedError
from worker_desk_example.worker import (
    APPROVED,
    Ask,
    Finish,
    Job,
    Move,
    NeedsYes,
    PretendWorker,
    ScriptedPlayer,
    Step,
)

from tests.worker_desk_example.desk_support import FakeClock, in_a_loop, settle


def _worker(*moves: Move) -> tuple[PretendWorker, FakeClock]:
    clock = FakeClock()
    return PretendWorker(ScriptedPlayer(moves), clock=clock), clock


def _kinds(worker: PretendWorker) -> list[str]:
    return [event.kind for event in worker.events]


@in_a_loop
async def test_a_job_runs_through_its_moves_each_numbered() -> None:
    worker, clock = _worker(
        Step("Opening the shop", 3), Ask("Which colour?", ("red", "blue")), Finish("Found it.")
    )
    assert worker.snapshot() is None
    await worker.start("find a lamp")
    await settle()
    job = worker.snapshot()
    assert job is not None and (job.state, job.current) == ("working", "Opening the shop")
    await clock.advance(3)
    job = worker.snapshot()
    assert job is not None and job.state == "waiting" and job.steps == ("Opening the shop",)
    assert job.open is not None and (job.open.number, job.open.options) == (1, ("red", "blue"))
    await worker.answer(1, "blue")
    await settle()
    job = worker.snapshot()
    assert job is not None and (job.state, job.result, job.seconds) == ("done", "Found it.", 3.0)
    await clock.advance(5)
    assert worker.snapshot() == job  # its time stopped with it
    assert _kinds(worker) == ["started", "step", "question", "closed", "done"]
    assert [event.number for event in worker.events] == [1, 2, 3, 4, 5]


@in_a_loop
async def test_an_answer_or_a_yes_for_another_number_is_refused() -> None:
    worker, _ = _worker(Ask("Which city?"), NeedsYes("send the form"))
    await worker.start("fill the form")
    await settle()
    with pytest.raises(RefusedError):
        await worker.answer(7, "Jeddah")
    with pytest.raises(RefusedError):
        await worker.approve(1)  # a question takes no yes
    await worker.answer(1, "Jeddah")
    await settle()
    with pytest.raises(RefusedError):
        await worker.answer(1, "Jeddah")  # settled: late words never reach the next one
    await worker.decline(2)
    await settle()
    assert _kinds(worker)[-1] == "done"


@in_a_loop
async def test_a_change_joins_the_goal_and_closes_what_was_asked_for_the_old_one() -> None:
    worker, clock = _worker(NeedsYes("book for two"), Step("Looking again", 2))
    await worker.start("book a table")
    await settle()
    await worker.change("for three")
    await settle()
    job = worker.snapshot()
    assert job is not None and job.open is None and "for three" in job.goal
    assert _kinds(worker) == ["started", "approval", "closed", "changed", "step"]
    await clock.advance(2)


@in_a_loop
async def test_a_pause_holds_the_next_move_and_a_stop_ends_it() -> None:
    worker, clock = _worker(Step("One", 2), Step("Two", 2))
    await worker.start("look")
    await settle()
    await worker.pause()
    await clock.advance(10)
    job = worker.snapshot()
    assert job is not None and job.state == "paused" and _kinds(worker).count("step") == 1
    await worker.resume()
    await settle()
    assert _kinds(worker).count("step") == 2
    await worker.stop()
    job = worker.snapshot()
    assert job is not None and job.state == "stopped"
    with pytest.raises(RefusedError):
        await worker.change("more")


@in_a_loop
async def test_a_second_job_beside_one_is_refused() -> None:
    worker, _ = _worker(Ask("Which?"))
    await worker.start("one")
    with pytest.raises(RefusedError):
        await worker.start("two")


def _reply(**move: object) -> tuple[ChatEvent, ...]:
    return ScriptedLLM.reply(json.dumps(move, ensure_ascii=False))


@in_a_loop
async def test_the_models_moves_are_read_within_their_limits() -> None:
    llm = ScriptedLLM(
        [
            ScriptedLLM.reply('Sure: {"move": "step", "text": "Opening noon", "seconds": 60}'),
            _reply(move="ask", text="Which size?", options=["S", "M"], goal="a shirt"),
            _reply(move="approve", text="order the shirt", text_ar="طلب القميص", pays=True),
            _reply(move="finish", text="Ordered."),
        ]
    )
    player = ModelPlayer(llm, lately=lambda: ["Person: the blue one"])
    job = Job(goal="buy a shirt", began=0.0)
    assert await player.move(job) == Step("Opening noon", seconds=5.0)
    assert await player.move(job) == Ask("Which size?", options=("S", "M"), goal="a shirt")
    assert await player.move(job) == NeedsYes("order the shirt", text_ar="طلب القميص", pays=True)
    assert await player.move(job) == Finish("Ordered.")
    asked = llm.requests[0].messages[-1].content
    assert "buy a shirt" in asked and "Person: the blue one" in asked


@in_a_loop
async def test_a_model_that_gives_no_move_is_asked_again_then_fails_the_job() -> None:
    good = ScriptedLLM([ScriptedLLM.reply("no idea"), _reply(move="finish", text="Here.")])
    assert await ModelPlayer(good).move(Job(goal="x", began=0.0)) == Finish("Here.")

    down = FunctionLLM(lambda _: [ProviderError("server_error", True)])
    clock = FakeClock()
    worker = PretendWorker(ModelPlayer(down), clock=clock)
    await worker.start("look")
    await clock.advance(20)
    job = worker.snapshot()
    assert job is not None and job.state == "failed" and len(job.steps) == 2


def test_a_step_never_repeats_the_read_backs_own_opening() -> None:
    """Heard in a live call: "The job is ready to The job is ready to book a table"."""
    made = _read('{"move": "approve", "text": "The job is ready to book a table for three"}')
    assert isinstance(made, NeedsYes) and made.text == "book a table for three"


@in_a_loop
async def test_a_step_that_has_its_yes_is_not_asked_for_again() -> None:
    """The real model asked the person to approve the same form twice in a row."""
    again = ScriptedLLM.reply('{"move": "approve", "text": "send the form"}')
    job = Job(goal="x", began=0.0, log=[f"{APPROVED}, and it is done: send the form"])
    finish = ScriptedLLM.reply('{"move": "finish", "text": "Sent."}')
    assert await ModelPlayer(ScriptedLLM([again, finish])).move(job) == Finish("Sent.")
    assert await ModelPlayer(ScriptedLLM([again, again])).move(job) == Step("Sending it")
