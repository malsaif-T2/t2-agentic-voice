"""The restart's join rule (D-150) of one call's talker for a brain (agent/team_talker.py): which
earlier turns' words a turn's `TeamTurn` carries (`earlier`), and whether a stop said alone came
between (`after_stop`).

- **From the talker's own records.** A turn whose brain run did not end, cancelled by the
  caller's new words (the session stops a reply in progress before it answers a newer turn), is
  kept; a chain of such turns joins, oldest first. A run that ended, its answer whole or its
  agent failed, ends the chain, its own turn and every one before it.
- **A stop breaks it.** When a turn of the caller's taken as a command (a stop said alone, which
  never reaches the talker) lies between the chain's newest turn and the new one in the call as
  heard (`TalkerTurn.conversation`), or the client's Stop came since (`stopped`: it records no
  turn), nothing is joined, and the new turn says so.
- **A pause said alone does not.** A command whose words only ask the agent to pause ("hold on",
  lahza: domain/interruptions.py's `asks_pause`, read with every word the interruption rule
  reads in the call, `rule_words`) stops the run as a stop does, but the caller has not dropped
  what they asked: its words join the next turn's.
- **Never by the turns' fates** `rolled_back` or `cut`: a waiting line that played makes a
  cancelled turn's fate `cut`, though their agent's run never ended.
"""

from __future__ import annotations

from dataclasses import dataclass

from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.events import TurnId
from t2_agentic_voice.core.settings.words import WordSettings
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.interruptions import asks_pause
from t2_agentic_voice.domain.words import WORD_KINDS, Words


@dataclass(frozen=True)
class BrainRun:
    """One run of the brain: the turn it answers and that turn's heard words."""

    turn_id: TurnId
    words: str


class TurnChain:
    """One call's runs whose end has not come (the module's docstring), oldest first; `words`,
    the words a command is read by, to tell a pause from a stop (none: every command a stop)."""

    def __init__(self, words: Words | None = None) -> None:
        self._words = words or Words()
        self._open: list[BrainRun] = []
        self._stop = False

    def start(self, turn: TalkerTurn) -> tuple[BrainRun, tuple[str, ...], bool]:
        """The run for `turn`, now kept as not ended; the words of the earlier turns it joins,
        oldest first; and whether a stop came between (then none are joined)."""
        chain = self._open
        stopped = bool(chain) and (self._stop or self._stop_after(turn, chain[-1].turn_id))
        self._stop = False
        run = BrainRun(turn_id=turn.turn_id, words=turn.words)
        self._open = [run] if stopped else [*chain, run]
        return run, () if stopped else tuple(each.words for each in chain), stopped

    def ended(self, run: BrainRun) -> None:
        """`run` ended: the chain up to it ends with it."""
        self._open = [each for each in self._open if each.turn_id > run.turn_id]

    def stopped(self) -> None:
        """The client's Stop, a stop with no turn: the runs not ended are kept from the next."""
        self._stop = bool(self._open)

    def _stop_after(self, turn: TalkerTurn, turn_id: TurnId) -> bool:
        """Whether a turn taken as a command, not a pause alone, lies after `turn_id`, before
        `turn`."""
        return any(
            t.fate == "command"
            and t.turn_id > turn_id
            and not asks_pause(t.words, words=self._words)
            for t in turn.conversation.turns
        )


def rule_words(agent: VoiceAgent, added: WordSettings | None) -> Words:
    """Every word the interruption rule may read in a call of `agent`, in any of its languages:
    each one's preset lists, the agent's `phrases` and the `words` settings group's additions
    (`added`), as voice/session/overlap.py's `call_words` gives them for one, none twice."""
    lists: dict[str, list[str]] = {kind: [] for kind in WORD_KINDS}
    for language in agent.languages:
        code = language.primary
        for words in (language.words, agent.phrases.words(code)):
            for kind in WORD_KINDS:
                lists[kind] += getattr(words, kind)
        for kind in WORD_KINDS:
            lists[kind] += () if added is None else getattr(added, kind).get(code, ())
    return Words.model_validate(
        {kind: tuple(dict.fromkeys(found)) for kind, found in lists.items()}
    )
