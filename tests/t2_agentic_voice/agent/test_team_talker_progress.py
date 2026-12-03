"""The team's own status lines, how a brain's reply ends, and the line for a pause it cannot say
(agent/team_talker.py, D-153), in a `TextCall` of a scripted brain on the virtual clock:

- **Status lines: their words, our timing.** A keep-alive's line is never said when it comes; it
  is said in the working line's slot, or in a still line's, where the gap then goes back to 10 s.
  The newest pending one replaces the older one, the same text as the last one said is ignored,
  and their text, a line of theirs or a pause drops one pending. It is no first words of theirs.
- **The end.** A run that ends cleanly having said nothing is silent (the owner, 2026-12-03:
  "Nothing", never the error notice); a run that fails after its first words says the error
  notice, never the cut-off one.
- **The fallback line** of a pause the brain cannot say is in the reply's language, or the
  team's own wording (`Language.progress["cannot_say"]`).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from t2_agentic_voice import Language, TeamTurn, VoiceAgent
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.brain_lines import CANNOT_SAY_LINES
from t2_agentic_voice.domain.ports.brain import (
    BrainCall,
    BrainEvent,
    BrainLine,
    BrainPause,
    BrainProgress,
    CallBrain,
)
from t2_agentic_voice.evals import TextCall, TextTurn

from tests.t2_agentic_voice.agent.brain_support import (
    ERROR,
    STILL,
    WORKING,
    BrainTextCall,
    Fail,
    ScriptedBrain,
    Step,
    Wait,
    phrases_of,
    text,
)

ASKED = "Where is my order?"
ANSWER = "Your order ships today."


def _heard(turn: TextTurn) -> list[tuple[str, bool]]:
    """Each clause the turn said, and whether it was a fixed phrase of ours."""
    return [(clause.text, clause.phrase) for clause in turn.clauses]


def _played(script: list[Step], seconds: float) -> TextTurn:
    brain = ScriptedBrain(lambda turn: script)

    async def scene() -> TextTurn:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(seconds)
            return turn

    return asyncio.run(scene())


def _status(line: str) -> BrainProgress:
    return BrainProgress(line=line)


def test_a_status_line_takes_the_working_lines_slot_and_is_no_first_words() -> None:
    turn = _played(
        [Wait(1.0), _status("Searching the guides."), Wait(20.0), *text(f"{ANSWER} ")], 30.0
    )
    assert _heard(turn) == [
        ("Searching the guides.", False),  # 2.5 s after the caller's turn
        (STILL, True),  # 10 s after it
        (ANSWER, False),
    ]
    assert turn.first_token_s is not None and turn.first_token_s >= 20.0


def test_a_status_line_takes_a_still_lines_slot_and_the_gap_goes_back_to_10_s() -> None:
    turn = _played(
        [Wait(5.0), _status("Checking the stock."), Wait(40.0), *text(f"{ANSWER} ")], 50.0
    )
    (working, phrase), *rest = _heard(turn)
    assert working in WORKING and phrase
    assert rest == [
        ("Checking the stock.", False),  # at 12.5 s, in the first still line's slot
        (STILL, True),  # 10 s later
        (STILL, True),  # 20 s after that
        (ANSWER, False),
    ]


def test_the_newest_status_is_said_once_and_their_words_drop_one_pending() -> None:
    script = [
        Wait(1.0),
        _status("Reading the order."),
        _status("Checking the stock."),
        Wait(5.0),
        _status("Checking the stock."),  # the line said last: ignored
        Wait(10.0),
        _status("Writing the email."),  # dropped by their words
        Wait(0.5),
        *text("Almost there. "),
        Wait(25.0),
        *text(f"{ANSWER} "),
    ]
    assert [line for line, _ in _heard(_played(script, 50.0))] == [
        "Checking the stock.",
        STILL,
        "Almost there.",
        STILL,
        ANSWER,
    ]


def test_a_line_of_theirs_or_a_pause_drops_a_pending_status() -> None:
    by_line = [
        Wait(3.0),
        _status("Looking it up."),
        Wait(1.0),
        BrainLine(text="Searching the guides."),
        Wait(15.0),
        *text(f"{ANSWER} "),
    ]
    (working, _), *rest = _heard(_played(by_line, 30.0))
    assert working in WORKING
    assert [line for line, _ in rest] == ["Searching the guides.", STILL, ANSWER]
    by_pause: list[Step] = [
        Wait(3.0),
        _status("Looking it up."),
        Wait(1.0),
        BrainPause(line="Which city?"),
    ]
    (working, _), *rest = _heard(_played(by_pause, 30.0))
    assert working in WORKING and rest == [("Which city?", False)]


def test_a_clean_run_that_said_nothing_is_silent() -> None:
    assert _heard(_played([Wait(1.0), *text(" ")], 10.0)) == []
    (working, _), *rest = _heard(_played([Wait(5.0)], 10.0))
    assert working in WORKING and rest == []


def test_a_run_that_fails_after_its_first_words_says_the_error_notice() -> None:
    script = [*text("Let me check that. "), Wait(1.0), Fail(RuntimeError("their agent broke"))]
    turn = _played(script, 10.0)
    assert _heard(turn)[0] == ("Let me check that.", False)
    assert phrases_of(turn) == [ERROR]


class _Asks:
    """A brain whose every run ends at a pause it cannot say."""

    def for_call(self, call: BrainCall) -> CallBrain:
        return self

    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        yield BrainPause(line=None)

    async def aclose(self) -> None:
        return None


def _fallback(
    languages: list[Language], language: LanguageTag, words: str
) -> list[tuple[str, str]]:
    agent = VoiceAgent(name="team", languages=languages, brain=_Asks())

    async def scene() -> list[tuple[str, str]]:
        async with TextCall(agent, language=language) as call:
            turn = await call.user(words)
            await call.advance(10.0)
            return [(clause.text, clause.language) for clause in turn.clauses]

    return asyncio.run(scene())


def test_the_fallback_line_is_said_in_the_replys_language() -> None:
    saudi = [Language.saudi_arabic(greeting="هلا."), Language.english(greeting="Hello.")]
    assert _fallback(saudi, "ar-SA", "احجز لي موعد") == [(CANNOT_SAY_LINES["ar-SA"], "ar-SA")]
    standard = [Language.arabic(greeting="أهلاً.")]
    assert _fallback(standard, "ar", "أريد حجز موعد") == [(CANNOT_SAY_LINES["ar"], "ar")]
    assert _fallback(saudi, "ar-SA", "Book me a slot please") == [(CANNOT_SAY_LINES["en"], "en")]


def test_a_teams_own_fallback_wording_is_said() -> None:
    own = Language.english(
        greeting="Hello.", progress={"cannot_say": "Please call us back on that."}
    )
    assert _fallback([own], "en", "Book me a slot") == [("Please call us back on that.", "en")]
