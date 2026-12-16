"""One run of a team's agent as the call's talker for a brain holds it (agent/team_talker.py):
the run's task and the queue it fills, the speech its words are cut into clauses by, and what of
its words the caller has not heard yet (plan 016, D-158).

- **Where its task runs.** Under `while_waiting="lines"` (W2, D-150) in the reply's cancel scope,
  so whatever stops the reply cancels the run. Under `"talker"` the talker holds it, outside
  every scope, as voice/session/action_job.py holds a write: a reply stopped leaves it working,
  its queue filling, and it is cancelled only by the waiting talker's tools, a stop said alone or
  the client's Stop, its silence past the brain's `timeout_s`, and the call's end (`dropped`).
- **Its words, never lost** (talker mode). The speech belongs to the run, so a clause half
  written when a reply stops is finished by the next reader. Each clause of theirs a reader makes
  is `produced`, and marked `yielded` as it goes to the session; an item taken from the queue but
  not read is put back (`front`). When the session says which clauses of the last reply did not
  play to their end (`TeamTalker.unplayed`), `handed_back` keeps those of their words, and those
  never given, first in line for the next reader (`kept`), unless their run had ended and the
  caller heard part of its answer: that is a barge-in over their answer, and the rest is dropped,
  as in W2.
- **An addition once it has ended.** The new run starts at once, and the ended one stays
  `before` it while its words are owed: read first, handed back first (plan 016's review).
- **What it tells the board** (agent/waiting_talker.py): the words their agent works on
  (`request`, the turn's and the earlier turns' it joins), when they were asked, the team's last
  status line (`status`, from a keep-alive), and whether the run has ended (`done`).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from typing import Final

from t2_agentic_voice.actions.runner import within
from t2_agentic_voice.agent.events import SpokenClause
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.agent.team_turns import BrainRun
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.domain.ports.brain import BrainEvent, BrainProgress, CallBrain, TeamTurn

_log = get_logger(__name__)

# How long a cancelled run is awaited, at most, on the call's clock: a reply's scope's own wait.
CANCEL_WAIT_S: Final = 0.1


@dataclass(frozen=True)
class Ended:
    """The brain's run ended: whole, or with its `failure`."""

    failure: Exception | None = None


type Item = BrainEvent | Ended


@dataclass(kw_only=True, eq=False)
class HeldRun:
    """One run of their agent (the module's docstring): its record in the turn chain (`run`),
    the words it works on (`request`) and when they were asked (`asked_at`), and its `speech`."""

    run: BrainRun
    request: str
    asked_at: float
    speech: TeamSpeech
    queue: asyncio.Queue[Item] = field(default_factory=asyncio.Queue)
    task: asyncio.Task[None] | None = None
    status: str | None = None
    last_at: float = 0.0
    done: bool = False
    read_end: bool = False
    first_words: bool = False
    front: Item | None = None
    before: HeldRun | None = None
    kept: list[SpokenClause] = field(default_factory=list)
    produced: list[SpokenClause] = field(default_factory=list)
    yielded: set[int] = field(default_factory=set)

    @property
    def pending(self) -> bool:
        """Whether the caller is still owed words of it: it has not ended for its reader, or
        words of it wait (`kept`), or of the run `before` it."""
        owed_before = self.before is not None and self.before.pending
        return not self.read_end or bool(self.kept) or owed_before

    async def next_item(self) -> Item:
        """The next item to read: one put back first, else the queue's next."""
        if self.front is not None:
            item, self.front = self.front, None
            return item
        return await self.queue.get()

    def taken(self, clauses: Sequence[SpokenClause]) -> list[SpokenClause]:
        """`clauses`, made from an item just read, are this reader's; they, to say."""
        self.produced += clauses
        return list(clauses)

    def given(self, clause: SpokenClause) -> SpokenClause:
        """`clause` goes to the session now."""
        self.yielded.add(id(clause))
        return clause

    def reading(self) -> list[SpokenClause]:
        """A new reader starts: the words kept are its first, the last reader's marks gone."""
        first, self.kept = self.kept, []
        self.produced, self.yielded = list(first), set()
        return first

    def handed_back(self, unplayed: Sequence[SpokenClause], cut: SpokenClause | None) -> bool:
        """The session's word on the last reply that read it (the module's docstring):
        `unplayed`, its clauses that did not play to their end, `cut` the one cut as it played;
        whether words of it, or of the run before it, are still owed (not when the rest is
        dropped)."""
        if self.before is not None and not self.before.handed_back(unplayed, cut):
            self.before = None
        gone = {id(clause) for clause in unplayed}
        theirs = self.produced
        kept = [c for c in theirs if id(c) not in self.yielded or id(c) in gone]
        heard = any(id(c) in self.yielded and id(c) not in gone for c in theirs)
        heard = heard or (cut is not None and any(c is cut for c in theirs))
        self.produced, self.yielded = [], set()
        if self.read_end and heard:  # a barge-in over their answer: the rest is dropped (W2)
            self.kept = []
            return self.pending
        self.kept = [*kept, *self.kept]
        return self.pending


async def run_into(
    brain: CallBrain, turn: TeamTurn, put: Callable[[BrainEvent], None]
) -> Exception | None:
    """The brain's run over `turn`, each event `put` as it comes; its failure, if any (their
    agent's, raised by the reply). A cancel closes its stream here and is raised."""
    events: AsyncIterator[BrainEvent] | None = None
    try:
        events = brain.run(turn)
        async for event in events:
            put(event)
    except Exception as error:
        return error
    finally:
        close = getattr(events, "aclose", None)  # an async generator's, as a run's is
        if close is not None:
            await close()
    return None


def put_event(held: HeldRun, clock: Clock) -> Callable[[BrainEvent], None]:
    """What puts each of the brain's events on `held`'s queue, its time and its team's status
    line kept for the board."""

    def put(event: BrainEvent) -> None:
        held.last_at = clock.now()
        if isinstance(event, BrainProgress) and event.line:
            held.status = event.line
        held.queue.put_nowait(event)

    return put


def in_line(held: HeldRun) -> list[HeldRun]:
    """The ended runs before `held` whose words are still owed, oldest first, then `held`."""
    runs = [held]
    while (before := runs[0].before) is not None:
        runs.insert(0, before)
    return [run for run in runs[:-1] if run.pending] + [held]


def cancelled(held: HeldRun) -> asyncio.Task[None] | None:
    """`held`'s run cancelled, its words gone with it; its task, while it closes."""
    held.kept, held.front = [], None
    task = held.task
    if task is None or task.done():
        return None
    task.cancel()
    return task


async def ended(task: asyncio.Task[None] | None, clock: Clock) -> None:
    """A cancelled run's `task` awaited at most `CANCEL_WAIT_S` on `clock`."""
    if task is not None:
        await within(task, CANCEL_WAIT_S, clock)


async def dropped(held: HeldRun, clock: Clock) -> None:
    """`held`'s run cancelled, awaited at most `CANCEL_WAIT_S` on `clock`; its words go with
    it."""
    await ended(cancelled(held), clock)
