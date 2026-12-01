"""The restart's join rule (D-150) of one call's talker for a brain (agent/team_talker.py): which
earlier turns' words a turn's `TeamTurn` carries (`earlier`), and whether a stop said alone came
between (`after_stop`).

- **From the talker's own records.** A turn whose brain run did not end, cancelled by the
  caller's new words (the session stops a reply in progress before it answers a newer turn), is
  kept; a chain of such turns joins, oldest first. A run that ended, its answer whole or its
  agent failed, ends the chain, its own turn and every one before it.
- **A stop said alone breaks it.** When a turn of the caller's taken as a command (a stop said
  alone, which never reaches the talker) lies between the chain's newest turn and the new one in
  the call as heard (`TalkerTurn.conversation`), nothing is joined, and the new turn says so.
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
    """One call's runs whose end has not come (the module's docstring), oldest first."""

    def __init__(self) -> None:
        self._open: list[BrainRun] = []

    def start(self, turn: TalkerTurn) -> tuple[BrainRun, tuple[str, ...], bool]:
        """The run for `turn`, now kept as not ended; the words of the earlier turns it joins,
        oldest first; and whether a stop said alone came between (then none are joined)."""
        chain = self._open
        stopped = bool(chain) and _stop_after(turn, chain[-1].turn_id)
        run = BrainRun(turn_id=turn.turn_id, words=turn.words)
        self._open = [run] if stopped else [*chain, run]
        return run, () if stopped else tuple(each.words for each in chain), stopped

    def ended(self, run: BrainRun) -> None:
        """`run` ended: the chain up to it ends with it."""
        self._open = [each for each in self._open if each.turn_id > run.turn_id]


def _stop_after(turn: TalkerTurn, turn_id: TurnId) -> bool:
    """Whether a turn taken as a command lies after `turn_id`, before `turn`."""
    return any(t.fate == "command" and t.turn_id > turn_id for t in turn.conversation.turns)
