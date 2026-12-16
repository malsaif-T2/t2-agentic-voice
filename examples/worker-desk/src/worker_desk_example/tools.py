"""The talker's tools over the desk (`desk_tools`): each one an order the person gave, plain and
under its own name, so a log shows what was chosen and code can refuse what cannot be.

- **The words** (words.py): with `caller` the tools take no text, and the desk sends what was
  heard; with `talker` and `both` they take a `message`, the talker's own wording.
- **Each order returns at once**, as passed on: the desk sends it when the person's turn has really
  ended, and the worker's news comes by the board. Each writes, so a stop lets it finish
  (`on_interrupt="finish"`), and none is for a turn the talker starts by itself.
- **`approve_step`** is an action (`@action`): the library reads the waiting step back and runs it
  only after the person's spoken yes. The talker gives nothing: the desk fills the step in, so it
  cannot word one thing and approve another. A step that spends money is refused here: only the
  button approves it.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated, Final

from pydantic import BaseModel, Field, JsonValue
from t2_agentic_voice import (
    Action,
    ActionContext,
    ActionRejected,
    CallContext,
    Claims,
    ReadBack,
    Say,
    Tool,
    action,
)

from worker_desk_example.board import status
from worker_desk_example.desk import Control, Desk
from worker_desk_example.jobs import Beside, Which
from worker_desk_example.shapes import RefusedError
from worker_desk_example.words import Words

type Answer = dict[str, JsonValue]
Message = Annotated[
    str,
    Field(
        min_length=1,
        max_length=1500,
        description=(
            "What they want passed on, in your words, in their language: complete, with what "
            "speech-to-text clearly misheard put right. Only what they said or agreed to."
        ),
    ),
]
BesideField = Annotated[
    Beside,
    Field(
        description=(
            "Only when a job is already under way, and only as they chose: replace, to cancel "
            "that job for this one; after, to do this one when it ends. Else ask."
        )
    ),
]
WhichField = Annotated[
    Which,
    Field(
        description=(
            "Which job they mean: current, the one under way; next, the one that starts after it, "
            "which the note names; both, only when they want neither."
        )
    ),
]
# How many steps one call may approve: a job may ask for several.
MOST_STEPS: Final = 50


class WaitingStep(BaseModel):
    """The step that waits: filled in by the desk, whatever the talker gives."""

    number: int = Field(default=0, description="Leave it out: the desk knows the step.")
    what: str = Field(default="", description="Leave it out: the desk knows the step.")


class ApprovedStep(BaseModel):
    """The step the worker was allowed to do."""

    number: int


def _order(name: str, description: str, function: Callable[..., Awaitable[Answer]]) -> Tool:
    return Tool.from_function(
        function, name=name, description=description, on_interrupt="finish", model_line=False
    )


def _carrying(
    words: Words, name: str, description: str, run: Callable[[CallContext, str], Awaitable[Answer]]
) -> Tool:
    """A tool that passes the person's words on, with the talker's `message` unless `words` is
    `caller`."""
    if words == "caller":

        async def as_heard(ctx: CallContext) -> Answer:
            return await run(ctx, "")

        return _order(name, f"{description} Their words are sent as heard.", as_heard)

    async def worded(ctx: CallContext, message: Message) -> Answer:
        return await run(ctx, message)

    return _order(name, description, worded)


def _start(desk: Desk, words: Words) -> Tool:
    description = (
        "Start a new web job from what they asked for. Any request to find, compare, fill in, "
        "book or order something on the web is one."
    )
    if words == "caller":

        async def as_heard(ctx: CallContext, beside: BesideField = "ask") -> Answer:
            return await desk.start(ctx, words, "", beside)

        return _order("start_task", f"{description} Their words are sent as heard.", as_heard)

    async def worded(ctx: CallContext, message: Message, beside: BesideField = "ask") -> Answer:
        return await desk.start(ctx, words, message, beside)

    return _order("start_task", description, worded)


def _control(desk: Desk, what: Control, description: str) -> Tool:
    async def pressed(ctx: CallContext) -> Answer:
        return await desk.control(ctx, what)

    return _order(f"{what}_task", description, pressed)


def approve_step(desk: Desk) -> Action:
    """The action that approves the waiting step on a spoken yes (the module's docstring)."""

    async def the_waiting_step(ctx: CallContext, draft: WaitingStep) -> WaitingStep:
        step = desk.step_to_approve()
        said = step.text if ctx.language == "en" or not step.text_ar else step.text_ar
        return WaitingStep(number=step.number, what=said.rstrip(" ."))

    @action(
        name="approve_step",
        description=(
            "Read the waiting step back to them and ask for their yes. Call it at once when the "
            "note says a step waits for it. Give no arguments."
        ),
        read_back=ReadBack(
            {
                "en": ("The job is ready to {what}.", "Shall I go ahead?"),
                # "al-khatwa al-jaya: ... akammil?": the next step: ... Shall I go on?
                "ar": ("الخطوة الجاية: {what}.", "أكمل؟"),
            },
            # kammil, kammilha, kammilu, tawakkal: go on, go on with it, go on (all), go ahead
            send_words={"ar": ["كمل", "كملها", "كملوا", "توكل"]},
        ),
        # "tamam": okay.
        sending=Say(en="Okay.", ar="تمام."),
        # "wasalat muwafagtak, wash-shughl mustamirr": your yes arrived, and the work goes on.
        done=Say(en="It has your yes, and the job goes on.", ar="وصلت موافقتك، والشغل مستمر."),
        # "hal-khatwa ma 'ad tintidhir, fa ma sar shay": it no longer waits; nothing was done.
        failed=Say(
            en="That step was no longer waiting, so nothing was sent.",
            ar="هالخطوة ما عاد تنتظر، فما صار شي.",
        ),
        claims=Claims(
            {
                "en": ["approved the step", "step is approved", "approved it for you"],
                # wafagt 'ala al-khatwa, tammat al-muwafaga 'ala al-khatwa: I approved the step,
                # the step was approved
                "ar": ["وافقت على الخطوة", "تمت الموافقة على الخطوة"],
            }
        ),
        validate=the_waiting_step,
        max_per_call=MOST_STEPS,
    )
    async def approve(ctx: ActionContext, draft: WaitingStep) -> ApprovedStep:
        try:
            await desk.approve_spoken(draft.number)
        except RefusedError as error:
            raise ActionRejected(error.reason) from None
        return ApprovedStep(number=draft.number)

    return approve


def desk_tools(desk: Desk, words: Words) -> list[Tool | Action]:
    """Every tool of the talker, on `desk`, the words carried as `words` says."""

    async def declined(ctx: CallContext) -> Answer:
        return await desk.decline(ctx)

    async def cancelled(ctx: CallContext, which: WhichField = "current") -> Answer:
        return await desk.cancel(ctx, which)

    async def status_now(ctx: CallContext) -> Answer:
        return {"status": status(desk.worker.snapshot())}

    return [
        Tool.from_function(
            status_now,
            name="task_status",
            description="How the job is going, only when they ask: found anything, how long?",
            read_only=True,
            model_line=False,
        ),
        _start(desk, words),
        _carrying(
            words,
            "change_task",
            "Change, narrow or add to the job under way, even while it waits for an answer or a "
            "yes: what they now want of it.",
            lambda ctx, message: desk.change(ctx, words, message),
        ),
        _carrying(
            words,
            "answer_question",
            "Pass on their answer to the job's open question. Never an answer of your own, a "
            "guess, or a question they asked back.",
            lambda ctx, message: desk.answer(ctx, words, message),
        ),
        approve_step(desk),
        _order(
            "decline_step",
            "They said no to the waiting step, and want nothing else of it.",
            declined,
        ),
        _control(desk, "pause", "Pause the job: they said stop or wait, and nothing more."),
        _control(desk, "resume", "Go on with the paused job."),
        _order(
            "stop_task", "Cancel a job for good: they said clearly that they drop it.", cancelled
        ),
    ]
