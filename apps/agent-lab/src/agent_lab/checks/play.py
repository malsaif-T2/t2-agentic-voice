"""One play of a scenario (suite.py) as one call held in text, through the library's `TextCall`
(the `evals` facade) alone, and a suite's plays in order (`play_suite`), ported from the friend's
`run_scenario` and `run_file` in `src/voice_agent/scenarios.py`.

**Saying the turns.** Each turn first moves the call's clock on `advance_s` (`TextCall.advance`),
then is said as it says: once the agent is silent, over its reply (`during="agent_speaking"`), or
while a tool of a reply runs (`at="tool_running"`). On the system clock `TextCall.user` returns
only once its reply is written, so the turn before one said at a tool is said as a task, as the
flight app's run says it. One said over the closing question (`during="closing_question"`) is
said as the flight app's lean play says it (its `lean_call.say`): the call moves on until the
reply before plays its last clause, every clause before it played, then the turn is said over
it and the call moves on until that reply ended and the turn was answered, or `HELD_S` passed (a
yes held there is answered once the reply's tail has passed, D-116); when that reply has ended by
then, or never came, the turn is said once the agent is silent. After the last turn the call
moves on, `STEP_S` at a time, until its reply is no longer pending, within `SETTLE_S` of the
call's clock. A wait given up on, or the talker's AssertionError (a fake model's script that ran
out), leaves the play `stuck`, a provider's failure `provider`; what the turns said before did is
still read.

**A play's hook** (`PlayHook`, the write replay's: replay.py) gives the model the call asks, is
told once the call has begun, before its first turn, and keeps the record once the call ended.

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
from typing import Final, Literal, Protocol

from t2_agentic_voice import ProviderError, VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import TextCall, TextTurn
from t2_agentic_voice.ports import ChatModel

from agent_lab.checks.expect import call_failures, form, turn_failures
from agent_lab.checks.judge import Judge, graded
from agent_lab.checks.record import PlayRecord, Stuck, TurnRecord
from agent_lab.checks.suite import Scenario, Suite, Turn

STEP_S: Final = 0.1  # how far the call moves on between two looks at it
SETTLE_S: Final = 60.0  # call seconds the last reply may take to end
HELD_S: Final = 2.0  # call seconds a yes held over a question may take to be answered
ClockKind = Literal["virtual", "system"]
NOTICES: Final = ("error", "cut_off")  # the failure notices a check listens for


def notices_of(agent: VoiceAgent) -> frozenset[str]:
    """The agent's failure notices in every language, in the scorers' form."""
    return frozenset(
        form(lang.notices[kind]).strip() for lang in agent.languages for kind in NOTICES
    )


class PlayHook(Protocol):
    """What a play does around its call (the module's docstring)."""

    def model(self, llm: ChatModel) -> ChatModel:
        """The model the play's call asks, given the run's."""
        ...

    async def began(self, call: TextCall) -> None:
        """The call has begun; its first turn is still to be said."""
        ...

    def ended(self, record: PlayRecord, call: TextCall) -> PlayRecord:
        """The record kept of the call that ended."""
        ...


async def _until(call: TextCall, ready: Callable[[], bool], limit_s: float = SETTLE_S) -> bool:
    """The call moved on, `STEP_S` at a time, until `ready`, at most `limit_s` call seconds."""
    for _ in range(round(limit_s / STEP_S)):
        if ready():
            return True
        await call.advance(STEP_S)
    return ready()


def _ended(before: TextTurn) -> bool:
    return all(clause.fate != "unplayed" for clause in before.clauses)


async def _over_question(call: TextCall, turn: Turn, before: TextTurn | None) -> TextTurn:
    """`turn` said over the closing question of `before`'s reply (the module's docstring)."""

    def at_question() -> bool:
        clauses = () if before is None else before.clauses
        return bool(clauses) and all(clause.fate == "played" for clause in clauses[:-1])

    if before is None or not await _until(call, at_question) or _ended(before):
        return await call.user(turn.says)  # said once the agent is silent
    said = await call.user(turn.says, during="agent_speaking")
    await _until(call, lambda: _ended(before))
    await _until(call, lambda: said.fate != "went_on", HELD_S)
    return said


async def _say(call: TextCall, turn: Turn, before: TextTurn | None = None) -> TextTurn:
    if turn.during == "closing_question":
        return await _over_question(call, turn, before)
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
            now = await _say(call, turn, said[-1] if said else None)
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
    hook: PlayHook | None = None,
) -> PlayRecord:
    """One play of `scenario` on `agent` and `llm` (the module's docstring), not yet checked."""
    notices = notices_of(agent)
    said: list[TextTurn] = []
    failure: Stuck | None = None
    turns: tuple[TurnRecord, ...] = ()
    violations: tuple[str, ...] = ()
    asks = llm if hook is None else hook.model(llm)
    made = TextCall(
        agent, llm=asks, settings=settings, language=scenario.language, clock=clock, today=today
    )
    began = False
    try:
        async with made as call:
            if hook is not None:
                await hook.began(call)
                began = True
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
    record = PlayRecord(
        scenario=scenario.id, repeat=repeat, turns=turns, violations=violations, failure=failure
    )
    return hook.ended(record, made) if hook is not None and began else record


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
    (None when no rubric is asked), whether its verdicts are verified, what says the run must
    stop (the paced model's cap or day), and each play's hook (None: none)."""

    llm: ChatModel
    settings: VoiceSettings
    clock: ClockKind = "system"
    judge: Judge | None = None
    verified: bool = False
    stopped: Callable[[], bool] = lambda: False
    hook: PlayHook | None = None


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
                hook=how.hook,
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
