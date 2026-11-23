"""A call held in one register (`words.fixed_register`, D-125), in either Arabic tag
(agent/prompt.py, D-141, by the owner's answer to plan 012's open question 3): a held MSA reply's
section and lines ask for MSA whether the reply is `ar-SA` or `ar`, where G19's offline count of
2026-11-23 found an `ar` reply's section asking for Saudi unless the caller spoke MSA; a held
Saudi one's ask for Saudi in either tag; a call not held reads as it did, in every tag. The
talker's requests read the same, a Najdi caller of an MSA-held `ar` call included. Every
sentence is written for the test."""

from __future__ import annotations

from typing import Any

import pytest
from t2_agentic_voice.actions.knowledge import NAME, knowledge_tool
from t2_agentic_voice.agent.prompt import (
    HELD_SAUDI_SECTION,
    LANGUAGE_LINES,
    LANGUAGE_SECTIONS,
    MSA_LANGUAGE_LINE,
    MSA_REPLY_LINE,
    MSA_SECTION,
    REPLY_LINES,
    language_section,
    reply_line,
)
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import TalkerTurn
from t2_agentic_voice.core.settings.llm import LlmSettings
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.words import WordSettings
from t2_agentic_voice.domain.ports.knowledge import Passage
from t2_agentic_voice.testing.knowledge_fake import FakeKnowledgeBase

from tests.t2_agentic_voice.agent.chat_support import FakeChat, call, calls, reply, said, talker

NAJDI = "ودي أحجز الحين رحلة الساعة 09:10"  # wddi, al-heen: Saudi forms
MSA_WORDS = "أريد أن أحجز رحلة إلى جدة"  # ureed: a form only MSA says
PASSAGE = Passage(id="made-up-ar-007", title="الرحلات", text="رحلة الساعة 09:10 متاحة.", score=0.7)


@pytest.mark.parametrize("tag", ["ar-SA", "ar"])
def test_a_held_register_asks_for_itself_in_either_arabic_tag(tag: LanguageTag) -> None:
    assert language_section(tag, "msa", held=True) == MSA_SECTION
    assert language_section(tag, "saudi", held=True) == HELD_SAUDI_SECTION
    assert reply_line(tag, "msa", held=True) == MSA_REPLY_LINE
    assert reply_line(tag, "msa", held=True, after_results=False) == MSA_LANGUAGE_LINE
    assert reply_line(tag, "saudi", held=True) == REPLY_LINES["ar-SA"]
    assert reply_line(tag, "saudi", held=True, after_results=False) == LANGUAGE_LINES["ar-SA"]


def test_english_and_a_call_not_held_read_as_they_did() -> None:
    for register in ("saudi", "msa"):
        for held in (False, True):
            assert language_section("en", register, held=held) == LANGUAGE_SECTIONS["en"]
            assert reply_line("en", register, held=held) == REPLY_LINES["en"]
        assert language_section("ar", register) == LANGUAGE_SECTIONS["ar"]  # as before
        assert reply_line("ar", register) == REPLY_LINES["ar"]
    assert language_section("ar-SA", "msa") == MSA_SECTION
    assert language_section("ar-SA", "saudi") == LANGUAGE_SECTIONS["ar-SA"]


def _requests(words: str, call_language: LanguageTag, held: WordSettings, **llm: Any) -> FakeChat:
    """The requests of one turn of a call in `call_language` held by `held`: a search, then a
    reply."""
    model = FakeChat(calls(call(NAME, query="رحلة")), said("تمام."))
    search = knowledge_tool(FakeKnowledgeBase([PASSAGE]), description="Search the flights.")
    settings = VoiceSettings(env="test", words=held, llm=LlmSettings(**llm))
    chat = talker(model, search, language=call_language, settings=settings)
    reply(chat, TalkerTurn(turn_id=1, words=words, language="ar"))
    return model


def _ends(model: FakeChat) -> tuple[list[str], list[str]]:
    """Each request's section (its prompt's last part) and its last system line past the prompt."""
    sections = [r.messages[0].content.rsplit("\n\n", 1)[1] for r in model.requests]
    lines = [r.messages[-1].content for r in model.requests if r.messages[-1].role == "system"]
    return sections, lines


def test_an_msa_held_ar_call_asks_a_najdi_caller_for_msa_in_its_section_and_lines() -> None:
    held = WordSettings(fixed_register="msa")
    sections, lines = _ends(_requests(NAJDI, "ar", held))
    assert sections == [MSA_SECTION, MSA_SECTION] and lines == [MSA_REPLY_LINE]
    always = _requests(NAJDI, "ar", held, reply_line_always=True)
    assert _ends(always)[1] == [MSA_LANGUAGE_LINE, MSA_REPLY_LINE]
    loose, _ = _ends(_requests(NAJDI, "ar", WordSettings()))  # not held: as before
    assert loose == [LANGUAGE_SECTIONS["ar"]] * 2


def test_a_saudi_held_call_asks_an_msa_caller_for_saudi_in_either_tag() -> None:
    held = WordSettings(fixed_register="saudi")
    for tag in ("ar-SA", "ar"):
        sections, lines = _ends(_requests(MSA_WORDS, tag, held))
        assert sections == [HELD_SAUDI_SECTION] * 2 and lines == [REPLY_LINES["ar-SA"]], tag
