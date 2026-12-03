"""The brain port (D-150): a team's own agent as a call's brain, in place of the library's talker.
A team gives `VoiceAgent(brain=...)` either an object that fills `Brain` (the library's own is
`TeamAgent`, a LangGraph agent's adapter in adapters/, D-151) or an async function that takes a
`TeamTurn` and yields the text to say (`BrainFunction`, for any other library: the shape of
OpenAI's voice workflow). The library's talker for a brain (agent/team_talker.py) drives it.

- **One call, one `CallBrain`.** `Brain.for_call` is called once a call, with the call's id, its
  verified caller and its language (`BrainCall`); the call's brain keeps that call's memory of
  their agent (a thread), and `aclose` ends it when the call ends.
- **One turn, one run.** `CallBrain.run(turn)` streams the run over one turn: pieces of their
  answer as they come (`BrainText`; one that `ends` has what is pending said at once, as a model
  call of theirs ends before a tool runs), a line of their own to say apart (`BrainLine`), a sign
  that their run still works with nothing to say (`BrainProgress`, a keep-alive, which may carry
  the team's own status line, D-153), and, when their agent stops to ask the caller something,
  `BrainPause` with the question to say, or None when it cannot be said; the stream ends when the
  run ends. A failure raises.
- **Cancelled at any moment.** The talker reads a run inside the reply's cancel scope, so a stop
  or new words cancel the task reading it and close the stream; a run's own clean-up must take
  no time (the scope waits 0.1 s), and any repair of their agent's memory waits for the next
  `run`. A cancelled run's later output is never read.
- **A restart.** When the caller's new words cancelled the run before, the next turn carries the
  cancelled turns' words in `earlier`, for the brain to join (`TeamTurn.text`) or, when their
  agent kept part of that run, to send alone (`words`); `after_stop` says a stop said alone came
  between, so nothing is joined.

What a brain says is the team's: the library adds no prompt, no yes rule and no number guard,
and their answer's language and numbers are theirs (D-150). Public through the `ports` facade,
except what a team's own hooks get and give (`TeamTurn`, `PauseVoice`, `PauseContext` and
`TeamProgress`), which the package root exports for teams.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.core.settings.tts import LanguageTag

_FROZEN = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class TeamTurn(BaseModel):
    """One turn of the caller's, as a brain gets it: the turn's heard `words`; `earlier`, the
    heard words of turns their agent was cancelled on by these new words, oldest first, to join;
    `after_stop`, whether a stop said alone came between the last run's turn and this one; the
    `language` the turn is answered in, the one the library's own lines are said in (the script
    of its words, a language it asked for, or a short turn's held one: agent/language.py's
    `reply_language`), not the one it was heard in, which stays the call's while the session
    holds its speech-to-text language; the `call_id`; and the call's verified `caller`. The
    language is there for a brain that wants it: the library never puts it in their prompt."""

    model_config = _FROZEN

    words: str = Field(min_length=1)
    earlier: tuple[str, ...] = ()
    after_stop: bool = False
    language: LanguageTag
    call_id: str = Field(min_length=1)
    caller: Caller

    @property
    def text(self) -> str:
        """The words to send when nothing of the cancelled runs was kept: `earlier` and `words`
        joined, oldest first."""
        return " ".join((*self.earlier, self.words))

    @property
    def restarted(self) -> bool:
        """Whether new words cancelled their agent's run on the turns before (`earlier`)."""
        return bool(self.earlier)


class BrainCall(BaseModel):
    """The call a brain is opened for: its id, its verified caller, and its language, fixed at
    join (`VoiceAgent.call_language`)."""

    model_config = _FROZEN

    call_id: str = Field(min_length=1)
    caller: Caller
    language: LanguageTag


class BrainText(BaseModel):
    """A piece of their agent's answer, as it comes: the talker makes it speakable and cuts it
    into clauses. `ends` says their text stops here for now (a model call of theirs ended, a tool
    may run next): what is pending of it is said at once, not held for the clause's end."""

    model_config = _FROZEN

    text: str
    ends: bool = False


class BrainLine(BaseModel):
    """A line of their agent's own, said apart from its answer (a LangGraph agent's custom
    `{"say": ...}` event): a step telling the caller what it does."""

    model_config = _FROZEN

    text: str = Field(min_length=1)


class BrainPause(BaseModel):
    """Their agent stopped to ask the caller something: `line`, the question to say, or None
    when the brain cannot say it (the talker then says a fixed line, and the brain closes the
    pause on the next turn). The caller's next turn answers it."""

    model_config = _FROZEN

    line: str | None = None


class BrainProgress(BaseModel):
    """Their run still works, with nothing to say (a keep-alive, D-153): a step of theirs began or
    ended. `line` is the team's own status line for the next waiting slot, if they gave one; the
    talker says it in its own time, never as their answer."""

    model_config = _FROZEN

    line: str | None = None


# What a run streams.
type BrainEvent = BrainText | BrainLine | BrainPause | BrainProgress


class CallBrain(Protocol):
    """One call's brain (the module's docstring)."""

    def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        """Their agent's run over `turn`, event by event; it ends when the run ends, and raises
        on a failure."""
        ...

    async def aclose(self) -> None:
        """Ends the call's brain: cancels a run still going and forgets the call."""
        ...


class Brain(Protocol):
    """A team's agent as a brain, for every call (the module's docstring)."""

    def for_call(self, call: BrainCall) -> CallBrain:
        """The brain of one call."""
        ...


# A brain for any other library: the turn in, the text to say out, as it comes.
type BrainFunction = Callable[[TeamTurn], AsyncIterator[str]]


@dataclass(frozen=True)
class PauseVoice:
    """How a team's `on_pause` says one of its agent's pauses: `line`, what the caller hears,
    and `answer`, which turns the caller's heard words into the value their agent resumes with
    (whether the words agree is the team's own rule, D-150). `after_stop`, when given, turns the
    caller's next words after a stop said alone into the value the pause is resumed with, in
    place of closing it (D-152); the value is all their agent gets."""

    line: str
    answer: Callable[[str], object]
    after_stop: Callable[[str], object] | None = None


@dataclass(frozen=True)
class PauseContext:
    """What a team's `on_pause(value, context)` may read of the run that paused (D-154): the
    `language` the turn is answered in, the call's verified `caller`, the `call_id`, and the
    thread's `values` at the pause, read only."""

    language: LanguageTag
    caller: Caller
    call_id: str
    values: Mapping[str, object]


@dataclass(frozen=True)
class TeamProgress:
    """One part of their run a team's `on_progress(event, turn)` is shown (D-153): `kind` "step",
    a root step of theirs began (`name`, its name; `data`, its input, to be read only), or
    "custom", a custom part that is not a `{"say": ...}` line (`name` empty; `data`, what their
    code wrote)."""

    kind: Literal["step", "custom"]
    name: str
    data: object
