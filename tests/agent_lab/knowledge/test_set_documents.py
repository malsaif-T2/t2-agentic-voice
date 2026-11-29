"""Plan 013's K4, the parsers' fidelity, over the set's six documents in all three types
(apps/agent-lab/evals/knowledge/documents/, frozen with the set; never edited here): the text
from Word and from Markdown equal to the written text after normalization, from PDF at least
0.98 of its characters by a similarity ratio; no page of the six flagged reversed; and every
procedure and every table row of the six whole in one chunk, a procedure's chunk giving its
items as its steps.

The written text is the questions file's (questions.toml, `span`): the Markdown with its marks
(`**`, `|`, `#`, list numbers and bullets) removed and one space between words, read here from
the Markdown's lines, not by the parser under test. The normalization is NFKC and whitespace
made one space; a table row's cells, which the parser joins by " | ", are read with a space
between them, as the written text has them.
"""

from __future__ import annotations

import functools
import re
import unicodedata
from pathlib import Path

import pytest
from agent_lab.knowledge.chunk import MAX_CHARS, Chunk, chunk
from agent_lab.knowledge.parse import ParsedDocument, parse
from rapidfuzz import fuzz

DOCUMENTS = Path(__file__).parents[3] / "apps/agent-lab/evals/knowledge/documents"
NAMES = ("clinic", "hr", "warranty", "baggage", "guide", "cafe")
TYPES = ("md", "docx", "pdf")
PDF_RATIO = 98.0

_DIVIDER = re.compile(r"\|(\s*:?-+:?\s*\|)+")
_MARKER = re.compile(r"(?:\d+\.|-)\s+")


def normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


@functools.cache
def written_lines(name: str) -> tuple[tuple[str, str], ...]:
    """The Markdown's lines as (kind, text): "row", "item" (a list item's first line), "more"
    (an item's indented line), "blank" or "text", each without its marks."""
    lines: list[tuple[str, str]] = []
    for raw in (DOCUMENTS / f"{name}.md").read_bytes().decode("utf-8").split("\n"):
        line = raw.strip().replace("**", "")
        if not line:
            lines.append(("blank", ""))
        elif _DIVIDER.fullmatch(line):
            continue
        elif line.startswith("|"):
            lines.append(("row", " ".join(c.strip() for c in line.strip("|").split("|"))))
        elif marker := _MARKER.match(line):
            lines.append(("item", line[marker.end() :]))
        elif raw.startswith("  ") and lines and lines[-1][0] in ("item", "more"):
            lines.append(("more", line))
        else:
            lines.append(("text", re.sub(r"^#{1,6}\s+", "", line)))
    return tuple(lines)


def written(name: str) -> str:
    return normalized("\n".join(text for _, text in written_lines(name)))


def written_wholes(name: str) -> list[str]:
    """Each procedure (a run of list items) and each table row, as the written text has it."""
    wholes: list[str] = []
    run: list[str] = []
    for kind, text in written_lines(name):
        if kind in ("item", "more"):
            run.append(text)
            continue
        if run:
            wholes.append(normalized(" ".join(run)))
            run = []
        if kind == "row":
            wholes.append(normalized(text))
    if run:
        wholes.append(normalized(" ".join(run)))
    return wholes


@functools.cache
def parsed(name: str, kind: str) -> ParsedDocument:
    return parse((DOCUMENTS / f"{name}.{kind}").read_bytes(), name=f"{name}.{kind}")


@functools.cache
def chunked(name: str, kind: str) -> tuple[Chunk, ...]:
    return chunk(f"doc-{name}", parsed(name, kind))


def extracted(document: ParsedDocument) -> str:
    return normalized("\n".join(b.text.replace(" | ", " ") for b in document.blocks))


@pytest.mark.parametrize("kind", ["md", "docx"])
@pytest.mark.parametrize("name", NAMES)
def test_word_and_markdown_read_as_the_written_text(name: str, kind: str) -> None:
    assert extracted(parsed(name, kind)) == written(name)


@pytest.mark.parametrize("name", NAMES)
def test_a_pdf_keeps_its_characters(name: str) -> None:
    assert fuzz.ratio(written(name), extracted(parsed(name, "pdf"))) >= PDF_RATIO


@pytest.mark.parametrize("kind", TYPES)
@pytest.mark.parametrize("name", NAMES)
def test_no_page_of_the_set_is_flagged_reversed(name: str, kind: str) -> None:
    assert parsed(name, kind).reversed_pages == ()


@pytest.mark.parametrize("kind", TYPES)
@pytest.mark.parametrize("name", NAMES)
def test_every_procedure_and_table_row_is_whole_in_one_chunk(name: str, kind: str) -> None:
    wholes = written_wholes(name)
    texts = [normalized(c.text.replace(" | ", " ")) for c in chunked(name, kind)]
    assert wholes and all(len(whole) <= MAX_CHARS for whole in wholes)
    assert [w for w in wholes if not any(w in text for text in texts)] == []


@pytest.mark.parametrize("kind", TYPES)
@pytest.mark.parametrize("name", NAMES)
def test_each_procedure_read_gives_its_items_as_its_chunks_steps(name: str, kind: str) -> None:
    procedures = [b for b in parsed(name, kind).blocks if b.kind == "procedure"]
    steps = {c.steps for c in chunked(name, kind)}
    assert procedures and all(p.items in steps for p in procedures)


@pytest.mark.parametrize("kind", TYPES)
@pytest.mark.parametrize("name", NAMES)
def test_each_chunk_is_within_the_most_and_its_id_its_own(name: str, kind: str) -> None:
    chunks = chunked(name, kind)
    assert all(0 < len(c.text) <= MAX_CHARS for c in chunks)
    assert len({c.id for c in chunks}) == len(chunks)
