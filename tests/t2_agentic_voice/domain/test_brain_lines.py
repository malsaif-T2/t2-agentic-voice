"""The fixed lines of an agent with a brain (domain/brain_lines.py, D-150, D-153): each language of
a brain agent gets the library's wording of each waiting line, and of the line for a pause its
brain cannot say (`cannot_say`), its team gave none of, key by key, while the presets, the team's
own languages and every agent with no brain stay as they were; the phrase cache declares both
waiting lines for a brain agent, never the pause's line, which is said as a clause, and none for
an agent whose tools name none."""

from __future__ import annotations

from collections.abc import AsyncIterator

from t2_agentic_voice import Language, TeamTurn, VoiceAgent
from t2_agentic_voice.domain.brain_lines import CANNOT_SAY, CANNOT_SAY_LINES, WAITING_LINES
from t2_agentic_voice.domain.fixed_phrases import fixed_phrases


async def _answer(turn: TeamTurn) -> AsyncIterator[str]:
    del turn
    yield "Hi."


def test_a_brain_agents_languages_get_each_line_their_team_gave_none_of() -> None:
    own = Language.english(greeting="Hi.", progress={"working": "Hold on a sec."})
    saudi = Language.saudi_arabic(greeting="هلا.")
    agent = VoiceAgent(name="team", languages=[own, saudi], brain=_answer)
    english, arabic = agent.languages
    assert dict(english.progress) == {
        "working": "Hold on a sec.",
        "still": WAITING_LINES["still"]["en"],
        "cannot_say": "I can't finish that on this call.",
    }
    assert dict(arabic.progress) == {
        **{key: lines["ar-SA"] for key, lines in WAITING_LINES.items()},
        CANNOT_SAY: CANNOT_SAY_LINES["ar-SA"],
    }
    assert dict(own.progress) == {"working": "Hold on a sec."}  # the team's language as given
    assert dict(saudi.progress) == {} == dict(Language.english(greeting="Hi.").progress)


def test_the_pauses_line_is_the_teams_own_when_given_and_one_a_language() -> None:
    own = Language.arabic(greeting="أهلاً.", progress={CANNOT_SAY: "اتصل بنا لاحقاً."})
    (arabic,) = VoiceAgent(name="team", languages=[own], brain=_answer).languages
    assert arabic.progress[CANNOT_SAY] == "اتصل بنا لاحقاً."
    assert set(CANNOT_SAY_LINES) == {"ar-SA", "ar", "en"}
    assert CANNOT_SAY_LINES["ar-SA"] == "ما أقدر أكمّل هذا الطلب في المكالمة."
    assert CANNOT_SAY_LINES["ar"] == "لا أستطيع إكمال هذا الطلب في هذه المكالمة."


def test_an_agent_with_no_brain_keeps_its_languages_as_given() -> None:
    languages = [Language.english(greeting="Hi.")]
    assert dict(VoiceAgent(name="echo", languages=languages).languages[0].progress) == {}
    talker = VoiceAgent(name="talker", languages=languages, instructions="Answer briefly.")
    assert dict(talker.languages[0].progress) == {}


def test_the_phrase_cache_declares_a_brain_agents_waiting_lines_and_no_one_elses() -> None:
    languages = [Language.english(greeting="Hi."), Language.arabic(greeting="أهلاً.")]
    agent = VoiceAgent(name="team", languages=languages, brain=_answer)
    declared = {(p.key, p.text, p.language) for p in fixed_phrases(agent) if p.kind == "progress"}
    assert declared == {
        (key, line, tag)
        for key, lines in WAITING_LINES.items()
        for tag, wordings in lines.items()
        if tag in ("en", "ar")
        for line in wordings
    }
    talker = VoiceAgent(name="talker", languages=languages, instructions="Answer briefly.")
    assert [p for p in fixed_phrases(talker) if p.kind == "progress"] == []
