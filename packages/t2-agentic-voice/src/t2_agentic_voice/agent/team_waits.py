"""The waiting slots of one reply of a brain's talker (agent/team_talker.py, D-150, D-153): when
its waiting lines fall due, when the brain has been silent too long, and the team's status lines
pending for a waiting slot (`Slots` says each slot due, `Waits` times them).

- **The working line** is due at a time the talker gives (`working_at`: 2.5 s after the caller's
  turn, `WORKING_AFTER_S`, but never sooner than `THEIR_TIME_S` into their run), never once their
  agent gave words (`theirs`).
- **Still lines back off.** The first is due 10 s after the last thing said (`STILL_AFTER_S`; at
  the start, 10 s after the working line's time). Each next one waits twice the gap before it:
  10, 20, 40 s, then every 60 s (`STILL_MOST_S`) while the run lives (`backed_off`). Anything
  said resets the gap to 10 s (`said`).
- **The silence that fails a reply** is `timeout_s` with no event at all from the brain, a
  keep-alive included (`heard`).
- **Status lines** (`Statuses`): the team's own words for the next waiting slot. The newest
  pending one replaces the older one; the same text as the last one said is ignored; their
  text, a line of theirs or a pause drops one pending (`drop`). A slot due says the one pending
  in its place, as a line in the voice of its script and apart from their answer's text, so a
  clause of theirs still pending is never cut; a still line's gap then goes back to 10 s. With
  none pending, the slot says our line: the working line in the reply's language, a still line
  in the last clause's.

Every time is on the call's clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from t2_agentic_voice.agent.events import ProgressDue, TalkerEvent
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.brain_lines import STILL, WORKING

# What the waiting lines name as their tool (`ProgressDue.tool`).
BRAIN: Final = "brain"
# The working line's time after the caller's turn (D-150).
WORKING_AFTER_S: Final = 2.5
# The first still line's gap after the last thing said, and the longest gap (D-153).
STILL_AFTER_S: Final = 10.0
STILL_MOST_S: Final = 60.0
# The least time their run has before the working line: a turn that closes at once starts it
# about 1 s after the caller's speech, leaving it 1.5 s of WORKING_AFTER_S; their agent's first
# words came 0.45 to 0.8 s after its start in the owner's calls of 2026-12-02.
THEIR_TIME_S: Final = 1.5
# How long the brain may give nothing before its run is cancelled, unless it says its own.
TIMEOUT_S: Final = 90.0
# The play a clock's sleep may leave, so a time due is never missed by a rounding; a time that
# never comes.
_SLACK_S: Final = 1e-6
NEVER: Final = float("inf")


class Waits:
    """One reply's times on `clock` (the module's docstring): the working line due at
    `working_at`, the brain's silence that fails the reply `timeout_s`, counted from its last
    event (`heard_at`, now unless given); and how long their agent's first words took
    (`first_words_s`)."""

    def __init__(
        self,
        clock: Clock,
        timeout_s: float,
        *,
        working_at: float,
        heard_at: float | None = None,
    ) -> None:
        self._clock, self._timeout_s = clock, timeout_s
        now = clock.now()
        self._started = now
        self._working_at = working_at
        self._gap = STILL_AFTER_S
        self._still_at = now + WORKING_AFTER_S + STILL_AFTER_S  # after the working line's time
        self._stalled_at = (now if heard_at is None else min(now, heard_at)) + timeout_s
        self.first_words_s: float | None = None

    def left(self) -> float:
        """How long until a waiting line or the timeout is due."""
        due = min(self._working_at, self._still_at, self._stalled_at)
        return max(0.0, due - self._clock.now())

    def heard(self) -> None:
        """The brain gave something: its silence starts again."""
        self._stalled_at = self._clock.now() + self._timeout_s

    def theirs(self) -> bool:
        """Their agent gave words: the working line is due no more; True the first time."""
        self._working_at = NEVER
        if self.first_words_s is not None:
            return False
        self.first_words_s = max(0.0, self._clock.now() - self._started)
        return True

    def working(self) -> bool:
        """Whether the working line is due now; never again once it was."""
        if self._clock.now() < self._working_at - _SLACK_S:
            return False
        self._working_at = NEVER
        return True

    def said(self) -> None:
        """Something was said: the next still line is due 10 s from now."""
        self._gap = STILL_AFTER_S
        self._still_at = self._clock.now() + self._gap

    def stalled(self) -> bool:
        return self._clock.now() >= self._stalled_at - _SLACK_S

    def still(self) -> bool:
        """Whether a still line is due now."""
        return self._clock.now() >= self._still_at - _SLACK_S

    def backed_off(self) -> None:
        """Our still line was said: the next waits twice the gap, at most `STILL_MOST_S`."""
        self._gap = min(2 * self._gap, STILL_MOST_S)
        self._still_at = self._clock.now() + self._gap


class Statuses:
    """The team's status lines of one reply (the module's docstring)."""

    def __init__(self) -> None:
        self._pending: str | None = None
        self._last: str | None = None

    def offer(self, line: str | None) -> None:
        """A keep-alive's `line`: pending for the next waiting slot, unless it says nothing or is
        the line said last."""
        if line and any(char.isalnum() for char in line) and line != self._last:
            self._pending = line

    def drop(self) -> None:
        """Their own words came: the line pending is said no more."""
        self._pending = None

    def take(self) -> str | None:
        """The line pending, to say now in a waiting slot; None when none waits."""
        line, self._pending = self._pending, None
        if line is not None:
            self._last = line
        return line


@dataclass(frozen=True)
class Slots:
    """One reply's waiting slots: its times (`waits`), the team's status lines pending
    (`statuses`), the speech a status line is said in (`said`, apart from their answer's, so
    their pending text is never cut), and the reply's `tag`, its working line's language."""

    waits: Waits
    statuses: Statuses
    said: TeamSpeech
    tag: LanguageTag

    def due(self, language: LanguageTag) -> list[TalkerEvent]:
        """What the slots due now say (the module's waiting lines): a status line pending in
        its place, else our working line, or our still line in `language`, the last clause's."""
        events: list[TalkerEvent] = []
        if self.waits.working() and not self._status(events):
            working = ProgressDue(
                tool=BRAIN, key=WORKING, language=self.tag, after_s=WORKING_AFTER_S
            )
            events.append(working)
        if self.waits.still() and not self._status(events):
            events.append(ProgressDue(tool=BRAIN, key=STILL, language=language))
            self.waits.backed_off()
        return events

    def _status(self, events: list[TalkerEvent]) -> bool:
        """Say the status line pending into `events`, the gap back to 10 s; whether one was."""
        line = self.statuses.take()
        if line is None:
            return False
        events += self.said.line(line)
        self.waits.said()
        return True
