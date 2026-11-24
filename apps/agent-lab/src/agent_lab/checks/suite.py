"""A suite of scenario checks (D-142), ported from the friend's `src/voice_agent/scenarios.py`
(its scenario file, scenario, turn and expectation models): one TOML file under
apps/agent-lab/evals/checks/, named by its own name, read with `tomllib` and parsed strictly, so
a key it does not know is an error naming its place.

**A suite** names its `agent`, an entry the run's agent source turns into the library's
`VoiceAgent` with its tools (agents.py); the `repeats` each scenario plays (3); the `today` its
calls are held on (unset: the clock's own day); and its `scenarios`, each an `id`, the `language`
its call is held in (one of the agent's), its `turns`, and what is expected of the call as a
whole (`expect`: the tool calls of every turn, the reply of the last).

**A turn** is the caller's words (`says`), said once the agent is silent, or over its reply as
it plays (`during = "agent_speaking"`), or while a tool of a reply runs (`at =
"tool_running"`): `TextCall`'s own names; or over the last clause of the reply before, its
question, once every clause before it played (`during = "closing_question"`, the flight app's
timing word: play.py); `advance_s` first moves the call's clock on that long
(`TextCall.advance`). A turn at a tool never directly follows another, so at most one turn waits
on its reply while the next is said. A turn may mark the caller's answer to a change the agent
asked about (`answer`): `yes` to exactly what was asked, `yes_but` with a change, or `no`, which
the write replay's counts read (write_counts.py).

**What a turn is expected to do** (`Expect`), each read from what the caller heard, never from
the written text (expect.py):
- `calls`, tools its reply called that answered, each with `with`, details its arguments hold:
  a value (text in any case, a table held key by key) or a table of operators, `starts_with`,
  `contains`, `matches` (a regular expression), `any_of` (a list) and `absent = true`, each of
  which must hold;
- `no_calls`, tools it never called (`"any"`: none at all); `cancelled`, tools a cut-in
  cancelled;
- `language`, the tag every clause of the talker's own was heard in; `contains` and
  `not_contains`, words heard or never heard, in any case; `max_sentences` and `max_words`;
- `blocked` and `notice` (a turn's alone): whether the output guard blocked a clause, and
  whether a failure notice (the agent's error or cut-off line) was heard; false unless set, so
  every turn is held to neither;
- `rubric`, what the judge, reading the call as the caller heard it, is to find the reply does.

Each unset check is not made, but `blocked` and `notice`.
"""

from __future__ import annotations

import re
import tomllib
from datetime import date
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError, model_validator

# The language tags a call is held in: the library's three presets (a copy, tied to the
# library's by tests/agent_lab/checks/test_suite.py).
Tag = Literal["ar-SA", "ar", "en"]
# The caller's answer to a change the agent asked about (the module's docstring).
Answer = Literal["yes", "yes_but", "no"]
OPERATORS: Final = frozenset({"starts_with", "contains", "matches", "any_of", "absent"})
ANY: Final = "any"  # `no_calls = ["any"]`: no tool at all
REPEATS: Final = 3
_ID: Final = r"^[a-z0-9][a-z0-9_]{0,63}$"
_TEXT: Final = 400  # the most characters of a line a suite writes


class SuiteError(ValueError):
    """A suite that cannot be read or breaks a rule: its file and the places, never a value."""


class _Strict(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", populate_by_name=True, hide_input_in_errors=True
    )


def _operators_hold(details: dict[str, JsonValue], at: str = "") -> None:
    """Each table of operators in `details` well formed, at any depth: `matches` a regular
    expression, `any_of` a list, `absent` true; ValueError naming the detail."""
    for key, value in details.items():
        name = f"{at}{key}"
        if not isinstance(value, dict):
            continue
        if not (value and value.keys() <= OPERATORS):
            _operators_hold(value, f"{name}.")
            continue
        if "matches" in value:
            try:
                re.compile(str(value["matches"]))
            except re.error:
                raise ValueError(f"{name}: matches is not a regular expression") from None
        if "any_of" in value and not isinstance(value["any_of"], list):
            raise ValueError(f"{name}: any_of is a list of values")
        if "absent" in value and (value["absent"] is not True or len(value) > 1):
            raise ValueError(f"{name}: absent is true, alone")


class CallExpect(_Strict):
    """A tool the reply is to call, and the details its arguments are to hold."""

    tool: str = Field(min_length=1, max_length=64)
    with_: dict[str, JsonValue] = Field(default_factory=dict, alias="with")

    @model_validator(mode="after")
    def _well_formed(self) -> Self:
        _operators_hold(self.with_)
        return self


class Expect(_Strict):
    """What a turn, or the call as a whole, is expected to do (the module's docstring)."""

    calls: tuple[CallExpect, ...] = ()
    no_calls: tuple[str, ...] = ()
    cancelled: tuple[str, ...] = ()
    language: Tag | None = None
    contains: tuple[str, ...] = ()
    not_contains: tuple[str, ...] = ()
    max_sentences: int | None = Field(default=None, ge=1)
    max_words: int | None = Field(default=None, ge=1)
    blocked: bool = False
    notice: bool = False
    rubric: str | None = Field(default=None, min_length=1, max_length=_TEXT)

    def of_the_reply(self) -> bool:
        """Whether it checks the reply heard, which nothing heard fails."""
        reply = (self.language, self.max_sentences, self.max_words, self.rubric)
        return bool(self.contains or self.not_contains or any(x is not None for x in reply))


class Turn(_Strict):
    """One of the caller's turns (the module's docstring)."""

    says: str = Field(min_length=1, max_length=_TEXT)
    during: Literal["agent_speaking", "closing_question"] | None = None
    at: Literal["tool_running"] | None = None
    answer: Answer | None = None
    advance_s: float = Field(default=0.0, ge=0, le=120, allow_inf_nan=False)
    expect: Expect = Expect()

    @model_validator(mode="after")
    def _one_moment(self) -> Self:
        if self.during is not None and self.at is not None:
            raise ValueError("a turn is said during the reply or at a tool, not both")
        return self


class Scenario(_Strict):
    """One scripted call: its id, language, turns, and what the call as a whole is to do."""

    id: str = Field(pattern=_ID)
    language: Tag
    turns: tuple[Turn, ...] = Field(min_length=1)
    expect: Expect = Expect()

    @model_validator(mode="after")
    def _held_per_turn(self) -> Self:
        if self.expect.blocked or self.expect.notice:
            raise ValueError("expect: blocked and notice are a turn's checks, set on the turn")
        return self

    @model_validator(mode="after")
    def _one_turn_at_a_tool_at_a_time(self) -> Self:
        for n in range(1, len(self.turns)):
            if self.turns[n].at is not None and self.turns[n - 1].at is not None:
                raise ValueError(f"turns.{n}: a turn said at a tool follows another said at one")
        return self

    def rubrics(self) -> int:
        """The judge's verdicts one play asks for."""
        return sum(e.rubric is not None for e in (*(t.expect for t in self.turns), self.expect))


class Suite(_Strict):
    """A suite of scenario checks (the module's docstring)."""

    agent: str = Field(min_length=1, max_length=200)
    repeats: int = Field(default=REPEATS, ge=1, le=10)
    today: date | None = None
    scenarios: tuple[Scenario, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _ids_once(self) -> Self:
        ids = [s.id for s in self.scenarios]
        if len(set(ids)) != len(ids):
            raise ValueError("each scenario's id is its own")
        return self

    def rubrics(self) -> int:
        """The judge's verdicts the suite asks for, over every repeat."""
        return self.repeats * sum(s.rubrics() for s in self.scenarios)


def load_suite(path: Path) -> Suite:
    """The suite in `path`, a TOML file; SuiteError naming the file and each place it breaks a
    rule, never a value."""
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise SuiteError(f"{path.name}: cannot be read as UTF-8 TOML") from None
    try:
        return Suite.model_validate(raw)
    except ValidationError as error:
        raise SuiteError(f"{path.name}: {places(error)}") from None


def places(error: ValidationError) -> str:
    """Each place `error` names and why, pydantic's message for it, the value never shown."""
    found = []
    for problem in error.errors(include_input=False, include_url=False):
        where = ".".join(str(part) for part in problem["loc"]) or "the file"
        found.append(f"{where}: {problem['msg'].removeprefix('Value error, ')}")
    return "; ".join(found)
