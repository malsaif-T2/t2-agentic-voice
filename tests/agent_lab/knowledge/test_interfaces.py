"""The documents' parsers', chunker's and normalizer's interfaces (agent_lab/knowledge/, D-149):
each parse refusal has our words, which name no document, and crosses back whole from the
parser's child process; the names the index builds on are where it imports them."""

from __future__ import annotations

import pickle
from typing import get_args

import pytest
from agent_lab.knowledge import chunk, parse, parsed
from agent_lab.knowledge.parse import Block, ParsedDocument, ParseError, ParseFault

PARSED = ParsedDocument(format="text", blocks=(Block(kind="paragraph", text="Made-up text."),))


@pytest.mark.parametrize("fault", get_args(ParseFault))
def test_each_refusal_has_our_words(fault: ParseFault) -> None:
    refused = ParseError(fault)
    assert (refused.fault, str(refused)) == (fault, refused.message)
    assert refused.message.endswith(".") and "made-up" not in refused.message


@pytest.mark.parametrize("fault", get_args(ParseFault))
def test_a_refusal_and_a_parsed_document_cross_back_from_the_parsers_process(
    fault: ParseFault,
) -> None:
    """The parser runs in a child process (jobs.py): what it answers or raises is pickled."""
    back = pickle.loads(pickle.dumps(ParseError(fault)))  # noqa: S301 - loads only bytes it dumped
    assert (type(back), back.fault, back.message) == (ParseError, fault, ParseError(fault).message)
    assert pickle.loads(pickle.dumps(PARSED)) == PARSED  # noqa: S301 - loads only bytes it dumped


def test_text_that_is_not_utf8_has_a_fault_of_its_own() -> None:
    assert "not_utf8" in get_args(ParseFault)
    assert "UTF-8" in ParseError("not_utf8").message


def test_the_names_built_on_are_parses_own() -> None:
    """The index imports the types from parse.py; they are parsed.py's, re-exported."""
    for name in ("Block", "ParsedDocument", "ParseError"):
        assert getattr(parse, name) is getattr(parsed, name)
    assert set(parse.__all__) >= {"Block", "BlockKind", "Format", "ParseError", "ParseFault"}


def test_the_title_separator_and_the_caps_are_the_plans() -> None:
    assert (chunk.SEPARATOR, chunk.MAX_CHARS, chunk.MAX_TITLE) == (" › ", 2000, 200)
