"""What one play of a scenario did, as the records a run keeps (one JSON line each): each turn's
words, what the caller heard of its reply (the library's `HeardClause`s), its tool calls (the
library's `TextToolCall`s), the clauses the output guard blocked and the failure notices heard;
the call's guard checks that failed (`TextCall.violations`); why the play could not go on; the
checks in code that failed (expect.py) and the judge's verdicts (judge.py); and, for a play whose
agent's writes are watched (the write replay: replay.py), what its write tools did
(`WritesSeen`), left out of a record that has none. Frozen and strict, so the records of two runs
compare equal exactly when they are the same (G9's offline count).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from t2_agentic_voice.evals import HeardClause, TextToolCall

# Why a play could not go on: a wait given up on, or the provider's failure.
Stuck = Literal["stuck", "provider"]


class _Data(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TurnRecord(_Data):
    """One said turn: its words, its fate, what the caller heard of its reply, its tool calls,
    how many clauses the guard blocked and how many failure notices were heard, the time to
    its first clause on the call's clock and the model requests it sent."""

    says: str
    fate: str
    heard: tuple[HeardClause, ...] = ()
    tools: tuple[TextToolCall, ...] = ()
    blocked: int = Field(default=0, ge=0)
    notices: int = Field(default=0, ge=0)
    first_clause_s: float | None = None
    model_requests: int = Field(default=0, ge=0)

    def heard_text(self) -> str:
        """What the caller heard of the reply, its clauses joined."""
        return " ".join(clause.text for clause in self.heard)

    def own(self) -> tuple[HeardClause, ...]:
        """The heard clauses of the talker's own words: no fixed phrase, none of the runtime's
        lines."""
        return tuple(c for c in self.heard if not (c.phrase or c.template))


class Verdict(_Data):
    """The judge's verdict on one rubric: the turn it judged (from 1; None for the call's
    last reply), whether the reply does what the rubric says (None: the judge gave no
    verdict), the judge's few words why, and whether the judge was calibrated (`verified`)."""

    turn: int | None
    rubric: str
    passed: bool | None
    why: str = ""
    verified: bool


class WritesSeen(_Data):
    """What a play's write tools did, read from its call's events (replay.py): the agent's
    write tools by name, the rail's refusals (writes.py's line (a)), the provider's rejections
    of its requests (each one, D-132's resent request's among them, and those the call still
    failed on after it), and the notes the demo server held once the play ended."""

    tools: tuple[str, ...]
    refused: int = Field(default=0, ge=0)
    rejected: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)
    notes: tuple[str, ...] = ()


def _none(value: object) -> bool:
    return value is None


class PlayRecord(_Data):
    """One play of one scenario, its `repeat` from 1 (the module's docstring)."""

    scenario: str
    repeat: int = Field(ge=1)
    turns: tuple[TurnRecord, ...]
    violations: tuple[str, ...] = ()
    failure: Stuck | None = None
    failures: tuple[str, ...] = ()
    verdicts: tuple[Verdict, ...] = ()
    writes: WritesSeen | None = Field(default=None, exclude_if=_none)

    @property
    def passed(self) -> bool:
        """It ran to its end, no check in code failed, no guard check failed, and each rubric
        passed."""
        judged = all(verdict.passed for verdict in self.verdicts)
        return self.failure is None and not self.failures and not self.violations and judged
