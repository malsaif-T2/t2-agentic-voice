"""Plain text and Markdown (parse_text.py, D-149): the encodings taken and the one refused, each
block Markdown names, the lists' rules, and a type read from the content with its name's
extension matching (parse.py)."""

from __future__ import annotations

import pytest
from agent_lab.knowledge.parse import Block, ParseError, parse

MARKDOWN = """# Rules

Intro, over
two lines, with **strong** words, `code` and a [link](https://example.test/a).

## Fees

| Item | Price |
| --- | ---: |
| Bag | SAR 150 |

1. Open the site.
2. Choose a seat
   and pay.

- A bullet.
- Another.

After the list.

```
# not a heading
```
"""


def test_markdown_blocks_in_order_with_their_heading_paths() -> None:
    parsed = parse(MARKDOWN.encode(), name="rules.md")
    assert parsed.format == "markdown"
    assert parsed.blocks == (
        Block("heading", "Rules"),
        Block(
            "paragraph", "Intro, over two lines, with strong words, code and a link.", ("Rules",)
        ),
        Block("heading", "Fees", ("Rules",)),
        Block("table_row", "Item | Price", ("Rules", "Fees")),
        Block("table_row", "Bag | SAR 150", ("Rules", "Fees")),
        Block(
            "procedure",
            "Open the site.\nChoose a seat and pay.",
            ("Rules", "Fees"),
            ("Open the site.", "Choose a seat and pay."),
        ),
        Block("procedure", "A bullet.\nAnother.", ("Rules", "Fees"), ("A bullet.", "Another.")),
        Block("paragraph", "After the list.", ("Rules", "Fees")),
        Block("paragraph", "# not a heading", ("Rules", "Fees")),
    )


def test_plain_text_has_no_headings_or_tables_but_its_lists() -> None:
    text = "# A line\n| a | b |\n\n1. One\n2. Two\n"
    assert [(b.kind, b.text) for b in parse(text.encode(), name="notes.txt").blocks] == [
        ("paragraph", "# A line | a | b |"),
        ("procedure", "One\nTwo"),
    ]


def test_a_number_inside_a_paragraph_starts_no_list() -> None:
    """A wrapped line that starts with "35. " goes on with its paragraph; 1 starts a list, and
    after a blank line any number does."""
    text = "It costs SAR\n35. It is lovely.\n\n4. Four\n5. Five\n"
    assert [(b.kind, b.text) for b in parse(text.encode(), name="n.md").blocks] == [
        ("paragraph", "It costs SAR 35. It is lovely."),
        ("procedure", "Four\nFive"),
    ]


def test_a_list_ends_at_a_line_after_a_blank_one_and_a_lazy_line_goes_on_with_its_item() -> None:
    text = "1. One\nstill one\n\nA paragraph.\n"
    assert [(b.kind, b.text) for b in parse(text.encode(), name="n.md").blocks] == [
        ("procedure", "One still one"),
        ("paragraph", "A paragraph."),
    ]


@pytest.mark.parametrize(
    "data",
    [
        "مرحبا بكم".encode(),
        b"\xef\xbb\xbf" + "مرحبا بكم".encode(),
        "﻿مرحبا بكم".encode("utf-16-le"),
        "﻿مرحبا بكم".encode("utf-16-be"),
    ],
)
def test_utf8_and_utf16_by_its_mark_are_read(data: bytes) -> None:
    assert parse(data, name="hello.txt").blocks == (Block("paragraph", "مرحبا بكم"),)


@pytest.mark.parametrize(
    "data",
    [
        "مرحبا بكم".encode("cp1256"),  # Windows Arabic
        "Plain".encode("utf-16-le"),  # UTF-16 with no mark: NUL characters as UTF-8
    ],
)
def test_text_that_is_not_utf8_is_refused(data: bytes) -> None:
    with pytest.raises(ParseError) as refused:
        parse(data, name="hello.md")
    assert refused.value.fault == "not_utf8"


@pytest.mark.parametrize(
    ("data", "name"),
    [
        (b"%PDF-1.7 made-up", "made-up.txt"),
        (b"PK\x03\x04made-up", "made-up.md"),
        (b"Plain text.", "made-up.pdf"),
        (b"Plain text.", "made-up.docx"),
        (b"Plain text.", "made-up.xlsx"),
        (b"Plain text.", "made-up"),
    ],
)
def test_the_wrong_type_for_the_extension_is_refused(data: bytes, name: str) -> None:
    with pytest.raises(ParseError) as refused:
        parse(data, name=name)
    assert refused.value.fault == "unreadable"


def test_the_extension_is_read_in_any_case() -> None:
    assert parse(b"Text.", name="NOTES.TXT").format == "text"
    assert parse(b"Text.", name="notes.Markdown").format == "markdown"


def test_invisible_characters_are_dropped_and_presentation_forms_folded() -> None:
    """A bidi mark, a byte-order mark and a soft hyphen go; NFKC reads a presentation form, and
    no space is left before a mark."""
    text = "‏ﻻ­ تأخير ﹼ﻿"
    assert parse(text.encode(), name="t.txt").blocks[0].text == "لا تأخيرّ"
