"""The `interruptions` group: what the agent does when the caller speaks over its reply (the
design's 7.6; plan 005).

Under `two_step`, the default since the owner's ruling of 2026-11-06 (plan 005, "The owner's
decisions"), the agent's voice is lowered at once (`duck_level`), the overlap is transcribed in a
first window (`first_window_ms`) and then whole, and the session's rule decides from each
transcript whether to stop: the bounds below are the rule's (plan 005's "The starting rule").
Under `drop`, a turn that began over a reply is not answered (io.py's drop rule): the half-duplex
call plan 003 built, kept as it was (GP-18). The duck level is the prototype's (its
`web/voice.js`, line 174, `duck(level = 0.25)`, read 2026-11-03); the window is plan 002's run
W3; the other bounds are the prototype's (its D30) and the starting rule's, but `short_s`: 1.6 s
in both, it is 1.2 s since the rule's one revision (plan 005's amendment (10), after its runs O1
and O2).

`yes_over_read_back` (D-108, off by default) is what a yes said over an action's read-back does:
here because the read-back is a reply, and a yes over it is speech over a reply that the session
takes, under `two_step` only. `answer_yes_over_question` (D-116, off by default) is the same ruling
for any reply that ends with a question: a bare yes said over that question, which the agent's
voice goes on over, is answered once the reply ends. An agent with a brain needs no setting: its
question keeps any words the voice goes on over, whatever this one says (D-155).
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from t2_agentic_voice.core.settings.base import Group

# How speech over a reply is taken: not answered (`drop`), or ducked and judged (`two_step`).
InterruptionMode = Literal["drop", "two_step"]


class InterruptionSettings(Group):
    """Interruptions: how the caller's speech over the agent's reply is taken, and the bounds of
    the rule that decides whether it stops the agent."""

    mode: InterruptionMode = Field(
        default="two_step",
        description=(
            "How the caller's speech over the agent's reply is taken: two_step, the default by "
            "the owner's ruling (plan 005), lowers the agent's voice, transcribes the speech, "
            "and stops the agent only when the rule says so; drop keeps the half-duplex "
            "behaviour from before plan 005 (the turn is not answered, so the agent never "
            "answers its own voice)."
        ),
    )
    duck_level: float = Field(
        default=0.25,
        ge=0,
        le=1,
        allow_inf_nan=False,
        description=(
            "How loud the agent's reply plays while the caller speaks over it, until the speech "
            "is judged, from 0 (silent) to 1 (unchanged)."
        ),
    )
    first_window_ms: int = Field(
        default=750,
        gt=0,
        description=(
            "The first part of the speech over a reply sent to speech-to-text before the caller "
            "has finished, counted from 300 ms before the speech detector heard it begin."
        ),
    )
    min_words: int = Field(
        default=2,
        ge=1,
        description="The fewest words over a reply that stop the agent when none is a listed word.",
    )
    short_words: int = Field(
        default=2,
        ge=0,
        description=(
            "The most words a short output holds: at most this many, under short_s of speech, "
            "and none a stop, repeat or no word, the agent goes on (a listening sound misheard)."
        ),
    )
    short_s: float = Field(
        default=1.2,
        gt=0,
        allow_inf_nan=False,
        description=(
            "The speech a short output stays under, for the agent to go on; 1.2 by the rule's "
            "one revision (plan 005)."
        ),
    )
    own_words_s: float = Field(
        default=5.0,
        gt=0,
        allow_inf_nan=False,
        description=(
            "How far back the agent's own words count: speech over a reply whose words are "
            "those of the clauses played this long before is its own voice, heard back."
        ),
    )
    yes_over_read_back: bool = Field(
        default=False,
        description=(
            "Whether a yes said over an action's read-back books once its summary has played "
            "whole, with no other words said after it (the closing question then cut), and a "
            "bare yes over the closing question books too, as khalas beside a yes or a send "
            "word does: the owner's 'Any yes books' (D-108). Off: a yes over the summary counts "
            "for nothing, and over the closing question a yes needs a send word."
        ),
    )
    answer_yes_over_question: bool = Field(
        default=False,
        description=(
            "Whether a yes said over the question that ends any reply of the agent's (a yes or "
            "a send word among only yes words, send words and fillers, never the agent's own "
            "words heard back, begun once every clause before the question played, or in the "
            "0.3 s after the reply ended), which the agent's voice goes on over, is answered as "
            "the caller's next turn once the reply's tail and the speech detector's lag have "
            "passed, never when the reply was stopped or other words were said after it: the "
            "owner's 'Any yes books' for agents with no read-back (D-116). An action's "
            "read-back keeps its own rule (yes_over_read_back). Off: such a yes is not answered. "
            "An agent with a brain (a team's own agent) is not ruled by this: its question keeps "
            "any of the caller's own words the voice goes on over, not only a yes, on or off "
            "(D-155)."
        ),
    )
