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

The embedders (`embed.py`, `embed_local.py`, `embed_t2.py`), the index and the search
(`index.py`, its file `index_file.py`, its lists `ranking.py`, its vectors held `vectors.py`), the
documents as the tool's knowledge base over it (`base.py`) and the measurement's runner
(`arms.py`, with `arms_args.py`, `arms_parts.py`, `arms_run.py`, `arms_set.py`, `arms_pass.py`,
`arms_metrics.py`, `arms_rule.py`, `arms_held_out.py`, `arms_card.py` and `arms_report.py`; the
model's queries recorded by `arms_record.py` and `arms_record_run.py`; K2's and K3's timings by
`arms_timing.py`, `arms_load.py` and `arms_times.py`) build on these, then the groups' store
(`store.py`, its rows `store_rows.py`, its originals `originals.py`), the embedder the lab runs
by its setting (`embedding.py`) and the indexing in the background (`jobs.py`, each document
parsed in a child process by `parse_child.py`).
"""
