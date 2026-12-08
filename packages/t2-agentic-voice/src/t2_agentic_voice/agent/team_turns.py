"""The restart's join rule (D-150) of one call's talker for a brain (agent/team_talker.py): which
earlier turns' words a turn's `TeamTurn` carries (`earlier`), and whether a stop came between
(`after_stop`).

- **From the talker's own records.** A turn whose brain run did not end, cancelled by the
  caller's new words (the session stops a reply in progress before it answers a newer turn), is
  kept; a chain of such turns joins, oldest first. A run that ended, its answer whole or its
  agent failed, ends the chain, its own turn and every one before it.
- **A stop breaks it.** A turn of the caller's taken as a command with no reply (a stop or a
  pause said alone, "hold on" as much as "stop": neither reaches the talker) that lies between
  the last run's turn and the new one in the call as heard (`TalkerTurn.conversation`), or the
  client's Stop since that turn (`stopped`: it records no turn), is a stop: nothing is joined,
  and the new turn says so (`after_stop`), whether or not the last run had ended, so a brain can
  close a question their agent still waits on.
- **The session's replay is no stop.** A repeat request said while no reply is in progress is a
  command turn too, but the session answers it with its replay of what was heard (its reply):
  the question it says again still waits for the caller's answer. A chain open then was already
  broken by a stop, since only a stop ends a reply in progress before its run ends.
- **Never by the turns' fates** `rolled_back` or `cut`: a waiting line that played makes a
  cancelled turn's fate `cut`, though their agent's run never ended.
- **A turn our waiting talker did not judge** (`while_waiting="talker"`, D-158): one whose reply
  was stopped before its tool began, or whose model failed, joins the next run as a cancelled
  run's turn does (`waited`), so a correction said in two parts reaches their agent whole; once
  the waiting talker has answered a later turn with no tool, it judged them too (`judged`).
"""

from __future__ import annotations

from dataclasses import dataclass

from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.events import TurnId


@dataclass(frozen=True)
class BrainRun:
    """One run of the brain: the turn it answers and that turn's heard words."""

    turn_id: TurnId
    words: str
    waited: bool = False  # a turn the waiting talker did not judge, with no run of its own


class TurnChain:
    """One call's runs whose end has not come, oldest first, and the turn of its last run (the
    module's docstring)."""

    def __init__(self) -> None:
        self._open: list[BrainRun] = []
        self._last: TurnId | None = None
        self._stop = False

    def start(self, turn: TalkerTurn) -> tuple[BrainRun, tuple[str, ...], bool]:
        """The run for `turn`, now kept as not ended; the words of the earlier turns it joins,
        oldest first; and whether a stop came since the last run's turn (then none are
        joined)."""
        last = self._last
        stopped = last is not None and (self._stop or _command_after(turn, last))
        self._stop, self._last = False, turn.turn_id
        chain = [] if stopped else self._open
        run = BrainRun(turn_id=turn.turn_id, words=turn.words)
        self._open = [*chain, run]
        return run, tuple(each.words for each in chain), stopped

    def ended(self, run: BrainRun) -> None:
        """`run` ended: the chain up to it ends with it."""
        self._open = [each for each in self._open if each.turn_id > run.turn_id]

    def stopped(self) -> None:
        """The client's Stop, a stop with no turn: the next turn comes after a stop."""
        self._stop = self._last is not None

    def waited(self, turn: TalkerTurn) -> None:
        """`turn` went to the waiting talker, which did not judge it: its words join the next
        run (the module's docstring)."""
        self._open = [*self._open, BrainRun(turn_id=turn.turn_id, words=turn.words, waited=True)]

    def judged(self) -> None:
        """The waiting talker answered a turn with no tool: the turns it did not judge since the
        last run join none."""
        while self._open and self._open[-1].waited:
            self._open.pop()


def _command_after(turn: TalkerTurn, turn_id: TurnId) -> bool:
    """Whether a turn taken as a command with no reply, not the session's replay, lies after
    `turn_id`, before `turn`."""
    return any(
        t.fate == "command" and t.reply_id is None and t.turn_id > turn_id
        for t in turn.conversation.turns
    )
