"""A team's LangGraph agent in whole calls (D-150): a `TextCall` of a `VoiceAgent` whose brain is
`TeamAgent` over a `create_agent` agent made of a script (fake_agent.py), its model and tools
waiting on the call's virtual clock, so the session, the brain's talker and the backend run
together as a call runs them.

- **A restart while their model writes** sends the turns' words joined, and nothing of the
  cancelled run reaches the next model call.
- **A restart after a finished tool** keeps its result: the tool ran once, and the next model
  call reads the call, its result and the new words, in that order.
- **A stop between** (the client's Stop, or "hold on" said alone, the owner's ruling) keeps the
  new words apart: the next model call reads them alone.
- **A listening sound** before the first waiting line leaves the run going: one model call.
- **Waiting lines** play while a slow tool runs, after their model's own "let me check": a still
  line 10 s after it, the next one 20 s later (D-153).
- **A static interrupt** (`interrupt_before`) says the fixed line, and the next turn works.
"""

from __future__ import annotations

import asyncio
from typing import Any

from t2_agentic_voice import Language, TeamAgent, VoiceAgent
from t2_agentic_voice.adapters.langgraph_threads import STOPPED
from t2_agentic_voice.agent.talker import Talker, TalkerCall
from t2_agentic_voice.core.clock import Clock
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.domain.brain_lines import CANNOT_SAY_LINES, WAITING_LINES
from t2_agentic_voice.evals import TextCall, TextTurn

from tests.t2_agentic_voice.agent.brain_support import say_now
from tests.t2_agentic_voice.team_agent.fake_agent import (
    FakeAgent,
    FakeCall,
    FakeReply,
    FakeTool,
    fake_graph,
)

ASKED = "I need my ticket"
MORE = "number 4521 please"
ANSWER = "Ticket 4521 is open."
HOURS = "When do you open?"
OPEN = "We open at 9."
(STILL,) = WAITING_LINES["still"]["en"]
SEARCH = FakeCall(name="search", args={"query": "ticket"})


class AgentCall(TextCall):
    """A text call of an agent whose brain is `TeamAgent` over `fake`'s graph (or `graph`), its
    model and tools waiting on the call's clock; the caller may speak at once (`say`)."""

    def __init__(self, fake: FakeAgent, *, graph: Any = None, **given: Any) -> None:
        brain = TeamAgent(fake_graph(fake) if graph is None else graph)
        voice = VoiceAgent(
            name="team", languages=[Language.english(greeting="Hello.")], brain=brain
        )
        super().__init__(voice, language="en", **given)
        self.fake = fake

    def _talker(self, call: TalkerCall, settings: VoiceSettings, clock: Clock) -> Talker:
        self.fake.sleep = clock.sleep
        return super()._talker(call, settings, clock)

    async def say(self, words: str) -> TextTurn:
        """The caller says `words` now, with no wait for the agent to be silent."""
        return await say_now(self, words)


def _texts(turn: TextTurn) -> list[str]:
    return [clause.text for clause in turn.clauses]


def test_a_restart_while_their_model_writes_sends_the_words_joined_and_nothing_cancelled() -> None:
    fake = FakeAgent(
        [
            "Let me look. I am going through every ticket we have on file for you right now.",
            ANSWER,
        ],
        words_per_s=2.0,
    )

    async def scene() -> None:
        async with AgentCall(fake) as call:
            first = await call.user(ASKED)
            second = await call.user(MORE, during="agent_speaking")
            await call.advance(10.0)
            assert first.fate == "cut" and _texts(first) == ["Let me look."]
            assert _texts(second) == [ANSWER]

    asyncio.run(scene())
    assert fake.inputs == ((f"human:{ASKED}",), (f"human:{ASKED} {MORE}",))


def test_a_restart_after_a_finished_tool_keeps_its_result_and_never_runs_it_again() -> None:
    fake = FakeAgent(
        [FakeReply(calls=(SEARCH,)), FakeReply(text="Found it.", after_s=30.0), ANSWER],
        tools={"search": FakeTool(text="ticket 4521: open", after_s=1.0)},
    )

    async def scene() -> None:
        async with AgentCall(fake) as call:
            await call.user(ASKED)
            await call.advance(4.0)  # the tool finished; their model writes on it
            second = await call.say(MORE)
            await call.advance(10.0)
            assert _texts(second) == [ANSWER]

    asyncio.run(scene())
    assert fake.seen == (SEARCH,)
    assert fake.inputs[-1] == (
        f"human:{ASKED}",
        "ai: calls=['call-0-0']",
        "tool:ticket 4521: open for=call-0-0",
        f"human:{MORE}",
    )


def test_the_clients_stop_then_new_words_sends_the_new_words_alone() -> None:
    fake = FakeAgent([FakeReply(text=ANSWER, after_s=30.0), OPEN])

    async def scene() -> None:
        async with AgentCall(fake) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            await call.stop()
            hours = await call.user(HOURS)
            await call.advance(5.0)
            assert _texts(hours) == [OPEN]

    asyncio.run(scene())
    assert fake.inputs == ((f"human:{ASKED}",), (f"human:{HOURS}",))


def test_hold_on_said_alone_then_new_words_sends_the_new_words_alone() -> None:
    fake = FakeAgent([FakeReply(text=ANSWER, after_s=30.0), OPEN])

    async def scene() -> None:
        async with AgentCall(fake) as call:
            await call.user(ASKED)
            await call.advance(1.0)
            hold = await call.say("hold on")
            assert hold.fate == "command"
            hours = await call.user(HOURS)
            await call.advance(5.0)
            assert _texts(hours) == [OPEN]

    asyncio.run(scene())
    assert fake.inputs == ((f"human:{ASKED}",), (f"human:{HOURS}",))


def test_a_listening_sound_before_the_first_waiting_line_leaves_the_run_going() -> None:
    fake = FakeAgent([FakeReply(text=ANSWER, after_s=5.0)])

    async def scene() -> None:
        async with AgentCall(fake) as call:
            first = await call.user(ASKED)
            await call.advance(1.0)
            assert first.clauses == ()  # nothing of the reply played yet
            sound = await call.say("uh huh")
            assert sound.fate == "went_on"
            await call.advance(10.0)
            assert _texts(first)[-1] == ANSWER

    asyncio.run(scene())
    assert fake.inputs == ((f"human:{ASKED}",),)


def test_waiting_lines_play_while_a_slow_tool_runs() -> None:
    fake = FakeAgent(
        [FakeReply(text="Let me check.", calls=(SEARCH,)), ANSWER],
        tools={"search": FakeTool(text="ticket 4521: open", after_s=25.0)},
    )

    async def scene() -> None:
        async with AgentCall(fake) as call:
            turn = await call.user(ASKED)
            await call.advance(40.0)
            assert turn.fate == "answered"
            assert _texts(turn) == ["Let me check.", STILL, ANSWER]

    asyncio.run(scene())
    assert fake.seen == (SEARCH,)


def test_a_static_interrupt_says_the_fixed_line_and_the_next_turn_works() -> None:
    write = FakeCall(name="file_ticket", args={"what": "printer"})
    fake = FakeAgent(
        [FakeReply(text="I will file it.", calls=(write,)), OPEN],
        tools={"file_ticket": "Filed."},
    )

    async def scene() -> None:
        async with AgentCall(fake, graph=fake_graph(fake, interrupt_before=["tools"])) as call:
            paused = await call.user("File a ticket for the printer")
            await call.advance(5.0)
            assert _texts(paused) == ["I will file it.", CANNOT_SAY_LINES["en"]]
            hours = await call.user(HOURS)
            await call.advance(5.0)
            assert _texts(hours) == [OPEN]

    asyncio.run(scene())
    assert fake.seen == ()
    assert fake.inputs[-1] == (
        "human:File a ticket for the printer",
        "ai:I will file it. calls=['call-0-0']",
        f"tool:{STOPPED} for=call-0-0",
        f"human:{HOURS}",
    )
