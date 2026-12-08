"""The waiting talker's turn in a call with a brain (plan 016, D-158; agent/team_talker.py): a
turn said while their agent's run is pending is answered by our own talker
(agent/waiting_talker.py), the board note at the end of its message, before the same reply reads
their run.

- **The caller's words alone.** The turn reaches it with no reply it cut, so the words of a turn
  whose reply their run's reading held are never joined to it (agent/context.py's
  `continued`): what their agent works on is the board note's.
- **Its events** go to the session as the library's talker's do (its clauses, its tool calls,
  its model's requests, counted under its model's name), but its `ReplyDone`: the reply goes on
  with their run.
- **Its tools** (`cancel_request`, `add_to_request`) are acted on as each begins
  (`ToolBegan`), the first of a reply alone (`tool`), by the talker's `act`, so their run stops
  while our talker still writes its few words.
- **A failure** of its model is logged by its kind alone (`waiting_talker_failed`), and the reply
  goes on to their run: the caller hears their words, never silence and no error notice.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import TYPE_CHECKING

from t2_agentic_voice.agent.events import ReplyDone, ReplyScope, ToolBegan
from t2_agentic_voice.agent.team_runs import HeldRun
from t2_agentic_voice.agent.waiting_talker import ADD, CANCEL, board_note
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.errors import ProviderError
from t2_agentic_voice.core.logging import get_logger

if TYPE_CHECKING:  # agent/talker.py builds the talkers, so only for the types
    from t2_agentic_voice.agent.talker import Talker, TalkerCall, TalkerEvent

__all__ = ["ADD", "CANCEL", "Company"]

_log = get_logger(__name__)


class Company:
    """One waiting reply of the call's waiting talker `waiting` (the module's docstring), on the
    call's `clock`; `tool`, the tool it called, if any, once its reply has run; `judged`, whether
    its reply ran to its end, its model's failure aside."""

    def __init__(self, waiting: Talker, call: TalkerCall, clock: Clock) -> None:
        self._waiting, self._call, self._clock = waiting, call, clock
        self.tool: str | None = None
        self.judged = False

    async def reply(
        self,
        turn: TalkerTurn,
        held: HeldRun,
        scope: ReplyScope,
        *,
        act: Callable[[str], Awaitable[None]],
    ) -> AsyncIterator[TalkerEvent]:
        """The waiting talker's reply to `turn` while `held` is pending, its board note on the
        turn; `act` told of its first tool as it begins (the module's docstring)."""
        asked_s = max(0.0, self._clock.now() - held.asked_at)
        note = board_note(held.request, asked_s=asked_s, status=held.status, ready=held.done)
        noted = turn.model_copy(update={"note": note, "cut_reply": None})  # its words alone
        ids = {"call_id": self._call.call_id, "turn_id": turn.turn_id}
        try:
            async for event in self._waiting.reply(noted, scope=scope):
                if (
                    isinstance(event, ToolBegan)
                    and self.tool is None
                    and event.tool in (ADD, CANCEL)
                ):
                    self.tool = event.tool
                    await act(event.tool)
                if not isinstance(event, ReplyDone):
                    yield event
            self.judged = True
        except ProviderError as error:
            _log.warning("waiting_talker_failed", **ids, failure=type(error).__qualname__)
        _log.info("waiting_talker_replied", **ids, tool=self.tool or "none", ready=held.done)
