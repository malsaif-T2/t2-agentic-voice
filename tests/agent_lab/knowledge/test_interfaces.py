"""The documents' parsers', chunker's and normalizer's interfaces (agent_lab/knowledge/, D-149)
import, and each function not built yet says so; each parse refusal has our words, which name no
document. Their behavior's tests replace these as each is built."""

from __future__ import annotations

import pickle
from collections.abc import Callable
from typing import get_args

import pytest
from agent_lab.knowledge import chunk, normalize, parse
from agent_lab.knowledge.chunk import Chunk
from agent_lab.knowledge.parse import Block, ParsedDocument, ParseError, ParseFault

PARSED = ParsedDocument(format="text", blocks=(Block(kind="paragraph", text="Made-up text."),))
CHUNK = Chunk(id="doc-k3m9x2pq-0", document="doc-k3m9x2pq", order=0, heading_path=(), text="x")


@pytest.mark.parametrize(
    "call",
    [
        lambda: normalize.for_keywords("Made-up text."),
        lambda: parse.parse(b"Made-up text.", name="made-up.txt"),
        lambda: chunk.chunk("doc-k3m9x2pq", PARSED),
        lambda: chunk.passage_title("Made-up group", "made-up.txt", CHUNK),
        lambda: chunk.passage_source("Made-up group", "made-up.txt"),
    ],
)
def test_each_interface_not_built_yet_says_so(call: Callable[[], object]) -> None:
    with pytest.raises(NotImplementedError):
        call()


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


def test_the_title_separator_and_the_caps_are_the_plans() -> None:
    assert (chunk.SEPARATOR, chunk.MAX_CHARS, chunk.MAX_TITLE) == (" \u203a ", 2000, 200)
