"""The desk between the talker and the worker: code, no model (plan 020). It holds the one job and
at most one that waits for it, and what the person was told.

- **The board** (`board`, the agent's `VoiceAgent.board`): the job's true state, read for every
  turn (board.py). News leaves it when a reply that had it was really heard: a turn of ours by its
  end (bell.py), the person's own by `AgentSpeechEnded`, at least half played.
- **Orders** go when the person's turn has really ended (orders.py), their words carried in the
  way chosen (words.py). An answer is for the question that was open when the person began to
  speak (chat.py); an old one is refused, and the talker asks the open one.
- **The buttons and the text box** reach the worker directly; a step they settle is put away in the
  call too.

The talker's tools call the methods under "From the talker" and raise `ToolError` for what cannot
be done, in words it can pass on."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Final, Literal

from pydantic import JsonValue
from t2_agentic_voice import BoardContext, CallContext, ToolError
from t2_agentic_voice.events import (
    AgentSpeechEnded,
    AppTurnBegan,
    CallEnded,
    CallStarted,
    Event,
    UserTurnEnded,
)

from worker_desk_example.bell import TICK_S, Bell
from worker_desk_example.board import cut, question_line, render, state_line, step_line
from worker_desk_example.chat import HEARD, Chat, Turn, spoken_s
from worker_desk_example.orders import Order, Orders
from worker_desk_example.shapes import Clock, MachineClock, Open, RefusedError, Worker, WorkerEvent
from worker_desk_example.words import Words, carried

OBSERVED: Final[tuple[type[Event], ...]] = (
    CallStarted,
    CallEnded,
    AppTurnBegan,
    UserTurnEnded,
    AgentSpeechEnded,
)
# What start_task does beside a job already under way.
type Beside = Literal["ask", "replace", "after"]
type Control = Literal["pause", "resume", "stop"]


class Desk:
    """The one desk of the server (the module's docstring), on `worker`; `notices`, the lines the
    library says when a reply failed, which tell no news."""

    def __init__(
        self, worker: Worker, *, clock: Clock | None = None, notices: frozenset[str] = frozenset()
    ) -> None:
        self.worker, self._clock, self._notices = worker, clock or MachineClock(), notices
        self.bell = Bell(self._clock, worker.snapshot)
        self.chat, self.orders = Chat(), Orders(self._order_refused)
        self.next_up: str | None = None
        self._asked: list[tuple[int, float]] = []  # each question's number, and when it opened
        self._untaken: str | None = None  # a new job's words, while the person chooses
        self._typed: set[int] = set()  # the call's turns that were typed
        self._settling: int | None = None  # the step a spoken yes is approving now
        worker.listen(self._happened)

    async def run(self) -> None:
        """Look at the time until cancelled."""
        while True:
            await self._clock.sleep(TICK_S)
            self.bell.tick()

    def board(self, ctx: BoardContext) -> str:
        """The note for this turn, and the news on it kept, to be settled when it was heard."""
        if ctx.app_turn:
            news, progress = self.bell.for_our_turn()
        else:
            news, progress = self.bell.news.untold(), False
            self._turn(ctx.heard).shown = frozenset(item.key for item in news)
        return render(
            self.worker.snapshot(),
            news=news,
            given=self.chat.given(),
            next_up=self.next_up,
            app_turn=ctx.app_turn,
            progress=progress,
        )

    # From the call

    async def observed(self, event: Event) -> None:
        """One of the call's events (`OBSERVED`), as the runtime's observers get them."""
        if isinstance(event, CallStarted):
            self.bell.call(event.call_id)
            self._typed.clear()
        elif event.call_id != self.bell.call_id:
            return  # an earlier call's: the newest has the desk
        elif isinstance(event, CallEnded):
            self.bell.call(None)
            self.orders.drop()
        elif isinstance(event, AppTurnBegan):
            if event.source == "typed":
                self._typed.add(event.turn_id)
        elif isinstance(event, UserTurnEnded):
            heard = event.heard.strip()
            self.bell.person_spoke(heard=bool(heard))
            if heard:
                self.chat.said("person", self._how(event.turn_id), heard)
                self._turn(event.heard).turn_id = event.turn_id
            await self.orders.turn_ended(event.heard)
        elif isinstance(event, AgentSpeechEnded):
            self.bell.talker_spoke()
            self.chat.said("talker", "spoken", event.text)
            turn = self.chat.over(event.turn_id)
            told = event.text.strip() not in self._notices | {""}  # a reply, not the error line
            if turn is not None and told and event.played_fraction >= HEARD:
                self.bell.news.told(turn.shown)

    def _how(self, turn_id: int) -> Literal["spoken", "typed"]:
        return "typed" if turn_id in self._typed else "spoken"

    def _turn(self, heard: str) -> Turn:
        """The turn of these words: the one under way, or a new one, begun as long ago as they
        took to say."""
        turn = self.chat.turn(heard)
        if turn is None:
            began = self._clock.now() - spoken_s(heard)
            asked = next((number for number, at in reversed(self._asked) if at <= began), None)
            turn = self.chat.opened(Turn(heard, asked))
        return turn

    # From the worker

    def _happened(self, event: WorkerEvent) -> None:
        if event.kind == "started":
            self.bell.job_began()
        elif event.kind in ("question", "approval"):
            self._opened()
        elif event.kind == "closed" and event.ref is not None:
            self.bell.news.closed(event.ref)
            if event.ref != self._settling:  # settled elsewhere: no yes is waited for now
                self.bell.withdraw()
        elif event.kind in ("done", "failed"):
            job = self.worker.snapshot()
            goal = "" if job is None else cut(job.goal, 100)
            ended = "is done" if event.kind == "done" else "failed"
            self.bell.tell("end", f'The job "{goal}" {ended}. {cut(event.text, 300)}')
        if event.kind in ("done", "failed", "stopped") and self.next_up is not None:
            self.bell.spawn(self._start_next())

    def _opened(self) -> None:
        job = self.worker.snapshot()
        asked = None if job is None else job.open
        if asked is None:
            return
        if asked.kind == "question":
            self._asked.append((asked.number, self._clock.now()))
            self.bell.tell("question", f"Ask them now {question_line(asked)}", asked.number)
        else:
            self.bell.tell("step", step_line(asked), asked.number)

    async def _start_next(self) -> None:
        request, self.next_up = self.next_up, None
        if request is not None:
            with suppress(RefusedError):  # another began meanwhile: the person's newer word
                await self.worker.start(request)

    # From the talker

    async def start(
        self, ctx: CallContext, words: Words, message: str, beside: Beside
    ) -> dict[str, JsonValue]:
        """A new job; beside one under way it is refused, and cancels nothing, unless the person
        chose to have it instead of that one, or after it."""
        job, heard = self.worker.snapshot(), ctx.heard
        busy = job is not None and not job.over
        if busy and beside == "ask":
            self._untaken = heard
            raise ToolError(
                f"A job is under way, {state_line(job)} Nothing was changed. Ask them once: "
                "instead of it, or after it? Then call start_task again with beside."
            )
        if busy and beside == "after" and self.next_up is not None:
            raise ToolError(f'One job already waits: "{cut(self.next_up, 100)}". Tell them.')
        if busy and self._untaken not in (None, heard):
            heard = f"{self._untaken}. {heard}"  # "after it" alone does not say what
        request = carried(words, heard, message)
        return await self._order(
            ctx, "start_task", message, request, lambda: self._begin(request, beside)
        )

    async def _begin(self, request: str, beside: Beside) -> None:
        job, self._untaken = self.worker.snapshot(), None
        if job is not None and not job.over:
            if beside == "ask":
                raise RefusedError("another job had begun meanwhile")
            if beside == "after":
                self.next_up = request
                return
            waits, self.next_up = self.next_up, None  # still the one after the new one
            await self.worker.stop()
            await self.worker.start(request)
            self.next_up = waits
            return
        await self.worker.start(request)

    async def change(self, ctx: CallContext, words: Words, message: str) -> dict[str, JsonValue]:
        """A change to the job under way."""
        self._under_way("No job is under way. For something new, call start_task.")
        text = carried(words, ctx.heard, message)
        return await self._order(
            ctx, "change_task", message, text, lambda: self.worker.change(text)
        )

    async def answer(self, ctx: CallContext, words: Words, message: str) -> dict[str, JsonValue]:
        """The answer to the open question, when it was open as the person began to speak."""
        asked = self._open("question", "No question is open. To pass something on: change_task.")
        if self._turn(ctx.heard).question != asked.number:
            raise ToolError(
                "They began to speak before this question was asked, so this is no answer to it. "
                f"Ask them now {question_line(asked)}"
            )
        text = carried(words, ctx.heard, message)
        return await self._order(
            ctx, "answer_question", message, text, lambda: self.worker.answer(asked.number, text)
        )

    async def decline(self, ctx: CallContext) -> dict[str, JsonValue]:
        """No to the step that waits."""
        step = self._open("step", "No step waits for a yes.")
        return await self._order(
            ctx, "decline_step", "", "", lambda: self.worker.decline(step.number)
        )

    async def control(self, ctx: CallContext, what: Control) -> dict[str, JsonValue]:
        """Pause, resume or cancel the job."""
        self._under_way("No job is under way.")
        return await self._order(ctx, f"{what}_task", "", "", getattr(self.worker, what))

    def step_to_approve(self) -> Open:
        """The step a spoken yes may approve: the one that waits, unless it spends money."""
        step = self._open("step", "No step waits for a yes.")
        if step.pays:
            raise ToolError(
                "This step spends money: only the Approve button on the page approves it. Say so."
            )
        return step

    async def approve_spoken(self, number: int) -> None:
        """The person's spoken yes to step `number`, after its read-back."""
        self._settling = number
        try:
            await self.worker.approve(number)
        finally:
            self._settling = None

    def _under_way(self, otherwise: str) -> None:
        job = self.worker.snapshot()
        if job is None or job.over:
            raise ToolError(otherwise)

    def _open(self, kind: Literal["question", "step"], otherwise: str) -> Open:
        job = self.worker.snapshot()
        if job is None or job.open is None or job.open.kind != kind:
            raise ToolError(otherwise)
        return job.open

    async def _order(
        self,
        ctx: CallContext,
        tool: str,
        message: str,
        sent: str,
        send: Callable[[], Awaitable[None]],
    ) -> dict[str, JsonValue]:
        """Note an order of this turn's, and say how the job stood as it was given."""
        before = state_line(self.worker.snapshot())
        order = Order(tool=tool, heard=ctx.heard, message=message, sent=sent, send=send)
        await self.orders.note(order, ended=self._turn(ctx.heard).turn_id is not None)
        return {"status": "passed on, not done yet", "job_before": before}

    def _order_refused(self, order: Order) -> None:
        about = f' ("{cut(order.sent, 80)}")' if order.sent else ""
        self.bell.tell("refused", f"{order.tool}{about} was not possible: {order.why}. Tell them.")

    # From the page

    def typed_to(self) -> Literal["call", "answer", "change", "new"]:
        """Where words typed now go: the call; else the open question, the job, or a new one."""
        job = self.worker.snapshot()
        if self.bell.call_id is not None:
            return "call"
        if job is None or job.over:
            return "new"
        return "answer" if job.open is not None and job.open.kind == "question" else "change"

    async def typed(self, text: str, question: int | None = None) -> None:
        """Words typed on the page, `question` the one it showed as they were begun."""
        if self.bell.typed(text):  # a turn of the conversation, answered aloud
            self.chat.opened(Turn(text, question))
            return
        job = self.worker.snapshot()
        self.chat.said("person", "typed", text)
        if job is None or job.over:
            await self.worker.start(text)
        elif job.open is not None and job.open.kind == "question":
            await self.worker.answer(job.open.number if question is None else question, text)
        else:
            await self.worker.change(text)

    async def answer_button(self, number: int, text: str) -> None:
        """One of question `number`'s choices pressed."""
        await self.worker.answer(number, text)
        self.chat.said("person", "typed", text)

    async def start_over(self) -> None:
        """Forget the job, the conversation and the news: the next try starts clean."""
        self.next_up = self._untaken = None
        await self.worker.aclose()
        self.chat, self.orders = Chat(), Orders(self._order_refused)
        self.bell.news.clear()

    async def aclose(self) -> None:
        """Let go of what is under way."""
        await asyncio.gather(self.bell.aclose(), self.worker.aclose())
