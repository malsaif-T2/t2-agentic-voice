"""What of a brain's reply the caller did not hear whole (plan 016, D-158): when a call with a
brain answers a new turn, the session tells its talker which clauses of its last reply did not
play to their end (agent/team_talker.py's `unplayed`), so their agent's words among them are
said by its next reply, never lost.

A clause the talker gave counts as heard whole only when every part of it the voice was asked
for (`Talk.asked`, by talker_play.py) played whole in the heard history (history.py); a clause
kept behind a newer turn and never asked for, one dropped before it was asked, and one cut as it
played (`cut`, the first so) did not. The session knows which clause played; the talker does
not.
"""

from __future__ import annotations

from t2_agentic_voice.agent.talker import SpokenClause
from t2_agentic_voice.voice.session.history import HeardHistory, HeardReply
from t2_agentic_voice.voice.session.talker_play import Talk


def unplayed_of(
    talk: Talk, history: HeardHistory
) -> tuple[tuple[SpokenClause, ...], SpokenClause | None]:
    """The clauses of `talk` that did not play to their end, in order, and the one cut as it
    played, if any (the module's docstring)."""
    heard: HeardReply | None = None
    if talk.reply is not None:
        try:
            heard = history.reply(talk.reply.reply_id)
        except KeyError:  # nothing of it was asked for
            heard = None
    unplayed: list[SpokenClause] = []
    cut: SpokenClause | None = None
    for clause in talk.spoken:
        indexes = talk.asked.get(id(clause), ())
        fates = [
            heard.clauses[index].fate
            for index in indexes
            if heard is not None and index < len(heard.clauses)
        ]
        if fates and len(fates) == len(indexes) and all(fate == "played" for fate in fates):
            continue
        unplayed.append(clause)
        if cut is None and "cut" in fates:
            cut = clause
    return tuple(unplayed), cut
