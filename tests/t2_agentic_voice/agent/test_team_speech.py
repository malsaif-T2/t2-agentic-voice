"""A team's agent's text made speakable by rules only (agent/markdown_speech.py,
agent/team_speech.py; D-150): markdown marks, headings, list markers, tables, code marks, links,
bare URLs and emoji out, odd characters made plain, each line said as a clause; the same however
the text was cut into pieces, with nothing held past the word not yet ended (or a link not yet
whole); and each clause in the voice of its script, an Arabic one with the caller's register."""

from __future__ import annotations

import pytest
from t2_agentic_voice.agent.events import SpokenClause
from t2_agentic_voice.agent.markdown_speech import MAX_LINK, MarkdownSpeech
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.core.settings.tts import LanguageTag


def _speech(language: LanguageTag = "en", *, english: bool = True) -> TeamSpeech:
    return TeamSpeech(language=language, arabic="ar-SA", english=english, register="msa")


def _said(text: str, *, pieces: int = 0, language: LanguageTag = "en") -> list[str]:
    """`text`'s clauses, fed whole, or in pieces of `pieces` characters."""
    speech = _speech(language)
    size = pieces or len(text) or 1
    clauses: list[SpokenClause] = []
    for at in range(0, len(text), size):
        clauses += speech.feed(text[at : at + size])
    return [clause.text for clause in clauses + speech.close()]


ANSWER = (
    "## Reset your password\n\n"
    "To reset it:\n"
    "1. Open **Settings** — then *Security*.\n"
    '2) Press `Reset` and follow [the link](https://help.example.com/reset "Help").\n'
    "- Done \U0001f389\n\n"
    "| Plan | Price |\n"
    "|:---|---:|\n"
    "| Basic | 10 SAR |\n\n"
    "```\nreset --all\n```\n"
    "> More at https://help.example.com.\n"
    "“It’s quick”… 9–12 minutes, snake_case _kept_ __init__.\n"
)
SAID = [
    "Reset your password.",
    "To reset it: Open Settings, then Security.",  # whole sentences in English (D-077)
    "Press Reset and follow the link.",
    "Done.",
    "Plan, Price.",
    "Basic, 10 SAR.",
    "reset --all.",
    "More at.",
    '"It\'s quick"...',
    "9-12 minutes, snake_case kept init.",
]


@pytest.mark.parametrize("pieces", [0, 1, 2, 3, 7])
def test_a_markdown_answer_is_said_as_plain_speech_however_it_streams(pieces: int) -> None:
    assert _said(ANSWER, pieces=pieces) == SAID


def test_the_first_clause_is_given_before_the_rest_of_its_line_or_answer() -> None:
    speech = _speech()
    assert speech.feed("1. Open **Settings**. Then ") == [
        SpokenClause(text="Open Settings.", language="en")
    ]
    assert speech.feed("press Reset") == []
    assert [c.text for c in speech.close()] == ["Then press Reset"]


def test_a_link_is_held_until_whole_and_a_bracket_that_is_none_is_let_go() -> None:
    marks = MarkdownSpeech()
    assert marks.feed("see [the guide](https://x.example/") == "see "
    assert marks.feed("a) now ") == "the guide now "
    assert marks.feed("[1] and ") == "[1] and "
    assert marks.feed("[" + "x " * MAX_LINK).startswith("[x x")  # too long to be a link


def test_bars_and_marks_never_open_a_line_and_a_line_with_its_mark_gets_none() -> None:
    text = "| a | b |\nWhat now?\nYes:\n— fine\n"
    assert _said(text) == ["a, b.", "What now?", "Yes: fine."]
    assert _said(text, language="ar-SA") == ["a,", "b.", "What now?", "Yes:", "fine."]


@pytest.mark.parametrize(
    ("language", "english", "tags"),
    [
        ("ar-SA", True, ["ar-SA", "en", "en", "ar-SA"]),
        ("en", True, ["ar-SA", "en", "en", "ar-SA"]),
        ("ar-SA", False, ["ar-SA", "ar-SA", "ar-SA", "ar-SA"]),
    ],
)
def test_each_clause_is_tagged_by_its_script(
    language: LanguageTag, english: bool, tags: list[LanguageTag]
) -> None:
    speech = _speech(language, english=english)
    clauses = speech.feed("افتح Outlook الآن. Then press Reset. 14:00. شكراً. ") + speech.close()
    assert [c.language for c in clauses] == tags
    assert [c.caller_register for c in clauses] == [None if tag == "en" else "msa" for tag in tags]


def test_a_reply_whose_first_clause_has_no_letter_takes_the_replys_tag() -> None:
    speech = _speech("ar-SA")
    clauses = speech.feed("14:00. Then press Reset. ") + speech.close()
    assert [c.language for c in clauses] == ["ar-SA", "en"]


def test_a_line_apart_says_what_is_pending_first() -> None:
    speech = _speech()
    assert speech.feed("Let me ") == []
    assert [c.text for c in speech.line("Searching the guides.")] == [
        "Let me",
        "Searching the guides.",
    ]
