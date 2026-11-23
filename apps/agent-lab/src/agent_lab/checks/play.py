"""One play of a scenario (suite.py) as one call held in text, through the library's `TextCall`
(the `evals` facade) alone, and a suite's plays in order (`play_suite`), ported from the friend's
`run_scenario` and `run_file` in `src/voice_agent/scenarios.py`.

**Saying the turns.** Each turn first moves the call's clock on `advance_s` (`TextCall.advance`),
then is said as it says: once the agent is silent, over its reply (`during="agent_speaking"`), or
while a tool of a reply runs (`at="tool_running"`). On the system clock `TextCall.user` returns
only once its reply is written, so the turn before one said at a tool is said as a task, as the
flight app's run says it. After the last turn the call moves on, `STEP_S` at a time, until its
reply is no longer pending, within `SETTLE_S` of the call's clock. A wait given up on, or the
talker's AssertionError (a fake model's script that ran out), leaves the play `stuck`, a
provider's failure `provider`; what the turns said before did is still read.

**What a turn did** is read once the call settled (record.py's `TurnRecord`): what the caller
heard (`TextTurn.heard`), its tool calls, the clauses the guard blocked, and the failure notices
heard, the agent's own error and cut-off lines in each of its languages, compared in the scorers'
form (expect.py's `form`). The checks in code run on the record (expect.py), then the judge on
each rubric (judge.py): a play is data first, so its record is the same on every run of the same
script on the virtual clock (G9).

`play_suite` plays every scenario once, then again, until each has the suite's repeats, and
stops before the next play once `stopped` says so (the run's cap or day), the play it stopped in
dropped, since it did not run whole.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final, Literal

from t2_agentic_voice import ProviderError, VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import TextCall, TextTurn
from t2_agentic_voice.ports import ChatModel

from agent_lab.checks.expect import call_failures, form, turn_failures
from agent_lab.checks.judge import Judge, graded
from agent_lab.checks.record import PlayRecord, Stuck, TurnRecord
from agent_lab.checks.suite import Scenario, Suite, Turn

STEP_S: Final = 0.1  # how far the call moves on between two looks at it
SETTLE_S: Final = 60.0  # call seconds the last reply may take to end
ClockKind = Literal["virtual", "system"]
NOTICES: Final = ("error", "cut_off")  # the failure notices a check listens for


def notices_of(agent: VoiceAgent) -> frozenset[str]:
    """The agent's failure notices in every language, in the scorers' form."""
    return frozenset(
        form(lang.notices[kind]).strip() for lang in agent.languages for kind in NOTICES
    )


async def _say(call: TextCall, turn: Turn) -> TextTurn:
    return await call.user(turn.says, during=turn.during, at=turn.at)


async def _settle(call: TextCall, said: Sequence[TextTurn]) -> None:
    for _ in range(round(SETTLE_S / STEP_S)):
        if not said or said[-1].fate != "pending":
            return
        await call.advance(STEP_S)
    raise TimeoutError("the last turn's reply never ended")


async def _said_all(
    call: TextCall, turns: Sequence[Turn], said: list[TextTurn], clock: ClockKind
) -> None:
    """Each of `turns` said when it says, kept in `said` as it is (the module's docstring)."""
    answering: asyncio.Task[TextTurn] | None = None
    try:
        for n, turn in enumerate(turns):
            if turn.advance_s:
                await call.advance(turn.advance_s)
            following = turns[n + 1] if n + 1 < len(turns) else None
            if clock == "system" and following is not None and following.at == "tool_running":
                answering = asyncio.create_task(_say(call, turn))
                continue
            now = await _say(call, turn)
            if answering is not None:
                said.append(await answering)
                answering = None
            said.append(now)
        await _settle(call, said)
    finally:
        if answering is not None:  # the turn before one that stuck, kept when it was said
            answering.cancel()
            (before,) = await asyncio.gather(answering, return_exceptions=True)
            if isinstance(before, TextTurn):
                said.append(before)


def _record(turn: TextTurn, says: str, notices: frozenset[str]) -> TurnRecord:
    heard = turn.heard()
    return TurnRecord(
        says=says,
        fate=turn.fate,
        heard=heard,
        tools=turn.tool_calls,
        blocked=len(turn.blocked),
        notices=sum(form(clause.text).strip() in notices for clause in heard),
        first_clause_s=turn.first_clause_s,
        model_requests=turn.model_requests,
    )


async def play(
    scenario: Scenario,
    agent: VoiceAgent,
    *,
    llm: ChatModel,
    settings: VoiceSettings,
    repeat: int = 1,
    clock: ClockKind = "system",
    today: date | None = None,
) -> PlayRecord:
    """One play of `scenario` on `agent` and `llm` (the module's docstring), not yet checked."""
    notices = notices_of(agent)
    said: list[TextTurn] = []
    failure: Stuck | None = None
    turns: tuple[TurnRecord, ...] = ()
    violations: tuple[str, ...] = ()
    try:
        async with TextCall(
            agent, llm=llm, settings=settings, language=scenario.language, clock=clock, today=today
        ) as call:
            try:
                await _said_all(call, scenario.turns, said, clock)
            except (AssertionError, TimeoutError):  # a wait given up on, or the talker's
                failure = "stuck"
            except ProviderError:
                failure = "provider"
            pairs = zip(said, scenario.turns, strict=False)  # said in the scenario's order
            turns = tuple(_record(t, turn.says, notices) for t, turn in pairs)
            violations = call.violations
    except AssertionError:  # the talker's, raised as the call ends
        failure = failure or "stuck"
    return PlayRecord(
        scenario=scenario.id, repeat=repeat, turns=turns, violations=violations, failure=failure
    )


def checked(record: PlayRecord, scenario: Scenario) -> PlayRecord:
    """`record` with the checks in code that failed, each naming its turn (from 1)."""
    found = [
        f"turn {n}: {failure}"
        for n, (turn, done) in enumerate(zip(scenario.turns, record.turns, strict=False), start=1)
        for failure in turn_failures(turn.expect, done)
    ]
    if record.failure is None:
        found += [f"the call: {f}" for f in call_failures(scenario.expect, record.turns)]
    return record.model_copy(update={"failures": tuple(found)})


@dataclass(frozen=True)
class SuitePlay:
    """How a suite's plays run: the talker's model, the call's settings and clock, the judge
    (None when no rubric is asked), whether its verdicts are verified, and what says the run
    must stop (the paced model's cap or day)."""

    llm: ChatModel
    settings: VoiceSettings
    clock: ClockKind = "system"
    judge: Judge | None = None
    verified: bool = False
    stopped: Callable[[], bool] = lambda: False


async def play_suite(
    suite: Suite,
    agent: VoiceAgent,
    how: SuitePlay,
    done: Callable[[PlayRecord], None] = lambda record: None,
) -> tuple[PlayRecord, ...]:
    """Every scenario of `suite` played its repeats (the module's docstring), each record
    checked, graded and handed to `done` as it finishes."""
    records: list[PlayRecord] = []
    for repeat in range(1, suite.repeats + 1):
        for scenario in suite.scenarios:
            record = await play(
                scenario,
                agent,
                llm=how.llm,
                settings=how.settings,
                repeat=repeat,
                clock=how.clock,
                today=suite.today,
            )
            if how.stopped():
                return tuple(records)
            record = checked(record, scenario)
            if how.judge is not None and scenario.rubrics():
                today = suite.today or date.today()
                record = await graded(
                    record, scenario, how.judge, verified=how.verified, today=today
                )
            if how.stopped():
                return tuple(records)
            records.append(record)
            done(record)
    return tuple(records)
