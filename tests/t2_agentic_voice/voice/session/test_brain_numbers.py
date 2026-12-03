"""How a talker's clause's digits are sent in a call with a brain (voice/session/open_reply.py's
`speech_of`; D-156, plan 015's gap 9): a run of five digits or more is an ID only when cued or
joined to letters or a hyphen, so their "12000 units" is said as a number, and their ticket
"T-MOCK-20261202-0001" digit by digit. Our own talker's clauses are sent as before, every such
run an ID. Both with the numbers as written and by register. The talkers are the tests' fakes,
and every text is made up."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from t2_agentic_voice import TeamTurn
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.settings.tts import SpokenNumbers
from t2_agentic_voice.domain.declaration import VoiceAgent
from t2_agentic_voice.domain.text.speaking import speak_id
from t2_agentic_voice.voice.session.commands import Speak

from tests.t2_agentic_voice.agent.brain_support import brain_agent
from tests.t2_agentic_voice.voice.session.session_support import greeted
from tests.t2_agentic_voice.voice.session.talker_support import AGENT, answer, talked, talker_call

CLAUSE = "Stock is 12000 units, ticket T-MOCK-20261202-0001."
TICKET = f"T-MOCK-{speak_id('20261202', language='en')}-{speak_id('0001', language='en')}."


async def _hi(turn: TeamTurn) -> AsyncIterator[str]:
    del turn
    yield "Hi."


def _sent(settings: VoiceSettings, agent: VoiceAgent, numbers: SpokenNumbers) -> list[str]:
    """What the clause of turn 0's reply (reply 1) is sent as, in a call of `agent`, its
    numbers said as `numbers` asks."""
    tts = settings.tts.model_copy(update={"spoken_numbers": numbers})
    io, _session, _talker = talker_call(
        settings.model_copy(update={"tts": tts}), lambda turn: answer(CLAUSE), agent=agent
    )

    async def drive() -> None:
        await greeted(io)
        await talked(io, 0, "Made-up request.")

    asyncio.run(drive())
    return [speak.text for speak in io.commands.of(Speak) if speak.reply_id == 1]


@pytest.mark.parametrize("numbers", ["as_written", "by_register"])
def test_a_brains_long_number_is_a_number_and_its_ticket_an_id(
    settings: VoiceSettings, numbers: SpokenNumbers
) -> None:
    assert _sent(settings, brain_agent(_hi), numbers) == [
        f"Stock is twelve thousand units, ticket {TICKET}"
    ]


@pytest.mark.parametrize("numbers", ["as_written", "by_register"])
def test_our_own_talkers_long_number_is_still_an_id(
    settings: VoiceSettings, numbers: SpokenNumbers
) -> None:
    stock = speak_id("12000", language="en")
    assert _sent(settings, AGENT, numbers) == [f"Stock is {stock} units, ticket {TICKET}"]
