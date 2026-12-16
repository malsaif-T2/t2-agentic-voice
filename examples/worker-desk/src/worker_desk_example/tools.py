"""The talker's tools over the desk (`desk_tools`): each one an order the person gave, plain and
under its own name, so a log shows what was chosen and code can refuse what cannot be.

- **The words** (words.py): with `caller` the tools take no text, and the desk sends what was
  heard; with `talker` and `both` they take a `message`, the talker's own wording.
- **Each order returns at once**, as passed on: the desk sends it when the person's turn has really
  ended, and the worker's news comes by the board. Each writes, so a stop lets it finish
  (`on_interrupt="finish"`), and none is for a turn the talker starts by itself.
- **The spoken line goes with the order** (`say`): the talker writes it in the call itself, and it
  ends the reply, so the model is not asked a second time. The person waits less, and a second
  answer is where the model asked questions of its own.
- **`just_talk`** is how the talker says something and passes nothing on. Every answer to the person
  is a tool, so the talker has to choose: left to speak freely while a job ran, it made up the
  weather and the price of gold, and chatted over wishes it never passed on (`outside` in the
  plan's log). It names why; "anything else" is sent back, once.
- **`approve_step`** is an action (`@action`): the library reads the waiting step back and runs it
  only after the person's spoken yes. The talker gives nothing: the desk fills the step in, so it
  cannot word one thing and approve another. A step that spends money is refused here: only the
  button approves it.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Annotated, Final, Literal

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
    ToolError,
    ToolResult,
    action,
)

from worker_desk_example.board import status
from worker_desk_example.desk import Desk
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
Spoken = Annotated[
    str,
    Field(
        min_length=1,
        max_length=300,
        description=(
            "What you say to them as you do it, spoken right after: one short, natural line in "
            'the language you answer in, like "Sure, only Lenovo then" or «أبشر، أدور لك الحين». '
            "It says what you do now, never that it is done. No question, no result."
        ),
    ),
]
SpokenChoice = Annotated[
    str,
    Field(
        min_length=1,
        max_length=300,
        description="What you say to them: that it is paused, then ask: cancel it, or carry on?",
    ),
]
# Else the model may go on calling tools until its requests run out, and say nothing.
SPEAK: Final = "Tell them in a sentence, in plain words. No other tool."
Choice = Annotated[
    Literal["after it", "instead of it", "neither", "they said something else"],
    Field(
        description=(
            "after it: later, then, when it is done, «بعده», «بعدين». instead of it: now, first, "
            "drop the other, «بداله», «الحين». neither: never mind, forget it, «لا خلاص»: only the "
            "new job is dropped. they said something else: a question, a wish, anything that does "
            "not choose."
        )
    ),
]
Why = Annotated[
    Literal[
        "greeting or thanks",
        "words for someone else",
        "they did not answer the open question",
        "the note has what they ask",
        "they choose between jobs",
        "they asked for another language",
        "anything else",
    ],
    Field(description="Why nothing is to be passed on or looked up."),
]
Talk = Annotated[
    str,
    Field(
        min_length=1,
        max_length=600,
        description="What you say to them, in the language you answer in: a sentence or two.",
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
    """The step that waits: filled in by the desk, whatever the talker gives, in both languages,
    since the person may change language between hearing it and saying yes."""

    number: int = Field(default=0, description="Leave it out: the desk knows the step.")
    what: str = Field(default="", description="Leave it out: the desk knows the step.")
    what_ar: str = Field(default="", description="Leave it out: the desk knows the step.")


class ApprovedStep(BaseModel):
    """The step the worker was allowed to do."""

    number: int


def _order(name: str, description: str, function: Callable[..., Awaitable[ToolResult]]) -> Tool:
    return Tool.from_function(
        function, name=name, description=description, on_interrupt="finish", model_line=False
    )


def _carrying(
    desk: Desk,
    words: Words,
    name: str,
    description: str,
    run: Callable[[CallContext, str], Awaitable[Answer]],
) -> Tool:
    """A tool that passes the person's words on, with the talker's `message` unless `words` is
    `caller`."""
    if words == "caller":

        async def as_heard(ctx: CallContext, say: Spoken) -> ToolResult:
            return _said(desk, ctx, await run(ctx, ""), say)

        return _order(name, f"{description} Their words are sent as heard.", as_heard)

    async def worded(ctx: CallContext, message: Message, say: Spoken) -> ToolResult:
        return _said(desk, ctx, await run(ctx, message), say)

    return _order(name, description, worded)


def _start(desk: Desk, words: Words) -> Tool:
    description = (
        "Start a new web job from what they asked for. Any request to find, compare, fill in, "
        "book or order something on the web is one."
    )
    if words == "caller":

        async def as_heard(
            ctx: CallContext, say: Spoken, beside: BesideField = "ask"
        ) -> ToolResult:
            return _said(desk, ctx, await desk.start(ctx, words, "", beside), say)

        return _order("start_task", f"{description} Their words are sent as heard.", as_heard)

    async def worded(
        ctx: CallContext, message: Message, say: Spoken, beside: BesideField = "ask"
    ) -> ToolResult:
        return _said(desk, ctx, await desk.start(ctx, words, message, beside), say)

    return _order("start_task", description, worded)


def _choose(desk: Desk) -> Tool:
    async def chosen(ctx: CallContext, which: Choice, say: Spoken) -> ToolResult:
        if not desk.turns.of(ctx.heard).offered:
            raise ToolError("No new job waits for a choice. For a new one: start_task.")
        if which == "they said something else":
            raise ToolError(
                "Nothing was chosen. Answer what they said: task_status for how it goes, "
                "change_task for a wish, answer_question for the job's question."
            )
        if which == "neither":  # the job under way goes on, untouched
            desk.ask_again()
            return _said(desk, ctx, {"status": "the new job is dropped"}, say)
        beside: Beside = "after" if which == "after it" else "replace"
        return _said(desk, ctx, await desk.choose(ctx, beside), say)

    return _order(
        "choose_job",
        "Their answer to your question about a new job: instead of the one under way, or after it?",
        chosen,
    )


def statements(say: str) -> str:
    """`say` without its questions: the job asks what it needs, and a question of the talker's own
    would have the person answer what no one waits for."""
    parts = re.findall(r"[^.!?؟]+[.!?؟]*", say)
    return "".join(part for part in parts if not part.rstrip().endswith(("?", "؟"))).strip()


def _said(
    desk: Desk, ctx: CallContext, answer: Answer, say: str, *, asks: bool = False
) -> ToolResult:
    """`answer`, and the line that ends the reply (`ToolResult.say`), so the model is not asked
    again; `asks`, whether it may hold a question. With nothing left to say, the model is."""
    line = say.strip() if asks else statements(say)
    if line:
        desk.only_said(ctx)
    return ToolResult(data=answer, say=line or None)


def approve_step(desk: Desk) -> Action:
    """The action that approves the waiting step on a spoken yes (the module's docstring)."""

    async def the_waiting_step(ctx: CallContext, draft: WaitingStep) -> WaitingStep:
        step = desk.step_to_approve()
        english = step.text.rstrip(" .")
        return WaitingStep(
            number=step.number, what=english, what_ar=step.text_ar.rstrip(" .") or english
        )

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
                "ar": ("الخطوة الجاية: {what_ar}.", "أكمل؟"),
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

    async def declined(ctx: CallContext, say: Spoken) -> ToolResult:
        return _said(desk, ctx, await desk.decline(ctx), say)

    async def cancelled(ctx: CallContext, say: Spoken, which: WhichField = "current") -> ToolResult:
        if desk.turns.of(ctx.heard).offered and desk.turns.send_back(ctx.heard):
            raise ToolError(
                "Nothing was cancelled. You had asked them about a new job: to drop that one, call "
                "choose_job with neither. Only if they clearly cancel the job under way, call "
                "stop_task again."
            )
        return _said(desk, ctx, await desk.cancel(ctx, which), say)

    async def paused(ctx: CallContext, say: SpokenChoice) -> ToolResult:
        return _said(desk, ctx, await desk.control(ctx, "pause"), say, asks=True)

    async def resumed(ctx: CallContext, say: Spoken) -> ToolResult:
        return _said(desk, ctx, await desk.control(ctx, "resume"), say)

    async def talked(ctx: CallContext, why: Why, say: Talk) -> ToolResult:
        if why == "anything else" and desk.turns.send_back(ctx.heard):
            raise ToolError(
                "Not said. Something new to find or look up is start_task; a change or an answer "
                "goes to change_task or answer_question."
            )
        if why == "they choose between jobs" and desk.jobs.under_way is not None:
            asked = desk.turns.of(ctx.heard).offered or desk.turns.whole(ctx.heard)
            desk.turns.offer(ctx.heard, asked)  # asked again, it is still that job
        if why != "the note has what they ask":
            desk.only_said(ctx)
        return ToolResult(data={"status": "said"}, say=say.strip() or None)

    async def status_now(ctx: CallContext) -> Answer:
        return {"status": status(desk.worker.snapshot()), "now": SPEAK}

    return [
        Tool.from_function(
            status_now,
            name="task_status",
            description="How the job is going, only when they ask: found anything, how long?",
            read_only=True,
            model_line=False,
        ),
        _start(desk, words),
        _choose(desk),
        _carrying(
            desk,
            words,
            "change_task",
            "Change, narrow or add to the job under way, even while it waits for an answer or a "
            "yes: what they now want of it.",
            lambda ctx, message: desk.change(ctx, words, message),
        ),
        _carrying(
            desk,
            words,
            "answer_question",
            "Pass on their answer to the job's open question. Never an answer of your own, a "
            "guess, or a question they asked back.",
            lambda ctx, message: desk.answer(ctx, words, message),
        ),
        approve_step(desk),
        Tool.from_function(
            talked,
            name="just_talk",
            description=(
                "Only when there is nothing to pass on or look up: a greeting, thanks, words for "
                "someone else, the open question again when they did not answer it, or what the "
                "note already says. Never for a fact from the web: that is start_task."
            ),
            model_line=False,
        ),
        _order(
            "decline_step",
            "They said no to the waiting step, and want nothing else of it.",
            declined,
        ),
        _order("pause_task", "Pause the job: they said stop or wait, and nothing more.", paused),
        _order("resume_task", "Go on with the paused job.", resumed),
        _order(
            "stop_task", "Cancel a job for good: they said clearly that they drop it.", cancelled
        ),
    ]
