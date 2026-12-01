"""The restart's join rule (D-150) of one call's talker for a brain (agent/team_talker.py): which
earlier turns' words a turn's `TeamTurn` carries (`earlier`), and whether a stop came between
(`after_stop`).

- **From the talker's own records.** A turn whose brain run did not end, cancelled by the
  caller's new words (the session stops a reply in progress before it answers a newer turn), is
  kept; a chain of such turns joins, oldest first. A run that ended, its answer whole or its
  agent failed, ends the chain, its own turn and every one before it.
- **A stop breaks it.** A turn of the caller's taken as a command (a stop or a pause said alone,
  "hold on" as much as "stop", or a repeat request the session answered: none reaches the
  talker) that lies between the last run's turn and the new one in the call as heard
  (`TalkerTurn.conversation`), or the client's Stop since that turn (`stopped`: it records no
  turn), is a stop: nothing is joined, and the new turn says so (`after_stop`), whether or not
  the last run had ended, so a brain can close a question their agent still waits on.
- **Never by the turns' fates** `rolled_back` or `cut`: a waiting line that played makes a
  cancelled turn's fate `cut`, though their agent's run never ended.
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


def _command_after(turn: TalkerTurn, turn_id: TurnId) -> bool:
    """Whether a turn taken as a command lies after `turn_id`, before `turn`."""
    return any(t.fate == "command" and t.turn_id > turn_id for t in turn.conversation.turns)
