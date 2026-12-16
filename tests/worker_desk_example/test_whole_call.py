"""The worker-desk example over the whole path, in text (whole_call.py): the job's news told by
itself, once; a change in the middle; a question asked, answered, and an answer begun before it
refused; a step approved by one spoken yes, and by the button, whose result is told all the same;
"stop" while nothing is said; words typed over a reply; and a result that was cut, told again."""

from __future__ import annotations

import asyncio

import pytest
from worker_desk_example.agent import notices
from worker_desk_example.worker import Ask, Finish, Move, NeedsYes, Step

from tests.worker_desk_example.desk_support import in_a_loop
from tests.worker_desk_example.whole_call import CHOICE, DONE, PROGRESS, DeskCall

FIND = "find me a desk lamp"
START = {FIND: ("start_task", {"message": FIND})}
RESULT = "The best is the Oslo lamp, 149 riyals at Jarir."
OPENING = Step("Opening the shops", 4)
SEND = NeedsYes("send the form to the clinic", text_ar="إرسال النموذج")


@in_a_loop
async def test_the_result_is_told_by_itself_once() -> None:
    async with DeskCall([OPENING, Finish(RESULT)], orders=START) as call:
        turn = await call.user(FIND)
        turn.expect.tool_call("start_task")
        await call.advance(30)
        assert call.job.goal == FIND
        assert call.told(RESULT) == 1 and call.told(DONE) == 1
        await call.advance(90)
        assert call.told(RESULT) == 1 and call.told(PROGRESS) == 0
        assert call.desk.bell.news.untold() == () and call.violations == ()


@in_a_loop
async def test_a_long_job_gets_a_short_line_and_a_change_goes_in_the_middle() -> None:
    change = "only black ones"
    moves: list[Move] = [
        Step("Opening the shops", 16),
        Step("Comparing the black ones", 4),
        Finish(RESULT),
    ]
    orders = {**START, change: ("change_task", {"message": "Only black lamps"})}
    async with DeskCall(moves, orders=orders) as call:
        await call.user(FIND)
        await call.advance(14)
        assert call.told(PROGRESS) == 1
        await call.user(change)
        await call.advance(30)
        assert call.job.goal == f"{FIND}. {change} (The talker understood: Only black lamps)"
        assert (call.told(PROGRESS), call.told(DONE), call.told(RESULT)) == (1, 2, 1)
        assert [order.status for order in call.desk.orders.kept] == ["sent", "sent"]


@in_a_loop
async def test_a_question_is_asked_by_itself_and_answered_by_a_short_word() -> None:
    ask = Ask("Which city are you in?")
    orders = {**START, "Jeddah": ("answer_question", {"message": "Jeddah"})}
    async with DeskCall([OPENING, ask, Step("Looking", 2), Finish(RESULT)], orders=orders) as call:
        await call.user(FIND)
        await call.advance(12)
        assert call.told(ask.text) == 1 and call.state == "waiting"
        await call.user("Jeddah")
        await call.advance(20)
        assert call.state == "done" and call.player_heard("The person answered: Jeddah")
        assert call.told(ask.text) == 1 and call.told(RESULT) == 1


@in_a_loop
async def test_a_short_answer_said_over_the_end_of_the_question_is_taken() -> None:
    ask = Ask("Which city are you in?")
    orders = {**START, "Jeddah": ("answer_question", {"message": "Jeddah"})}
    async with DeskCall([OPENING, ask, Finish(RESULT)], orders=orders) as call:
        await call.user(FIND)
        await call.until_saying(ask.text)
        await call.advance(0.8)
        await call.user("Jeddah", during="agent_speaking")
        await call.advance(20)
        assert call.player_heard("The person answered: Jeddah")
        assert call.told(ask.text) == 1 and call.told(RESULT) == 1


@in_a_loop
async def test_an_answer_begun_before_the_question_opened_is_refused_and_the_question_asked() -> (
    None
):
    """The first question is answered on the page while the person says its answer: the words are
    no answer to the second, which the talker asks, once."""
    city, name = Ask("Which city are you in?"), Ask("Which name shall I give?")
    late = "well I am in the city of Jeddah"
    orders = {
        **START,
        late: ("answer_question", {"message": "Jeddah"}),
        "Sara": ("answer_question", {"message": "Sara"}),
    }
    async with DeskCall([OPENING, city, name, Finish(RESULT)], orders=orders) as call:
        await call.user(FIND)
        await call.advance(12)
        speaking = asyncio.ensure_future(call.user(late))
        await asyncio.sleep(0)
        await call.desk.answer_button(1, "Jeddah")
        turn = await speaking
        await call.advance(12)
        turn.expect.said(contains=name.text)
        assert call.state == "waiting" and call.told(name.text) == 1
        assert not call.player_heard(f"The person answered: {late}")
        await call.user("Sara")
        await call.advance(20)
        assert call.player_heard("The person answered: Sara") and call.told(RESULT) == 1


@pytest.mark.parametrize(
    ("which", "goal", "waits"),
    [
        ("after it", FIND, "what is the weather"),
        ("instead of it", "what is the weather", None),
        ("neither", FIND, None),
    ],
)
@in_a_loop
async def test_the_choice_about_a_new_job_carries_what_was_asked(
    which: str, goal: str, waits: str | None
) -> None:
    """The choice alone does not say what the new job is, and "neither" leaves the first be."""
    orders = {
        **START,
        "what is the weather": ("start_task", {"message": "what is the weather"}),
        "that one": ("choose_job", {"which": which}),
    }
    async with DeskCall([Step("Opening the shop", 60)], orders=orders) as call:
        await call.user(FIND)
        await call.user("what is the weather")
        assert call.job.goal == FIND and call.desk.jobs.next_up is None
        await call.user("that one")
        await call.advance(1)
        assert call.job.goal.startswith(goal)
        assert (call.desk.jobs.next_up or "").startswith(waits or "")
        assert (call.desk.jobs.next_up is None) == (waits is None)


@in_a_loop
async def test_a_step_is_told_after_a_reply_that_did_not_say_it() -> None:
    """ "You're welcome" is heard with the step on its note, and the step still waits to be told."""
    thanks = "thanks a lot for that"
    talk = {"why": "greeting or thanks", "say": "You're welcome."}
    orders = {**START, thanks: ("just_talk", talk)}
    async with DeskCall([Step("Opening", 3), SEND], orders=orders) as call:
        await call.user(FIND)
        speaking = asyncio.ensure_future(call.user(thanks))
        await call.advance(4)
        await speaking
        await call.advance(20)
        assert call.told(SEND.text) == 1 and call.state == "waiting"


@pytest.mark.parametrize("detour", [("wait", "carry on"), ("what is the weather", "that one")])
@in_a_loop
async def test_an_open_question_is_asked_again_when_they_say_to_go_on(
    detour: tuple[str, str],
) -> None:
    orders = {
        **START,
        "wait": ("pause_task", {}),
        "carry on": ("resume_task", {}),
        "what is the weather": ("start_task", {"message": "what is the weather"}),
        "that one": ("choose_job", {"which": "after it"}),
    }
    ask = Ask("Which colour do you want?")
    async with DeskCall([ask], orders=orders) as call:
        await call.user(FIND)
        await call.advance(10)
        assert call.told(ask.text) == 1
        for words in detour:
            await call.user(words)
        await call.advance(60)
        assert call.told(ask.text) == 2 and call.state == "waiting"


@in_a_loop
async def test_one_spoken_yes_approves_the_step_the_talker_brought_up_itself() -> None:
    sent = "The clinic has the form."
    async with DeskCall([OPENING, SEND, Finish(sent)], orders=START) as call:
        await call.user(FIND)
        await call.advance(15)
        assert call.told(SEND.text) == 1 and call.state == "waiting"
        yes = await call.user("Yes, go ahead.")
        await call.advance(30)
        yes.expect.action_completed("approve_step")
        assert call.told(SEND.text) == 1 and call.told(sent) == 1  # one yes, one result
        assert call.violations == ()


@in_a_loop
async def test_a_step_is_brought_up_and_approved_in_saudi_arabic() -> None:
    yes = "نعم كمل"  # na'am, kammil: yes, go on
    async with DeskCall([SEND, Finish("وصل النموذج.")], language="ar-SA") as call:
        await call.worker.start("عبي النموذج")  # abbi an-namudhaj: fill in the form
        await call.advance(15)
        (asked,) = call.app_turns
        asked.expect.read_back(contains=SEND.text_ar)
        asked.expect.language("ar-SA")
        agreed = await call.user(yes)
        await call.advance(20)
        agreed.expect.action_completed("approve_step")
        assert call.state == "done" and call.told("وصل النموذج.") == 1


@in_a_loop
async def test_a_no_that_changes_the_step_is_a_change_and_the_step_is_asked_anew() -> None:
    change = "no, three people"
    orders = {**START, change: ("change_task", {"message": change})}
    again = NeedsYes("send the form for three people")
    async with DeskCall([SEND, again, Finish("Sent.")], orders=orders) as call:
        await call.user(FIND)
        await call.advance(15)
        await call.user(change)
        await call.advance(20)
        assert call.job.goal == f"{FIND}. {change}" and call.state == "waiting"
        assert not call.player_heard(f"The person said no to this step; do not do it: {SEND.text}")
        assert (call.told(SEND.text), call.told(again.text)) == (1, 1)
        yes = await call.user("Yes, go ahead.")
        await call.advance(20)
        yes.expect.confirmed("approve_step", number=2)
        assert call.told("Sent.") == 1


@in_a_loop
async def test_the_button_approves_the_step_and_its_result_is_told_though_no_one_spoke() -> None:
    sent = "The clinic has the form."
    async with DeskCall([OPENING, SEND, Finish(sent)], orders=START) as call:
        await call.user(FIND)
        await call.advance(15)
        assert call.told(SEND.text) == 1
        await call.worker.approve(1)
        await call.advance(30)
        assert call.told(SEND.text) == 1 and call.told(sent) == 1
        late = await call.user("Yes, go ahead.")  # approves nothing now
        late.expect.no_action()
        assert call.violations == ()


@in_a_loop
async def test_a_result_that_claims_the_booking_is_said_after_the_button_in_other_words() -> None:
    """The output guard's rule A knows an action by the call's record alone, and a button leaves
    none there: the claim is held back, and the model, told so, says the result as the note has it.
    What the person hears is the result, never the error line."""
    booked = "Table 48291 is reserved for two."
    async with DeskCall(
        [NeedsYes("book the table", pays=True), Finish(booked)], orders=START
    ) as call:
        call.model.claims = {booked: "I have booked your table, number 48291."}
        await call.user(FIND)
        await call.advance(15)
        await call.worker.approve(1)
        await call.advance(30)
        assert [clause.text for turn in call.app_turns for clause in turn.blocked] == [
            "I have booked your table, number 48291."
        ]
        assert call.told("I have booked") == 0 and call.told(booked) == 1
        assert not any(line in call.said for line in notices())


@in_a_loop
async def test_stop_said_while_no_one_speaks_pauses_the_job() -> None:
    orders = {**START, "stop": ("pause_task", {}), "carry on": ("resume_task", {})}
    async with DeskCall([Step("Opening the shops", 9), Finish(RESULT)], orders=orders) as call:
        await call.user(FIND)
        await call.advance(6)
        turn = await call.user("stop")
        turn.expect.tool_call("pause_task")
        await call.advance(20)
        assert call.state == "paused" and call.told(CHOICE) == 1
        await call.user("carry on")
        await call.advance(20)
        assert call.state == "done" and call.told(RESULT) == 1


@in_a_loop
async def test_words_typed_over_a_reply_stop_it_and_are_answered_in_the_same_conversation() -> None:
    typed, long = "my email is sara@example.com", "It looks at four shops now. " * 4
    orders = {**START, typed: ("change_task", {"message": typed})}
    says = {"how is it going": long.strip()}
    async with DeskCall([Step("Opening", 30), Finish(RESULT)], orders=orders, says=says) as call:
        await call.user(FIND)
        await call.advance(4)
        await call.user("how is it going")
        await call.advance(2)  # past its first sentence: a text call tells no share of a cut one
        await call.desk.typed(typed)
        await call.advance(8)
        (turn,) = call.app_turns
        turn.expect.tool_call("change_task")
        turn.expect.said(contains=DONE)
        assert call.job.goal == f"{FIND}. {typed}"
        assert ("person", "typed", typed) in [(e.who, e.how, e.text) for e in call.desk.chat.lines]
        assert call.told("It looks at four shops now.") < 4
        await call.advance(40)
        assert call.told(RESULT) == 1 and call.violations == ()


@in_a_loop
async def test_a_result_cut_at_its_start_is_told_again_and_then_never() -> None:
    async with DeskCall([OPENING, Finish(RESULT)], orders=START) as call:
        await call.user(FIND)
        await call.until_saying(RESULT)
        await call.advance(1)
        await call.stop()  # the page's Stop, before the lamp was named
        await call.advance(0.5)
        assert call.told("is done.") == 1 and call.told(RESULT) == 0
        assert len(call.desk.bell.news.untold()) == 1
        await call.advance(30)
        assert call.told("is done.") == 2 and call.told(RESULT) == 1
        assert call.desk.bell.news.untold() == ()
        await call.advance(90)
        assert call.told(RESULT) == 1


@in_a_loop
async def test_the_person_who_speaks_first_hears_the_news_once_in_their_own_answer() -> None:
    says = {"how is it going": "It has just finished."}
    async with DeskCall(
        [Step("Opening the shops", 8), Finish(RESULT)], orders=START, says=says
    ) as call:
        await call.user(FIND)
        await call.advance(7)  # it ends while they speak
        turn = await call.user("how is it going")
        await call.advance(60)
        turn.expect.said(contains="just finished")
        assert call.told(RESULT) == 1
