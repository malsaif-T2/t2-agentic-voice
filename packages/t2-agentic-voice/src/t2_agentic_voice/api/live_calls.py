"""A call under way, as the app that serves it reaches it (plan 020): `LiveCall`, which
`VoiceRuntime.live_call(call_id)` gives, so a worker's news is told when it comes (`speak_up`),
words typed on the page join the same conversation (`typed`), and a read-back waiting for the
caller's yes is put away when a button settled it (`withdraw`).

Each method is called on the runtime's own event loop and may be called at any moment: a call that
has ended meanwhile answers "dropped" (or False), never an error. Typed words never confirm an
action: only a spoken yes does (docs/SECURITY.md, invariant 1).
"""

from __future__ import annotations

from typing import Protocol

from t2_agentic_voice.core.app_turns import MOST_TYPED_CHARS, AppTurnEnd
from t2_agentic_voice.core.errors import InvalidRequestError


class AppTurns(Protocol):
    """The part of voice's entry point a `LiveCall` reaches (voice/entry.py's `Calls`, which says
    what each promises), as a protocol of its own, so the package root, which exports `LiveCall`,
    imports nothing of voice's for it."""

    async def app_turn(
        self, call_id: str, *, words: str | None = None, urgent: bool = False
    ) -> AppTurnEnd: ...

    async def withdraw(self, call_id: str) -> bool: ...


class LiveCall:
    """One connected call, by its id (the module's docstring). Cheap: it holds nothing of the
    call's, so an app may keep one or ask for it each time."""

    def __init__(self, call_id: str, *, _calls: AppTurns) -> None:
        self._call_id, self._calls = call_id, _calls

    @property
    def call_id(self) -> str:
        """The call's id."""
        return self._call_id

    async def speak_up(self, *, urgent: bool = False) -> AppTurnEnd:
        """Have the talker tell what the agent's board holds and it has not told yet, at the next
        free moment; returns once that turn has ended, with how. It waits while the caller or the
        agent speaks, while a read-back waits for its yes, and, unless `urgent`, for a few seconds
        after a question of the agent's; `urgent` is for a question or an approval the app's
        worker waits on. Asked again while one waits, it joins that one. If the caller speaks
        before its first sound it is dropped: their own turn reads the same board.
        InvalidRequestError for a call whose agent has no board."""
        return await self._calls.app_turn(self._call_id, urgent=urgent)

    async def typed(self, text: str) -> AppTurnEnd:
        """Answer `text`, typed by the caller, aloud, as a turn of theirs; returns once the reply
        has ended, with how. It stops a reply in progress as new words do, waits while the caller
        speaks, and withdraws a waiting read-back as a correction. InvalidRequestError for a text
        that says nothing or is over `MOST_TYPED_CHARS` characters."""
        words = text.strip()
        if not words:
            raise InvalidRequestError("The typed text says nothing. FIX: send some words.")
        if len(words) > MOST_TYPED_CHARS:
            raise InvalidRequestError(
                f"The typed text is too long. FIX: send at most {MOST_TYPED_CHARS} characters.",
                details={"characters": len(words), "most": MOST_TYPED_CHARS},
            )
        return await self._calls.app_turn(self._call_id, words=words)

    async def withdraw(self) -> bool:
        """Put away the read-back waiting for the caller's yes, with nothing sent and nothing said
        as a decline (the step was settled on the page); whether one was waiting."""
        return await self._calls.withdraw(self._call_id)
