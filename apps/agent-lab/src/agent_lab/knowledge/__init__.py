"""Knowledge bases from uploaded documents (D-149, plan 013): named groups of documents that an
agent searches through one tool, by keywords over Arabic-normalized text and by a multilingual
embedding, the two fused.

- `normalize.py`: the keyword normalizer, for the index and the query alike;
- `parse.py`: a document's text out of its file (PDF, Word, plain text, Markdown), its blocks in
  reading order with their heading paths, or its refusal, of a closed kind (`ParseError`);
- `chunk.py`: a parsed document's chunks, by its structure, and the title and source a passage
  of each carries in a search.

The embedders (`embed.py`), the index and the search (`index.py`) and the measurement's runner
(`arms.py`) build on these three, then the groups' store (`store.py`), the indexing
(`jobs.py`) and the search tool (`tool.py`). Until each of the three is built, its functions are
interfaces that raise NotImplementedError, each module's docstring saying what it does and which
of plan 013's K4 counts it holds; its data types are the ones the rest builds on.
"""
