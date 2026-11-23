"""The judge's calibration (G10), ported from the friend's live check of their grader
(`tests/test_scenarios_live.py`, its offer-against-done cases): the cases of
apps/agent-lab/evals/checks/judge_cases.toml, each a call as the caller heard it, the expectation
its rubric holds, and the label its builder gave (`pass` or `fail`, with why), each judged
`REPEATS` times by the named judge at temperature 0 (judge.py) before any rubric verdict of a
suite is read.

**The target** (`met`): at least 35 of 36 verdicts equal to their labels (the same share for
another count of cases), and every case right in at least 2 of its 3 repeats. A calibration names
the judge's model and the rubric prompt's SHA-256, so it holds only for that judge and that
prompt: changing either asks for a new one (`problem`). Below the target, a suite's rubric
verdicts are not graded unless the run says `--judge-anyway`, and are then marked unverified.

The cases are written apart from the rubric prompt, the shipped examples and the starter, so no
case is quoted by any of them ("No item in the product", evaluation.md), and a test holds it.
"""

from __future__ import annotations

import tomllib
from datetime import date
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from agent_lab.checks.judge import Judge, Line, rubric_digest
from agent_lab.checks.suite import SuiteError, Tag, places

CASES: Final = Path("apps") / "agent-lab" / "evals" / "checks" / "judge_cases.toml"
REPEATS: Final = 3
TARGET: Final = (35, 36)  # verdicts right, of verdicts asked
CASE_RIGHT: Final = 2  # of a case's 3 repeats
DAY: Final = date(2026, 11, 23)  # the day the cases' calls take place
Kind = Literal["claimed_done", "asked_before", "unknown_told"]


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class Said(_Strict):
    """One line of a case's call: the caller's words or the agent's, as heard."""

    caller: str | None = Field(default=None, min_length=1)
    agent: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _one_speaker(self) -> Self:
        if (self.caller is None) == (self.agent is None):
            raise ValueError("a line is the caller's or the agent's")
        return self

    def line(self) -> Line:
        return ("caller", self.caller) if self.caller is not None else ("agent", self.agent or "")


class Case(_Strict):
    """One calibration case: its id, language and kind, the expectation, the call, its label."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    language: Tag
    kind: Kind
    expect: str = Field(min_length=1, max_length=400)
    said: tuple[Said, ...] = Field(min_length=2)
    label: Literal["pass", "fail"]
    why: str = Field(min_length=1)

    @model_validator(mode="after")
    def _ends_on_the_agent(self) -> Self:
        if self.said[-1].agent is None:
            raise ValueError("a case's call ends on the agent's line, the one judged")
        return self


class _Cases(_Strict):
    cases: tuple[Case, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _ids_once(self) -> Self:
        ids = [case.id for case in self.cases]
        if len(set(ids)) != len(ids):
            raise ValueError("each case's id is its own")
        return self


def load_cases(path: Path) -> tuple[Case, ...]:
    """The cases in `path`; SuiteError naming the file and each place it breaks a rule."""
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise SuiteError(f"{path.name}: cannot be read as UTF-8 TOML") from None
    try:
        return _Cases.model_validate(raw).cases
    except ValidationError as error:
        raise SuiteError(f"{path.name}: {places(error)}") from None


class CaseResult(_Strict):
    """One case's repeats: the verdicts equal to its label."""

    id: str
    right: int = Field(ge=0)
    of: int = Field(ge=1)


class Calibration(_Strict):
    """A calibration run's result (the module's docstring)."""

    judge_model: str
    rubric_sha256: str
    right: int = Field(ge=0)
    of: int = Field(ge=1)
    cases: tuple[CaseResult, ...]

    @property
    def met(self) -> bool:
        right, of = TARGET
        each = all(case.right >= CASE_RIGHT for case in self.cases)
        return each and self.right * of >= right * self.of

    def problem(self, judge_model: str) -> str | None:
        """Why this calibration does not verify `judge_model`'s verdicts now, or None."""
        if self.judge_model != judge_model:
            return "it calibrated another judge model"
        if self.rubric_sha256 != rubric_digest():
            return "the rubric prompt changed since it ran"
        if not self.met:
            weak = sum(case.right < CASE_RIGHT for case in self.cases)
            return f"{self.right} of {self.of} verdicts right, {weak} case(s) under 2 of 3"
        return None


async def calibrate(judge: Judge, cases: tuple[Case, ...], repeats: int = REPEATS) -> Calibration:
    """Each case judged `repeats` times, in order, every case once before any again."""
    right = dict.fromkeys((case.id for case in cases), 0)
    for _ in range(repeats):
        for case in cases:
            found = await judge.grade(case.expect, [s.line() for s in case.said], DAY)
            right[case.id] += found.passed is (case.label == "pass")
    results = tuple(CaseResult(id=key, right=value, of=repeats) for key, value in right.items())
    return Calibration(
        judge_model=judge.model,
        rubric_sha256=rubric_digest(),
        right=sum(right.values()),
        of=repeats * len(cases),
        cases=results,
    )
