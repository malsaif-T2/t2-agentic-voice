"""Knowledge bases from uploaded documents (D-149, plan 013): named groups of documents that an
agent searches through one tool, by keywords over Arabic-normalized text and by a multilingual
embedding, the two fused.

- `normalize.py`: the keyword normalizer, for the index and the query alike;
- `parse.py`: a document's text out of its file (PDF, Word, plain text, Markdown), its blocks in
  reading order with their heading paths, or its refusal, of a closed kind (`ParseError`), by
  its readers (`parse_pdf.py` with `pdf_lines.py`, `parse_word.py`, `parse_text.py`), what a
  parse gives in `parsed.py`;
- `chunk.py`: a parsed document's chunks, by its structure, and the title and source a passage
  of each carries in a search;
- `tool.py`: the lab's search of documents, `search_documents`, over the groups an agent ticks;
- `eval_set.py` and `split.py`: the knowledge set's reading and its split (plan 013's K1).

The embedders (`embed.py`), the index and the search (`index.py`) and the measurement's runner
(`arms.py`) build on these, then the groups' store (`store.py`) and the indexing (`jobs.py`).
"""
