"""What a brain's talker says while their agent works, and how its reply ends (agent/team_talker.py,
D-150), in a `TextCall` of a scripted brain on the virtual clock: the working line 2.5 s after the
caller's turn when nothing was said, then a still line 10 s after the last thing said, a spoken
preamble included, at most three, none while their text flows; a brain silent past its timeout
(90 s, or its own `timeout_s`) is cancelled and told as the error notice, and so is a reply that
said nothing; their markdown is said as plain speech before their run ends, and each clause in
the voice of its script."""

from __future__ import annotations

import asyncio

from t2_agentic_voice import TeamTurn

from tests.t2_agentic_voice.agent.brain_support import (
    ERROR,
    STILL,
    WORKING,
    BrainTextCall,
    ScriptedBrain,
    Step,
    Wait,
    phrases_of,
    text,
    words_of,
)

ASKED = "Where is my ticket?"
ANSWER = "Ticket 4521 is open."


def _after(seconds: float) -> ScriptedBrain:
    return ScriptedBrain(lambda turn: [Wait(seconds), *text(f"{ANSWER} ")])


def test_the_waiting_lines_come_on_time_and_at_most_three_still_lines() -> None:
    brain = _after(60.0)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            counts = []
            for step in (2.2, 0.2, 10.0, 0.2, 10.0, 10.0, 20.0):
                await call.advance(step)
                counts.append(len(phrases_of(turn)))
            # the working line 2.5 s after the caller's speech ended (the turn closed 0.2 s
            # later, as the speech detector stops), then 12.5, 22.5 and 32.5 s into the reply
            assert counts == [0, 1, 1, 2, 3, 4, 4]
            await call.advance(10.0)
            working, *still = phrases_of(turn)
            assert working in WORKING and still == [STILL] * 3
            assert words_of(turn) == [ANSWER]

    asyncio.run(scene())


def test_a_still_line_follows_a_spoken_preamble_and_the_working_line_does_not() -> None:
    brain = ScriptedBrain(
        lambda turn: [*text("Let me look that up. "), Wait(25.0), *text(f"{ANSWER} ")]
    )

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(30.0)
            assert [clause.text for clause in turn.clauses] == [
                "Let me look that up.",
                STILL,  # 10 s after the preamble
                STILL,  # 10 s after the line before
                ANSWER,
            ]

    asyncio.run(scene())


def test_no_still_line_while_their_text_flows() -> None:
    def flowing(turn: TeamTurn) -> list[Step]:
        steps: list[Step] = [Wait(3.0)]
        for word in ("One.", "Two.", "Three.", "Four.", "Five.", "Six."):
            steps += [*text(f"{word} "), Wait(8.0)]
        return steps

    brain = ScriptedBrain(flowing)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(60.0)
            (line,) = phrases_of(turn)  # the working line alone, said before the first word
            assert line in WORKING
            assert words_of(turn) == ["One.", "Two.", "Three.", "Four.", "Five.", "Six."]

    asyncio.run(scene())


def test_a_brain_silent_past_its_timeout_is_cancelled_and_told_as_the_error_notice() -> None:
    brain = _after(200.0)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(89.0)
            assert ERROR not in phrases_of(turn) and brain.cancelled == []
            await call.advance(2.0)
            assert phrases_of(turn)[-1] == ERROR and brain.cancelled == [ASKED]
            await call.user("Hello?")

    asyncio.run(scene())
    assert brain.turns[-1].earlier == ()  # a run that failed joins nothing


class _QuickBrain(ScriptedBrain):
    timeout_s = 5.0


def test_a_brain_names_its_own_timeout() -> None:
    brain = _QuickBrain(lambda turn: [Wait(30.0), *text(f"{ANSWER} ")])

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(6.0)
            assert phrases_of(turn)[-1] == ERROR and brain.cancelled == [ASKED]

    asyncio.run(scene())


def test_a_reply_that_said_nothing_is_told_as_the_error_notice() -> None:
    brain = ScriptedBrain(lambda turn: text("https://help.example.com/tickets "))

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            await call.advance(5.0)
            assert words_of(turn) == [] and phrases_of(turn) == [ERROR]

    asyncio.run(scene())


def test_a_markdown_answer_is_said_clean_its_first_sentence_before_the_run_ends() -> None:
    pieces = (
        "## Reset",
        " your password\n\n1. Open **Set",
        "tings**\n",
    )
    rest = (
        "2. Press `Re",
        "set` — see [the guide](https://help.example.com/re",
        "set) \U0001f642\n",
    )
    brain = ScriptedBrain(lambda turn: [*text(*pieces), Wait(5.0), *text(*rest)])

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user("How do I reset my password?")
            assert words_of(turn) == ["Reset your password.", "Open Settings."]
            await call.advance(6.0)
            assert words_of(turn) == [
                "Reset your password.",
                "Open Settings.",
                "Press Reset, see the guide.",
            ]

    asyncio.run(scene())


def test_each_clause_is_said_in_the_voice_of_its_script() -> None:
    answer = (
        "افتح الإعدادات ثم اختر Outlook. ",
        "Then press Reset. ",
        "14:00. ",
        "شكراً لك.",
    )
    brain = ScriptedBrain(lambda turn: text(*answer))

    async def scene() -> None:
        async with BrainTextCall(brain, language="ar-SA") as call:
            turn = await call.user("وين التذكرة حقتي؟")
            await call.advance(10.0)
            assert [(c.text, c.language) for c in turn.clauses] == [
                ("افتح الإعدادات ثم اختر Outlook.", "ar-SA"),
                ("Then press Reset.", "en"),
                ("14:00.", "en"),
                ("شكراً لك.", "ar-SA"),
            ]

    asyncio.run(scene())
