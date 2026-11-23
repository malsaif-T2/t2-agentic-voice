"""An agent's Arabic held by the register it was put with (api/call_agents.py's `put(agent, *,
register=...)`, D-141, by the owner's answer to plan 012's open question 3: one Arabic an agent,
Saudi Najdi `ar-SA` or MSA `ar`, held for the whole call, no caller matching): two agents on one
runtime, an `ar` one put with "msa" and an `ar-SA` one with "saudi", each get their own held
section, reply lines, notices and number words, whatever register their caller speaks; the
runtime's settings are untouched. Every sentence is written for the test."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from t2_agentic_voice.agent.events import SpokenClause
from t2_agentic_voice.agent.prompt import (
    HELD_SAUDI_SECTION,
    LANGUAGE_LINES,
    MSA_LANGUAGE_LINE,
    MSA_SECTION,
    NO_MORE_TOOLS,
)
from t2_agentic_voice.agent.talker import ChatTalker, TalkerCall
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.identity import Caller
from t2_agentic_voice.core.settings.llm import LlmSettings
from t2_agentic_voice.domain.declaration import Language
from t2_agentic_voice.domain.text.arabic_numbers import Register
from t2_agentic_voice.domain.text.spoken_text import speak_text

from tests.t2_agentic_voice.agent.chat_support import FakeChat, reply, said
from tests.t2_agentic_voice.api.agent_support import NAME, OTHER, choose, harness, lab, setup_of
from tests.t2_agentic_voice.api.choice_support import choice_settings
from tests.t2_agentic_voice.api.runtime_support import joined, offered, serving
from tests.t2_agentic_voice.fakes import FakeClock

pytestmark = pytest.mark.usefixtures("patched_stores")

CALLER = Caller(subject="caller-1")
NAJDI = "ودي أحجز الحين موعد"  # wddi, al-heen: Saudi forms
MSA_WORDS = "أريد أن أحجز موعدا"  # ureed: a form only MSA says
CLAUSE = "موعدك الساعة 09:10 صباحاً."
MSA_AGENT = lab(languages=[Language.arabic(greeting="مرحبا، أنا مساعد المواعيد.")])
SAUDI_AGENT = lab(OTHER, languages=[Language.saudi_arabic(greeting="هلا، معك مساعد المواعيد.")])


def _replied(talker: object, words: str) -> tuple[str, str, SpokenClause]:
    """The section and the line that end the request of a reply to `words`, and its clause."""
    assert isinstance(talker, ChatTalker)
    model = talker.model
    assert isinstance(model, FakeChat)
    events = reply(talker, TalkerTurn(turn_id=1, words=words, language="ar"))
    (request,) = model.requests[-1:]
    section = request.messages[0].content.rsplit("\n\n", 1)[1]
    (clause,) = [e for e in events if isinstance(e, SpokenClause)]
    return section, request.messages[-1].content, clause


def test_two_agents_on_one_runtime_are_each_held_in_their_own_register(tmp_path: Path) -> None:
    chat = FakeChat(said(CLAUSE), said(CLAUSE))
    settings = choice_settings(tmp_path, llm=LlmSettings(reply_line_always=True))
    rig = harness(tmp_path, chat=chat, settings=settings)
    agents = rig.runtime.call_agents
    assert agents.put(MSA_AGENT, register="msa") == 1
    assert agents.put(SAUDI_AGENT, register="saudi") == 1
    talkers: dict[str, tuple[ChatTalker, str, Language, Register | None]] = {}

    async def scene() -> None:
        async with serving(rig.app()) as http:
            for name, words in ((NAME, NAJDI), (OTHER, MSA_WORDS)):  # the other register's caller
                call_id, secret = await joined(http)
                assert (await choose(http, call_id, secret, agent=name)).status_code == 204
                assert (await offered(http, call_id, secret)).status_code == 200
                setup = setup_of(rig, call_id, rig.calls.offers[call_id][3], CALLER)
                talker = setup.talker
                assert isinstance(talker, ChatTalker)
                fresh = ChatTalker(  # on the test's clock, as the session's would be
                    talker.agent,
                    model=talker.model,
                    runner=talker.runner,
                    settings=talker.settings,
                    call=TalkerCall(call_id=call_id, caller=CALLER, language=setup.language.tag),
                    clock=FakeClock(),
                )
                register = setup.settings.words.fixed_register
                talkers[name] = (fresh, words, setup.language, register)

    asyncio.run(scene())
    found = {
        name: (*_replied(talker, words), language, register)
        for name, (talker, words, language, register) in talkers.items()
    }
    msa_section, msa_line, msa_clause, msa_language, msa_held = found[NAME]
    saudi_section, saudi_line, saudi_clause, saudi_language, saudi_held = found[OTHER]
    assert (msa_held, saudi_held) == ("msa", "saudi")
    # A tool-less agent's one request is its turn's last: its line opens with NO_MORE_TOOLS.
    msa_said = f"{NO_MORE_TOOLS} {MSA_LANGUAGE_LINE}"
    assert (msa_section, msa_line) == (MSA_SECTION, msa_said)  # to a Najdi caller
    saudi_said = f"{NO_MORE_TOOLS} {LANGUAGE_LINES['ar-SA']}"
    assert (saudi_section, saudi_line) == (HELD_SAUDI_SECTION, saudi_said)  # to an MSA caller
    assert msa_language.notices == Language.arabic(greeting="x").notices  # MSA's
    assert saudi_language.notices == Language.saudi_arabic(greeting="x").notices  # Saudi's
    assert msa_language.notices != saudi_language.notices
    assert (msa_clause.caller_register, saudi_clause.caller_register) == ("msa", "saudi")
    msa_words = speak_text(msa_clause.text, language="ar", register=msa_clause.caller_register)
    saudi_words = speak_text(
        saudi_clause.text, language="ar-SA", register=saudi_clause.caller_register
    )
    assert msa_words == "موعدك الساعة التاسعة وعشر دقائق صباحاً."  # its part said once
    assert saudi_words == "موعدك الساعة تسع وعشر دقايق صباحاً."
    assert rig.settings.words.fixed_register is None  # the runtime's own untouched
    assert rig.runtime._settings is rig.settings
