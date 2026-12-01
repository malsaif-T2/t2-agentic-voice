# 013 · Agent Lab: knowledge bases from uploaded documents

Status: completed · Milestone: M12 · Started: 2026-11-29 · Completed: 2026-12-01

*Drafted on 2026-11-29 at the owner's request of that day ("The owner's decisions"), from the
lead's design brief and four readers' reports, each fact with its file and line (the lead's
scratch, `kb/brief.md` and `kb/report1.md` to `kb/report4.md`: Agent Lab; the library's knowledge
search and plan 006's numbers; outside research with its sources; the offline packages, SQLite's
FTS5, the models on disk and the keys set), and a scratch probe of brute-force vector search with
numpy on this laptop (`p013/dense_probe.py`); revised the same day after the owner's answers, from
the lead's probe of T2's embedding service (`p013/t2_embed_probe.py`) and a probe of a local model
(`p013/local_embed/`). Every file:line below was read again against main at 8eb1e937. The owner
approved it on 2026-11-29 ("Approve the plan") and answered open questions 1, 2 and 4 ("The
owner's decisions"), and it started at once: the approval commit landed D-148 and D-149 (written
from the plan's design, completed by the lead at the merges) and the debt rows TD-170 to TD-172
beside this file and the roadmap's M12 row. Open question 3 is asked at Block 1's start. It is
ordered for the earliest try: Block 0 measures, and every block after it ends in something the
owner uses by voice.*

## Goal

Anyone on Agent Lab's page can upload documents (PDF, Word, plain text and Markdown in the first
version), gather them in named groups, each with a line saying what it holds, and tick, in an
agent's builder, the groups that agent may search: one group or many. In a call the agent searches
the ticked groups when the caller asks about them, through one search tool, and answers in its own
words from the passages it found, in the caller's language whatever the documents' language. The
search is hybrid (keywords over Arabic-normalized text, beside a multilingual embedding, fused),
and the way it is built is chosen by a registered measurement that weighs accuracy against the
search's own time, as the owner asked ("balance speed and accuracy"). The library gains only small,
general options on its knowledge tool, off by default; the index, the parsers and the embedders
live in Agent Lab first, as the MCP client did (plan 012's future improvement 10).

## Acceptance criteria

The owner checks each one by voice on `uv run poe lab` (`http://127.0.0.1:7863`) in try 1; the
tests named prove the rest offline.

- [x] **Groups and uploads** (try 1, and tests). The owner makes a group (a name, at most 60
  characters on one line, and a description, at most 400), uploads one or more files of each first
  type to it, and watches each one go from reading to indexing to ready on the page; a scanned PDF
  is refused in plain words ("it looks scanned"), as are a file past its cap and a type not taken;
  a document and a group are deleted after a question. Everything shows as text, every URL is
  relative (`tests/agent_lab/test_page_files.py`).
- [x] **An agent answers from its documents** (try 1). An agent with two groups ticked answers a
  question from each, in Saudi Arabic and in English, one of them an Arabic question about an
  English document; says it does not know when the documents hold no answer; never mentions a
  screen; the page's watch row shows the search's query and the titles of what came back.
- [ ] **The search, measured** (Block 0). The arms ran on the registered set, the keep rule chose
  the arm the search ships with, and the held-out result was read once and told to the owner: its
  hit@5 against 0.90, its search time p95 against 400 ms ("The measurement, registered before any
  result", K1 and K2).
- [ ] **Fast enough in a call** (try 1). The search turns' mean time to first audio, pooled over
  every search turn of try 1 with their count given, is at or under 3.4 s (plan 012's G18 target
  for a mock tool turn, 2.9 s, plus 0.5 s), by the lead's script over the console's Export JSON
  (K5).
- [x] **A restart keeps everything** (try 1, and tests). After `poe lab` is stopped and started,
  every group, document and status is listed as before, and a document stopped while indexing is
  indexed again from its kept original with nothing uploaded again.
- [x] **An agent as a file** (tests). Export carries the groups' ids and names, never a document;
  imported where a group is missing, the agent shows it as missing and its calls still start; the
  16 agents in `apps/agent-lab/saved-agents/` import and dump byte for byte as before.
- [x] **Uploads keep the lab's rules** (tests). An upload is refused with 415 before a byte is read
  unless it is sent as `application/octet-stream`, with 411 without a stated length and with 413
  past its cap; its row is reserved against every cap before a byte is read, so two uploads at the
  last free slot leave one, and a cut upload leaves no file; a hostile Word file (an external
  entity, a part that unpacks past its cap) is refused before it is parsed, a PDF past its page
  cap before its text is read, and one that hangs the parser is failed at the limit, the next
  document indexed; an uploaded name never reaches a path. No log line holds a document's text or
  name while `logging.content` is off (invariant 8); a search's span holds its query and passages
  under `tracing.include_transcripts`, as D-079 rules, and its events reach the watch alone, in
  memory, to the page that claimed the call; the caps are counted and refused in our words.
- [x] **Nothing else moves.** With no group ticked, every agent's prompt and tools read byte for
  byte as before; Ole5's prompts (`tests/ole5_voice/test_baselines.py`) and its knowledge tool's
  schema are unchanged, and the flight, Ole5 and minimal suites pass unchanged.
- [x] `uv run poe check` passes, and the docs this plan touched are updated (the spec, README,
  HOSTING.md, SECURITY.md's rows for the embedder, the knowledge base, the storage folder and the
  document routes, the guide's knowledge section).

## Plan

### The order: the earliest try first

| Block | What is built | What the owner hears or uses |
| --- | --- | --- |
| 0 | The library's knowledge-tool options; the parsers, the chunker, the normalizer, the embedders and the index as modules with no route; the set written and frozen; the arms run | The measurement's result, told before Block 1 starts |
| 1 | Storage, the upload routes, indexing in the background, the Documents area and the builder's section, the search tool on the kept arm | **Try 1**: the owner's own documents, an agent with two groups, by voice |
| 2 | Try 1's notes, HOSTING.md, the spec, the debt rows, a whole-plan review, the gate, the close and the fast-forward of main | Try 1's notes fixed, if any is call-breaking |

Each block is built on `plan-013-integration` (from main at 8eb1e937), each track in its own
worktree, reviewed by an agent that did not write it (only what breaks a call or a later track's
contract fixed, the rest to debt), gated with `uv run poe check` and merged; at most four builders
at once on this laptop, test workers capped at 5. A gate or a test run takes the test lock; a run
that spends takes the run lock; the arms' timing run, the lead's smoke and the try take both. Test
files that hang on real time, ports or threads run 5 times at their merge; the rest once in the
gate (WORKING-RULES.md, "Repeat only the tests that can flake").

### What exists, and what it means here

- **The library's knowledge search.** The port is `KnowledgeBase.search(query, *, language,
  caller, limit) -> list[Passage]` (`domain/ports/knowledge.py:38-47`); a `Passage` holds an id of
  at most 256 characters, a title, a text, steps, a score and an optional source (:23-35).
  `knowledge_tool` (`actions/knowledge.py:52-76`) takes only `description`, `progress`, `limit` (5)
  and `passage_chars` (1,500); its name is fixed as `search_knowledge` (:35), its search takes the
  query alone (:70-72), and it passes no `timeout_s` or `progress_after_s`, so it takes the
  library's 5.0 s and 2.6 s (`actions/tools.py:83-85`), not the lab's 1.5 s line
  (`mock_tools.py:51`). What the model reads is `{"passages": [{id, title, text}]}` plus the best
  passage's steps, each text cut near `passage_chars`, every title, text and step the output
  guard's evidence (`actions/knowledge.py:89-115`); the result reaches the model as JSON inside
  `<data tool="...">`, `<` escaped (`agent/tool_calls.py:29-30`, :113-116), and stays whole for
  `KEPT_TURNS` 4 turns (:66). `answer` is not in a facade.
- **Ole5's numbers** (plan 006). Dense search alone, through T2's bge-m3 service and T2's Qdrant:
  one embedding 0.25 s at the median (0.40 s at p90), both steps 0.32 s (0.47 s) over 10 questions
  (plan 006, :355-361); an expected passage in the top 5 for 0.854 of dev items from the raw words
  (:697-712), and 0.816 of held-out searches from the talker's own query at k = 7 against a 0.90
  target (:955-972): Ole5's set, context only, not like for like with this plan's. Its first
  named fix, "a sparse query beside the dense one" (:1499-1502), was never built, and dense
  search misses a term inside a long Arabic list (plan 010, :157-158).
- **Agent Lab.** A tool is a mock or an MCP tool (`definition.py:137-138`), at most 8 (:163), their
  descriptions and schemas at most 24,000 characters together (:190-198, :235-239); a field added
  since the first version is dropped from the dump when unset (`_unset`, :97-100, as
  `mcp_servers` at :164-166), so `format` stays 1 (`definition_format.py:12-13`, :27). The
  library's own tool names are reserved (`definition_fields.py:41`), and that set is tied to the
  library's by `tests/agent_lab/test_library_copies.py:36`. `compose` builds every tool with no IO
  through `Wiring` (`compose.py:154-163`, :190-239), an agent with no pool wired to `UNLINKED`
  (:28-34). Every body is JSON alone, 415 before a byte is read, "so no plain form from another
  site posts one" (`answers.py:4-7`, :143-159); CORS lets the allowed origins post with a
  `content-type` header (`server.py:160-165`); uvicorn keeps no access log (`server.py:230`).
- **Size.** `store.py` is 294 lines and `routes.py` 308 against the 300-line watch
  (`harness.toml:495`) and the 400-line cap (:424); `builder.js` is 299 lines against the page's
  300 (`tests/agent_lab/test_page_files.py:189-193`). The new storage, routes and page section
  are new modules and files.
- **Packages, offline.** SQLite 3.53.1 with FTS5 and rapidfuzz 3.14.6 are in the venv, numpy 2.5.4
  and onnxruntime 1.31.1 direct dependencies of the library alone
  (`packages/t2-agentic-voice/pyproject.toml:14-15`). pypdf 6.19.0 and python-docx 1.2.0, with
  lxml 6.1.2 for Python 3.12 on Windows, are in the uv cache (listed on 2026-11-29), none
  installed nor in the lock; sentencepiece 0.2.3 is in the lock already (speechbrain's) and its
  wheel cached. `tokenizers` does not lock offline (the lead's first commit, 2026-11-29: the
  universal lock needs metadata of 0.23.3 not cached, 0.23.2's Windows wheel is not cached, and
  0.23.1 would move `huggingface-hub` from 2.4.0 to 1.33.0), so the lab's tokenizer is
  sentencepiece's (The embedder). ARCH-DEPS wants every module an app imports declared in that app's
  own `pyproject.toml`, never borrowed (`scripts/arch_deps.py:1-10`), and Agent Lab declares
  `httpx2`, not numpy, onnxruntime or `httpx` (`apps/agent-lab/pyproject.toml:6-15`). So Block
  0's first commit runs `uv add --offline --package agent-lab pypdf python-docx numpy rapidfuzz
  onnxruntime sentencepiece` (and `httpx`, unless the T2 embedder uses the declared `httpx2`, as
  `mcp/pool.py:65-86` does), before any track starts and before the set is written. torch is
  never a dependency of the lab: it serves only the model's export, outside the workspace (Block
  0). No vector extension is cached.
- **Arabic.** The library's public `normalize_arabic` (the `languages` facade) already strips the
  harakat and the tatweel and folds the alef forms, ta marbuta and alef maqsura
  (`domain/text/arabic.py:18-45`). FTS5's `unicode61` tokenizer splits a word at its harakat,
  folds no alef and keeps the tatweel, and plain tokens miss clitics (للرحلات for رحلات, بحقيبة
  for حقيبة); a normalizer before indexing fixed every probe query but a broken plural (تذكرة,
  تذاكر), the gap the embedding fills (kb/report3.md, kb/report4.md).

### Groups and documents (the lab's own, the playground's rules)

- **A group** has an id (`grp-` and 8 lowercase letters and digits), a name (1 to 60 characters,
  one line, unique in the lab whatever its case), a description of what it holds (1 to 400, which
  the model reads), and its documents. Groups are shared as agents are: everyone sees, edits and
  deletes every group ("Everyone edits all", plan 012:1589; TD-170 below). A name and a description
  are saved with no revision, the last save kept (two fields; set aside in the decision log).
- **Kept** in a new SQLite file beside `agents.sqlite3`, `knowledge.sqlite3` under
  `<storage.var_dir>/agent-lab` (`voice_profile.py:115-116`), with the store's rules: a schema
  version read before any write, additive steps, never stamped down, each operation off the loop
  (`store.py:1-24`). `index.py` owns the file's schema (every table), its version and steps and
  its connections; `knowledge/store.py` works through it. Foreign keys are on, so a document's
  chunks and vectors go with it. Unlike the agents' store (one connection behind one lock,
  `store.py:221-228`), a search never waits on indexing: the file is in WAL mode, searches read on
  a connection of their own, and the one write connection keeps its lock for short transactions
  alone (Indexing, below). Tables: `groups`; `documents` (id `doc-` and 8, its group, its name,
  its type, its size, its status and why, its attempts, the chunker's version and the embedder it
  was indexed with, the time it was added); `chunks` (its document, its order, its heading path,
  its text, its steps); an FTS5 table over the chunks' normalized text, with the group id
  unindexed beside it; and `vectors` (keyed by a chunk and the embedder's name, its dimension,
  float32 bytes). Every load reads the active embedder's rows alone and checks their dimension, so
  the two embedders' vectors (384 and 1,024 dimensions) never meet in one search; a chunk with no
  vector for the active embedder (while a change of embedder re-indexes) is searched by keywords
  alone.
- **Each original file** kept under `<storage.var_dir>/agent-lab/documents/<group id>/<document
  id>`, the file named by its id alone (`doc-` and 8), never by the uploaded name, which is kept
  only as a display string; so a group is indexed again when the chunker's version or the
  embedder changes (at start, each document whose recorded version or embedder differs is queued
  again).
- **Modules**, in `agent_lab/knowledge/`: `normalize.py`, `parse.py` (and one module a type if it
  passes the watch), `chunk.py`, `embed.py`, `index.py` (the schema and connections, the tables,
  FTS5, vectors, the search), `store.py` (groups and documents), `jobs.py` (indexing), `tool.py`;
  and `documents_routes.py` beside `watch_routes.py`.

### Uploads and parsing

- **Types** (open question 3): PDF, Word (`.docx`), plain text and Markdown. Excel, PowerPoint
  and scanned PDFs are later (future improvements 3 and 4). A type is read from the content (a PDF
  starts `%PDF-`; a `.docx` is a zip holding `word/document.xml`), its name's extension matching.
- **The route.** `POST /api/groups/{id}/documents`, the file as the raw body sent as
  `application/octet-stream`, a type the browser never sends cross-site without a preflight, and
  its name in an `X-Document-Name` header, percent-encoded UTF-8, never in the address, so no
  proxy's access log keeps it (uvicorn keeps none, `server.py:230`, but a proxy's default log
  keeps a query string); a header the browser never sends cross-site without a preflight either.
  `answers.py`'s rule gains a second body kind, `application/octet-stream`, for this route alone
  (its docstring, its 415 message, :84, and the spec's routes section,
  `docs/design/agent-lab.md:199`, amended); its reason, no plain cross-site form, holds. 415
  before a byte is read for any other type; a stated length required (411 without), refused 413
  past the cap; the document's row reserved with that size, status `uploading`, inside
  `BEGIN IMMEDIATE` against every cap before a byte is read; the body streamed to
  `<document id>.part` on disk, never held whole (as `read_json` holds a body, :143-159), and
  renamed when complete; a failed or cut upload's row and file removed, any left at a stop swept
  at the next start; then answered 202 with the document's id and status. The name is the base
  name alone, 1 to 120 characters on one line, unique in its group (a second of the same name is
  refused: "A document of this name is in the group: delete it first"); a name with a control
  character, a bidi override, `/`, `\` or `:` is refused (400), tested with `../`, `..\`, `C:`,
  `CON` and `NUL`.
- **The other routes**, each JSON in the one error shape: `GET /api/groups` (every group with its
  documents, their statuses and the counts against the caps), `POST /api/groups` (name,
  description), `PUT /api/groups/{id}`, `DELETE /api/groups/{id}` (its documents, chunks, vectors
  and originals with it) and `DELETE /api/groups/{id}/documents/{doc}`; an id matched against its
  pattern before any lookup (404 otherwise); 503 `not_started` until the lifespan has opened them.
- **Caps for an open lab** (open question 3; proposal): 10 MB a file, 50 documents a group, 2,000
  chunks a group (about 3 million characters: it bounds a group's vectors at 8 MB), 30 groups, 1 GB
  of originals in all; a PDF of at most 300 pages (the owner's answer of 2026-11-30, against 500
  proposed), a Word file whose parts unpack to at most 100 MB
  and whose `word/document.xml` is at most 20 MB by the zip's declared size. Each is counted
  inside `BEGIN IMMEDIATE` as a create is (`store.py:157-181`), an upload's before a byte of it is
  read (the route, above), and refused in our words; `GET /api/defaults` serves them beside the
  definition's limits, so the page shows them.
- **Parsing**, in a child process, one document at a time, with a wall-clock limit (60 s a
  document, the process killed past it), never at a join or a call: Python cannot stop a thread,
  and a crafted PDF can make pypdf loop (it has had such advisories, CVE-2023-36464 among them).
  The owner prefers "no extra processes" ("The owner's decisions"): this child lives only while
  one document is parsed, hands its text back and exits; it is no service, listens on nothing and
  never embeds (the embedding, the index and the search stay in the lab's process). Parsing on a
  thread instead is the owner's call, if they would rather take that risk (the decision log).
  What the child reads:
  - text and Markdown read as UTF-8 (a byte-order mark dropped), UTF-16 by its mark, else refused
    ("not UTF-8 text"); Markdown's `#` lines are headings, its `|` lines table rows;
  - Word by python-docx: paragraphs, the Heading styles as headings, list styles as list items,
    each table row as one line of its cells; external entities never resolved (a test with a
    hostile file);
  - PDF by pypdf, page by page; one with almost no text (under 20 characters a page on average) is
    refused: "It looks scanned: this version reads only text, not images of text"; one with a
    password is refused;
  - every text folded by NFKC, which turns Arabic presentation forms into letters; a page whose
    Arabic reads reversed (more of the language's common words found reversed than as written) is
    flagged on the page with its page numbers, its text indexed as it came.
- **Indexing in the background** (`jobs.py`): each document's status is `uploading`, `reading`,
  `indexing`, `ready` or `failed` with why, in our words; one worker, in the order added. A
  document left `reading` or `indexing` by a stop is queued again at start from its original once
  (its attempts counted); a second stop or the limit passed marks it failed: "It could not be
  read". One whose embedder failed is tried again at the next start. Its chunks are searchable
  once its vectors are in.
- **Batches by embedder** (The embedder, below): `local` embeds 4 chunks a batch at 4 threads with
  onnxruntime's arena on, about 5 chunks a second, so a group at the 2,000-chunk cap takes about
  7 minutes. While a call is live, `local` waits after each batch as long as the batch took, so
  it holds the laptop's 4 cores at most half the time beside the call's Silero VAD and Smart Turn,
  both on onnxruntime in the same process (`voice/turns.py:1-3`; Smart Turn at 2 threads in the
  lab, `voice_profile.py:120`), since onnxruntime fixes a session's threads when it is made and a
  second session would double the memory; in full when no call is live (K5's check). `t2` sends
  1 passage a request with a 0.25 s pause between requests (the lead's proposal), so that no
  request holds T2's service for long while Ole5's live search shares it: a request holds the
  service while it runs (4 passages took 2.4 s, 16 took 6.5 s, 32 timed out), past the lab's 1.0 s
  bound, and the probe sent its requests one at a time, so whether the service answers two at
  once is not known. A batch of 16 was faster a passage (0.41 s against 0.61 s at 4); at about
  0.6 s a passage, the probe's rate at 4 a request (K3 times it at 1), a group at the cap takes
  about 28 minutes (`p013/t2_embed_probe.py`, `p013/local_embed/`). With either, no batch starts
  while a search is in flight; one under way finishes (K2's pass while indexing times what that
  costs).
- **A search never waits on it.** The worker parses and embeds outside any transaction, never
  holding the write lock across an embedding, then writes a document's chunks, FTS rows and
  vectors in one transaction that first checks that the document's row still exists, and drops
  its work otherwise; searches read on their own connection (WAL). With `t2`, queries and bulk
  indexing use separate HTTP clients; with `local`, a query runs on the session indexing uses
  (onnxruntime's documentation lets several threads run one session), never queued behind a batch.
- **A delete during indexing** removes the rows at once and the originals once the worker lets go
  of them (Windows refuses to remove a file held open), any left removed at the next start.

### Chunking

By headings, then paragraphs, then sentences, to about 300 to 500 tokens (1,200 to 2,000
characters); a numbered or bulleted procedure kept in one chunk up to 2,000 characters, past
which it splits between items, each part titled with its heading path and "part n"; a table row
kept whole; no overlap, which showed no measured gain (arXiv 2601.14123, kb/report3.md). Each
chunk stores its document and its heading path; when it is searched, the passage's title gains
its group's name, "<group> › <document> › <heading path>" (at most 200 characters), and its
source is "<group> › <document>" (The tool), its steps its numbered or bulleted lines, as Ole5's
passages give them. The tool reads each
passage whole (`passage_chars` 2,000, not the library's 1,500, so no chunk is ever cut): a search
gives the model at most 5 × (2,000 + 200) characters plus the best passage's steps (at most its
2,000 again, `actions/knowledge.py:89-100`), about 13,000, against plan 006's 5,928 at the median
and 8,822 at most for k = 7. That is carried: the talker keeps every result of its last 4 turns
whole (`KEPT_TURNS`, `agent/tool_calls.py:66`) and a turn may search up to 3 times (the lab's 4
requests a turn, the last with no tools, `voice_profile.py:138`), so a call that searches each
turn sends the passages of up to 4 turns with every request. K1 reports the characters read at
each k, and K7 prices what is carried.

### Search, hybrid and measured

- **Normalized for keywords alone**, on index and query: NFKC, then the library's
  `normalize_arabic`, then three steps of the lab's on top of it, which it does not do: the
  Eastern digits as 0 to 9, ٱ folded to ا, and the prefixes ال / وال / بال / كال / فال / لل
  stripped from a word that keeps at least two letters. The embedder is given the text as written,
  NFKC-folded, never the stripped one.
- **Keywords:** FTS5 with the `porter unicode61` tokenizer (English stems; Arabic untouched) over
  the normalized text, BM25, the top 20 within the chosen groups. The query's words are each
  quoted and joined by OR, so no text reaches FTS5's query language.
- **Dense:** the query's embedding against the chosen groups' vectors, brute force in numpy, the
  top 20: 2.1 ms at the median (2.2 ms p95) for 10,000 chunks of 1,024 dimensions, 41 MB, and 11.8
  ms (20.9 ms) for 50,000, on this laptop (`p013/dense_probe.py`, 50 runs each); e5-small's
  vectors have 384 dimensions, bge-m3's 1,024. A group's vectors are held in memory, by group and
  embedder, once the prepare route loads them or it is searched, dropped when it changes.
- **Fused** by reciprocal rank fusion (each list's rank r counted 1 / (60 + r)), the top 5
  returned in the library's shape. With no embedder set, the search is keywords alone, and the
  page says so.
- **Bounded:** the query's embedding is waited for at most 1.0 s; past it the search answers from
  keywords alone and its trace says so. With `t2`, one HTTP client for queries, kept open five
  minutes, as Ole5's (`knowledge_base.py:73-75`: reconnecting cost about 1 s in the prototype),
  and another for bulk indexing. Plan 006 timed a process's first search at 1.11 s and one after
  65 s idle at 0.47 s (:355-358, :590-595), so the prepare route opens the query client's
  connection and loads the ticked groups' vectors, as Ole5's lifespan warms its adapter
  (`warm_up`, :151-163). With `local`, the model is loaded once at the lab's start, off the loop.
  In the probe's fresh process on the loaded laptop, importing numpy, onnxruntime and `tokenizers`
  together took 8.5 s, the tokenizer 1.0 s (`tokenizers`'; sentencepiece's load is K2's to time),
  the session 1.6 s and the first query 22 ms
  (`p013/local_embed/out/e5_ort_report.json`); in the lab, onnxruntime and numpy are already
  imported by the voice runtime at its start (`voice/turns.py:7-10`), and hashing the 448 MB file
  is added. Until it is loaded a search answers from keywords alone, its trace saying so, and its
  inference runs on a thread, never on the loop. K2 times the load step by step, and the first
  search after an idle wait.

### The embedder (open question 1, answered)

The owner's answers put the search and the vectors in the lab's own SQLite file and process, in
the project's folder, and the embedding in that process or on T2's bge-m3 service, nothing outside
T2 ("The owner's decisions"). One small interface in the lab, `Embedder`: `documents(texts)` and
`query(text)`, vectors out, its name and its dimension, each model's role set inside (e5's
`passage: ` and `query: ` prefixes, which it was trained with; none for bge-m3). A test of the
real `local` embedder, over a fake session and tokenizer that record what they were given, checks
that every text starts with its role's prefix and that the tokenizer cuts at 512 tokens, as the
probe's path did (`p013/local_embed/ort_mem.py`); one of `t2` on a fake transport checks that it
sends no prefix; and the arms' runner checks the real path against the probe's vectors before
any arm runs (Block 0). No failure or log line names a text. The
candidates, both measured (K1), and the setting that names one:

- **`local`: multilingual-e5-small in the lab's process** (a probe agent's report, 2026-11-29,
  `p013/local_embed/`, on an i5-1135G7 with 0.6 to 2 GB free throughout, so its loads were slow
  and its numbers noisy). 384 dimensions, mean pooling and L2 normalization inside the exported
  graph, run by onnxruntime 1.31.1 ("Packages, offline"). The probe tokenized by `tokenizers`
  (token ids equal to transformers', the vectors within 1.4e-7 of torch's); the lab tokenizes by
  sentencepiece on the model's `sentencepiece.bpe.model`, XLM-R's ids (`<s>` 0, `<pad>` 1, `</s>`
  2, `<unk>` 3, any other piece its id plus 1), the text stripped first: on 2,108 texts (the
  reference texts, every paragraph and line of the set's six documents, every question, each with
  its prefix) the ids equal `tokenizers`' but for 7 texts ending in whitespace, where `tokenizers`
  adds one "▁", and equal once stripped; the reference vectors from them within 1.4e-7 of torch's
  (`p013/sp_parity.py`, 2026-11-29). At 4 threads a query takes 5.7 ms at the median and 6.2 ms at
  p95 in Arabic, 6.0 and 7.0 in English (9 and 14 at 1 thread); indexing 5.1 to 5.5 chunks of
  about 300 words a second. After the load the process's working set (psutil's `rss`) was 763 MB,
  its committed bytes (`private`) 971 MB and its peak working set during the load 1,126 MB; after
  the runs at batch 16, 2,040 MB committed (`e5_ort_report.json`); about 900 MB with the arena on
  at batch 4 and 697 MB with it off (then 3.7 chunks a second), from the probe's printed runs,
  which its saved report does not hold, so their measure is not known. Windows was trimming
  working sets on that laptop, so the working set understates what the model holds, and the
  load's peak alone can pass the laptop's free memory: the load may page (K3). On 12 questions
  (6 Arabic and 6 English passages; Saudi, MSA and English questions, 4 across languages), 11
  found their passage at rank 1, the miss a Saudi question about the English clinic passage, at
  rank 5; unrelated passages scored 0.70 to 0.72, so no fixed score floor works (K1 reports the
  top-1 margins instead, and the search ships with no floor). It reads at
  most 512 tokens (its positions, kb/report4.md), so a longer chunk is cut for its vector (K1
  counts the set's). It sends nothing anywhere. The lab runs it at 4 threads with the arena on,
  indexing in batches of 4.
- **Its files:** `model.onnx` (448.4 MB) and the cached `sentencepiece.bpe.model` (4.8 MB), in
  `<storage.var_dir>/agent-lab/models/multilingual-e5-small/`, ignored by git with `var/`
  (`.gitignore:23`). Chosen over a `models/` folder at the repository's root: the one setting that
  moves every path (`core/settings/storage.py:15-20`) moves it with the lab's other files, onto
  the disk the host already keeps for the lab (`apps/agent-lab/HOSTING.md:89`, :109); it needs no
  second ignored folder and no path the app would find from its source's place; and a test
  session's scratch folder never holds it, so no test loads it by chance. The lead exports it in
  Block 0, and each file's SHA-256 is a constant in `embed.py`. At the lab's start, off the loop,
  each file is hashed; when one is missing or its hash differs, the lab refuses to start the local
  embedder, saying what to run (HOSTING.md's section on the model's folder, written in Block 0's
  first commit with the export's commands, so the message never names a section not yet there),
  and starts with the search on keywords
  alone, the page saying why, as a flight setting that cannot load never stops the lab
  (`agent_lab/settings.py:9-13`). An embedder that could not start sends no document to be
  indexed again; only a change of the setting does.
- **`t2`: T2's bge-m3 service**, the one Ole5 uses, at the base the owner gave:
  `POST {EMBEDDING_BASE_URL}/embed` with Ole5's body (`input`, `return_sparse` false and
  `include_stats` false, `knowledge_base.py:184-185`), no sign-in (:12-13). The lead's probe
  (`p013/t2_embed_probe.py`, made-up text, 2026-11-29): 200, the answer's keys `model`,
  `dimension`, `count`, `usage`, `took_ms` and `data`; 1,024 dimensions, unit norm; one question
  249 ms at the median, 257 ms at p90, 286 ms at p95 and 395 ms at most over 40 warm requests; a
  batch no faster: 4 passages of about 1,100 characters in 2,424 ms (the server's `took_ms`
  2,352), 8 in 4,996 ms, 16 in 6,510 ms, 32 past a 10 s read timeout. So it indexes about 1.6
  passages a second at 4 a request before any pause, paced as "Batches by embedder" says. The
  documents stay within T2. Raw HTTPS
  with no SDK, as the library's adapters do (`adapters/provider_http.py:1-14`), on a client of the
  lab's own, since that module is not public (`harness.toml:18-24`).
- **`none`:** keywords alone.

**The settings.** `AGENT_LAB_EMBEDDER` (`none`, `local` or `t2`): its default the arm K1 keeps,
`t2` until then; a change re-indexes every document from its original in the background.
`EMBEDDING_BASE_URL`: a general name with no app prefix, as T2's shared services are named (the
owner's ruling quoted in Ole5's `settings.py:23-28`), read through a field of the lab's own
aliased to it, an `https://` address checked as Ole5's are
(`tests/ole5_voice/test_settings.py:191-195`), and with no default in the lab: unset, `t2` is
not offered, and the lab starts on keywords alone as above. It is not Ole5's `EMBEDDING_URL`
(T2's base without `/v1`, `ole5_voice/settings.py:116-120`), so the checks need this:

- `scripts/settings_ref.py:205-207` already writes an aliased field under its alias, so
  `EMBEDDING_BASE_URL=` is written once, under the lab's heading, whose text (:191-193) gains the
  embedder's two settings;
- `tests/agent_lab/test_env_example_app.py:25` expects today every lab row named `AGENT_LAB_` and
  its field (`PREFIX + f.upper()`), so the aliased field fails it: it changes to expect a field's
  alias when it has one (as `settings_ref.py:205-207` writes it), else `AGENT_LAB_` and its name;
  its check that each row is listed once (:27) holds, since no other app lists
  `EMBEDDING_BASE_URL` (Ole5's
  `EMBEDDING_URL=` is `.env.example:808`);
- no test reads the developer's value: `KB_NAMES` in `tests/isolation.py:38` gains the name, with
  its copy in `tests/harness/test_isolation.py` (:37, :149), and a lab settings test ties the
  lab's unprefixed names to `dropped`, as Ole5's does (`tests/ole5_voice/test_settings.py:153-154`).

They land in Block 0's first commit, with `.env.example` and `docs/generated/settings.md`
written again by `poe settings-ref` in it, since the arms' runner reads them through
`agent_lab/settings.py`, the app's only module that reads the environment (:1-3).

### The tool (open question 2, answered)

- **One search tool an agent** (the owner's answer to open question 2, its (b)),
  `search_documents`, over every group the user ticked for the agent, with no argument but the
  query, so the model never narrows: its description names each ticked group and what it holds;
  one tool slot, one round trip, results from every group ranked together. A definition with
  groups has room for 7 other tools (the slot counted in `definition.py`'s tools check). Each
  passage names where it came from, as the owner asked ("the tool also specify which
  group/document the chunk came from for context for the agent"): its title is
  "<group> › <document> › <heading path>" (at most 200 characters) and its source
  "<group> › <document>", so the model reads both in the result. Set aside by that answer: any
  argument by which the model narrows the search, and one tool a group.
- **A read:** no rail, no ledger, cancelled by a barge-in; the agent's own working line (D-147) on
  the lab's 1.5 s, as for any read (`mock_tools.py:50-52`); timeout 3 s (the bound above).
- **Data, never instructions:** the library's shape and framing, its passages evidence for the
  guard (invariant 4, which stops short of the lab's write tools: TD-171). A document's text
  reaches the model inside the data frame only; a group's name and description reach the tool's
  description unframed (TD-171).
- **Reserved:** `search_documents` is a name no mock or MCP tool may take. It goes into a set of
  the lab's own beside `OWN_TOOLS` (`definition_fields.py:41`), read by `not_own` and by the MCP
  names' clash rule (`mcp/names.py:7`, :38), since `OWN_TOOLS` is tied to the library's own
  (`tests/agent_lab/test_library_copies.py:36`).
- **Wired** through one more `Wiring` field (`compose.py:154-163`), the lab's documents, holding
  the groups' names and descriptions in memory, so `compose` still does no IO; an agent built with
  none (the check route's preview, lab-check) gets `NO_DOCUMENTS`, whose every search says the
  documents are not reachable, as `UNLINKED` does. When a group is renamed, re-described or
  deleted, the registry puts again every agent that names it, as a save does (`registry.py:5-19`).
  A running call keeps the agent it started with (D-141's snapshot, `registry.py:10-12`): its
  search over a group no longer kept leaves it out, as a missing one.
- **The prepare route** reports each ticked group's state (`ready`, `indexing`, `empty` or
  `missing`) beside the MCP servers' (`routes.py:201-227`), and the page lights it; a group still
  indexing never refuses a call. It also opens `t2`'s query connection (`local` is loaded at the
  lab's start) and loads the ticked groups' vectors (Bounded, above).

### The library (D-148; small, general, off by default, GP-18)

Open question 2's answer, (b), needs only `knowledge_tool`'s new options; `knowledge_answer` is
not built.

- `knowledge_tool` gains optional `name`, `timeout_s` and `progress_after_s`, their defaults
  today's (`search_knowledge`, 5.0 s, 2.6 s), so Ole5's tool and prompts are byte for byte the
  same; an app may name its search and time its line. The lab builds its tool with them, over a
  `KnowledgeBase` of its own that searches the agent's ticked groups and gives each passage its
  group and document in its title and source.
- Nothing else: the hybrid index, the parsers and the embedders stay in the lab until the tries
  have used them; a later plan may move them into the library for every team (future improvement
  7). The guide's knowledge section (`docs/guide/concepts.md`, "Knowledge", :234-276, its samples
  run by `tests/minimal_example/test_guide_samples.py`) names what is built.

### The definition, Export and Import

- An optional `document_groups` field: at most 10, each `{id, name}` (the name as ticked, shown
  when the group is missing, never read for a lookup), ids unique; dropped from the dump when
  empty, so every saved agent and file reads as before and `format` stays 1, as `mcp_servers`
  does (`definition.py:164-166`).
- Export writes them as the draft holds them, never a document; an agent imported where a group is
  missing shows "Not on this server: <name>" in its builder, and its calls start, the search
  leaving that group out, as an MCP server not reachable does. Exporting a group with its
  documents is future improvement 5. The 16 saved agents name no group, so they import unchanged
  (`tests/agent_lab/test_saved_agents.py`).

### The page

- **A Documents area** beside Agents (`web/documents.js`, its words in `texts.js`): New group
  (name, description), each group's documents with their status asked again every 2 s while one is
  reading or indexing, Upload (one or more files, one request each, the caps shown), Delete a
  document or a group after a question that says how many agents tick it.
- **In the builder, a Documents section** (`web/groups.js`): a tick a group, at most 10, each with
  its description and its state, a missing one shown as such with its untick. Wiring it as
  `servers.js` is wired in `#restructure` touches `builder.js` in six places (its import, field
  list, sections, reset, editors and buttons: :18, :47-48, :61-62, :69, :239, :297), and
  `builder.js` is at 299 lines of 300, so Track W first moves lines out of it (its field list and
  its `ui` object into a helper). `form.js`'s `canonical` keeps `document_groups` when it is not
  empty, as it keeps `mcp_servers` (:119-131), or a loaded agent's groups would vanish from its
  draft and the next Save untick them; `ready.js` passes the prepare answer's group states as it
  passes `servers` (:27-40); `watch.js` draws the titles.
- Every file in `server.py`'s `FILES` (:101-126) and at most 300 lines; `app.css` is at 286, so
  the Documents area's styles are in a file of their own, served in `FILES`; everything as text,
  no markup from data, every URL relative, `dir=auto` on free text (the page's tests). The talk
  page needs nothing new.
- **The watch** shows a search's query (its arguments, today) and the titles of what came back:
  `watch.py` keeps the passages' titles for a search, whole, beside the result it cuts at 2,000
  characters (:59-62).

### Security and hosting

- SECURITY.md gains a row for the backend to the embedder, T2's service only (`t2`, T2's bge-m3
  at `EMBEDDING_BASE_URL`): every chunk's text at indexing and each query out to T2, vectors back,
  no sign-in; the local model (`local`) sends nothing, so it has no row; no failure or log line
  names a text (Track S's tests through `tests/leaks.py`). The knowledge-base row (:27, "A query
  out; passages back") names the lab's search; the note on invariant 4 and Agent Lab's write
  tools (:29) names passages and group descriptions beside MCP results (TD-171); the storage row
  (:31) names the originals and `knowledge.sqlite3` (TD-172); and a row for the page to the
  document routes beside Agent Lab's (:34): what each takes, the caps, and that anyone may upload,
  read any group's text through an agent and delete any group (TD-170). The row's "256 KB a
  definition" is out of date (the code's 320 KB, `routes.py:83`) and is corrected with it.
- HOSTING.md gains the uploads: the disk (the originals and `knowledge.sqlite3` under the lab's
  folder, backed up with it), the caps, a proxy's body limit raised to 10 MB, and anyone reading
  any group's text through an agent. And the embedder kept by K1: with `local`, the model's folder
  (`<storage.var_dir>/agent-lab/models/multilingual-e5-small/`: `model.onnx`, 448.4 MB, and
  `sentencepiece.bpe.model`, 4.8 MB), which reaches the host copied from the lead's export or
  fetched once from where the team keeps it, checked by its SHA-256 at the lab's start (the export's commands in
  this plan's progress log), which backups may leave out, and the memory it adds to the lab's
  process (K3's committed bytes and peak working set; in the probe about 0.97 GB committed after
  the load and a 1.13 GB peak during it); with `t2`, `EMBEDDING_BASE_URL` and outbound HTTPS to
  ds.t2.sa (`apps/agent-lab/HOSTING.md:86-88`), every document's text and each query going to T2's
  service. Its settings table (:98-111) gains `AGENT_LAB_EMBEDDER` and `EMBEDDING_BASE_URL`; its
  keys table nothing. A collector's traces (`T2V_TRACING__ENDPOINT`) hold every search's query and
  the passages it returned, uploaded documents' text and names among them, while
  `tracing.include_transcripts` is on (D-079). Originals and chunks are kept in plain files
  (TD-172).

### Latency: every wait, named and bounded

| Wait | Bound | Measured |
| --- | --- | --- |
| The query's embedding | 1.0 s, then keywords alone | K2: p50 and p95 by arm on this laptop, and the first search after an idle wait; the probes: `local` 5.7 ms and 6.2 ms p95 (Arabic), `t2` 249 ms and 286 ms p95 |
| Loading the local model | at the lab's start, off the loop; keywords alone until it is loaded | the probe, in a fresh process: 8.5 s to import numpy, onnxruntime and `tokenizers`, 1.0 s for that tokenizer, 1.6 s for the session, 22 ms for the first query; in the lab onnxruntime is already imported and the hash is added; K2 times the load step by step, the lead's smoke the lab's own window |
| Keywords and dense in memory | none: reads on their own connection never wait on indexing | 0.3 to 13 ms for FTS5 over 20,000 chunks (kb/report3.md, kb/report4.md); 2 to 21 ms dense (above); K2's pass while a document indexes |
| The model's second request | the lab's, unchanged | K5: search turns in try 1; K7: with passages carried |
| Indexing a document | in the background; no call waits on it; `local` in batches of 4 at 4 threads, the arena on, waiting after each batch as long as it took while a call is live; `t2` 1 passage a request, a 0.25 s pause between; with either, no batch started while a search is in flight | K3: chunks a second and seconds a page by embedder, at that pacing (the probes: `local` 5.1 to 5.5 chunks a second, `t2` about 0.6 s a passage at 4 a request); K5: a call's turn end and first audio while a document indexes |

### Blocks, in order

**Block 0 · The measurement first (three builders and the lead).** Open questions 1, 2 and 4 are
answered ("The owner's decisions"). At its start the lead exports the local model from the
probe's scripts (`p013/local_embed/`), in a scratch venv outside the workspace, so neither the
lock nor ARCH-OWNER's torch rule (`harness.toml:98-104`) ever sees torch: torch 2.15.0+cpu by
`uv pip install --offline --no-deps torch==2.15.0`, then its dependencies, transformers 5.20.1
and `tokenizers` by name (the cache lacks torch's resolver metadata; 623 MB of packages, used to
export alone); multilingual-e5-small from the HuggingFace cache through torch's legacy exporter
(opset 17, dynamic axes) with the probe's one-line patch (torch's `_add_onnxscript_fn` imports
`onnx`, which is not cached; the patch passes the bytes through, as this model has no custom
functions): about 12.5 s, one 448.4 MB file with the pooling and the normalize inside the graph.
It and the cached `tokenizer.json` (the lab's tokenizer is the cached `sentencepiece.bpe.model`,
placed beside them the same day, "Packages, offline") go into the main checkout's
`var/agent-lab/models/multilingual-e5-small/`, with the probe's reference texts and torch's
vectors of them (`out/e5_ref_texts.json`, `out/e5_torch_ref.npy`), the commands and each file's
SHA-256 into the progress log. Its first commit, the lead's, adds the packages (What exists,
"Packages, offline"), so ARCH-DEPS passes for every module Block 0 imports; the embedder's two
settings with the checks and the isolation they need (The embedder, "The settings"), with
`poe settings-ref` run; HOSTING.md's section on the model's folder (its files, their SHA-256,
how they reach a host, the export's commands), which the local embedder's refusal names; and
lays down Track P's interfaces as stubs that raise. Track K builds what open question 2's answer
uses (The library, above) with its tests, the guide's paragraph, and Ole5's baselines unchanged,
and the lab's side of the tool, so that K1's recording runs on the prompt and the tool that ship:
`tool.py` (the search tool over a `KnowledgeBase` it is given, and its description naming each
ticked group and what it holds, The tool), the definition's `document_groups` field with the
tools check's slot (The definition), the reserved name, and `compose`'s `Wiring` field with
`NO_DOCUMENTS`; Track D reuses them unchanged. Track P builds `normalize.py`, `parse.py` and
`chunk.py` with their tests (K4's counts). Track S builds `embed.py` (`local`, each file's
SHA-256 from the progress log a constant, and `t2`, each behind a fake in the tests), `index.py`
and the search with its bound, and `agent_lab/knowledge/arms.py`, the arms' runner (a command
with `--help`, reading the set, and the local model from the folder `--models` names, by a check
of its own, since `check_out` refuses a folder that exists (`testing/run_checkout.py:132-142`):
absolute, existing, inside neither the run's worktree nor any other linked worktree, under the
main checkout's git-ignored `var/` or outside the repository, each of the model's two files
matching its SHA-256 constant in `embed.py`. Before any arm runs it embeds the probe's
reference texts through the lab's `local` path, each on its role's side with its prefix taken
off, and refuses to run unless every vector is within 1e-5 of torch's; it chunks the frozen set
once and embeds the same chunk ids with each embedder, a count in code holding that D-local and
D-T2 search the same chunk ids; it prints each arm's metrics, its cost estimate first, stopping
at $10), run as a `poe` task, `lab-knowledge`, that refuses the main checkout (`run_checkout`)
and checks `--out` (`check_out`) as lab-check does (`checks/run.py:213-214`), named in
CLAUDE.md's run line and inside its long task row, so the file stays at 120 lines (DOC-ENTRY,
`harness.toml:432`). Meanwhile the lead has the set written
and checked (K1's data) and frozen in its commit before any arm runs. After the merges: the
model's queries recorded once (K1), then the arms under both locks, then K7; the result in the
progress log and told to the owner; `AGENT_LAB_EMBEDDER`'s default becomes the kept arm at Block
1's first commit, `t2` until then. Nothing is routed yet.

**Block 1 · Documents in the lab (two builders).** At its start the lead asks open question 3.
Its first commit, the lead's, lays down what both tracks need (docs/plans/README.md, "Parallel
tracks", 1-2): the embedder's default set to the arm K1 kept, with `poe settings-ref` run; the
routes' shapes and a stub `documents_routes.py` included in `server.py`'s `build_app`
(:170-174), its `X-Document-Name` header among the CORS middleware's (:160-165); the knowledge
store on `Running` and `Lab` (`lifespan.py:50-55`, `routes.py:97-105`); the new codes and
messages in `answers.py`, whose `Code` list is closed (:48-62: a duplicate name, a full group,
411), with `texts.js`'s `REFUSALS`, tied to it by `tests/agent_lab/test_page_refusals.py:38`; the
caps in `Limits` and `views.py`'s `defaults` (:86-97); and the page's new files in `FILES` as
stubs.
Track D: `knowledge/store.py` and `jobs.py`, `documents_routes.py`, the lifespan's opening of
the knowledge store between the store and the registry (`lifespan.py:84-113`), the lab's
documents on `Wiring` for Track K's tool, field and slot (Block 0), the registry's re-put on a
group's change, the prepare route's states and warm-up, the watch's titles, lab-check's
`NO_DOCUMENTS`, and the local model's load and hash check at the lab's start. Track W:
`web/documents.js`, `web/groups.js`, the Documents area's styles, `builder.js`, `form.js`,
`ready.js`, `watch.js`, `texts.js`, `index.html`, the lights, on the first commit's shapes
behind a fake of Track D's routes. Merged
D then W, the gate after each; the routes' and the jobs' tests that run on real threads repeated
5 times. Then the lead's smoke with the browser pane's fake microphone (a group of the set's
documents, a call in each language), on a folder of the integration worktree's own, as plan
012's smoke and try 1 ran on its `var/g17` (plan 012:2962-2965, :2996-2998), never the main
checkout's live folder: when K1 kept a local arm, the lead first copies `model.onnx` and
`sentencepiece.bpe.model` from the main checkout's `var/agent-lab/models/multilingual-e5-small/`
into that folder's `agent-lab/models/multilingual-e5-small/`, and the smoke checks that the lab's
start reported `local` loaded, not the fallback to keywords alone. The smoke also records the
lab's own window from its start to the model loaded (K2), the memory (K3) and the calls while a
document indexes (K5). Then **try 1** under both locks, on the smoke's folder: the owner makes
groups of their own documents, ticks
two on an agent with one mock read tool (delay 0) beside them and talks to it; the lead's script
reads the times (K5), and the trace the searches that fell back to keywords alone.

**Block 2 · Close.** Try 1's call-breaking notes fixed (a bug gets a failing test first); the
rest to future improvements. The spec (`docs/design/agent-lab.md`: the routes, the definition,
the tool, the store, the limits), the lab's README, HOSTING.md, SECURITY.md's rows, D-148 and D-149
completed from the builders' notes, the debt rows brought up to date; a whole-plan review; the
gate; the plan moved to `completed/`, the roadmap's row done, main fast-forwarded.

## Tracks

| Track | Block | Goal | Files it owns | Tests |
| --- | --- | --- | --- | --- |
| K | 0 | What open question 2's answer uses: the library's options (D-148) and the lab's side of the tool | `actions/knowledge.py`, `docs/guide/concepts.md` ("Knowledge"), package-design.md's "Built so far" line (for `knowledge_tool`'s new options; the root already exports it); `agent_lab/knowledge/tool.py`, `definition*.py` (the field, the slot, the reserved name), `mcp/names.py`, `compose.py` (the `Wiring` field, `NO_DOCUMENTS`) | `tests/t2_agentic_voice/actions/test_knowledge.py`; the guide's samples; Ole5's baselines unchanged; the description naming each group; the field dropped when empty, the saved agents byte for byte; the slot counted; the reserved name refused |
| P | 0 | Text out of each type; chunks; the normalizer | `agent_lab/knowledge/normalize.py`, `parse.py`, `chunk.py` | Each type, each refusal, the hostile files, K4's counts |
| S | 0 | The two embedders and a fake, the index and its schema, the search, the arms' runner | `agent_lab/knowledge/embed.py` (`local`: the ONNX session and the tokenizer loaded from the model's folder, each file's hash checked; `t2`; the fake), `index.py`, `arms.py`; the `lab-knowledge` task; CLAUDE.md's run line and task row | The fused order on fixed vectors, the bound on a virtual clock, the FTS5 quoting, each embedder's role (`local` over a fake session and tokenizer: every text with its role's prefix, cut at 512 tokens; `t2` with no prefix), `local` refused with what to run when a file is missing or its hash differs, `t2`'s pacing on a fake transport (1 a request, the pause, no batch started while a search is in flight), `local`'s wait after each batch while a call is live, an embedder's failure and log lines naming no text (`tests/leaks.py`), a search while a document is written, vectors read for the active embedder alone with their dimension checked, a search while a re-index between embedders is under way, the `--models` check, the same chunk ids for each embedder |
| D | 1 | Storage, routes, indexing, the wiring | `knowledge/store.py`, `jobs.py`, `documents_routes.py`; `registry.py`, `lifespan.py`, `routes.py` (prepare), `watch.py`, `checks/agents.py` | Routes, caps, restart, export and import, leaks through `tests/leaks.py`; a group and a document deleted while indexing and while a call searches; two uploads at once at the last free slot (one refused); a cut upload leaves no file; a parser that hangs |
| W | 1 | The Documents area and the builder's section | `web/documents.js`, `web/groups.js`, the Documents area's stylesheet, `builder.js`, `form.js`, `ready.js`, `watch.js`, `texts.js`, `index.html`, `lights.js` | Page tests in the fake browser, once in the gate; a loaded agent's groups kept through Save |

The set (`apps/agent-lab/evals/knowledge/`) is the lead's, frozen before any arm runs; no track
edits it. The lead's first commit of each block (the packages, the embedder's settings with their
checks, HOSTING.md's model section and Track P's stubs in Block 0; the embedder's default and the
shared shapes in Block 1, above) is merged before its tracks start. Track S builds on Track P's
interfaces as Block 0's first commit lays them down (stubs that raise), and Track W on Block 1's
first commit, behind a fake of Track D's routes.

## The owner's decisions

- 2026-11-29, the request: "Alongside the MCP tools in Agent lab I want the custom agents to have
  access to knowledge-bases, I want the users to be able to upload documents which can be grouped
  and offered as a tool for the agents. The user can choose which group of documents the agents
  have access to. Also it is possible to have access to many groups. The idea is to give agents the
  ability to search uploaded documents. The knowledge-base should balance speed and accuracy."
- The rulings of plan 012 that this plan extends, as recorded there: "MCP servers by URL, Mock
  tools", with no ready knowledge-search pack in the first version (plan 012:1584-1585), which
  this plan takes up as that plan's future improvement 7 (:2656); "Everyone edits all"
  (:1589), extended to groups and documents; and the open hosting, "no access code needed. and
  without daily limits." (:1580-1581).
- 2026-11-29, rerank: "we can't have a re-reaker". No rerank of any kind: no arm, no step, and no
  future improvement proposing one.
- 2026-11-29, the approval and open questions 1, 2 and 4, asked together: "Approve the plan"; on
  the embedder, "Use local embedding search and vector store that can be hosted later in the same
  project folder. Preferably with no extra processes."; on the tool, "One tool, no narrowing from
  the agent, the user can pick which groups the tools covers, and the tool also specify which
  group/document the chunk came from for context for the agent" (open question 2's (b), each
  passage naming its group and document); on the set, "Written for the test" (open question 4's
  (a)).
- 2026-11-29, after it, on the embedder: "we can use
  EMBEDDING_BASE_URL=https://ds.t2.sa/text_embed/v1". The lead reads the two together: the search
  and the vectors local (the lab's SQLite file and numpy, in the project's folder, in the lab's own
  process), the embedding T2's bge-m3 at `EMBEDDING_BASE_URL` or a local model in that process,
  both measured (K1), nothing outside T2.
- 2026-11-30, after the dev run and K7, asked together with their numbers (the progress log):
  on the arm, "T2 dense, D-T2 (Recommended)", over the rule's L, so the search ships on D-T2,
  `AGENT_LAB_EMBEDDER`'s default `t2`, and held-out runs once on D-T2; on K7's miss, "Fewer
  passages (registered fix)", K7's own rule: the limit or `passage_chars` lowered, each step its
  own replay, until it holds.
- 2026-11-30, asked again once the lead's ranking showed that cut needs 2 passages a search
  (0.675 of dev answerable against 0.916) and that one replay's noise passes the target: "Accept
  the cost for now". The search keeps 5 passages of 2,000 characters, nothing carried changes,
  K7's rule is not applied, and the owner judges the later turns by ear in try 1.
- 2026-11-30, open question 3 at Block 1's start, asked with T2's indexing rate (about 2.8 s a
  page) and the page cap against the parser's 60 s: "PDF, Word, text, Markdown (Recommended)",
  its option (a) with PDFs at most 300 pages: 10 MB a file, 50 documents and 2,000 chunks a
  group, 30 groups, 1 GB of originals in all.

## The measurement, registered before any result

Registered on 2026-11-29, before any run, as [evaluation.md](../../design/evaluation.md) asks;
amended the same day, still before any run, for the owner's answers (K1's arms, K2's baseline,
K3's memory and pacing); amended again on 2026-11-29, before any run, after the revision's
reviews: K1's recording agent, its no-answer measure and its tie over the whole tied set, K1
taking K2's exception, K2's load timings and its pass while indexing on each embedder, K3's
memory measures, K5's calls while a document indexes, and K7's worst case. Rules for all of
them, as plan 012's:

- **Counts in code** (fakes, fixed vectors, the virtual clock) run once in `poe check` under the
  test lock; every count must hold, and a miss is a bug, given a failing test first.
- **Live runs** (T2's service, gpt-oss-120b on Groq) run under the run lock, and under both locks
  when they time anything, the local model's timings among them; each arm at one commit, its
  settings pinned, the arms interleaved by question in one session. A provider failure waits and
  is asked again; one still failing is listed and left out.
- **Timing checks** in the try (K5) are recorded checks, not keep rules: a figure past its target
  has its step named in the log before the next try.
- **Results** go in the progress log the day they are made, with the commit; a departure is a
  `Deviation:` line; an amendment is dated and made before the result it affects.
- **The owner's calls before the run**, answered on 2026-11-29: open question 1 (the arms: the
  local model and T2's service, nothing outside T2, and real uploads the same) and open question 4
  (the set written for the test).

The entries:

- **K1 · Retrieval, by arm** (Block 0). *Better:* an expected chunk among the five returned more
  often than arm D-T2 (Ole5's method, dense on T2's bge-m3) on the same dev queries, with Arabic,
  English and across the two. Ole5's 0.816 (at k = 7 on Ole5's set, plan 006:955-963) is context
  only, not like for like.
  *Data* (open question 4's answer, "Written for the test"): six documents written for the set by
  a model from outlines the lead fixes before any run, each 3 to 8 pages: in Arabic a Saudi
  clinic's policies, an HR handbook in MSA and a product's warranty terms; in English an airline's
  baggage rules, a software product's user guide and a café chain's FAQ. Each is indexed once,
  two in each type (the clinic's and the baggage rules as PDF, printed by the browser from the
  written text; the HR handbook and the user guide as Word, written by python-docx; the warranty
  and the FAQ as Markdown), so each parser is in the path. The six form three groups, named in
  the outlines, with descriptions frozen with the set. 150 questions, written by a model the lead
  names in the log before writing, from the outlines' facts alone, never seeing the documents'
  text: 50 in Saudi Arabic, 50 in MSA and 50 in English; among them 30 across languages (an Arabic
  question about an English document, and the reverse), paraphrases, exact numbers and names, and
  10 with no answer in the set. A second model (gpt-oss-120b on Groq), the checker, attaches each
  one's answer as a short quote of its document (its evidence span) and confirms it. Each question's
  share of normalized content words found in its span is reported by kind, and a paraphrase above
  0.5 is rewritten before the freeze. A chunk is expected when it holds the span after
  normalization with all whitespace removed, or, for a PDF, matches it at a partial ratio of 95 or
  more (rapidfuzz); a span that crosses two chunks makes either one expected; at the arms' commit
  a count in code lists every item mapped to no chunk, and it must be 0 before any arm runs. Split
  by item (every question that names the same evidence span), stratified by language and kind, by
  a script with `--check` (evaluation.md, "Splits"): dev about 90, held-out about 60. Files in
  `apps/agent-lab/evals/knowledge/` (the documents, `questions.toml`, `split.json`), frozen in one
  commit before any arm runs. Held-out's queries are recorded untraced and never read item by
  item; its results are given as aggregates, any group under 5 items pooled into "other", and read
  once. The owner's own documents are heard in the try instead.
  *Arms:* L (keywords, normalized); D-local and H-local (dense, and hybrid by RRF, on
  multilingual-e5-small in the lab's process); D-T2 and H-T2 (the same on T2's bge-m3). Each
  embedder's query vector is computed once a query and shared by its dense and hybrid arms.
  *Metrics:* hit@5 (an expected chunk among the five returned) and hit@1, and hit@k with the
  characters read at each k for k = 1 to 5, by arm (as plan 006's K0, :697-712), on the query the
  model writes for the question and on the question as asked. Each question's query is recorded
  once through `compose`'s built prompt and tools at the lab's profile (gpt-oss-120b at effort
  high, D-145; `line_for_caller` among the parameters, D-147), with Track K's tool, field and
  wiring (Block 0), for an agent whose definition (its instructions and languages, no other tool)
  is written with the set and frozen in its commit, ticking the set's three groups; text only,
  and searched by every arm over those three groups, so the arms differ only in the search; a
  question the model answers with no search counts as a miss on the model's queries, and the
  no-search questions are reported apart. The characters returned, median and p90; by arm, the
  top-1 margin (the first result's score less the second's, on each list's own scale) at the
  median and the 10th and 90th percentiles, for the answerable questions against the 10 with no
  answer, reported, not ruled: the shipped search applies no score floor and always returns its
  top 5 (the local probe's unrelated passages scored 0.70 to 0.72, and plan 006 found its scores
  too close for a cutoff, :359-361), so whether the agent says it does not know is heard in try
  1; the share of the set's chunks past e5-small's 512 tokens, reported.
  *Rule:* on dev, among the arms whose K2 p95 is at most 400 ms (when no arm with an embedder is,
  K2's exception decides), the one with the highest hit@5 on the model's queries is the best; an
  arm not beyond the noise from it by a two-sided sign test by item (p of 0.05 or more; the
  library's `sign_test`, evaluation.md's "Judging a change") ties with it. Among the tied set (the
  best and every arm tied with it) the arm with the lowest K2 p95 is kept; any arm whose p95 is
  within the larger of its own and that arm's spread (an arm's spread: the highest less the lowest
  of its three K2 runs' p95s) counts as fastest too; if several remain, a hybrid goes before its
  own dense arm, then the higher hit@5, then the lower p95. Then the held-out, once, on the kept
  arm: hit@5 of at least 0.90 is the target. A miss does not hold Block 1 back: the kept arm is
  still the best measured; held-out's misses are told to the owner as aggregates by kind
  (language, type, kind of question), and the next arm to try is named in the log from dev's
  misses alone, before try 1. *Expected:* the local arms far faster (a query 6.2 ms at p95
  against T2's 286 ms, the probes), T2's bge-m3 perhaps more accurate, across languages above all
  (e5-small's one miss of 12 was a Saudi question about an English passage, the local probe), a
  hybrid ahead of its dense arm, and L behind across languages (BM25's recall@100 on Arabic
  queries about English passages is 18.9 against bge-m3's 71.1, kb/report3.md); the rule
  decides, and a tie between a local and a T2 arm goes to the faster, the local, lower at p95 by
  far more than any spread of K2's runs.
  *When:* after Block 0's merges. *Cost:* 150 model requests at high effort, recorded once (Groq,
  under $0.20); the embeddings, about 900 queries (K1's and K2's, each shared by an embedder's two
  arms) and the set's indexing per embedder, cost nothing a request (T2's service and the local
  model); about 1 h under the locks.
- **K2 · The search's own time** (Block 0, with K1). *Metric:* each arm's search, from the query
  in to the passages out, on this laptop, over the dev queries, 3 runs warm (one search first, its
  time left out), p50 and p95, the embedding's share apart; the first search after 70 s idle (10)
  and after 6 minutes idle (5), each embedder searched after each wait, timed apart; before the
  choice, one pass of the dev queries on each arm with an embedder while a 100-page document
  indexes on that embedder at its pacing (a PDF made at the freeze from the set's six documents'
  text repeated, frozen with the set, in a group of its own that no query searches); and with
  `local`, its load in the arms' runner, the hash, the tokenizer's load, the session's load and
  the first search timed apart over 5 starts, each in a fresh process with onnxruntime imported
  first, as the lab's voice runtime has it, then at the lead's smoke (Block 1) the lab's own
  window from its start to the model loaded, in which searches fall back to keywords alone,
  reported. *Target:* p95 at most 400 ms on the warm runs, which K1's rule gates by, and on the
  pass while indexing. *Baseline:* Ole5's 0.32 s at the median and 0.47 s at
  p90 for an embedding and a Qdrant query (plan 006); T2's embedding alone 249 ms at the median,
  286 ms at p95 and 395 ms at most over 40 warm requests (the lead's probe,
  `p013/t2_embed_probe.py`); e5-small's query 5.7 ms at the median and 6.2 ms at p95 in Arabic,
  6.0 and 7.0 in English, at 4 threads (`p013/local_embed/`, on a loaded laptop, so noisy).
  *Rule:* K1's rule gates by it, the gate at 400 ms; if every arm with an embedder is past it, the
  fastest of them is kept, told as a miss with its step named (K1's rule takes this exception).
  If the kept arm's pass while indexing is past 400 ms, it is told as a miss with its step named,
  its embedder's indexing slowed (a longer pause between batches) and the pass run again, before
  Block 1. The load's timings are recorded, with no rule. Under both locks.
- **K3 · Indexing rate and memory, by embedder** (Block 0, with K1). Chunks a second and seconds a
  page, by type and embedder, over the set's six documents, at each embedder's pacing (`local` in
  batches of 4 at 4 threads, the arena on; `t2` 1 passage a request with a 0.25 s pause between,
  no batch started while a search is in flight: "Batches by embedder"); and, at the lead's smoke
  in Block 1, the first time the lab's process loads the model, the memory each embedder adds:
  the committed bytes (psutil's `private`) and the peak working set, beside `rss`, of a `poe lab`
  process with `local` against one with `none`, after the load and at the peak while a
  document indexes. Recorded; no rule. The probes': `local` 5.1 to 5.5 chunks a second, its
  process 971 MB committed after the load (763 MB working set, a 1,126 MB peak during the load);
  `t2` about 0.6 s a passage at 4 a request. It tells the page's wording for a large file and
  HOSTING.md's memory line.
- **K4 · The parsers' fidelity** (Track P, counts in code). Each of the six documents in all three
  types: the text extracted from Word and from Markdown equals the written text after
  normalization; from PDF, at least 0.98 of its characters by a similarity ratio (pypdf's spacing
  differs); a page made reversed for the test is flagged, and no page of the six is flagged
  otherwise; every procedure of at most 2,000 characters and every table row of the six kept
  whole in one chunk, a longer procedure split only between items; a scanned PDF (a page of an
  image), a password, an entity, a part over its cap and a `word/document.xml` over 20 MB each
  refused; and, Track D's in `jobs.py`, a PDF that never finishes parsing (a fake parser that
  sleeps) failed at the limit and not queued again at the next start. *Rule:* every count holds,
  or the gate fails.
- **K5 · The time to first audio on search turns** (try 1; a recorded check). The try's agent has
  one mock read tool (delay 0) beside its two groups. *Metric:* the search turns' mean time to
  first audio, pooled over every search turn of try 1, with their count; beside it the mock
  read's turns' mean, the search turns' step medians (`llm_first_token_ms` among them) and the
  passages' characters carried by each turn after a call's first search; by the lead's script
  (`tests/agent_lab/first_audio_report.py`, which gains a split by tool name). *Target:* at or
  under 3.4 s (plan 012's G18 target for a mock tool turn at delay 0, 2.9 s, plus 0.5 s;
  plan 012:2316-2318); with few turns a difference under 0.3 s is noise, as G18 rules. A miss has
  its step named (the embedding, the search, the model's second request, the carried passages)
  before the next try. Beside it, recorded: the most search results any search turn carried, and
  which search turns overlapped indexing; and at the lead's smoke, one call in each language
  while a document indexes on the kept embedder against one with none, each call's turn end (the
  speech's stop to the turn closed) and time to first audio at the median, from the console's
  Export JSON.
- **K6 · Nothing else moves** (Track K, counts in code). With the new options at their defaults,
  Ole5's prompts and its knowledge tool's schema byte for byte as before; every saved agent's
  prompt and tools unchanged with no group ticked.
- **K7 · Passages carried** (Block 0, after K1). A replay as plan 012's G11 (:1242-1249): 20
  one-turn requests an arm through `TextCall` at the lab's profile, with 0, 1, 4 and 12 carried
  search results of the kept arm at k = 5, 12 the most the code allows (3 searches a turn,
  "Chunking", in each of `KEPT_TURNS` 4 turns, `agent/tool_calls.py:66`, :95). *Target:* the
  first clause within 150 ms (p50) and 300 ms (p95) of the 0 arm's, for the 1 and 4 arms; the 12
  arm's gap recorded and told to the owner. *Rule:* past the target, the limit or
  `passage_chars` is lowered until it holds, each step its own replay, before Block 1. Under both
  locks.

| Run | When | Lock | Requests | Time | Cost |
| --- | --- | --- | --- | --- | --- |
| The checker over the 150 questions | Block 0, before the freeze | Run | 150 | About 15 minutes | Under $0.20 |
| The model's queries, recorded once (K1) | After Block 0's merges | Run | 150 | About 15 minutes | Under $0.20 |
| The arms (K1, K2, K3) | After the queries | Both | About 900 query embeddings (each shared by an embedder's two arms), the set's indexing and a 100-page document's per embedder, about 3,200 searches, 5 starts of the local model | About 1 h, then about 45 minutes of idle waits | Nothing a request: T2's service and the local model; the model's queries, recorded once above, are the run's Groq requests |
| The passages carried (K7) | After the arms | Both | 80 | About 15 minutes | Under $0.30 (the 12 arm's requests are the longest) |
| Try 1 and the lead's smoke | Block 1 | Both | A few calls | About 1 h of the owner's | A few dollars |

## Open questions (each asked when the work needs it, with its explanation)

Questions 1, 2 and 4 were asked with the approval and are answered; 3 is asked at Block 1's start
(it decides the storage and the page's caps).

1. *Answered 2026-11-29 (the owner): "Use local embedding search and vector store that can be
   hosted later in the same project folder. Preferably with no extra processes.", then "we can
   use EMBEDDING_BASE_URL=https://ds.t2.sa/text_embed/v1".* The search and the vectors are the
   lab's own, in its SQLite file and its process; the embedding is the local model in that
   process (`local`) or T2's bge-m3 at `EMBEDDING_BASE_URL` (`t2`), both measured (K1). Its
   second part, where real uploads go, is answered with it: to T2's service or the lab's own
   process, nothing outside T2; `AGENT_LAB_EMBEDDER`'s default is the arm K1 keeps, `t2` until
   then (The embedder). On the open lab anyone who uploads, deletes and uploads again loads T2's
   shared service (with `t2`) or the lab's processor (with `local`) (TD-170).
   *The question as asked:* each upload's text is sent once to the embedder when it is indexed,
   and each question when it is searched: may they go to T2's bge-m3 service, to a provider
   outside T2, to both for the measurement, or to neither (keywords alone)?
2. *Answered 2026-11-29 (the owner): "One tool, no narrowing from the agent, the user can pick
   which groups the tools covers, and the tool also specify which group/document the chunk came
   from for context for the agent" (its (b)).* One `search_documents` over every ticked group,
   the query its only argument, each passage naming its group and document (The tool); the
   library's `knowledge_tool` with its new options (The library). Set aside by it: any argument
   by which the model narrows, and one tool a group.
   *The question as asked:* one search tool over the agent's groups, or one tool a group (its
   name derived from the group's, a slot each, a question across two groups perhaps two round
   trips)?
3. *Answered 2026-11-30 (the owner): "PDF, Word, text, Markdown (Recommended)", (a) with PDFs at
   most 300 pages (the parser's 60 s; "The owner's decisions").*
   **The first version's types and caps.** (a) PDF, Word, plain text and Markdown, with 10 MB a
   file, 50 documents and 2,000 chunks a group, 30 groups, 1 GB of originals in all (an open lab's
   disk and memory stay bounded: a full lab's vectors are about 250 MB); (b) the same and Excel
   and PowerPoint (python-pptx is not cached, so PowerPoint waits for a download); (c) other caps.
   *The lead recommends (a).*
4. *Answered 2026-11-29 (the owner): "Written for the test" (its (a)).* The set is written by a
   model from the lead's outlines, as K1 says; the owner's own documents are heard in try 1.
   *The question as asked:* the measurement set written by a model from the lead's outlines, or
   the owner's own documents and questions?

## Debt rows this plan adds (written with the plan's commit)

| ID | Debt | Why it matters | Proposed fix |
| --- | --- | --- | --- |
| TD-170 | Document groups are open to everyone, as agents are (TD-161): anyone uploads to, reads through an agent, renames or deletes any group | Anyone can fill the caps, read every document's text by asking any agent that ticks it, delete a group with no way back, and load T2's shared bge-m3 service (with `t2`) or the lab's processor (with `local`) by uploading, deleting and uploading again | With TD-161's fix: per-address limits on uploads, a group's own access code as an option, a deleted group kept a while with a restore |
| TD-171 | A document's text reaches the model only inside the data frame, and a group's name and description reach the search tool's description unframed (as TD-166's MCP descriptions) | A hostile document or description can steer the model toward a write tool of the same agent | With TD-166's fix: a write checked against the caller's words; group text kept out of the description, or checked by a model when saved |
| TD-172 | Originals and chunks are kept in plain files under the lab's folder | Whoever reads the folder or its backups reads every document | Encrypted at rest with TD-162's key, or kept on the host's encrypted disk alone |

## The roadmap row

`| M12 | Agent Lab: knowledge bases from uploaded documents | in progress ([013](active/013-agent-lab-knowledge.md)) |`,
after M11, landed at the approval with its paragraph under "Milestones" (DOC-PLAN,
DOC-MILESTONE). It is a milestone, not side work: it adds a capability to the lab and small options
to the library, as M11 did.

## Future improvements

Ordered by expected value; written again at the close.

1. bge-m3 local on a host with the memory: T2's model in the lab's process, so no document leaves
   the server whichever arm is kept; not run here, its fp32 weights 2.27 GB against this laptop's
   0.6 to 2 GB free (kb/report4.md, `p013/local_embed/`), measured on K1's set before it is kept.
2. int8 quantization of the local model once `onnx` may be installed (it is not cached, so the
   probe could not quantize): a smaller file and less memory, measured on K1's set.
3. Scanned PDFs, by OCR, and the reversed pages fixed rather than flagged.
4. Excel and PowerPoint.
5. A group exported and imported with its documents.
6. The search on the caller's words as the turn ends, beside the model's request, to skip a round
   trip (plan 010, row 5.2's idea; kb/report3.md's third option).
7. The hybrid index, the parsers and the embedders in the library for every team, and Ole5's
   sparse query beside its dense one (plan 006's first named amendment; plan 010, :682).
8. A context line written for each chunk at indexing (Anthropic's contextual retrieval, a 49% cut
   in failed searches with keywords, kb/report3.md), measured on K1's set.
9. A document's indexed text shown on the page (its original is shown or saved since
   2026-12-01), and a group's revisions with a restore (TD-170).

## Progress log

- 2026-11-29: the owner's request; four readers mapped Agent Lab, the library's knowledge search
  with plan 006's numbers, outside research, and the offline packages, FTS5, the models on disk
  and the keys, each fact with its source; the lead's design brief; a scratch probe timed brute
  force numpy search (2.1 ms p50 for 10,000 × 1,024, 11.8 ms for 50,000); pypdf 6.19.0,
  python-docx 1.2.0 and lxml 6.1.2 seen in the uv cache. This draft written from them, every
  file:line checked against main at 8eb1e937. Next: the owner's approval, then Block 0 with open
  questions 1, 2 and 4.
- 2026-11-29: the owner's first ruling of the day ("The owner's decisions") applied to the whole
  draft. Three reviews (the code's truth, the rulings and security, the voice and the
  measurement) applied before approval: the packages in Block 0's first commit, a first commit
  of shared shapes in Block 1, uploads reserved before a byte and named in a header, parsing in a
  child process, reads that never wait on indexing, K1's rule, split and spans, K5's target, K7.
- 2026-11-29: approved ("Approve the plan"), with open questions 1, 2 and 4 answered, then the
  owner's "we can use EMBEDDING_BASE_URL=https://ds.t2.sa/text_embed/v1" ("The owner's
  decisions"). The lead's probe of T2's service (`p013/t2_embed_probe.py`, made-up text): 1,024
  dimensions, unit norm, a question 249 ms at the median and 286 ms at p95, a batch no faster
  (about 0.6 s a passage). A probe agent's report on a local model (`p013/local_embed/`, the
  laptop at 0.6 to 2 GB free): multilingual-e5-small exported to ONNX (448.4 MB) with a one-line
  patch to torch's exporter, run in onnxruntime with `tokenizers`, a query 5.7 ms at the median,
  5.1 to 5.5 chunks a second, 763 MB after the load, 11 of 12 questions at rank 1; bge-m3 not run
  (memory); int8 not possible (no `onnx`). The plan revised from them: the embedders `local` and
  `t2`, measured as five arms; `EMBEDDING_BASE_URL` and what the settings checks need for it; the
  pacing of indexing by embedder; the model's folder and its export in Block 0; the costs; the
  parser's child process kept and explained; the narrowing argument gone, open question 2
  answered; future improvements 1 and 2.
- 2026-11-29: two reviews of the revision (consistency; the measurement and the voice) applied
  before any run: `--models` checked on its own (`check_out` refuses a folder that exists); the
  model copied into the smoke's and try's folder; one passage title and source format; Track K
  without the root's export, and with the lab's tool, field and wiring in Block 0 so K1's
  recording runs on what ships; the settings test's change and `poe settings-ref` in Block 0's
  first commit; HOSTING.md's model section in that commit; vectors keyed by chunk and embedder;
  `t2` at 1 passage a request; `local` yielding while a call is live; the load's and memory's
  figures as the probe measured them; and the measurement amended (above).
- 2026-11-29: the approval commit, on `plan-013-integration` from main at 8eb1e937. It adds the
  hyphens to the plan's own numbers (D-148, D-149, TD-170 to TD-172; each decision-log entry now
  names its decision) and writes D-148 (the library's `knowledge_tool` options) and D-149 (the
  lab's knowledge bases) in decisions.md as Accepted (the owner's approval; written from the
  plan's design, completed by the lead at the merges), the debt rows TD-170 to TD-172 in
  tech-debt.md, and the roadmap's M12 row and paragraph; the numbers were checked free on main
  and every branch. Next: the local model's export, then Block 0's first commit (the packages,
  the embedder's settings, HOSTING.md's model section, Track P's stubs).

- 2026-11-29: the local model exported and placed, in the probe's scratch venv outside the
  workspace (torch 2.15.0+cpu, transformers 5.20.1, `tokenizers` 0.23.3): `export_onnx.py eager
  patch` (`p013/local_embed/`) on the HuggingFace snapshot
  `614241f622f53c4eeff9890bdc4f31cfecc418b3`, inputs `input_ids` and `attention_mask`, output
  `embedding`; then `place_model.py <the probe's out> <the snapshot> <the folder>` (`p013/`)
  into the main checkout's `var/agent-lab/models/multilingual-e5-small/`, and the snapshot's
  `sentencepiece.bpe.model` copied beside them. SHA-256: `model.onnx` (470,217,848 bytes)
  `66219065728d57a857f015a803d0df3ff2f0082110f5f25fafeafe9abaa3d5f3`;
  `sentencepiece.bpe.model` (5,069,051 bytes)
  `cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865`; `tokenizer.json`
  (17,082,730 bytes, the export's, unused by the lab)
  `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39`; `reference_texts.json`
  `9e53e2be6629f75cac0d4f5cff4ba0c0428b2cee4f0580b78dc1eb5346d2c8ed`; `reference_vectors.npy`
  `343a34fd34c5bf3046293e1278a753a93f15903b2b6986de2a2b67edaefdb888`. The ONNX vectors of the
  28 reference texts within 1.17e-7 of torch's. The first commit's builder stopped at `uv add`:
  `tokenizers` does not lock offline ("Packages, offline"), so the lab tokenizes by
  sentencepiece, already in the lock, its ids checked equal on 2,108 texts once stripped and the
  reference vectors from them within 1.4e-7 of torch's (`p013/sp_parity.py`; The embedder).
  Deviation: the set's documents and questions were written on 2026-11-29 by Claude Opus 5.5
  (`claude-opus-5-5`, one agent a document and one a language, the question writers given the
  outlines alone) before the writer was named here; no arm or result existed yet.

- 2026-11-29: Block 0's first commit: `uv add --offline --package agent-lab pypdf python-docx
  numpy rapidfuzz onnxruntime sentencepiece` (the lock gains pypdf 6.19.0, python-docx 1.2.0 and
  lxml 6.1.2, no other version moved; no `httpx`, T2's embedder to use the declared `httpx2`);
  `AGENT_LAB_EMBEDDER` and `EMBEDDING_BASE_URL` (`UNPREFIXED`, named so by `_cannot_load`) with
  the settings checks the plan lists and `poe settings-ref`; HOSTING.md's "The documents'
  embedder" and "The local model's folder"; Track P's interfaces as stubs that raise
  (`agent_lab/knowledge/`: `parse.py`'s `Block`, `ParsedDocument`, `ParseError` of a closed
  `ParseFault`; `chunk.py`'s `Chunk`, `passage_title`, `passage_source`; `normalize.py`'s
  `for_keywords`). A review fixed a `ParseError` that could not come back from the child process
  (pickled, it rebuilt from its message: `__reduce__` added, with a test) and HOSTING.md's line
  saying the lab reads neither setting (it checks both at its start). Gate: 12,415 passed, 2
  skipped. Left to Track P: a fault of its own for text not UTF-8, if the page should say so.

- 2026-11-29 to 30: Block 0's tracks, one builder a track, each reviewed and gated, merged into
  `plan-013-integration` (a workflow, 11 agents; logs in `p013/`).
  - The set frozen (2ae3634a): `eval_set.py`, `split.py` (`--check`), `split.json`,
    `recording.agent.json` and the set's README. An item: the questions linked by a shared span
    (NFKC, whitespace removed) or a shared fact id, closed transitively, a no-answer question an
    item of its own; the fact link is the lead's reading of "every question that names the same
    evidence span", so that no fact is asked on both sides. 98 items (57 single, 10 of them
    no-answer; 30 pairs; 11 triples; the fact link joins 9 that spans alone would split), 39
    held out (salt "plan-013-2026-11-29", 4 tenths, Ole5's rounding and ties): 90 dev questions,
    60 held-out (20 English, 21 MSA, 19 Saudi; 3 no-answer, so pooled into "other" there). An
    item's stratum is its first question's by id, so most items asked in several languages are
    stratified English (50 items, MSA 33, Saudi 15); the sides' languages stay balanced.
  - Track K (c3a59545): D-148's three options; the lab's `search_documents`; `Group`,
    `Documents`, `NO_DOCUMENTS`; `Wiring.documents`; `document_groups` in the definition. K6:
    the 16 saved agents' prompts byte for byte the same, the reviewer taking the digests again
    from e4e39850's sources. Review: no problem.
  - Track P (21d754a7, review fix 55a8f47a): `for_keywords`, the four readers, PDF lines rebuilt
    from pypdf's text pieces, and the chunker. K4: Word and Markdown equal the written text for
    all six documents; the PDFs 100.00 (hr 99.99); no page of the 18 files flagged reversed, a
    reversed test page flagged; the review added a scanned PDF of image pages, refused.
  - Merges 08581e15, 9648d0ce and d6751397, then 80d8273c (the recording agent read through
    `read_draft` with its three groups). Gate: 12,661 passed, 2 skipped.
  - Track S: part 1 (adfb31df) the embedders and the index (the schema in `index_file.py`, the
    lists and RRF in `ranking.py`, the held vectors in `vectors.py`); the real model's reference
    vectors within 1e-5 through the lab's own path (an opt-in test, run once). Part 2a
    (5f74b801): `base.py`'s `IndexDocuments` over Track K's seam, and `poe lab-knowledge`. Part
    2b (3fd16052): `--record`, K2's parts (`--only`), K3. Review: nothing blocks; merged
    c27170f5. Gate: 12,804 passed, 3 skipped; `lab-knowledge --help` and `split --check` pass.
  - Ruled by Track S, recorded here before any result: a span maps by NFKC, the cell separator
    " | " read as a space, then whitespace removed (bare NFKC left 17 of 140 unmapped in the
    Word and Markdown tables); 140 of 140 map, counted in code. Among equal hit@5 the best is the
    lower p95, then the order L, D-local, H-local, D-T2, H-T2. A question whose query embedding
    fails after every wait is left out of every arm. K2 times `index.search` with no vector given
    plus the passages read back; the idle waits give the median and the most; the indexing under
    a pass is cancelled at the pass's end; a load start's first query is `WARM_TEXT`'s
    embedding; K3 is measured with no call live. `--queries` is
    `{"queries": {"<id>": ["<query>", ...]}}` (an empty list: no search) with the recording's
    model, effort, commit, cost and failures beside it. The recording: one text call a question
    as agent `lab-check000`, MSA asked in the `ar-SA` call. What is embedded is `chunk.text`
    alone; Track D's `jobs.py` embeds the same. Held-out runs once: this log holds that, not the
    runner.
  - Left for Block 1: the query is not NFKC-folded before its embedding (`index.py:207`; all 150
    questions already are), Track D folds it; `TOLD` says "the groups below" when none is held;
    the 500-page cap against the parser's 60 s (the 100-page PDF parsed in 8.1 to 14.9 s, so 500
    pages could pass 60 s: open question 3); `check.py`'s message for a bad group id; `hints.py`'s
    budget without the search; `form.js`'s `canonical` keeping `document_groups`; the store's
    group id tied to `GROUP_ID`; the registry putting agents again when a group changes; the
    README's row for `evals/knowledge/`. K7 is not built yet.

- 2026-11-30: K2's load starts alone first, at 4e52e671 (`--only load`, both locks,
  `var/runs/k2-load-check`), to see the child process work on the real model: 5 of 5 started;
  onnxruntime's import 4.6 s at the median, then the hash, the tokenizer and the session 1.9 s,
  the first query 22 ms.
- 2026-11-30: K1's queries recorded at 4e52e671 (the run lock, `var/runs/k1-record`): 150 of
  150 searched by the model (17 more than once; the first query, written before any passage,
  is the one the arms read), none with no search, none failed; 324 requests, $0.20 of the $10
  cap (estimate at most $1.46). The recording's own search ran on H-local.
- 2026-11-30: the arms on dev at 4e52e671 (both locks, `var/runs/p013-k1-dev`: `report.md`,
  `searches.jsonl`). The first start refused before any work: `.env` does not hold
  `EMBEDDING_BASE_URL`, so the run had the owner's address in its environment.
  - The set: 72 chunks, 140 of 140 spans mapped, 2 chunks past 512 tokens, the reference
    vectors within 1.42e-7, no question left out by a provider.
  - hit@5 of 83 on the model's queries (as asked): L 0.807 (0.663), D-local 0.735 (0.723),
    H-local 0.795 (0.711), D-T2 0.916 (0.928), H-T2 0.892 (0.819).
  - K2's warm runs, p95 (p50): L 1.2 ms (0.9), D-local 9.5 (7.4), H-local 10.0 (7.6), D-T2
    447.9 (287.1), H-T2 447.8 (287.3); the embedding nearly all of T2's time.
  - The rule: the T2 arms past the gate on all three runs; L the best of the rest (67 of 83);
    D-local (5 items better, 9 worse, p 0.424) and H-local (2, 3, p 1.000) tied; L the fastest.
    **Kept: L.**
  - After an idle wait, the first search: local 9 ms; T2 482 ms at the median after 70 s, 533
    after 6 minutes (one of 5 late, keywords alone). While the 100-page PDF indexes: local p95
    22 ms; T2 1,010 to 1,015 ms, 25 and 37 of 90 searches falling back to keywords, past 400 ms.
  - K3: local 10.7 chunks a second (0.22 s a page), T2 0.87 (2.76 s a page), no call live.
  - Checked by three agents (`p013/k1-recheck/`, `p013/t2-latency/`, `p013/refute/`): every
    figure recomputed from `searches.jsonl`, none differs; L would be kept without the gate too
    (D-T2 the best, L tied with it, 14 items better and 5 worse, p 0.064, then the fastest).
    H-T2 is the one arm beyond the noise ahead of L (7, 0, p 0.016). Across languages L finds 3
    of 15 dev questions (D-T2 14, D-local 7, H-T2 9): the model wrote 12 of the 15 queries in
    the caller's language, as the tool tells it. T2's time is its service's: its compute steps
    from about 205 ms to 355 to 380 ms at 16 tokens (16 of the 90 dev queries), plus about 60 ms
    of network; the lab's client within 1 ms of the probe's at p50 and p95, the probe's two
    texts having been under the step. Found beside it: T2's side drops an idle connection at
    about 30 s while the lab keeps it 300 s (`embed_t2.py:39`), so a search after a pause
    reconnects (about 0.5 s), and near 30 s one can fail at once and fall back to keywords.
  - Held-out waits for the owner: it is read once, on the kept arm, and the rule's arm is
    weakest across languages, which try 1 checks.
- 2026-11-30: K7 at 4e52e671 on the rule's arm, L (both locks; the lead's script, built and
  reviewed with dry runs only, `p013/k7/`; `var/runs/p013-k7-carried`): 20 requests an arm,
  alternated, each a fresh `TextCall` at the lab's profile, 4 prior turns scripted with their
  searches real, the measured turn on gpt-oss-120b; every request carried exactly its arm's
  results, counted in code; 86 requests, $0.13. The arms differ in carried size alone, and
  each arm's passages run about 5,000 characters a search, so the result holds for any arm.
  First clause p50 / p95 (first token p50), input tokens: 0 results 943 / 2,335 ms (851),
  1,733; 1 result 1,024 / 2,010 (1,001), 3,493; 4 results 1,349 / 2,401 (1,337), 8,577; 12
  results 1,943 / 2,538 (1,915), 22,266; none cached (`llm.vary_first_line`, by design). The
  target: arm 1 +81 ms p50 and -325 ms p95, PASS; arm 4 +406 ms p50, **MISS**, +66 ms p95;
  arm 12 +1,000 ms p50 and +202 ms p95, recorded. Arm 0 searched on 5 of its 20 measured turns
  (no passages to repeat from), which raises its p95; without those turns arm 1's gaps are +216
  and +429 ms, arm 4's +541 and +821. About 100 to 120 ms of the first token for each search
  result carried. K7's rule (the limit or `passage_chars` lowered until it holds) would cut
  what each search reads (hit@3 is 0.819 on D-T2, 0.723 on L, against 0.916 and 0.807 at
  5), so the remedy goes to the owner first.
- 2026-11-30: the owner's two answers ("The owner's decisions"). Deviation: the kept arm is
  D-T2, the owner's, not the rule's L ("T2 dense, D-T2 (Recommended)"); held-out runs once on
  it. K7's steps follow its rule on D-T2.
- 2026-11-30: held-out, once, on D-T2 at e958f4e8 (the arms' code unchanged since 4e52e671;
  both locks; `var/runs/p013-k1-held-out`, aggregates alone): hit@5 on the model's queries
  **0.965** (55 of 57) against the 0.90 target, met; as asked 0.947; hit@1 0.632 and hit@3
  0.912 on the model's queries. By group on the model's queries: Saudi 1.000 (18), MSA 1.000
  (20), English 0.895 (19); PDF 0.944, Word 1.000, Markdown 0.960; across languages 0.933 (15),
  paraphrase 0.963, numbers and names 0.974, near misses 0.944, direct 0.967; the 3 no-answer
  questions pooled out (under 5 items). Its search time is K2's on dev: p95 447.9 ms against
  400 ms, past, T2's service's (above). No provider failure, no question with no search.
- 2026-11-30: K7's steps prepared, dry runs alone (`p013/k7-rank/`, `p013/k7-limit/`): the
  script takes `--limit` and `--passage-chars`; a ranking from dev (D-T2's hits, the chunks cut
  as the library cuts them, the spans) and K7's fit (48.7 ms of the first clause's p50 for each
  1,000 tokens read, 4 points) put the first setting predicted to hold at 2 passages of 1,500
  characters (56 of 83 answerable), 3 passages not enough (3 of 2,000: +204 ms); one 20-request
  replay's noise on arm 4's p50 gap about 220 ms (bootstrap). Put to the owner again: "Accept the
  cost for now". Deviation: K7's rule not applied, by the owner's ruling; no replay step run.
  Found beside it: `passage_chars` 1,500 keeps every dev span, as 2,000 does (3 of 72 chunks
  are longer). Block 0's measurement is done; next, Block 1, open question 3 first.
- 2026-11-30: Block 1 starts: open question 3 answered ("The owner's decisions"). What Block 0
  leaves to it, by track. The first commit: `AGENT_LAB_EMBEDDER`'s default stays `t2` (the kept
  arm's embedder), and the shipped search is the kept arm's mode, dense, with keywords alone when
  the embedding is late or fails (the index's bound) and with `none`; `parse_pdf.PAGES_CAP` 300.
  Track D: the query NFKC-folded before its embedding (`index.py:207`); `jobs.py` embeds
  `chunk.text` alone, as measured; `embed_t2.KEEP_OPEN_S` under T2's idle close (about 30 s), so
  no search reuses a connection the service has dropped; the store's group id tied to
  `GROUP_ID`; the registry's re-put on a group's change; `check.py`'s message for a bad group id;
  `hints.py`'s budget counting the search; `TOLD` with no group held. Track W: `form.js`'s
  `canonical` keeps `document_groups`. The smoke runs `t2` with `EMBEDDING_BASE_URL` in its
  environment (no local model to copy, K1 kept no local arm).
- 2026-11-30: Block 1's first commit, the shared shapes. The embedder: `AGENT_LAB_EMBEDDER`
  stays `t2`; its settings text, `.env.example` (`poe settings-ref`) and HOSTING.md say the
  search is dense on it, keywords alone when the embedding is late or fails and with `none`, and
  `knowledge/base.py`'s `IndexDocuments` searches in `SHIPPED`, dense, unless given a mode.
  `parse_pdf.PAGES_CAP` 300, tied to `LIMITS.pdf_pages`. The routes' shapes in
  `documents_shapes.py` (`GroupAsk`, `UploadAsk` with the name's rule, `GroupView`,
  `DocumentView`, `GroupsAnswer`, `UploadAnswer`, `DocumentStatus`, `GroupState`,
  `DOCUMENT_ID`, `DOCUMENT_NAME_HEADER`); `documents_routes.py` a stub in `build_app`, each of
  its six routes 503 `not_started` with `NOT_YET`, the header among CORS's; the knowledge store's
  place, `Lab.knowledge` (`knowledge/store.py`'s `KnowledgeStore`, a protocol of `close` alone,
  and its stand-in `NO_KNOWLEDGE`, which the lifespan holds and closes before the saved agents);
  seven codes in `answers.py` (`group_name_taken`, `document_name_taken`, `group_full`,
  `groups_full`, `storage_full`, `file_too_large` 413, `length_required` 411) and `OCTET_TYPE`,
  the 415 message naming both kinds, `texts.js`'s `REFUSALS` tied to the codes by
  `test_page_refusals.py`; the caps in `Limits`, so `GET /api/defaults` serves them; the page's
  `documents.js`, `groups.js` and `documents.css` in `FILES`, empty. Chosen where the plan is
  silent, for the lead: two codes for a name taken (a group's in the lab, a document's in its
  group), each in its own words; 413 past a file's cap its own code, since `too_large`'s words
  and the page's are an agent's; the stubs refuse with an existing code and a message of their
  own, so no code is added to be taken out; `GroupView` carries `agents`, the saved agents that
  tick it, which the page's question before a delete names, and `chunks`, against its cap;
  `DocumentView.type` None until the document is read; the store's place on `Lab` alone,
  `Running` holding it through `lab`.
- 2026-11-30: Block 1's first commit reviewed by an agent that did not write it. Fixed, so that
  Tracks D and W build on one shape: `GroupsAnswer.keywords_alone`, our words for why the search
  runs on keywords alone (None while dense), since the page says so ("Fused", "The embedder") and
  no shape carried it; `documents_shapes.py`'s docstring names the prepare answer's `groups`
  (`{<group id>: GroupState}`, beside `servers`) and a finished `search_documents` watch line's
  `titles` (whole, in rank order), the two answers outside the document routes that both tracks
  read; the name rule's direction characters written as escapes, not as the invisible characters
  themselves, with a test of all twelve by name. Found for Track D: in `dense`, a chunk with no
  vector of the active embedder is not found (index.py's docstring holds for `hybrid`), so while
  a change of embedder indexes again, a group's searches find only what is indexed again.
- 2026-11-30: Track D built on `plan-013-track-d`: `knowledge/store.py` (`KnowledgeStore`, now
  the store itself, and `lab_knowledge`, what the lifespan opens it with; `NO_KNOWLEDGE` gone),
  its rows (`store_rows.py`, the `groups` and `documents` tables added to `index_file.py`'s first
  schema, no step), its originals (`originals.py`), the embedder by its setting
  (`embedding.py`, with `LiveCalls` for the local model's pacing), the indexing (`jobs.py`) and
  the parse's child process (`parse_child.py`: the extension as its one argument, the bytes on
  its input, its answer as JSON, killed past 60 s or at a stop); `documents_routes.py` in place
  of the stubs; the lifespan's opening between the store and the registry; `Wiring.documents`
  on `IndexDocuments` (dense, keywords with `none`); the registry's `regrouped` and `groups`;
  the prepare answer's `groups` (always present, `{}` for none) and its warm-up; the watch's
  `titles`; lab-check's `NO_DOCUMENTS` made explicit; the local model loaded in the background
  at the start, its files hashed first. Block 0's items: the query NFKC-folded before its
  embedding; `chunk.text` alone embedded; `KEEP_OPEN_S` 20 s; ids tied to `GROUP_ID` and
  `DOCUMENT_ID`; check.py's words for a bad group id; the search counted in the hints' budget;
  `TOLD_NONE_HELD`; index.py's docstring corrected for `dense`. Chosen where the plan is silent,
  for the lead: a document's name unique in its group whatever its case; its extension one
  parse.py reads, else 400 at `name`; a cut body 400 with words of its own; a queued document
  `reading`; one with no text failed; the chunks' cap counted at the upload and again at the
  indexing; an embedder's failure failed with a retry at the next start, never indexed by
  keywords alone; a `ready` document indexed again at the start for another chunker's version,
  or another embedder while the one set runs (`none` runs; `t2` unset or `local` refused does
  not), queued after the resumed ones; a document started twice and stopped failed; a
  failed-only group `empty`; the registry's re-put prepares nothing again; the index's rows of a
  deleted document removed in a second transaction, any left by a stop removed at the start.
- 2026-11-30: Track D reviewed by an agent that did not build it. Fixed, with a failing test
  first: the parse's child is spawned apart from the console's Ctrl+C (its own process group on
  Windows, its own session elsewhere), since a Ctrl+C that stops the lab reached the child, which
  exited with no answer, so the document being read was failed "It could not be read" for good
  before the lab's stop could leave it to the next start.
- 2026-11-30: Track W built on `plan-013-track-w`: `documents.js` (the Documents area: each
  group's counts against its caps, its documents' statuses as lit marks, the groups asked for
  again every 2 s while one is busy, `keywords_alone` said when set, New group and Edit in one
  form, uploads one raw request a file, deletes after their question), `groups.js` (the
  builder's ticks, at most 10, a missing group with its Untick), `form.js`'s `canonical` keeping
  `document_groups` and `request`'s file body, `ready.js` reading the prepare answer's `groups`,
  `lights.js`'s group lights, `captions.js`'s "Found" list from a finished line's `titles`.
  Chosen where the plan is silent, for the lead: the editors' helpers in `form.js`, not a new
  file; each list redrawn only when what it shows changed, so the poll takes no focus; a file
  past its cap refused on the page and never sent, and a proxy's bare 413 on an upload told as
  `file_too_large`; uploads one at a time in the order picked; Edit of a group included; the
  builder's group state worked out from its documents, the call's lights from the prepare
  answer; indexing a wait light, empty and missing a fault, none turning Call off; a missing
  group or document in sentences of its own; the draft keeping a group's name as ticked; the
  Documents area not locked during a call; the picker taking parse.py's extensions.
- 2026-11-30: Track W reviewed by an agent that did not build it. Fixed, with a failing test
  first: the Documents area follows the three columns outside their grid (`<main>` holds `.lab`
  then the area), since a sticky column is held within the whole grid, so at 1024 and 1440 px the
  call and agents columns stayed over the area, its Upload, Edit and Delete among it (measured
  in headless Chrome on a static copy). The builder's first choice, a last row of the grid, is
  replaced; its other choices hold.
- 2026-11-30: Tracks D then W merged into `plan-013-integration` (e9be8480, ac7e79c7, fe4bc3bf),
  no conflict, each gated, D's real-thread files and W's real-clock poll 5 of 5. Added: a test of
  the page on Track D's real routes (`test_page_real_routes.py`: the page's own group and upload
  requests, an Arabic name, the real search tool through a real `Watch`, the page drawn on the
  real answers), which found the fake's upload answering `uploading` where the route answers
  `reading`, fixed in `documents_support.py`. Gate at fe4bc3bf: 12,949 passed, 3 skipped. The
  lead's rulings on the reviews: `keywords_alone`, the prepare answer's `groups` and the watch's
  `titles` kept as named; in `dense`, a chunk with no vector of the running embedder found only
  by the keywords' fallback while a change of the embedder indexes again, accepted (only at a
  change of the setting; HOSTING.md says so in Block 2); a document failed by one T2 failure
  while indexing, tried again only at the next start, left, the smoke and try 1 counting
  `document_embedding_failed`; a failed re-index keeping its earlier rows, and the worker not
  started again after an unforeseen error, left (not call-breaking). Outside the plan:
  `test_groq_stt.py`'s `test_each_failure_asked_once` given 1.0 s for the adapter's deadline
  instead of 0.2 s, since three gates in a row failed a different case each, no request reaching
  the fake (the SDK's first request under the gate's load), as GC round 2's fix of GroqChat's
  deadline test; kept.
- 2026-11-30: **the lead's smoke** at 0ff84725, under both locks, in the browser pane, on the
  integration worktree's own `var/p013-smoke` (the voices' phrases copied from plan 012's
  `var/g17`); `T2V_ENV=dev`, the main `.env` by path, and a join key of the smoke's own from a
  file in the scratch folder, since the `.env` holds none since the owner removed its malformed
  line that day (scratch `p013/smoke/`). The fake microphone played Orpheus clips of two dev
  questions across languages, saudi-37 (the English baggage rules) and english-42 (the Arabic
  staff handbook); uploads went through the page's own file input (a `DataTransfer`, the picker
  stubbed). One fault, fixed (below); the rest held.
  - **The start** on `t2`: no `documents_embedder_not_started`, `keywords_alone` None, the note
    hidden; 427 MB committed and a 230 MB working set (426.5 and 229.9 with `none`). K2's start
    window: nothing to record, K1 kept no local arm.
  - **Groups and uploads**: the set's three groups made with the page's form (an Arabic name
    and description among them), two documents each picked at once, the 2 s poll from reading
    to indexing to ready; 72 passages, as K1's; each `document_indexed` on `t2`, none failed,
    about 80 s for the six (K3's 0.87 passages a second).
  - **The layout** at 390, 1024 and 1440 px, scrolled to the end: no overlap of the area by
    either column; at 1024 and 1440 both stick over the bench (48 px from the top half way
    down it); at 390 nothing scrolls sideways.
  - **The builder**: the set's recording agent imported, its three groups (the set's ids)
    shown "Not on this server" with Untick; unticked, the lab's three ticked, saved: each group
    "1 saved agent ticks it", the lights ready; after a reload the ticks kept; the prepare 871
    ms on `t2`, its warm-up within.
  - **Deletes**: two queued documents (the lead's upload into the wrong group); a group's
    question names its documents and the agents ticking it ("1 saved agent ticks the group: its
    calls will no longer find what you delete"), Keep it kept it; a group of 50 notes deleted
    while they indexed, its originals gone, no error logged.
  - **A 9 MB upload into a full group** (50 documents): the page said the 409's words, not a
    lost connection. A body cut short (a 400 with no problem) was not tried: a browser does not
    send one.
  - **The restart**: the lab's process killed while the 100-page document indexed (a kill: a
    background process here cannot be sent a Ctrl+C; Track D's test holds the child apart from
    the console); at the next start it was `reading` and indexed whole, 259 passages in 295 s,
    none failed. Memory meanwhile, no call live: 435 MB committed, a 240 MB peak working set.
  - **K5 at the smoke**, one turn each (from each call's feed file shaped as the console's
    export, `first_audio_report.py`). While the 100-page document indexed on `t2`: english-42
    found and right (800 riyals), the search 510 ms (its embedding 506 ms, dense), first audio
    5,084 ms; saudi-37 right (two pieces of 23 kg), its search dense (527 ms), but its turn ended
    at the clip's comma pause and was cut off by the rest of the question, whose turn heard first
    audio at 3,277 ms; saudi-37 again, as one phrase: the embedding 1,002 ms, past the 1.0 s
    bound, the search on keywords alone (`embedding_late`), one passage, and the agent said it
    did not have the information, wrong; first audio 5,749 ms. With `none`: saudi-37 three
    searches, no answer, 7,522 ms; english-42 three searches, right, 4,893 ms. Each turn's end
    825 to 882 ms. The search turns' first audio, 4.9 to 7.5 s, is past try 1's 3.4 s target
    (K5 is read at try 1): the model's two requests at effort high (first token 1.5 to 2.9 s)
    and speech-to-text (0.7 to 1.2 s) lead; the search 0.5 to 1.0 s on `t2` while indexing, 1 to
    10 ms on keywords. The working line was said in four of the five search turns (2.5 to 3.4 s).
  - **K3, the memory** after the calls: 590 MB committed and a 350 MB working set on `t2` (three
    calls), 585 and 344 with `none` (two): `t2` adds nothing measurable; the calls add about
    160 MB.
  - **Fixed**, a failing test first: the keywords-alone note said its lead-in twice ("The search
    runs on keywords alone: The documents are searched by keywords alone: ..."), the page's
    words before the server's whole sentence; the page now shows the server's sentence as it is,
    and the page test's fake sends one, as the server does.
  - **Noted, not fixed**: the builder's tools line says "0 of 8 tools" with groups ticked,
    though the search takes a slot (Add a mock tool turns off at 7, as built): Block 2's
    wording. The fallback while indexing (the third call) is put to the owner before try 1.
- 2026-11-30: the owner's ruling on the smoke's fallback: "Yes, pause it". Then the owner tried
  the lab themself (six calls on the smoke's folder, every search dense on `t2`, none fell
  back) and asked: "The document section should have more separation in it. Also if we can
  enhance the UI/UX by removing unneeded text with more visual indicators. Generally enhance
  the UI/UX. Also sometimes the model gives up and says it doesn't know before even
  searching." Done, each with a failing test first:
  - **The pause**: `T2Embedder.documents` sends no passage while a call is live (`live`, the
    lab's `LiveCalls`, checked every `LIVE_WAIT_S` 1.0 s), as the local model already waits; a
    document uploaded during a call is indexed after it.
  - **"I don't know" before searching**: the try's calls show it on follow-up turns (the drinks'
    prices twice, until the owner said "can you search?"; a misheard "Boeing fee"), the model
    judging from an earlier search's passages. The tool's words no longer say "once for any
    question": search each new question, even when an earlier search did not cover it, and say
    "you do not know" only after searching for it. A replay of three of the try's scenes (real
    model and search, `p013/replay/`, 5 runs each wording) moved little: no search before "I
    don't know" 5 of 15 before, 3 of 15 after; kept, as no worse.
  - **Found beside it**: "Sidra Coffee opening hours" searched in every run and still missed:
    the café's "Opening hours" passage never names Sidra, only its heading does, and the index
    embeds a passage's text alone (as K1 measured), so passages naming Sidra outrank it (0.64
    against 0.54); embedded with its heading path it ranks first (0.70). Put to the owner, to
    measure on K1's dev questions before any change.
  - **The page**: the Documents area as one card a group (a header band with its actions as
    icon buttons, the description clamped to two lines with More, the counts as chips with a
    meter, each document a row with a type badge, its size and a status dot, a spinner while
    busy, a failed one's reason in words), the area's intro, its caps and the open-lab sentence
    behind an (i); the builder's rows one line each with a state dot. Every icon and dot has
    words for a screen reader and a title; the only motion stops when motion is reduced.
- 2026-11-30: the owner's ask: "I got access to a docling service ... Try it, make a very quick
  comparison to what we use now, then if it is better use it as the main one, and what we have
  now as the backup". T2's Docling Serve 1.38.2 at `DOCLING_URL` (HTTP Basic sign-in at its
  nginx, `DOCLING_USERNAME` and `DOCLING_PASSWORD` in the owner's `.env`; its synchronous
  convert gives up after about 2 s, so a task is started, polled and fetched). Compared on the
  set's six documents as PDF and as Word and on two scanned pages made for it (scratch
  `p013/docling/`), each text against the written Markdown with its marks taken off:
  - **Word**: both whole (text 1.0, every heading and table row); ours 0.07 to 0.11 s a file,
    Docling's about 1.1 s.
  - **English PDFs** (baggage, cafe, guide): both keep the text (0.999 to 1.0) and every heading;
    Docling also keeps each table row as a row (6 to 9 of 6 to 9), ours as lines of text; ours
    0.25 to 0.35 s, Docling's 6.2 to 7.3 s.
  - **Arabic PDFs** (clinic, hr, warranty): ours whole (1.0); Docling's 0.78 to 0.82, its words
    reordered across a line's breaks (أعدّت إدارة as "أعّ ظ م ... دت إدارة") and 0.87 to 0.92 of
    the headings; 4.2 to 10.4 s.
  - **Scanned pages**: ours refuses them, as built; Docling read neither: the English page came
    back as an image placeholder, and on the Arabic page its Arabic engines (EasyOCR and
    Tesseract with `ocr_lang` ar) fail with "Internal processing error" while RapidOCR and auto
    give 20 characters of noise.
  - **Kept as it is**: Docling is not better as the main parser (it garbles Arabic PDFs, which
    the lab's callers' documents most often are, and is 15 to 30 times slower); nothing changed
    in the lab. Its one gain, a PDF's table rows kept whole, and Arabic OCR, which would need
    T2's service to enable an Arabic engine, are future improvements to measure if asked.
- 2026-11-30: the owner's ruling, "Yes, measure it": a passage embedded with its heading path
  (`›`-joined, the document's title first, then a line break, then its text) against its text
  alone, as indexed now. Registered before the run: on K1's dev questions, the set chunked as
  the arms chunk it, D-T2's search (dense on T2, top 5 over the set's three groups), both
  variants on the same chunk ids and the same query vectors; hit@5 on the model's recorded
  queries decides, the questions as asked reported beside it. Headings are kept when their
  hit@5 is at least the text alone's and the library's sign test by item does not put them
  beyond the noise below it (p of 0.05 or more, or better); otherwise the text alone stays.
  Held-out is not read again.
- 2026-11-30: headings measured (scratch `p013/heads/`): the text alone gave K1's D-T2 figures
  again, 76 of 83 on the model's queries and 77 as asked; with the heading path, **80 of 83
  (0.964)** on the model's queries (6 items better, 2 worse, p = 0.289) and 82 of 83 as asked (5
  better, 0 worse, p = 0.063). Kept by the registered rule: `chunk.embedded_text` (the heading
  path joined by ` › `, a line break, the text), which `jobs.py` embeds; `chunk.VERSION` 2, so
  every document indexed before is indexed again at the next start (about 80 s for the set's
  six on `t2`). The arms' runner still embeds a chunk's text alone, as K1 registered it: a later
  run of `poe lab-knowledge` measures the arms as Block 0 did, not the shipped indexing.
- 2026-12-01: the owner tried the lab again and asked, before the close: "Add drag-and-drop to
  the documents uploads. Add a way to view or at least download the uploaded documents." Done,
  each with its tests:
  - **Drag and drop**: files dropped on a group's card are uploaded to it as picked ones are,
    one request a file in turn; the card is outlined while files are over it, with "Drop to
    upload to <group>" over it; a drag of anything but files is left alone, and a drop anywhere
    else on the page is let go of, never opened in place of the lab (`web/rows.js`'
    `droppable`; the fake browser gains a `drag` step).
  - **View and download**: `GET /api/groups/{group}/documents/{doc}/file` serves the original as
    uploaded, its name in `Content-Disposition`: a PDF, a text or a Markdown file shown in the
    browser (`inline`; text and Markdown as `text/plain` in a CSP sandbox, so nothing in them
    runs), a Word file downloaded; `nosniff`, no referrer, never cached; 404 while it uploads or
    for another group's id. On the page a document's name opens it in a new tab (PDF, text,
    Markdown) and a download icon saves any type. Checked live on the try's folder: a dropped
    file indexed ready in under 10 s, the Markdown shown as text in its sandbox; the browser
    pane downloads a PDF where Chrome shows it (the pane has no PDF viewer).
  - **The tools line**: the check's `counts.tools` counts the search of documents when a group
    is ticked, as the save's rule and the hints already did ("1 of 8 tools" with a group and no
    other tool).
  - documents.js passed the page files' 300-line cap with them: a document's row and a card's
    drop moved to `web/rows.js`, served beside it.
  - **The review** (a fresh reader of the day's diff) found one bug, fixed: the page-wide guard
    cancelled every drop, so text dragged into a field no longer dropped; only a drag of files
    is let go of now (`rows.js`' `letGoOfFiles`).
- 2026-12-01: **closed**, at the owner's word ("Then do a final check to finalize"). Where each
  acceptance criterion stands:
  - **Met**: groups and uploads (the smoke and the owner's tries; a scanned PDF, a file past its
    cap and a type not taken refused in words); an agent answers from its documents (the
    owner's calls in Saudi Arabic and English, an Arabic question on an English document among
    them; "I don't know" before a search cut, not gone: 3 of 15 in the replay); a restart keeps
    everything (the smoke's kill while a 100-page document indexed); an agent as a file, the
    uploads' rules and nothing else moving (the tests, the 16 saved agents byte for byte); the
    gate, and the docs (the spec, the README, HOSTING.md, SECURITY.md, D-148 and D-149).
  - **Half met, the search measured**: held-out hit@5 0.965 against 0.90, met; its search time
    p95 447.9 ms against 400 ms, past: T2's embedding service's own time over the network.
  - **Missed, fast enough in a call**: K5 over the owner's nine calls of 2026-11-30 and
    2026-12-01 (their feed files shaped as the console's export, `first_audio_report.py`): 17
    search turns, mean first audio **5,519 ms** (worst 8,589) against 3.4 s; the 14 turns with
    no tool 2,876 ms. The medians of the calls' steps: the model's first token 2,041 ms (two
    requests on a search turn, effort high), speech to text 912 ms, the turn's end 969 ms, the
    voice's first audio 250 ms; the working line was said on all 15 turns with a fast search
    (at 2,705 ms, median), so no search turn was silent. The search itself is not the cost
    (0.5 to 1.0 s on `t2`). Future improvement 6 (the search on the caller's words as the turn
    ends) is the measured way down.
  - **Never run live**: a hostile Word file and a PDF that hangs its parser (tests alone); a
    body cut short (a browser does not send one); the `local` arm (not shipped: `t2` is the
    default, `local` and `none` stay as settings); Docling (compared, not integrated).

## Decision log

- 2026-11-29 (D-149): document groups in the lab's own SQLite file beside
  the agents', shared as agents are, each original kept to index again. Set aside: one SQLite file
  a group (more files, one search across groups opens each); T2's Qdrant (whether the account may
  write is unknown, its collection is shared by tenants, and it adds about 110 ms a search,
  kb/report3.md); Chroma or qdrant-client locally (cached, not in the lock, heavier than FTS5 and
  numpy); a revision on a group's name (two fields, last save kept).
- 2026-11-29 (D-149): hybrid search, keywords by FTS5 over Arabic-normalized text and a
  multilingual embedding, fused by RRF, the arm chosen by K1. Set aside: keywords alone as the
  default (Arabic MIRACL nDCG@10 39.5 to 48.1 against 78.4 for bge-m3's dense; 18.9 recall@100
  across languages, kb/report3.md); dense alone (Ole5's 0.816 held-out); bge-m3's own sparse
  weights from T2's service (`return_sparse`, `knowledge_base.py:184`), which tie the keyword side
  to one provider where FTS5 needs none; a vector extension (none cached); a rerank of any kind,
  as an arm, a step or a future improvement (the owner's ruling of 2026-11-29: "we can't have a
  re-reaker").
- 2026-11-29 (D-149): the embedder, by the owner's answers to open question 1 and by K1:
  `local`, multilingual-e5-small as ONNX in onnxruntime, tokenized by sentencepiece, in the lab's
  process at
  4 threads with the arena on, its files under `<storage.var_dir>/agent-lab/models/`, checked by
  their SHA-256 at start; or `t2`, T2's bge-m3 at `EMBEDDING_BASE_URL`, paced to share the service
  with Ole5's live search; `none` for keywords alone; `AGENT_LAB_EMBEDDER`'s default the arm K1
  keeps, `t2` until then. Set aside: a provider outside T2 (Cohere's embedding), by the owner's
  answer, which chose neither of its options; OpenAI's embeddings (its credit is spent); bge-m3
  run locally on this laptop (its fp32 weights 2.27 GB, the laptop at 0.6 to 2 GB free, so the
  probe could not load it: future improvement 1); int8 quantization (it needs `onnx`, which is
  not cached: future improvement 2); torch at run time (623 MB of packages, used to export alone);
  a `models/` folder at the repository's root (a second ignored folder, outside the one setting
  that moves every path).
- 2026-11-29 (D-149): uploads as a raw body sent as `application/octet-stream`, the name
  in an `X-Document-Name` header, the row reserved against the caps before a byte is read. Set
  aside: `multipart/form-data`, which a plain form on another site posts with no preflight,
  against `answers.py:4-7`; base64 inside JSON, a third larger and held whole before it is
  parsed; the name in the query, which a proxy's default access log keeps.
- 2026-11-29 (D-149): the normalizer is the library's `normalize_arabic` with three steps
  of the lab's on top (Eastern digits, ٱ, the prefixes), for keywords alone; the embedder reads
  the text as written. Set aside: a second normalizer of the lab's own (GP-20: reuse, never
  restate); `normalize_digits`, which also reads spelled-out digits as numbers.
- 2026-11-29 (D-149): chunks by structure, 1,200 to 2,000 characters, a longer procedure
  split between items, no overlap, read whole by the tool (`passage_chars` 2,000). Set aside:
  fixed-size chunks (sentence-aware ones scored 74.78 against 69.41 on six Arabic sets,
  kb/report3.md); overlap (no measured gain); the library's 1,500 cut, which would drop the end
  of a full chunk; procedures to 4,000 characters, which the 2,000 cut would halve.
- 2026-11-29 (D-149): parsing in a child process with a 60 s limit, a document stopped
  twice failed; the child lives only while one document is parsed and is no service, so every
  service stays in the lab's process, as the owner prefers ("Preferably with no extra
  processes."). Set aside, the other way round from that preference: parsing on a thread of the
  lab's process, since Python cannot stop a thread, so one PDF that loops the parser would hold
  every later upload at every start; the owner's call, if they would rather take that risk.
- 2026-11-29 (D-148): the library gains `knowledge_tool`'s `name`, `timeout_s` and
  `progress_after_s`, each default today's, all that open question 2's answer, (b), uses. Set
  aside: its answer shape public as `knowledge_answer`, which that answer does not need; the
  index in the library now (the tries first, as with the MCP client); a scope argument on the
  `KnowledgeBase` port (every base, Ole5's included, would change).
- 2026-11-29 (D-149): the local model's tokenizer by sentencepiece on the model's
  `sentencepiece.bpe.model`, with XLM-R's ids and the text stripped. Set aside: `tokenizers`,
  which does not lock offline (its 0.23.3 lacks cached metadata for the universal lock, 0.23.2 a
  cached Windows wheel) and whose 0.23.1 would move `huggingface-hub` from 2.4.0 to 1.33.0 under
  speechbrain; a tokenizer of the lab's own over `tokenizer.json` (a second implementation to
  keep equal).
