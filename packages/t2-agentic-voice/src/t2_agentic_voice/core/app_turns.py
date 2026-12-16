"""The turns an app starts (plan 020): where a turn came from (`TurnSource`), and how one the app
started ended (`AppTurnEnd`), as `LiveCall.speak_up` and `LiveCall.typed` (api/live_calls.py) tell
it. An app marks its news as told only on an end that says the caller heard it, so the end says
how much of the reply really played, never that a reply was written.
"""

from __future__ import annotations

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

# Where a turn came from: the caller's `speech`; words `typed` into the call, the caller's too;
# or the `app`, which had the talker speak up, so no one said anything.
TurnSource = Literal["speech", "typed", "app"]
# The two an app starts.
AppTurnSource = Literal["typed", "app"]
# How a turn the app started ended (`AppTurnEnd`).
AppTurnHow = Literal["said", "silent", "cut", "dropped", "failed"]
# The most characters typed into a call at once (`LiveCall.typed`).
MOST_TYPED_CHARS: Final = 4000


class AppTurnEnd(BaseModel):
    """How a turn the app started ended, `how`:

    - `said`: the talker's reply played whole.
    - `cut`: it began to play and was stopped (the caller's words, the Stop button, the call's
      end); `played` says how much of it was heard.
    - `silent`: the talker had nothing to say.
    - `dropped`: nothing played: the caller spoke first (their own turn reads the same board), a
      stop came before the first sound, or the call was over.
    - `failed`: the model or the voice failed, or the output guard held a sentence back, with the
      error notice said or nothing. The caller may have heard the news before it, so `played` says
      whether it was told, as for a reply cut.

    `played` is the share of the reply the caller heard, 0 to 1, and 0 when there was none: the
    error notice is no part of it, and a sentence the guard held back counts as not heard. `text`
    is what they heard of it ("" for nothing), call content, never logged."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    how: AppTurnHow
    played: float = Field(default=0.0, ge=0, le=1, allow_inf_nan=False)
    text: str = Field(default="", repr=False)


# The end of a turn nothing came of: what every request to a call that is over gets.
DROPPED: Final = AppTurnEnd(how="dropped")
