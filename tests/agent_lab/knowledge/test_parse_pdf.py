"""A PDF's text and blocks (parse_pdf.py, pdf_lines.py, D-149) on made-up PDFs: an Arabic line's
reading order, a page made reversed flagged, headings by size, items by their numbers, and each
refusal (scanned, a password, past the page cap, the owner's 300, before any text is read, not
a PDF). The set's six PDFs are K4's (test_set_documents.py)."""

from __future__ import annotations

import re

import pytest
from agent_lab.definition_fields import LIMITS
from agent_lab.knowledge import parse_pdf
from agent_lab.knowledge.parse import ParseError, parse
from agent_lab.knowledge.pdf_lines import reading_order

from tests.agent_lab.knowledge.pdf_support import Drawn, blank_pdf, scanned_pdf, text_pdf

ARABIC = [
    "ذهب الطالب إلى المدرسة في الصباح من البيت",
    "وجلس على الكرسي مع صديقه الذي يحب هذه المادة",
]


LTR_RUN = re.compile(r"[A-Za-z0-9٠-٩]+(?:[ .:,٬-]*[A-Za-z0-9٠-٩]+)*")


def drawn(line: str) -> str:
    """`line` as a browser draws a right-to-left line, left to right, for the simple lines
    below: its characters reversed, each run of Latin letters and digits kept as written."""
    return LTR_RUN.sub(lambda m: m.group()[::-1], line)[::-1]


@pytest.mark.parametrize(
    "line",
    [
        "تعمل العيادات من 8 صباحًا حتى 11 مساءً.",
        "يدفع عبر Apple Pay أو نقدًا",
        "الإجازة ٢١ يومًا، وتصبح ٣٠ يومًا بعد ٥ سنوات.",
        "بين ٧:٣٠ و٩:٣٠ صباحًا، بحد أقصى ٨٬٠٠٠ ريال",
        "رسوم الكشف (ريال) عبر تطبيق «واحتي» اليوم",
        "الطرازات MP-18 وMP-24 فقط",
    ],
)
def test_a_right_to_left_line_reads_in_its_order(line: str) -> None:
    """Digits, Latin and number separators kept left to right, the paired marks unmirrored."""
    mirrored = drawn(line).translate(str.maketrans("()«»", ")(»«"))
    assert reading_order(mirrored) == line


def test_a_left_to_right_line_reads_an_arabic_word_in_its_order() -> None:
    assert reading_order("The word " + "مرحبا"[::-1] + " means hello") == (
        "The word مرحبا means hello"
    )


def test_arabic_lines_read_in_order_and_no_page_is_flagged() -> None:
    parsed = parse(text_pdf([ARABIC, ["An English line, then a number: 42."]]), name="made-up.pdf")
    assert [b.text for b in parsed.blocks] == [
        " ".join(ARABIC),
        "An English line, then a number: 42.",
    ]
    assert ([b.page for b in parsed.blocks], parsed.reversed_pages) == ([1, 2], ())


def test_a_page_made_reversed_is_flagged_and_kept_as_it_came() -> None:
    parsed = parse(text_pdf([ARABIC, ARABIC], reversed_pages=frozenset({2})), name="m.pdf")
    assert parsed.reversed_pages == (2,)
    assert parsed.blocks[1].text == " ".join(line[::-1] for line in ARABIC)


def test_larger_fonts_are_headings_and_numbered_lines_a_procedure() -> None:
    page: list[Drawn] = [
        ("Booking Rules", 18.0),
        "The body text of the rules, the most of the page by its characters.",
        ("Online", 14.0),
        "To book online:",
        "1. Open the site.",
        "2. Choose a seat.",
    ]
    parsed = parse(text_pdf([page]), name="rules.pdf")
    assert [(b.kind, b.text, b.heading_path) for b in parsed.blocks] == [
        ("heading", "Booking Rules", ()),
        ("paragraph", page[1], ("Booking Rules",)),
        ("heading", "Online", ("Booking Rules",)),
        ("paragraph", "To book online:", ("Booking Rules", "Online")),
        ("procedure", "\n".join(STEPS), ("Booking Rules", "Online")),
    ]
    assert parsed.blocks[-1].items == STEPS


STEPS = ("Open the site.", "Choose a seat.")


def test_a_number_that_does_not_go_on_a_list_starts_a_line_of_text() -> None:
    """A wrapped line that starts with "35. " is text: a list starts at 1 or goes on in order."""
    parsed = parse(text_pdf([["It costs SAR", "35. It is a lovely drink to share."]]), name="m.pdf")
    assert [(b.kind, b.text) for b in parsed.blocks] == [
        ("paragraph", "It costs SAR 35. It is a lovely drink to share.")
    ]


@pytest.mark.parametrize("data", [scanned_pdf(2), blank_pdf(2)], ids=["images", "blank"])
def test_a_pdf_with_no_text_is_refused_as_scanned(data: bytes) -> None:
    """A page of an image (K4) holds no text, as a blank page holds none."""
    with pytest.raises(ParseError) as refused:
        parse(data, name="scan.pdf")
    assert refused.value.fault == "scanned"


def test_a_pdf_with_too_little_text_a_page_is_refused_as_scanned() -> None:
    """Under 20 characters a page on average: a scan with a printed page number."""
    with pytest.raises(ParseError) as refused:
        parse(text_pdf([["Page 1"], ["Page 2"], ["Page 3"]]), name="scan.pdf")
    assert refused.value.fault == "scanned"


def test_a_pdf_with_a_password_is_refused() -> None:
    with pytest.raises(ParseError) as refused:
        parse(text_pdf([ARABIC], password="made-up-secret"), name="locked.pdf")
    assert refused.value.fault == "password"


def test_a_pdf_locked_only_against_changes_is_read() -> None:
    """Encrypted with an empty password, as a viewer opens it with none."""
    parsed = parse(text_pdf([ARABIC], password=""), name="open.pdf")
    assert parsed.blocks[0].text == " ".join(ARABIC)


def test_the_page_cap_is_the_owners_and_the_one_the_page_shows() -> None:
    """300 pages (the owner's of 2026-11-30, open question 3: T2 indexes about 2.8 s a page, and
    the 100-page PDF parsed in 8.1 to 14.9 s against the parser's 60 s), as `GET /api/defaults`
    serves it."""
    assert parse_pdf.PAGES_CAP == LIMITS.pdf_pages == 300


def test_a_pdf_past_its_page_cap_is_refused_before_its_text_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def never(*_: object) -> list[object]:
        raise AssertionError("a page's text was read")

    monkeypatch.setattr(parse_pdf, "page_lines", never)
    with pytest.raises(ParseError) as refused:
        parse(blank_pdf(parse_pdf.PAGES_CAP + 1), name="long.pdf")
    assert refused.value.fault == "too_large"


@pytest.mark.parametrize("data", [b"%PDF-1.7\nnot a PDF at all", b"%PDF-"])
def test_a_pdf_that_is_not_whole_is_unreadable(data: bytes) -> None:
    with pytest.raises(ParseError) as refused:
        parse(data, name="broken.pdf")
    assert refused.value.fault == "unreadable"
