"""The model's own progress line in the call (voice/session/talker_progress.py, own_line.py,
`session.model_progress_line`), on the fake clock: its take asked for as the tool call lands, the
line said at its time once its take is ready, or as the take comes within the grace, else the
stock line; the stock line when no take came; nothing when the answer comes first; with the
setting off, the stock line as before and no take asked for. Its caption marked `progress`, and
the stock line's too, only with the setting on; and the progress lines out of the next turn's
context with it on, in it with it off. The fake talker is the tests' own (talker_support.py)."""

from __future__ import annotations

import asyncio
import dataclasses
from dataclasses import dataclass, field

import pytest
from t2_agentic_voice.agent.talker import ProgressDue, ToolBegan
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.ports.text_to_speech import AudioChunk
from t2_agentic_voice.voice.protocol import Caption, wire
from t2_agentic_voice.voice.session.call import CallSession
from t2_agentic_voice.voice.session.io import SpeechTake

from tests.t2_agentic_voice.fakes import FakeClock, tone
from tests.t2_agentic_voice.session_fakes import FakeSessionIO
from tests.t2_agentic_voice.voice.session.session_support import (
    captions,
    greeted,
    play,
    report,
    speaks,
)
from tests.t2_agentic_voice.voice.session.talker_support import (
    AGENT,
    PROGRESS,
    FakeTalker,
    Script,
    Step,
    Work,
    answer,
    phrases,
    settle,
    talked,
)

AFTER_S = 2.0
OWN = "Let me check your ticket."
FOUND = "Found it."
BEGAN = ToolBegan(call_id="t-1", tool="search_help")
DUE = ProgressDue(tool="search_help", key="looking", language="en", after_s=AFTER_S, line=OWN)
GRACE_S = 0.4


@dataclass
class FakeSpeech:
    """A line's take, ready `delay` seconds on the call's clock after it is asked for, or none
    when `fails`; each ask kept, with when it came."""

    clock: FakeClock
    delay: float = 0.0
    fails: bool = False
    held: bool = False
    asked: list[tuple[str, LanguageTag, float]] = field(default_factory=list)

    async def take(self, text: str, *, language: LanguageTag) -> SpeechTake | None:
        self.asked.append((text, language, self.clock.now()))
        await self.clock.sleep(self.delay)
        if self.fails:
            return None
        return SpeechTake(audio=AudioChunk(pcm16=tone(0.3, 24_000), sample_rate=24_000))


def _on(settings: VoiceSettings) -> VoiceSettings:
    session = settings.session.model_copy(update={"model_progress_line": True})
    return settings.model_copy(update={"session": session})


def _call(
    settings: VoiceSettings, script: Script, **speech: float | bool
) -> tuple[FakeSessionIO, FakeSpeech, FakeTalker]:
    io = FakeSessionIO(settings, agent=AGENT, phrases=phrases(AGENT))
    talker = FakeTalker(io.clock, script=script, commands=io.commands.commands)
    made = FakeSpeech(io.clock, **speech)  # type: ignore[arg-type]
    io.setup = dataclasses.replace(io.setup, talker=talker, speech=made)
    session = CallSession(io.setup, io.commands)
    io.attach(session)
    return io, made, talker


def _said(io: FakeSessionIO, reply_id: int = 1) -> list[str]:
    return [s.text for s in speaks(io, reply_id)]


def _due_in(settings: VoiceSettings) -> float:
    """How long after the turn is heard the line falls due: its detector's stop came late."""
    return AFTER_S - settings.turns.vad_stop_ms / 1000


async def _moved(io: FakeSessionIO, seconds: float) -> None:
    await io.clock.advance(seconds)
    await settle()


async def _end(io: FakeSessionIO) -> None:
    await io.ending()
    await io.close()


def _slow(turn: TalkerTurn) -> list[Step]:
    return [BEGAN, DUE, Work(5.0), *answer(FOUND)]


def test_the_take_is_asked_as_the_call_lands_and_the_line_said_at_its_time(
    settings: VoiceSettings,
) -> None:
    io, speech, _ = _call(_on(settings), _slow, delay=0.5)
    due = _due_in(settings)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        assert [(text, tag) for text, tag, _ in speech.asked] == [(OWN, "en")]
        await _moved(io, due - 0.01)
        assert _said(io) == []
        await _moved(io, 0.01)
        assert _said(io) == [OWN]
        (line,) = speaks(io, 1)
        assert line.audio is not None and len(line.audio.pcm16) > 0  # the take, no request
        await _moved(io, 5.0)
        assert _said(io) == [OWN, FOUND]
        await play(io, 1)
        await _end(io)

    asyncio.run(drive())
    assert report(io).turns[0].times.progress_ms is not None


def test_a_take_ready_after_its_time_is_said_as_it_comes_within_the_grace(
    settings: VoiceSettings,
) -> None:
    due = _due_in(settings)
    io, _, _ = _call(_on(settings), _slow, delay=due + 0.3)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        await _moved(io, due)
        assert _said(io) == []
        await _moved(io, 0.3)
        assert _said(io) == [OWN]
        await _end(io)

    asyncio.run(drive())


def test_a_take_later_than_the_grace_leaves_the_stock_line(settings: VoiceSettings) -> None:
    due = _due_in(settings)
    io, _, _ = _call(_on(settings), _slow, delay=due + 1.0)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        await _moved(io, due + GRACE_S - 0.01)
        assert _said(io) == []
        await _moved(io, 0.01)
        assert _said(io) == [PROGRESS["en"]]
        await _moved(io, 1.0)
        assert _said(io) == [PROGRESS["en"]]  # the take came too late: never said after
        await _end(io)

    asyncio.run(drive())


def test_no_take_leaves_the_stock_line_at_its_time(settings: VoiceSettings) -> None:
    io, _, _ = _call(_on(settings), _slow, fails=True)
    due = _due_in(settings)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        await _moved(io, due)
        assert _said(io) == [PROGRESS["en"]]
        await _end(io)

    asyncio.run(drive())


def test_a_call_that_lands_past_the_time_says_the_line_once_its_take_comes(
    settings: VoiceSettings,
) -> None:
    def late(turn: TalkerTurn) -> list[Step]:
        return [Work(3.0), BEGAN, DUE, Work(5.0), *answer(FOUND)]

    io, _, _ = _call(_on(settings), late, delay=0.3)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        await _moved(io, 3.0)
        assert _said(io) == []
        await _moved(io, 0.3)
        assert _said(io) == [OWN]
        await _end(io)

    asyncio.run(drive())


def test_an_answer_ready_first_says_no_line(settings: VoiceSettings) -> None:
    def quick(turn: TalkerTurn) -> list[Step]:
        return [BEGAN, DUE, Work(0.5), *answer(FOUND)]

    io, _, _ = _call(_on(settings), quick, delay=0.1)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        await _moved(io, 0.5)
        assert _said(io) == [FOUND]
        await _moved(io, AFTER_S + 1.0)
        assert _said(io) == [FOUND]
        await play(io, 1)
        await _end(io)

    asyncio.run(drive())


def test_off_the_stock_line_is_said_and_no_take_asked(settings: VoiceSettings) -> None:
    io, speech, _ = _call(settings, _slow, delay=0.1)
    due = _due_in(settings)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        await _moved(io, due)
        assert _said(io) == [PROGRESS["en"]]
        await _moved(io, 5.0)
        await play(io, 1)
        await _end(io)

    asyncio.run(drive())
    assert speech.asked == []
    assert all("progress" not in wire(c) for c in captions(io))


def _two_turns(settings: VoiceSettings) -> tuple[FakeSessionIO, FakeTalker]:
    io, _, talker = _call(settings, _slow, delay=0.1)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        await _moved(io, 6.0)
        await play(io, 1)
        await _moved(io, 2.0)
        await talked(io, 1, "Thanks.")
        await _end(io)

    asyncio.run(drive())
    return io, talker


def test_on_each_progress_caption_is_marked_and_kept_out_of_the_models_context(
    settings: VoiceSettings,
) -> None:
    io, talker = _two_turns(_on(settings))
    marked = [(c.text, c.progress) for c in captions(io) if c.reply_id == 1]
    assert marked == [(OWN, True), (FOUND, False)]
    line, found = [wire(c) for c in captions(io) if c.reply_id == 1]
    assert line["progress"] is True and "progress" not in found
    (reply,) = [r for r in talker.turns[1].conversation.replies if r.reply_id == 1]
    assert [clause.text for clause in reply.clauses] == [FOUND]


def test_on_the_stock_lines_caption_is_marked_too(settings: VoiceSettings) -> None:
    io, _, _ = _call(_on(settings), _slow, fails=True)

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Where is my ticket?")
        await _moved(io, 6.0)
        await play(io, 1)
        await _end(io)

    asyncio.run(drive())
    line, _ = [c for c in captions(io) if c.reply_id == 1]
    assert (line.text, line.progress) == (PROGRESS["en"], True)


def test_off_the_progress_line_stays_in_the_models_context(settings: VoiceSettings) -> None:
    io, talker = _two_turns(settings)
    (reply,) = [r for r in talker.turns[1].conversation.replies if r.reply_id == 1]
    assert [clause.text for clause in reply.clauses] == [PROGRESS["en"], FOUND]
    assert all(c.progress is False for c in captions(io))


def test_a_caller_caption_is_never_a_progress_line() -> None:
    with pytest.raises(ValueError, match="progress line"):
        Caption(speaker="caller", text="Hi", final=True, turn_id=1, progress=True)
