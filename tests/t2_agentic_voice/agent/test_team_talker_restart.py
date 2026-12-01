"""The restart with a brain (agent/team_talker.py, agent/team_turns.py; D-150), in a `TextCall` of
a scripted brain on the virtual clock. New words while the brain works cancel its run, and the
next run carries the cancelled turn's words to join (a chain of them, oldest first), until a run
ends; a stop said alone between keeps them apart. Before the first waiting line any heard word
restarts; once it played, the two-step rule judges, so one word ("hello?") or a listening sound
goes on and the run with it, while more words restart."""

from __future__ import annotations

import asyncio

from t2_agentic_voice import Phrases, TeamTurn
from t2_agentic_voice.agent.team_turns import TurnChain, rule_words
from t2_agentic_voice.core.conversation import Conversation, PastTurn, TalkerTurn
from t2_agentic_voice.core.settings.words import WordSettings
from t2_agentic_voice.domain.words import PRESET_WORDS

from tests.t2_agentic_voice.agent.brain_support import (
    WORKING,
    BrainTextCall,
    ScriptedBrain,
    Step,
    Wait,
    brain_agent,
    phrases_of,
    text,
    words_of,
)

ASKED = "I need my ticket"
MORE = "number 4521 please"
ANSWER = "Ticket 4521 is open."


def _slow(turn: TeamTurn) -> list[Step]:
    """Every run works a minute, then answers."""
    return [Wait(60.0), *text(f"{ANSWER} ")]


def test_new_words_while_the_brain_works_restart_its_run_with_the_words_joined() -> None:
    brain = ScriptedBrain(_slow)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            second = await call.say(MORE)
            await call.advance(61.0)
            assert first.fate == "rolled_back" and first.clauses == ()
            assert words_of(second) == [ANSWER]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    _, joined = brain.turns
    assert (joined.words, joined.earlier, joined.after_stop) == (MORE, (ASKED,), False)
    assert joined.text == f"{ASKED} {MORE}" and joined.restarted


def test_a_chain_of_restarts_joins_oldest_first_until_a_run_ends() -> None:
    brain = ScriptedBrain(_slow)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            await call.user(ASKED)
            await call.advance(1.0)
            await call.say("number 4521")
            await call.advance(1.0)
            third = await call.say("from last week")
            await call.advance(61.0)
            assert words_of(third) == [ANSWER]
            await call.user("thanks")  # after a run that ended: a turn of its own
            await call.advance(61.0)

    asyncio.run(scene())
    assert brain.cancelled == [ASKED, "number 4521"]
    assert [turn.earlier for turn in brain.turns] == [(), (ASKED,), (ASKED, "number 4521"), ()]
    assert brain.turns[2].text == f"{ASKED} number 4521 from last week"


def test_a_stop_said_alone_keeps_the_new_words_apart() -> None:
    brain = ScriptedBrain(
        lambda turn: _slow(turn) if turn.words == ASKED else text("We open at 9.")
    )

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            await call.user(ASKED)
            await call.advance(1.0)
            stop = await call.say("stop")
            assert stop.fate == "command"
            hours = await call.user("When do you open?")
            await call.advance(5.0)
            assert words_of(hours) == ["We open at 9."]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    last = brain.turns[-1]
    assert (last.words, last.earlier, last.after_stop) == ("When do you open?", (), True)


def test_the_clients_stop_keeps_the_new_words_apart() -> None:
    brain = ScriptedBrain(
        lambda turn: _slow(turn) if turn.words == ASKED else text("We open at 9.")
    )

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            await call.user(ASKED)
            await call.advance(1.0)
            await call.stop()
            hours = await call.user("When do you open?")
            await call.advance(5.0)
            assert words_of(hours) == ["We open at 9."]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    last = brain.turns[-1]
    assert (last.words, last.earlier, last.after_stop) == ("When do you open?", (), True)


def test_a_pause_said_alone_keeps_the_stopped_words_for_the_next_turn() -> None:
    brain = ScriptedBrain(_slow)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            await call.user(ASKED)
            await call.advance(1.0)
            hold = await call.say("hold on")
            assert hold.fate == "command"
            more = await call.user(MORE)
            await call.advance(61.0)
            assert words_of(more) == [ANSWER]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    last = brain.turns[-1]
    assert (last.words, last.earlier, last.after_stop) == (MORE, (ASKED,), False)


def test_a_listening_sound_over_the_answer_leaves_the_run_going() -> None:
    brain = ScriptedBrain(lambda turn: [*text(f"{ANSWER} "), Wait(5.0), *text("Filed on Monday. ")])

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            turn = await call.user(ASKED)
            sound = await call.user("uh huh", during="agent_speaking")
            await call.advance(10.0)
            assert sound.fate == "went_on"
            assert words_of(turn) == [ANSWER, "Filed on Monday."]

    asyncio.run(scene())
    assert len(brain.turns) == 1 and brain.cancelled == []


def test_one_word_before_the_first_waiting_line_restarts_the_run() -> None:
    brain = ScriptedBrain(_slow)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            assert first.clauses == ()  # no waiting line yet: nothing of the reply played
            await call.say("hello?")
            await call.advance(61.0)

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    assert [(turn.words, turn.earlier) for turn in brain.turns] == [
        (ASKED, ()),
        ("hello?", (ASKED,)),
    ]


def test_one_word_after_the_waiting_line_goes_on_and_more_words_restart() -> None:
    brain = ScriptedBrain(_slow)

    async def scene() -> None:
        async with BrainTextCall(brain, language="en") as call:
            first = await call.user(ASKED)
            await call.advance(3.0)  # the working line plays from 2.5 s
            (line,) = phrases_of(first)
            assert line in WORKING
            hello = await call.say("hello?")
            assert hello.fate == "went_on"  # two-step's `min_words`: one word goes on
            assert brain.cancelled == []
            await call.advance(5.0)
            correction = await call.say("it is the printer one")
            await call.advance(61.0)
            assert words_of(correction) == [ANSWER]

    asyncio.run(scene())
    assert brain.cancelled == [ASKED]
    assert [turn.earlier for turn in brain.turns] == [(), (ASKED,)]


def _turn(turn_id: int, words: str, *before: PastTurn) -> TalkerTurn:
    return TalkerTurn(turn_id=turn_id, words=words, conversation=Conversation(turns=before))


def test_the_join_rule_reads_the_talkers_own_records_and_a_command_between() -> None:
    chain = TurnChain()
    first, earlier, stopped = chain.start(_turn(1, "a"))
    assert (earlier, stopped) == ((), False)
    cut = PastTurn(turn_id=1, words="a", fate="cut")  # a waiting line played: still joined
    second, earlier, stopped = chain.start(_turn(2, "b", cut))
    assert (earlier, stopped) == (("a",), False)
    rolled = PastTurn(turn_id=2, words="b", fate="rolled_back")
    command = PastTurn(turn_id=3, words="stop", fate="command")
    third, earlier, stopped = chain.start(_turn(4, "c", cut, rolled, command))
    assert (earlier, stopped) == ((), True)
    chain.ended(third)
    assert chain.start(_turn(5, "d"))[1:] == ((), False)
    del first, second


def test_a_pause_said_alone_joins_and_the_clients_stop_breaks() -> None:
    chain = TurnChain(PRESET_WORDS["ar"])
    chain.start(_turn(1, "a"))
    pause = PastTurn(turn_id=2, words="لحظه لو سمحت", fate="command")  # lahza, please
    assert chain.start(_turn(3, "b", pause))[1:] == (("a",), False)
    chain.stopped()  # the client's Stop, which records no turn
    assert chain.start(_turn(4, "c"))[1:] == ((), True)
    assert chain.start(_turn(5, "d"))[1:] == (("c",), False)  # once only
    stop = PastTurn(turn_id=6, words="لحظه وقف", fate="command")  # lahza, wagif (stop)
    assert chain.start(_turn(7, "e", stop))[1:] == ((), True)
    ended = TurnChain(PRESET_WORDS["ar"])
    ended.ended(ended.start(_turn(1, "a"))[0])
    ended.stopped()  # nothing open: nothing to keep apart
    assert ended.start(_turn(2, "b"))[1:] == ((), False)


def test_the_rule_words_are_every_language_of_the_agents_with_its_teams_additions() -> None:
    agent = brain_agent(ScriptedBrain(_slow)).model_copy(
        update={"phrases": Phrases.defaults().extend(wait={"en": ["one sec"]})}
    )
    words = rule_words(agent, WordSettings(wait={"ar": ("ثانيه",)}))
    for wait in ("hold on", "لحظه", "one sec", "ثانيه"):
        assert wait in words.wait
    assert {"stop", "وقف"} <= set(words.stop)
