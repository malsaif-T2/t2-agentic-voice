"""A team's agent's text made speakable by rules only (agent/markdown_speech.py,
agent/team_speech.py; D-150, D-156): markdown marks, headings, list markers, tables, code marks,
links, bidi marks and emoji out, a bare URL said as its site, odd characters made plain, each line
said as a clause; the same however the text was cut into pieces, with nothing held past the word
not yet ended (or a link not yet whole); and each clause in the voice of its script, an Arabic
one with the caller's register, a quoted Arabic run in an English clause a clause of its own."""

from __future__ import annotations

import pytest
from t2_agentic_voice.agent.events import SpokenClause
from t2_agentic_voice.agent.markdown_speech import MAX_LINK, MarkdownSpeech
from t2_agentic_voice.agent.team_speech import TeamSpeech
from t2_agentic_voice.core.settings.tts import LanguageTag

from tests.t2_agentic_voice.team_agent.replicas import isolated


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
    "More at help.example.com.",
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


def _clauses(text: str, language: LanguageTag = "en") -> list[tuple[str, LanguageTag]]:
    """`text`'s clauses, fed whole, each with the tag it is said in."""
    speech = _speech(language)
    return [(c.text, c.language) for c in speech.feed(text) + speech.close()]


def test_bidi_marks_are_taken_out_before_any_rule() -> None:
    """R2's numbers in bidi isolates, and the marks pasted Arabic carries (D-156)."""
    assert _said(isolated("Stock is 12000 units, 3 left.")) == ["Stock is 12000 units, 3 left."]
    # every mark removed, each written as its escape: RLM, LRM, LRI, PDI, ALM, RLE, PDF, LRE,
    # LRO, RLO, RLI, FSI
    marked = "\u200fالمخزون\u200e \u206612000\u2069\u061c"
    marked += " \u202bوحدة\u202c.\u202a\u202d\u202e\u2067\u2068"
    assert _said(marked, language="ar-SA") == ["المخزون 12000 وحدة."]


@pytest.mark.parametrize("pieces", [0, 1, 4])
@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("Click Send on https://www.amazon.sa/dp/B0X?ref=1.", "Click Send on amazon.sa."),
        ("More at https://help.example.com.", "More at help.example.com."),
        ("Log in at <http://user@Portal.Example.com:8443/login>!", "Log in at portal.example.com!"),
        ("See www.Example.org/a/b, then call.", "See example.org, then call."),
    ],
)
def test_a_bare_url_is_said_as_its_site_its_marks_kept(text: str, said: str, pieces: int) -> None:
    assert _said(text, pieces=pieces) == [said]


def test_a_quoted_arabic_run_in_an_english_clause_is_a_clause_in_the_arabic_voice() -> None:
    send = "إرسال"  # irsaal, send
    assert _clauses(f"Press «{send}» to send.") == [
        ("Press", "en"),
        (send, "ar-SA"),
        ("to send.", "en"),
    ]
    assert _clauses(f"Press \u201c{send}\u201d, then wait.") == [  # curly quotes
        ("Press", "en"),
        (send, "ar-SA"),
        ("then wait.", "en"),
    ]
    # a mark alone after it joins it, so the last clause still ends with the question mark
    assert _clauses(f"Do you want «{send}»?") == [("Do you want", "en"), (f"{send}?", "ar-SA")]
    # an English part with digits and no letter after it stays in the English voice
    assert _clauses(f"Is it «{send}», 5?") == [("Is it", "en"), (send, "ar-SA"), ("5?", "en")]


def test_a_latin_name_or_a_quote_inside_an_arabic_sentence_stays_one_arabic_clause() -> None:
    open_now = 'افتح "Outlook" الآن.'  # iftah, al-aan
    press = "اضغط «إرسال»."  # idghat
    assert _clauses(open_now, "ar-SA") == [(open_now, "ar-SA")]
    assert _clauses(press, "ar-SA") == [(press, "ar-SA")]
    assert _clauses("Open «Outlook» now.") == [("Open «Outlook» now.", "en")]
