"""The orders the talker's tools give (`Orders`), each sent to the worker only once the person's
turn has really ended. The talker starts on a turn before it is certain to be over, so a tool may
run on half a sentence: an order is noted with the words it was given on, and the turn's end
(`UserTurnEnded`) sends it when those are the turn's words, or drops it when the turn went on (the
talker then reads the whole turn and orders again). An order noted after the turn's end goes at
once.

Every order is kept with what was heard and what was sent, for the page to show."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from t2_agentic_voice import get_logger

from worker_desk_example.shapes import RefusedError
from worker_desk_example.words import plain

Status = Literal["waiting", "sent", "dropped", "refused"]
# The orders kept for the page.
KEPT = 30

log = get_logger(__name__)


@dataclass
class Order:
    """One order: the tool that gave it, the words heard, the talker's own (`message`), what the
    worker is sent (`sent`, "" for an order that carries no words), and how it went."""

    tool: str
    heard: str
    message: str
    sent: str
    send: Callable[[], Awaitable[None]]
    number: int = 0
    status: Status = "waiting"
    why: str = ""


class Orders:
    """The orders of the call, one of each tool a turn; `refused` is told of one the worker did
    not take."""

    def __init__(self, refused: Callable[[Order], None]) -> None:
        self._refused = refused
        self._count = 0
        self.kept: list[Order] = []

    async def note(self, order: Order, *, ended: bool) -> None:
        """Take `order`: sent now when its turn has `ended`, else at its end. A second of the same
        tool on the same words takes the first's place, or is nothing when that one went."""
        for other in reversed(self.kept):
            if other.tool != order.tool or plain(other.heard) != plain(order.heard):
                continue
            if other.status == "waiting":
                other.status, other.why = "dropped", "given again"
            elif ended and other.status == "sent" and other is self.kept[-1]:
                return
            break
        self._count += 1
        order.number = self._count
        self.kept = [*self.kept[-(KEPT - 1) :], order]
        if ended:
            await self._send(order)

    async def turn_ended(self, heard: str) -> None:
        """The person's turn is over, and these are its words."""
        for order in self.kept:
            if order.status != "waiting":
                continue
            if plain(order.heard) == plain(heard):
                await self._send(order)
            else:
                order.status, order.why = "dropped", "the person went on"

    def drop(self) -> None:
        """The call ended: an order whose turn never did goes nowhere."""
        for order in self.kept:
            if order.status == "waiting":
                order.status, order.why = "dropped", "the call ended"

    async def _send(self, order: Order) -> None:
        order.status = "sent"
        try:
            await order.send()
        except RefusedError as error:
            order.status, order.why = "refused", error.reason
            log.info("order_refused", tool=order.tool)
            self._refused(order)
