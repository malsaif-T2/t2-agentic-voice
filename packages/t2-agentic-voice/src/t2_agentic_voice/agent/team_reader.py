"""The reader of a team's agent's run (agent/team_talker.py, D-150, D-153, D-158): one reply's
reading of one run (agent/team_runs.py), what it says while it waits and what of their words it
says, as the talker's module docstring tells.

- **Owed words first.** Their words a stopped reply left unheard (`HeldRun.kept`) are said before
  anything new of the run, each clause again whole.
- **Each item as it comes.** A piece of their answer, a line or a pause is cut into clauses by the
  run's own speech and said; a keep-alive's status line waits for a waiting slot; the run's end
  ends the reading (`read_end`), its failure raised. Each clause made is the run's `produced`, and
  marked as it goes to the session (`given`), so a reply stopped loses none of it.
- **Waiting lines** (agent/team_waits.py): the working line only in a reply that has not had the
  waiting talker's words (`after`), the still lines in every one; the brain's silence counted from
  its last event (`HeldRun.last_at`), so the waiting talker's reply does not lengthen it. Past
  `timeout_s` the reading raises `RunStalled`, which the talker ends and tells.
- **Their first words** give `ModelReplied`, and the reading `ModelRequested`, only in a reply that
  started their run (`fresh`): a reading after the waiting talker's reply counts no new `brain`
  request.
- **Its end.** An item taken and not read is put back for the next reader; under "lines" the run is
  cancelled with the reader, under "talker" it is kept (`brain_run_kept`).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

from t2_agentic_voice.actions.runner import within
from t2_agentic_voice.agent.events import (
    ModelReplied,
    ModelRequested,
    ReplyDone,
    SpokenClause,
    TalkerEvent,
)
from t2_agentic_voice.agent.team_runs import Ended, HeldRun, Item
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.agent.team_waits import (
    BRAIN,
    NEVER,
    THEIR_TIME_S,
    WORKING_AFTER_S,
    Slots,
    Statuses,
    Waits,
)
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import BrainEvent, BrainLine, BrainProgress, BrainText

_log = get_logger(__name__)


class RunStalled(Exception):  # noqa: N818  # a signal to the talker, which raises the error
    """The brain gave nothing for its `timeout_s` while a reply read its run."""


@dataclass(frozen=True, kw_only=True)
class Reading:
    """What one reply reads a run with: the call's `clock` and id, the brain's `timeout_s`,
    whether the run outlives the reader (`holds`, under "talker"), the line for a pause the brain
    cannot say, and the speech our own status lines are said in (`lines`, in the reply's
    language)."""

    clock: Clock
    timeout_s: float
    call_id: str
    holds: bool
    cannot_say: str
    lines: TeamSpeech


async def read(
    reading: Reading,
    turn: TalkerTurn,
    held: HeldRun,
    *,
    fresh: bool,
    after: bool,
    last: bool,
) -> AsyncIterator[TalkerEvent]:
    """Read `held`'s run for the reply to `turn` (the module's docstring); `last`, the reply
    ends with it (`ReplyDone`)."""
    clock, speech, now = reading.clock, held.speech, reading.clock.now()
    spoken = turn.spoken_at  # unknown: given now, the session times it
    working_at = now if spoken is None else max(spoken + WORKING_AFTER_S, now + THEIR_TIME_S)
    waits = Waits(
        clock, reading.timeout_s, working_at=NEVER if after else working_at, heard_at=held.last_at
    )
    slots = Slots(waits, Statuses(), reading.lines, reading.lines.language)
    if fresh:
        yield ModelRequested(model=BRAIN)
    for clause in held.reading():  # their words owed, first
        yield held.given(clause)
        waits.said()
    got: asyncio.Future[Item] | None = None
    try:
        while not held.read_end:  # once its end was read, only the words owed are left
            got = got or asyncio.ensure_future(held.next_item())
            if not got.done():
                await within(got, waits.left(), clock)
            if not got.done():
                if waits.stalled():
                    raise RunStalled
                for event in slots.due(speech.language):
                    yield event
                continue
            item, got = got.result(), None
            waits.heard()
            if isinstance(item, Ended):
                held.read_end = True
                if item.failure is not None:
                    raise item.failure
                break
            if isinstance(item, BrainProgress):
                slots.statuses.offer(item.line)
                continue
            if _theirs(item):
                slots.statuses.drop()
                if waits.theirs() and fresh:
                    yield ModelReplied(model=BRAIN, first_token_s=waits.first_words_s)
            for clause in held.taken(_said(speech, item, reading.cannot_say)):
                yield held.given(clause)
                waits.said()
        for clause in held.taken(speech.close()):
            yield held.given(clause)
        if fresh and waits.first_words_s is None:
            yield ModelReplied(model=BRAIN)
        if last:
            yield ReplyDone()
    finally:
        _let_go(reading, turn, held, got)


def _let_go(
    reading: Reading, turn: TalkerTurn, held: HeldRun, got: asyncio.Future[Item] | None
) -> None:
    """A reader of `held` ends (the module's docstring)."""
    if got is not None:
        if got.done() and not got.cancelled():
            held.front = got.result()  # taken, never read
        got.cancel()
    if not reading.holds:
        if held.task is not None:
            held.task.cancel()
    elif not held.read_end:
        _log.info("brain_run_kept", call_id=reading.call_id, turn_id=turn.turn_id)


def _theirs(event: BrainEvent) -> bool:
    """Whether `event` holds their agent's words: a piece with a letter or a digit, a line, or a
    pause; never a keep-alive."""
    if isinstance(event, BrainText):
        return any(char.isalnum() for char in event.text)
    return not isinstance(event, BrainProgress)


def _said(speech: TeamSpeech, event: BrainEvent, cannot_say: str) -> list[SpokenClause]:
    """The clauses `event` says: a piece of the answer's (and what is pending, when it ends a
    model call of theirs), or a line's or a pause's apart (`cannot_say` for one the brain cannot
    say)."""
    if isinstance(event, BrainText):
        said = speech.feed(event.text)
        return [*said, *speech.close()] if event.ends else said
    if isinstance(event, BrainLine):
        return speech.line(event.text)
    if isinstance(event, BrainProgress):
        return []  # a keep-alive says nothing
    return speech.line(event.line or cannot_say)
