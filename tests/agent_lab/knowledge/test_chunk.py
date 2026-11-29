"""The chunker (chunk.py, D-149) on made-up documents: a chunk never crosses a heading, blocks
packed within `MAX_CHARS`, a procedure kept whole up to it and past it split only between its
items as titled parts, a longer paragraph split between sentences, one procedure a chunk, the
ids, and the title and source a passage carries. The set's six documents are K4's
(test_set_documents.py)."""

from __future__ import annotations

from agent_lab.knowledge.chunk import (
    MAX_CHARS,
    MAX_TITLE,
    SEPARATOR,
    VERSION,
    Chunk,
    chunk,
    passage_source,
    passage_title,
)
from agent_lab.knowledge.parse import Block, ParsedDocument


def doc(*blocks: Block) -> ParsedDocument:
    return ParsedDocument(format="markdown", blocks=blocks)


def sentence(n: int, size: int = 100) -> str:
    """A made-up sentence of `size` characters, its number in it."""
    head = f"Sentence {n} "
    return head + "x" * (size - len(head) - 1) + "."


def test_a_chunk_never_crosses_a_heading_and_holds_no_heading_text() -> None:
    parsed = doc(
        Block("heading", "A"),
        Block("paragraph", "One.", ("A",)),
        Block("heading", "B", ("A",)),
        Block("paragraph", "Two.", ("A", "B")),
        Block("paragraph", "Three.", ("A", "B")),
    )
    chunks = chunk("doc-made0up1", parsed)
    assert [(c.heading_path, c.text) for c in chunks] == [
        (("A",), "One."),
        (("A", "B"), "Two.\nThree."),
    ]


def test_blocks_are_packed_in_order_within_the_most_characters() -> None:
    paragraphs = [Block("paragraph", sentence(n, 700)) for n in range(5)]
    chunks = chunk("doc-made0up1", doc(*paragraphs))
    assert [c.text.count("\n") + 1 for c in chunks] == [2, 2, 1]
    assert all(len(c.text) <= MAX_CHARS for c in chunks)
    assert "\n".join(c.text for c in chunks) == "\n".join(p.text for p in paragraphs)


def test_a_procedure_up_to_the_most_is_whole_in_one_chunk_with_its_steps() -> None:
    items = tuple(sentence(n, 390) for n in range(5))  # 1,954 characters, one a line
    before = Block("paragraph", sentence(9, 500))
    procedure = Block("procedure", "\n".join(items), items=items)
    chunks = chunk("doc-made0up1", doc(before, procedure))
    assert [(c.text, c.steps, c.part) for c in chunks] == [
        (before.text, (), None),
        (procedure.text, items, None),
    ]


def test_a_longer_procedure_splits_only_between_its_items_into_titled_parts() -> None:
    items = tuple(sentence(n, 450) for n in range(10))
    procedure = Block("procedure", "\n".join(items), ("Steps",), items)
    chunks = chunk("doc-made0up1", doc(Block("paragraph", "Intro.", ("Steps",)), procedure))
    parts = [c for c in chunks if c.part is not None]
    assert [c.part for c in parts] == [1, 2, 3]
    assert [item for c in parts for item in c.steps] == list(items)
    assert all(c.text == "\n".join(c.steps) and len(c.text) <= MAX_CHARS for c in parts)
    assert chunks[0].text == "Intro." and chunks[0].part is None
    assert passage_title("G", "d.md", parts[1]) == SEPARATOR.join(["G", "d.md", "Steps", "part 2"])


def test_one_procedure_a_chunk() -> None:
    first = Block("procedure", "a\nb", items=("a", "b"))
    second = Block("procedure", "c", items=("c",))
    chunks = chunk("doc-made0up1", doc(first, Block("paragraph", "Between."), second))
    assert [(c.text, c.steps) for c in chunks] == [("a\nb\nBetween.", ("a", "b")), ("c", ("c",))]


def test_a_longer_paragraph_splits_between_its_sentences_and_a_row_between_its_words() -> None:
    text = " ".join(sentence(n, 300) for n in range(10))
    row = " | ".join(["cell"] * 500)
    chunks = chunk("doc-made0up1", doc(Block("paragraph", text), Block("table_row", row)))
    assert all(len(c.text) <= MAX_CHARS for c in chunks)
    joined = [c.text for c in chunks if c.text.startswith("Sentence")]
    assert " ".join(joined) == text and all(t.endswith(".") for t in joined)
    assert " ".join(c.text for c in chunks if not c.text.startswith("Sentence")) == row


def test_one_long_word_is_cut() -> None:
    chunks = chunk("doc-made0up1", doc(Block("paragraph", "x" * (2 * MAX_CHARS + 1))))
    assert [len(c.text) for c in chunks] == [MAX_CHARS, MAX_CHARS, 1]


def test_ids_are_the_same_at_each_chunking_and_differ_between_documents() -> None:
    parsed = doc(*(Block("paragraph", sentence(n, 1500)) for n in range(3)))
    first, again = chunk("doc-made0up1", parsed), chunk("doc-made0up1", parsed)
    other = chunk("doc-made0up2", parsed)
    assert first == again
    assert [c.id for c in first] == [f"doc-made0up1.v{VERSION}.{n}" for n in range(3)]
    assert not {c.id for c in first} & {c.id for c in other}
    assert [c.order for c in first] == [0, 1, 2] and {c.document for c in other} == {"doc-made0up2"}


def test_a_title_names_the_group_the_document_and_the_heading_path() -> None:
    made = Chunk("doc-made0up1.v1.0", "doc-made0up1", 0, ("Rules", "Fees"), "Text.")
    assert passage_title("Travel", "baggage.pdf", made) == "Travel › baggage.pdf › Rules › Fees"
    assert passage_source("Travel", "baggage.pdf") == "Travel › baggage.pdf"


def test_a_long_title_drops_its_outer_headings_first_then_is_cut() -> None:
    path = tuple(f"Heading {n} " + "h" * 40 for n in range(6))
    made = Chunk("doc-made0up1.v1.0", "doc-made0up1", 0, path, "Text.", part=3)
    title = passage_title("Travel", "baggage.pdf", made)
    assert len(title) <= MAX_TITLE
    assert title.startswith("Travel › baggage.pdf › … › ") and title.endswith(
        path[-1] + " › part 3"
    )
    longest = Chunk("doc-made0up1.v1.0", "doc-made0up1", 0, ("h" * 300,), "Text.")
    cut = passage_title("G" * 60, "d" * 120, longest)
    assert len(cut) == MAX_TITLE and cut.endswith("…")
