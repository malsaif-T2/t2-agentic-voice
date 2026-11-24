"""The rail a write tool runs behind (D-142; the owner's ruling 4, "Writes, model judges yes"), and
what each call keeps of its writes. The rail is the flight agent's booking check (D-113, as the
owner loosened it on 2026-11-18), read from the same events in the same way, its `Said`, `Heard`,
`cut_by` and `spoke_over` copied from apps/flight-voice-agent/src/flight_voice/lean/
booking_check.py, since an app imports no other app.

A write tool passes the rail in a call (`Rail.passed`) when, among the call's events since that
tool was last refused in it:
- a reply of the agent's to a turn of the caller's ended (never the greeting or a spoken notice,
  which answer no turn, nor a reply cut before any of it was said, its end told with no text);
- and the caller spoke after it: a turn heard after it ended; or, for a reply cut short, a later
  turn heard before it ended (`cut_by`); or a later turn heard before it ended whose speech began
  once some of the reply had played (`spoke_over`): a turn that cuts a reply, or a yes said over
  its closing question, which the library answers once the reply has ended
  (`interruptions.answer_yes_over_question`, D-116), is told before the reply's end is.
The rail reads no words and no punctuation: whether the caller agreed is the model's judgement
(any yes counts), and lists stay out of it. A refusal starts the rail again for that tool from
the events seen so far (`refused`), so a retry with no new turn of the caller's is refused again.

**The events.** The rail reads each call's `AgentSpeechEnded` (the reply's text, how much of it
played, the turn it answered) and each `UserTurnEnded` with words heard (its turn, and what of a
reply it began over had played), which the app observes (`runtime.on(kind)(rail.observed)` for
each kind of `OBSERVED`), kept per call in order and dropped at `CallEnded`, at most `MAX_CALLS`
calls kept (the oldest dropped past it). A call held in text reads them from the call itself
instead (`read_from`, the `TextCall`'s `emitted`), each new one starting the rail afresh, since
all of them share one call id.

**Each call's writes** (`Ledger`): the write tools running now (a second call of one is refused
at once, writes.py's line (d)), the tools locked once a write's end is not known (never sent
again in the call: invariant 6's own rule), and the writes made, each tool's name with the
arguments it was sent, so a try shows what a mock write did, and how many of the call's events
the rail had seen as it ended (`Made.seen`: a call repeating it is refused, line (d), until a
reply ended and the caller spoke after it, `answered_since`); nothing of it outlives the call.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Final

from pydantic import JsonValue
from t2_agentic_voice.events import AgentSpeechEnded, CallEnded, Event, UserTurnEnded

__all__ = [
    "MAX_CALLS",
    "OBSERVED",
    "Heard",
    "Ledger",
    "Made",
    "Rail",
    "Said",
    "cut_by",
    "spoke_over",
]

MAX_CALLS: Final = 64
# The events the app observes for the rail.
OBSERVED: Final[tuple[type[Event], ...]] = (AgentSpeechEnded, UserTurnEnded, CallEnded)


@dataclass(frozen=True)
class Said:
    """A reply of the agent that ended: its text, the share of it that played, and the caller's
    turn it answered (None for the greeting or a notice)."""

    text: str
    played: float
    turn: int | None = None


@dataclass(frozen=True)
class Heard:
    """A turn of the caller's that was heard, its number, and what of the reply its speech
    began over had played by then (None for a turn begun while the agent was silent)."""

    words: str
    turn: int | None = None
    played: str | None = None


Seen = Said | Heard


@dataclass(frozen=True)
class Made:
    """A write made in a call: the tool's name, the arguments it was sent, and how many of the
    call's events the rail had seen as it ended."""

    tool: str
    arguments: dict[str, JsonValue]
    seen: int = field(default=0, compare=False)


@dataclass
class Ledger:
    """What a call keeps of its writes (the module's docstring)."""

    running: set[str] = field(default_factory=set)
    locked: set[str] = field(default_factory=set)
    made: list[Made] = field(default_factory=list)
    since: dict[str, int] = field(default_factory=dict)


@dataclass
class _Call:
    seen: list[Seen] = field(default_factory=list)
    ledger: Ledger = field(default_factory=Ledger)


def _seen(events: Sequence[Event], call_id: str) -> list[Seen]:
    found: list[Seen] = []
    for event in events:
        if event.call_id != call_id:
            continue
        if isinstance(event, AgentSpeechEnded):
            found.append(Said(event.text, event.played_fraction, event.turn_id))
        elif isinstance(event, UserTurnEnded) and event.heard.strip():
            found.append(Heard(event.heard, event.turn_id, event.reply_played))
    return found


def cut_by(said: Said, before: Sequence[Seen]) -> bool:
    """Whether a turn of the caller's later than the one `said` answered, heard among `before`
    (the events seen before `said` ended), cut it: `said` played not whole."""
    if said.played >= 1 or said.turn is None:
        return False
    answered = said.turn
    return any(isinstance(e, Heard) and e.turn is not None and e.turn > answered for e in before)


def spoke_over(said: Said, before: Sequence[Seen]) -> bool:
    """Whether a turn of the caller's later than the one `said` answered, heard among `before`
    (the events seen before `said` ended), began once some of `said` had played: what had played
    then (`Heard.played`) is not empty and begins its text."""
    if said.turn is None:
        return False
    answered = said.turn
    return any(
        isinstance(each, Heard)
        and each.turn is not None
        and each.turn > answered
        and bool(each.played)
        and said.text.startswith(each.played or "")
        for each in before
    )


class Rail:
    """Each call's events and its writes' ledger (the module's docstring)."""

    def __init__(self, *, max_calls: int = MAX_CALLS) -> None:
        self._max = max_calls
        self._calls: OrderedDict[str, _Call] = OrderedDict()
        self._source: Callable[[], Sequence[Event]] | None = None

    def __len__(self) -> int:
        return len(self._calls)

    def read_from(self, source: Callable[[], Sequence[Event]]) -> None:
        """Read every call's events from `source` (a call held in text: its `emitted`), keeping
        nothing of the calls read before: every call held in text has the same id, so a new
        source is a new call."""
        self._source = source
        self._calls.clear()

    async def observed(self, event: Event) -> None:
        """Keep a reply that ended and a turn heard; drop an ended call's: `runtime.on(kind)
        (rail.observed)` for each kind of `OBSERVED`."""
        if isinstance(event, CallEnded):
            self._calls.pop(event.call_id, None)
            return
        self._call(event.call_id).seen.extend(_seen((event,), event.call_id))

    def ledger(self, call_id: str) -> Ledger:
        """What the call keeps of its writes so far."""
        return self._call(call_id).ledger

    def passed(self, call_id: str, tool: str) -> bool:
        """Whether a reply of the agent's to a turn of the caller's ended since `tool` was last
        refused in the call, and the caller spoke after it (the module's docstring)."""
        return self.answered_since(call_id, self.ledger(call_id).since.get(tool, 0))

    def answered_since(self, call_id: str, start: int) -> bool:
        """Whether, among the call's events from its `start`th seen, a reply of the agent's to a
        turn of the caller's ended and the caller spoke after it (the module's docstring)."""
        seen = self._events(call_id)[start:]
        for n, each in enumerate(seen):
            if not isinstance(each, Said) or each.turn is None or not each.text.strip():
                continue  # a reply cut before any of it was said answered nothing
            after = any(isinstance(later, Heard) for later in seen[n + 1 :])
            if after or cut_by(each, seen[:n]) or spoke_over(each, seen[:n]):
                return True
        return False

    def refused(self, call_id: str, tool: str) -> None:
        """`tool` was refused in the call: the rail starts again for it from the events seen."""
        self.ledger(call_id).since[tool] = self.seen(call_id)

    def seen(self, call_id: str) -> int:
        """How many of the call's events the rail has seen so far."""
        return len(self._events(call_id))

    def _call(self, call_id: str) -> _Call:
        held = self._calls.get(call_id)
        if held is None:
            held = self._calls[call_id] = _Call()
            while len(self._calls) > self._max:
                self._calls.popitem(last=False)
        return held

    def _events(self, call_id: str) -> list[Seen]:
        if self._source is not None:
            return _seen(self._source(), call_id)
        return self._call(call_id).seen
