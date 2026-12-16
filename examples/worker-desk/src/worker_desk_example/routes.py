"""The page's own routes (`desk_router`), all of the one desk, on this machine only: what it shows
(`GET api/state`, asked twice a second), the words typed (`POST api/say`), the buttons
(`api/press`), how the words are carried (`api/words`), and a clean start (`api/reset`). Every body
is parsed strictly; a refusal is a status and one sentence."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated, Final, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

from worker_desk_example.desk import Desk
from worker_desk_example.shapes import RefusedError
from worker_desk_example.words import Words

# The most characters typed at once, the library's own limit for a call (`LiveCall.typed`).
MOST_TYPED: Final = 4000


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Said(_Body):
    """Words typed, and the number of the question the page showed as they were begun."""

    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MOST_TYPED)
    ]
    question: int | None = None


class Pressed(_Body):
    """A button: the job's, or the card's of question or step `number`, with a choice's `text`."""

    what: Literal["approve", "decline", "answer", "pause", "resume", "stop", "drop_next"]
    number: int = 0
    text: str = Field(default="", max_length=300)


class Chosen(_Body):
    """How the words are carried from the next call on."""

    words: Words


class WordsInUse:
    """The way the words are carried now, and how another is put in use."""

    def __init__(self, words: Words, use: Callable[[Words], Awaitable[None]]) -> None:
        self.words, self._use = words, use
        self.changing = False

    async def choose(self, words: Words) -> None:
        """Put `words` in use, unless it is."""
        if words == self.words:
            return
        self.changing = True
        try:
            await self._use(words)
            self.words = words
        finally:
            self.changing = False


def state(desk: Desk, way: WordsInUse) -> dict[str, JsonValue]:
    """Everything the page shows, as it stands now."""
    job = desk.worker.snapshot()
    lines: list[JsonValue] = [
        {"who": each.who, "how": each.how, "text": each.text} for each in desk.chat.lines
    ]
    orders: list[JsonValue] = [
        {
            "number": each.number,
            "tool": each.tool,
            "heard": each.heard,
            "message": each.message,
            "sent": each.sent,
            "status": each.status,
            "why": each.why,
        }
        for each in desk.orders.kept
    ]
    return {
        "words": way.words,
        "changing": way.changing,
        "call": desk.bell.call_id is not None,
        "typed_to": desk.typed_to(),
        "job": None if job is None else job.model_dump(mode="json"),
        "next_up": desk.jobs.next_up,
        "lines": lines,
        "orders": orders,
    }


def desk_router(desk: Desk, way: WordsInUse) -> APIRouter:
    """The routes, under `/api`."""
    router = APIRouter(prefix="/api")

    @router.get("/state")
    async def shown() -> dict[str, JsonValue]:
        return state(desk, way)

    @router.post("/say", status_code=204)
    async def say(said: Said) -> None:
        await _taken(desk.typed(said.text, said.question))

    @router.post("/press", status_code=204)
    async def press(pressed: Pressed) -> None:
        worker = desk.worker
        match pressed.what:
            case "approve":
                await _taken(worker.approve(pressed.number))
            case "decline":
                await _taken(worker.decline(pressed.number))
            case "answer":
                await _taken(desk.answer_button(pressed.number, pressed.text))
            case "pause":
                await _taken(worker.pause())
            case "resume":
                await _taken(worker.resume())
            case "stop":
                await _taken(worker.stop())
            case "drop_next":
                await _taken(desk.jobs.drop_next())

    @router.post("/words", status_code=204)
    async def words(chosen: Chosen) -> None:
        _no_call(desk)
        await way.choose(chosen.words)

    @router.post("/reset", status_code=204)
    async def reset() -> None:
        _no_call(desk)
        await desk.start_over()

    return router


async def _taken(command: Awaitable[None]) -> None:
    try:
        await command
    except RefusedError as error:
        raise HTTPException(409, detail=error.reason) from None


def _no_call(desk: Desk) -> None:
    if desk.bell.call_id is not None:
        raise HTTPException(409, detail="a call is under way: end it first")
