# The knowledge set

The documents and questions that Agent Lab's document search is measured on (plan 013's K1,
"Data"; [evaluation.md](../../../../docs/design/evaluation.md)). Every organization, product and
phone number in it is invented, except the Red Crescent's 997.

**It is frozen.** An arm runs only on the files committed here, at its commit. A change to any
of them is a new set: it is made before any run that reads it, never after a result.

## The files

- `outlines.toml`: the writers' brief. The three groups (id, name and description, frozen as
  written), the six documents (two a group, two of each type) with their sections and the facts
  each must state, the near misses, and the topics no document covers.
- `documents/<id>.md`: each document's text, as written.
- `documents/<id>.pdf` and `documents/<id>.docx`: the same text as PDF and as Word. Each
  document is uploaded as one file, by its type in the outlines: `clinic.pdf` and
  `baggage.pdf`, `hr.docx` and `guide.docx`, `warranty.md` and `cafe.md`. The others are there
  for the parsers' tests, which read every document in all three types.
- `load/load-100-pages.pdf`: 100 pages of the six documents' text repeated, indexed in a group
  of its own, which no question searches, while the search is timed.
- `questions.toml`: the 150 questions, 50 each in Saudi Arabic, MSA and English, each
  answerable one with its evidence span, 10 with no answer. Its header says every field and
  kind.
- `split.json`: each question's side, `dev` or `held-out`, by its id, with the split's salt.
- `recording.agent.json`: the agent the model's search queries are recorded through, in the
  saved agents' format: its languages, greetings and instructions, no tool, and the set's three
  groups ticked.

## How it was made

- The outlines by the lead's agent, before any document or question was written.
- The documents by Claude Opus 5.5 agents, one a document, each from its outline alone.
- The questions by Claude Opus 5.5 agents, one a language, from the outlines alone, never seeing
  a document's text.
- The checker, gpt-oss-120b on Groq, quoted each answerable question's span from its document
  and confirmed the answer, and found none of the 10 others answered; each quote was then found
  in its document in code.
- The PDFs printed by Edge headless and the Word files written by python-docx, both from the
  Markdown.
- The split by [split.py](../../src/agent_lab/knowledge/split.py): by item (the questions that
  share an evidence span or a fact), stratified by language and kind, from a salted order, 4
  tenths of the items held out. `python -m agent_lab.knowledge.split` writes it; with `--check`
  it fails when the committed file is not the one the questions give, and a test runs that
  check in `poe check`.

[eval_set.py](../../src/agent_lab/knowledge/eval_set.py) is the set's typed reading:
`load_set` reads these files and refuses what a runner could not rely on.
