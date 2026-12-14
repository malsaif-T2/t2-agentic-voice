# Agent Lab as built (`apps/agent-lab/`, package `agent_lab`)

Agent Lab is the app where anyone builds a voice agent on a page and talks to it at once: its
title, languages, greetings, instructions, voice and tools are saved on the server, and each call
picks its agent while the server runs (D-142, on the library's per-call agent, D-141). This page
is its spec as built when plan 012 closed (2026-11-29), with the knowledge bases plan 013 added
(D-148, D-149; "Documents an agent searches", below): each part, the file that holds it, and the
decision or ruling it rests on. Read it before changing the app. The reasons are in
[decisions.md](decisions.md) (D-140 to D-149, and D-103 as amended on 2026-11-26); the history
and the measurements (G1 to G22) in plan 012, and the documents' (K1 to K7) in plan 013; the
files one by one in the app's
[README](../../apps/agent-lab/README.md); the library's side of a per-call agent in
[serving.md](../guide/serving.md) ("One server, several agents"). A module's path below is from
`apps/agent-lab/src/agent_lab/`, a `web/` path from `apps/agent-lab/`, a test's from the
repository's root, and a path named as the library's from its package, `t2_agentic_voice/`.

- **Status:** built, and tried by the owner by voice in five tries on this laptop (2026-11-24 to
  2026-11-26, plan 012's progress log), its documents in the owner's try of 2026-11-30 (plan
  013's progress log). It serves on 127.0.0.1:7863 alone; nothing is deployed.
  Hosting it openly is a plan of its own, for when the server is available (D-142, item 6):
  TD-160 and TD-161 are what that plan lifts first ("The limits, by ruling", below), and
  [HOSTING.md](../../apps/agent-lab/HOSTING.md) lists what the step needs.
- **Not built:** the lab page's own call panel (each turn's words, its three times and its tool
  calls, the call's setup and its mean and worst first audio, G18), moved to plan 012's future
  improvements (item 26) by the owner's pick of 2026-11-29. A call's timings are read on the
  library's test console under `env` dev, and `tests/agent_lab/first_audio_report.py` works out
  each call's mean time to first audio from the console's Export JSON.

## The rulings it is built on

The owner's rulings of 2026-11-23 (plan 012, "The owner's decisions"), by the numbers D-142 and
the code cite them by:

1. **"Each call picks."** A call names its agent by id among the agents the app put, beside its
   speech-to-text, model and voice, with no restart: the library's `CallAgents` (D-141), kept in
   step with the saved agents by `registry.py`.
2. **Hosting: "no access code needed. and without daily limits".** The token route is open and
   keeps no count (`server.py`, `AccessCodeGuard(tokens_per_day=None)`, D-141 item 9); laptop
   first (TD-161).
3. **Tools: "MCP servers by URL, Mock tools".** Mock tools whose answer the user writes
   (`mock_tools.py`) and the tools of MCP servers over streamable HTTP (`mcp/`); no local
   command and no legacy SSE.
4. **Writes: "Writes, model judges yes".** A tool marked "changes things" runs once the model
   judges that the caller agreed, behind a rail of the flight agent's kind (D-113), not the
   library's read-back `Action` (`writes.py`, `rail.py`). A departure from invariants 1 and 6 for
   Agent Lab's tools alone ([SECURITY.md](../SECURITY.md)).
5. **Saved agents: "Everyone edits all".** No accounts; anyone changes or deletes any agent, and
   a save over a newer revision is refused (`store.py`; TD-161).
6. **MCP tokens: "Saved, write-only".** Saved on the server, never shown, logged, traced or put
   in front of the model; changing a server's address clears its token (`store_tokens.py`,
   `mcp/results.py`; TD-162).
7. **MCP addresses: "any address now".** Any `http` or `https` address
   (`definition_mcp.py`'s `address_problem` checks its form alone; TD-160).
8. **The name: "Agent Lab".** `apps/agent-lab`, package `agent_lab`, settings prefix
   `AGENT_LAB_`, port 7863, `poe lab`.

The later rulings, each where it applies below: one Arabic an agent, Saudi Najdi or MSA, held for
the whole call, and English if ticked (open question 3, D-141 item 11); every candidate voice
with its latency note (G20's sheet); `guard.min_id_digits` 5 and the general opening kept (open
question 6); "Flight's, OpenAI listed", "Use the drafts", "English only" and "1.5 s line, 10 s
cap" (open questions 1, 2, 4 and 5); "15 s read, 20 s write" and no done phrases for writes (open
questions 7 and 8, 2026-11-24); gpt-oss-120b at effort high (D-145), the flight agent built in
(D-146) and the tools' characters raised to 24,000 ("Raise it", 2026-11-25); the agent's own
working line (D-147) and a call's language detected (D-142's and D-103's amendments,
2026-11-26).

## How it runs

```bash
uv run poe lab        # the lab, on http://127.0.0.1:7863/ (keys from .env)
uv run poe lab-mcp    # the demo notes MCP server, on 127.0.0.1:7864
```

- **One app** (`server.py`): FastAPI serving the page's files from a fixed map (`FILES`), the
  library's token route (`POST /token`, open), Agent Lab's routes (`routes.py`,
  `watch_routes.py`) and the library's router under `/voice` (`VOICE_PREFIX`: the call set-up,
  `/voice/choices`, and the test console at `/voice/dev/console` under `env` dev alone). uvicorn
  runs one worker on a selector loop (aioice's sockets stop receiving on Windows's proactor
  loop), with no access log and proxy headers trusted only from `server.forwarded_allow_ips`.
- **Its settings** (`settings.py`, the only module that reads the environment): its own under
  `AGENT_LAB_` (`AGENT_LAB_MAX_AGENTS`, 100; `AGENT_LAB_FLIGHT_AGENT`, on; `AGENT_LAB_EMBEDDER`,
  `t2`, beside the general `EMBEDDING_BASE_URL`, "Documents an agent searches"), the library's under
  `T2V_` with `T2V_JOIN__CURRENT_KID` required, and, for the built-in flight agent, the flight
  app's own under `FLIGHT_VOICE_`, from the same `--env-file`. A failure is one
  ConfigurationError naming each setting, never a value.
- **Its folder** is `agent-lab` under `T2V_STORAGE__VAR_DIR` (`voice_profile.py`'s
  `APP_FOLDER`): the runtime's lock, used tokens and phrase files, and the saved agents
  (`agents.sqlite3`), and the documents (`knowledge.sqlite3`, the originals under `documents/`),
  apart from the flight app's, since the runtime's lock allows one process a folder and both
  servers start on one `.env`.
- **The lifespan** (`lifespan.py`), in order: the store opened (one saved by a newer Agent Lab
  stops the start, the file untouched); the knowledge store opened, its indexing resumed and the
  embedder started in the background (`knowledge/store.py`'s `lab_knowledge`); the MCP SDK
  imported off the loop, its loggers silenced; the pool of MCP links opened; every saved agent
  that builds put (`registry.py`); the built-in agents put; then the runtime started. As it ends:
  the registry's tasks cancelled, the runtime stopped, every link closed in its owner task, the
  knowledge store and then the store closed, then what each built-in agent holds open closed.
  The join never awaits the pool.
- **The runtime's own agent** is `starter.py`'s `STARTER` (`agent-lab`): it greets with, and
  answers every turn with, the line that no agent was chosen. It speaks all three of the
  library's languages, since D-141 puts an agent only in languages the runtime's own agent
  speaks. The page never sends a call without an agent.
- **What it imports:** the library's public API alone, and of the apps the flight app alone,
  through its `[[apps]]` entry's `may_import` in `harness.toml` (D-146, ARCH-PUBLIC,
  [ARCHITECTURE.md](../../ARCHITECTURE.md)); only `flight_agent.py` and `settings.py` import it,
  and no app imports Agent Lab. Every other value of another app's it uses is copied with its
  reason (TD-167).
- **Observers:** `make_app` gives the rail (`rail.py`'s `OBSERVED`) and the watch
  (`watch.py`'s `WATCHED`) each call's events through `runtime.on`; the built-in flight agent's
  observers see its own calls alone (`built_in.py`'s `its_own`).

## The two pages

Both are plain HTML, CSS and JavaScript with no build step, on the library's reference client
(`./voice/client/1/t2v-client.js`, loaded at the first call). Both keep the rules
`tests/agent_lab/test_page_files.py` holds: no inline script or style and nothing from another
origin, so the library's page headers (`page_headers`: a Content-Security-Policy with no inline
script, framed by no page, the microphone for this origin alone) hold; every URL relative, so the
lab serves under a sub-path behind a proxy; no script sets a style, writes markup or keeps
anything in storage; every text set with `textContent`, from `web/texts.js` and
`web/talk_texts.js`, in English (the owner's "English only"), every free text `dir=auto`; each
file at most 300 lines. The page's tests run on the suite's fake browser under Node
(`tests/agent_lab/test_page_*.py`).

### The lab page (`web/index.html`, `app.css`, `app.js`)

Three parts, wired by `app.js`: the saved agents, the builder and the call. From 1280 px they sit
side by side (3 : 4 : 5), the list and the call held to the window's height; from 980 to 1279 px
the agents become a select row above the builder, the call beside both, so Call is on the first
screen; under 980 px one column, the call before the builder (`web/app.css`; D-142, as built at
Blocks 2b and 2c). A light workbench, the call a dark stage. Under the three columns, outside their
grid, the Documents area (`web/documents.js`, `documents.css`; "Documents an agent searches",
below).

- **Agents** (`web/agents.js`): the built-in agents first, then the saved ones, newest first,
  each by its title, languages, tool count and time saved, one that needs a fix or was saved by
  a newer Agent Lab marked so. New offers a blank agent, a shipped example or a copy of a saved
  one, each filling an unsaved draft, so only Save adds an agent. Export writes
  `<id>.agent.json` (the draft's shape: no id, revision or token); Duplicate is an export and an
  import in one press; Import posts a file of at most 256 KB as a new agent; Delete asks first and
  deletes only on "Delete it".
- **The builder** (`web/builder.js`), in titled sections with Save at its foot: Agent (title,
  languages, a greeting for each, prefilled from `GET /api/defaults`), Instructions (with their
  count and "What the model is told", `web/told.js`), Tools (mock tools, `web/tools.js`), MCP
  servers (`web/servers.js`, their tools `web/found.js`) and Documents (the groups it searches,
  `web/groups.js`). The draft is checked on each change and
  250 ms after typing stops (`POST /api/agents/check`, nothing saved, the latest answer winning);
  each problem shows at its field, hints beside their tool, never blocking. Save is off while the
  draft has problems, is unchanged, is saving, or a call runs. A save carries the revision it
  edited: a 409 is said and the agent reloaded with the other changes. A built-in agent opens read
  only (`web/builtin.js`) but for its voice, kept on the server as it is picked (`keepVoice`).
- **The call** (`web/call.js`): the heading "Call · <agent>"; Options, a closed fold whose
  summary names its three picks in short words: Hear (speech-to-text) and Think (model), per
  call, and the voice, the agent's own and saved with it (`web/choices.js`); the language to
  start in; the readiness lights (`web/lights.js`: the voice getting ready, ready or refused, and
  each MCP server connected, not reachable or needing a token, and each ticked group ready,
  indexing, empty or missing, none of which turns Call off, since the call still starts); the
  conversation filling the column (`web/captions.js`: what was heard and
  said, at most 200 lines, a progress line its own small line, D-147, and each tool call one
  folded row from the watch, `web/watch.js`); and under it the dock: Call, or Save and talk for
  an unsaved draft (one press saves, prepares and calls), the button to the agent's talk page
  (shown for a saved agent with no unsaved change and no fix needed, never during a call), Hang
  up, Mute, the state and the reason, and across the dock a line when the call's Nearfield
  paused or stopped (red) or is back (amber), from the watch. During a call the list, the builder and the menus are
  locked ("Hang up to change the agent."). Under `env` dev the test console's link shows.
- **Getting ready** (`web/ready.js`): the agent in hand, or a voice picked, asks
  `POST /api/agents/{id}/prepare` for the saved revision on that voice; a 202 is asked again at
  once, six times in a row, then every 30 s. A draft never saved prepares nothing until its save.

### The talk page (`web/talk.html`, `talk.css`, `talk.js`, `talk_texts.js`, `orb.js`, `cards.js`)

`talk?agent=<id>` presents one agent in the flight page's look, copied (an app imports no other
app's page): its title, the orb moving with the sound (its level a `data-level` attribute, so no
script sets a style), one round button that calls and then ends the call, Mute, a button for each
language of a two-language agent, and the conversation folded (D-142, as built at Block 2b). It
reads the agent and the server's menu, prepares the agent on its saved voice with Call off until
it is ready, and calls it with the server's own speech-to-text and model; a built-in agent on its
own model offer. A server that is not connected is one line naming no address; an address with
no agent, or an agent that cannot be called, is one sentence and the link back. It shows nothing
of the builder (no instructions, tools, addresses or tokens). The built-in flight agent's talk
page (`talk?agent=flight-lean`) shows the cards his calls send, his flights and their links to
book (`web/cards.js`, copied from the flight page's); the lab page shows no cards.

## The routes

Agent Lab's own routes (`routes.py`, `watch_routes.py`, `discovery.py`; their answers in
`views.py`), each JSON alone and never cached:

- `GET /api/agents`: the built-in agents, then the saved ones newest first (the store keeps the
  order each was made, so a save again keeps an agent's place).
- `POST /api/agents`: a new agent from a draft, a file or a picked example; 400 with its problems,
  409 `full` past `AGENT_LAB_MAX_AGENTS`, 201 with its summary.
- `POST /api/agents/check`: the check, nothing saved, 200 whatever its problems.
- `GET /api/agents/{id}`: one agent's definition with, beside it, whether each MCP server holds a
  saved token (`has_token`); a built-in agent's read-only view, with the voice kept for it.
- `PUT /api/agents/{id}/voice`, `{"voice": <offer id or null>}`: a built-in agent's voice kept
  (in `meta`, `voice:<id>`; the schema's version unchanged), 200 with its view; 409
  `not_built_in` for a saved agent, whose voice goes with its save; 400 for a voice not offered.
- `PUT /api/agents/{id}?revision=N`: the next revision over N; 409 `edited_meanwhile` when another
  was saved since, 409 `newer` for an agent a newer Agent Lab saved, 404 when there is none.
- `DELETE /api/agents/{id}`: its row and its tokens, and the agent removed from the registry; 204.
- `POST /api/agents/{id}/prepare`, `{"voice": <offer id or null>}`: its phrases made on that voice
  and each MCP server's link opened, each server's state in the answer (`connected`,
  `not_reachable`, `needs_token`), and the search of its ticked groups warmed, each group's state
  beside them (`groups`); 200 ready, or 202 preparing after 20 s
  (`PREPARE_ANSWER_S`); 409 `needs_fix`, 400 for a voice the server cannot use, 503
  `voice_unavailable`.
- `POST /api/mcp/tools`: an MCP server's tools, discovered, nothing saved.
- `GET /api/examples`, `GET /api/examples/{slug}`, `GET /api/defaults` (the format number, the
  default greetings, every limit, each voice's note, and under `env` dev the demo server's
  address).
- `POST /api/watch`, `POST /api/calls/{call_id}/watch`, `GET /api/calls/{call_id}/events`: the
  watch ("The watch", below).
- `/api/groups` and under it: the document groups, their uploads and their originals
  (`documents_routes.py`; "Documents an agent searches", below).

How every route reads and refuses (`answers.py`): a body not sent as `application/json` is 415
before a byte is read (an upload alone is sent as `application/octet-stream`, a second kind
that, like JSON, no plain form on another site posts); a body past its cap is 413 before it is parsed (a definition 320 KB, a
prepare 256 bytes, a discovery 8 KB); every refusal is one shape, `{code, message, reference,
problems}` (GP-19), its message ours and never a value the request sent, its problems by field;
any other exception a 500 logged by its kind alone. An id or a slug is matched against its pattern
before any lookup, and a save or a delete of a built-in agent is 409 `built_in` before its body is
read. A route that needs the saved agents answers 503 `not_started` until the lifespan opened
them. The security rows of these routes are in [SECURITY.md](../SECURITY.md).

## An agent's definition and its check

**The definition** (`definition.py`, its shared rules `definition_fields.py`, its MCP parts
`definition_mcp.py`) is what the page drafts, a file holds and the store keeps: strict pydantic,
extra fields refused, frozen, no IO. Its limits (`LIMITS`, which `GET /api/defaults` serves and the
page shows beside each field):

- `format`, a whole number of 1 or more; `title`, 1 to 60 characters on one line;
- `languages`, 1 or 2: at most one Arabic, Saudi Najdi (`ar-SA`) or formal (`ar`, MSA), and `en`;
  `greetings`, one a language, 1 to 200 characters on one line, no unseen character;
- `instructions`, 1 to 6,000 characters (about 1,500 tokens); `voice`, an offer id or none;
- `tools`, at most 8, mock and MCP, 7 when the agent ticks a document group (its search takes the
  eighth slot), names unique, descriptions and schemas together at most 24,000
  characters (16,000 until the owner's "Raise it" of 2026-11-25, when a real server's seven tools
  took 20,433);
- a mock tool: a name by the library's rule and not one of its own (`switch_language`,
  `search_knowledge`) nor the lab's (`search_documents`, `LAB_TOOLS`), a description of 1 to 400 characters, up to 8 parameters (string, number,
  integer or boolean, each with whether it is required and a description), a reply of up to 2,000
  characters, a delay of 0 to 10 s, and `changes_things`;
- `mcp_servers`, at most 3: a `key` (lowercase letters, digits, `_` and `-`, at most 32), a
  `label` (at most 60), an `address` (`http` or `https`, at most 2,000 characters, a host, no
  user name or password, no space or control character);
- an MCP tool: its `server` key, its `remote_name` (`[A-Za-z0-9._-]`, 1 to 128), the `name` the
  model sees, its `description` (1 to 400), `changes_things` (a tool that does not say it reads
  changes things, as one with no `readOnlyHint` does), and its `input_schema` as discovered, a
  snapshot of at most 20 properties and 8,192 characters whose references stay within it and
  make at most 100 copies once inlined (a fan-out froze the server, the whole-plan review of
  2026-11-29), so an agent builds at start with no network;
- `document_groups` (plan 013), at most 10: each a group's `id` (`grp-` and 8 lowercase letters
  or digits, each once) and its `name` as it was ticked (1 to 60 characters, one line), shown
  when the group is missing and never read for a lookup; never a document;
- a token sent with a save (`{"set": ...}` or `{"clear": true}`): trimmed, then visible ASCII
  alone, 1 to 4,096 characters, held in memory alone and never in a dump.

The id, the revision, the time saved and `has_token` are the server's, refused in a draft or a
file. A refusal names its field's path and never its value.

**Its format number** (`definition_format.py`, ported from the friend's repository): `upgraded`
is the one way a definition comes in (a store read, a save, the check, an import, an example). It
refuses a definition that is not an object, has no `format`, has one that is not a whole number
of 1 or more (a bool refused first), or one newer than `FORMAT`; an older one is upgraded in
memory, step by step (`UPGRADES`), and never written back. A field added later is optional, so
`FORMAT` stays 1 until a change that is not additive.

**The check** (`check.py`, ported from the friend's draft check) reads a draft exactly as a save
does (`read_draft`: the format, the strict parse, the voice among the offers, the agent built), so
the check and the save always agree. Each problem is at its path (`greetings.en`,
`tools[1].parameters[0].name`) in our words, never pydantic's text. Beside them: the hints
(`hints.py`, ported from the friend's tool review, never blocking): a description under 6 words,
a parameter with none, a tool marked as reading whose name says it changes things (23 verbs of
theirs and 23 of ours, read on every word of the name), more than 5 tools; the counts; and `told`,
the system prompt the talker is given in each of the agent's languages in its held register, but
for the first line each request opens with (`llm.vary_first_line`).

## From a definition to the library's agent

`compose.py` builds the library's `VoiceAgent` from a definition, with no IO, so every saved agent
is rebuilt at start whatever its servers are doing:

- **Named** by its id, `lab-` and 8 lowercase letters or digits, an agent name and an offer id at
  once; its version `r<revision>`, stamped on its traces.
- **A general agent** (`framing` "general", D-141 item 7), its instructions evidence for the
  output guard's rule on numbers (`instructions_as_evidence`, D-141 item 8, as written for the
  call's day), so a number the user wrote is said; short overlaps judged by a model
  (`ask_on_uncertain_overlaps`, D-069); its time zone Riyadh's, +03:00.
- **Each language** from the library's preset, with its greeting and the stock progress line in
  three wordings said in turn (`WORKING_WORDINGS`, "Use the drafts").
- **Its instructions**, written for the day (the library's `Dated`, D-135; `dated.py`): the
  calendar of the prompt's day in the reply's language (today and each day to the end of next
  week with its weekday, and the Saudi week's ranges), kept for the day; the user's instructions;
  for a Saudi Arabic reply the flight app's Najdi line (`NAJDI`, copied, TD-167); the tools line
  (its tools by name, and that it has no others); the write line when it has a write tool
  (`writes.py`); and for an agent of one language its one-language line (`ONE_LANGUAGE`). The
  calendar is there because the model counted weekdays wrong from "Today is" alone, and the
  one-language line because an English-only agent answered an Arabic caller in Arabic on 3 of 15
  turns (both G12, D-142 as built at G12's fixes).
- **Its Arabic register** (`register_of`): `ar-SA` is held as Saudi, `ar` as MSA, for the whole
  call whatever the caller speaks, put with `CallAgents.put(agent, register=...)` and applied as
  `words.fixed_register` (D-141 item 11, D-125).
- **Its tools**, in the definition's order: a mock read (`mock_tools.py`), an MCP read
  (`mcp/tools.py`'s `read_tool`), and a write of either kind (`writes.py`). An MCP tool's server
  is called only when the model calls the tool; an agent composed with no pool (the check's
  preview, `lab-check`) is wired to `UNLINKED`, whose every call says its server is not
  reachable. An agent that ticks a document group gains `search_documents` after them, on the
  lab's documents (`Wiring.documents`, held in memory, so building does no IO), or on
  `NO_DOCUMENTS` for an agent composed to be shown or checked, whose every search says the
  documents are not reachable.
- **A tool's parameters** (`bridge.py`): its JSON schema made a pydantic model at runtime, each
  property an alias, so `user-id` or `model_config` pass; the model is shown the schema as given,
  values are checked only to be present, and the tool or its server checks their types.

A definition the library still refuses is a `ComposeError` at `tools[i]` or at the whole draft.

## Saved agents, the store and the registry

**The store** (`store.py`) is one SQLite file, `agents.sqlite3` in the lab's folder, readable by
its owner alone where the system allows, on one connection behind a lock, each operation off the
loop. Its `meta.schema_version` (`SCHEMA_VERSION`, 2) is read before any write: a newer one stops
the start with its FIX and the file untouched; an older one takes the additive steps of
`SCHEMA_STEPS`; it is never stamped down (the flight call log does, TD-169). An agent is one row:
its id, its revision, its definition's JSON and the time saved. A save is `UPDATE ... WHERE id=?
AND revision=?`, so a save over someone else's is 409 (ruling 5); a create counts and inserts
inside `BEGIN IMMEDIATE`, so two creates at 99 leave 100; a delete removes the row, so only the
latest revision is kept (TD-161). A read goes through `upgraded` and is never written back: a row
of a newer format is listed as `newer`, one that no longer parses as `needs_fix` with its
problems.

**The tokens** (`store_tokens.py`, ruling 6) are a table of their own, so no read of a definition
reads one: one row a server with a token, its agent, its key, the address it was saved for, and the
token, plain at rest (TD-162). A save's token changes are made in its own transaction: `set`
saves or replaces it, `clear` clears it, none keeps it unless the server's address changed (then
it is cleared, since anyone could otherwise point the server elsewhere and receive it); a server
the save drops, or a deleted agent, loses its token at once. The pool reads a token
(`token_for`); no route does, and the page learns only `has_token`.

**The registry** (`registry.py`) keeps the runtime's registry of call agents in step: at start
every saved agent that builds is put with its register, and one that does not build, or that the
library refuses, is listed as `needs_fix` with the field at fault and not put; on a save the agent
is built and put again, replacing its earlier revision, then prepared on its voice in the
background (the save never waits); on a delete it is removed. When a document group is renamed,
described again or deleted, every agent that ticks it is put again (`regrouped`), so its next
call's search names the group as it now is. After each, the pool is told the MCP
servers the registered agents name (`Pool.keep`), so a link no agent names closes. `prepare` runs
one task an agent's revision and voice, shared by a page that asks again.

**The library's side** (D-141; `api/call_agents.py`, in the `server` facade): `runtime.call_agents`
is empty and does no IO until an app puts an agent. `put` checks an agent as it is put (the call
choices on, a name of an offer id's shape, `[a-z][a-z0-9-]{0,39}`, other than the runtime
agent's, no `Action`, languages the runtime's own agent speaks, at most 200 agents) and returns
its revision. A call's choice names it (`CallChoice.agent`, sent by the browser client beside the
other three ids) and keeps a snapshot of the agent as put, so a running call keeps the revision it
started with and a save applies from the next call. A choice waits for its phrases on the chosen
voice at most 30 s, then is refused as still getting ready (`AGENT_PREPARING`). A call's built
parts are kept per put (at most 64) and an agent's phrase sets per voice (at most 24); the phrase
files are shared, keyed by text, model and voice, and never trimmed (TD-164). A chosen agent
declares no actions (D-141 item 6), and the test console's setup panel names the runtime's own
agent (TD-163).

## Mock tools

A mock tool (`mock_tools.py`) answers with the reply its author wrote, after its delay: as JSON
data when the reply parses, else `{"text": ...}`, each `{name}` in a text filled from the argument
of that name by a pattern over the tool's own parameter names, never `str.format`, so any other
brace stays text. Its result is the guard's evidence, so an ID it gives may be said. Its timeout is
its delay plus 5 s; its progress line comes 1.5 s after the caller stopped, once a reply ("1.5 s
line, 10 s cap", 2026-11-23); a barge-in cancels a read. A mock tool that changes things is a write
(`writes.py`'s `mock_write`), its writes kept per call in the rail's ledger.

## MCP tools

The client is `mcp` 2.3 (`<3`) over `httpx2`, streamable HTTP alone (ruling 3), in the app, not
the library (D-142 item 3). No module imports the SDK at its top: it is imported once in the
lifespan, off the loop (`mcp/pool.py`'s `import_sdk`, GP-17), and its loggers and its HTTP
clients' (`mcp`, `httpx2`, `httpcore2`, `httpx`, `httpcore`) write nothing unless
`logging.content` is on, which is dev only, since their lines name an address and can carry a
server's echo of its token (D-142, as built at Block 2).

- **Discovery** (`POST /api/mcp/tools`, `discovery.py`, `mcp/discover.py`): a session of its own,
  `initialize` then `list_tools` page by page, at most 50 tools within 10 s (`MOST_TOOLS`,
  `START_BOUND_S`), with the token typed on the page or the one saved for that same address,
  never sent back. Each tool comes back with its remote name, the name the model will see, a
  title, its description cut to 400 characters, its parameters, its `readOnlyHint` (none reads as
  changing things, since the MCP spec calls the hint untrusted), its hints, its schema and, when
  it cannot be attached, why. A failure is a 400 at the token or the address, in our words.
- **Names** (`mcp/names.py`): an MCP name made one the library takes (each other character `_`,
  `t_` before a name that does not start with a letter or `_`, cut at 60, `_2` on a clash with
  another tool or the library's own); the user may rename it, and the server is always called by
  its own name. The pattern is tied to the library's by `tests/agent_lab/mcp/test_names.py`
  (GP-20).
- **The pool** (`mcp/pool.py`'s `Links`, the protocol in `mcp/protocol.py`): one link per address
  and token, shared by the agents that name the pair, each held by an owner task
  (`mcp/link.py`, `mcp/session.py`). A link opens on prepare or the first call; the join never
  awaits it. It closes after 10 minutes unused, once no agent names it, or at the end; at most 20
  are held (the least recently used idle one closed, a new one refused when all are busy). A
  closed session is never sent a DELETE.
- **A call's bounds:** 15 s a read and 20 s a write (the owner's "15 s read, 20 s write"); the
  SDK's read timeout half a second under what is left, the library runner's own timeout one
  second over, so the pool's outcome always answers first.
- **A lost session** is a 404 to a POST that carried `mcp-session-id`: the link reopens at once
  and the call is sent once more within its bound, since the server ran nothing; a second loss is
  the tool failing. A -32600 with no such mark (a 202 answered to a call among them) is never sent
  again, since its call may have run. A failed connect is tried again after 1, 2 and 4 s, then
  every 5 s.
- **The outcomes**, each in our words and logged by kind and code alone: `LinkDownError`
  (nothing was sent), `EndUnknownError` (sent, and whether it ran is not known:
  `CONNECTION_CLOSED`, which marks the link broken, a timeout, a -32600 with no mark) and
  `ToolFailedError`.
- **Results** (`mcp/results.py`): structured content first, a text block equal to it dropped,
  other text read as JSON when it parses, an image or a file named only, the whole cut at 4,000
  characters (an error at 300), the cut saying how many characters are not shown. Every string a
  server sends is cleared of the link's token before any cut, and again in the JSON it is read as
  (ruling 6).
- **A read tool** (`mcp/tools.py`'s `read_tool`): its parameters from its snapshot through the
  bridge, its working line at 1.5 s, a barge-in cancelling it on the server too.
- **At each connect** the pool compares the remote names each agent attached with the live list
  and logs a tool gone by the agent's id, the server's key and its name, never the address.

**The demo notes server** (`demo_mcp.py`, `demo_notes.py`, ported from the friend's example
server) lets a try use an MCP tool, a token and a write with no outside service, at
`http://127.0.0.1:7864/mcp`: `list_notes`, `read_note` and `slow_lookup` (8 s) read, `add_note`
and `delete_note` change things, the notes kept in a JSON file across restarts. It runs on the
SDK's low-level `Server` with DNS-rebinding protection (loopback names alone), asks for the bearer
token in `--token-file` when one is given, and compares it as bytes. The page offers its address
under `env` dev alone ("Demo server only for now").

**The owner's own Google** is an agent of theirs on Zapier's hosted MCP server, in managed mode,
with no lab code (plan 012's Block 6, amended 2026-11-25 to the owner's pick of Zapier), kept to
the lab on 127.0.0.1; every user's own Google waits for the hosting plan.

## Writes, behind the caller's yes as the model judges it

A tool marked "changes things", mock or MCP, is a library `Tool` that writes (`writes.py`), as the
lean flight agent's `book_trip` is (D-113): no read-back and no yes rule. The model judges that
the caller agreed (ruling 4), and the rail (`rail.py`) holds the write until the call's events
say the caller answered (D-142 item 4).

- **What the model is told:** the write line after the instructions ("say in one short sentence
  what it will do and ask; use it once the caller clearly agrees, and never say it is done before
  its answer says so", naming the write tools), and each write tool's description ending with
  `DESCRIPTION_END`. A write tool declares no done phrases (the owner, 2026-11-24: "leave at up to
  the agent").
- **The rail** (its event reading copied from the flight agent's booking check,
  `apps/flight-voice-agent/src/flight_voice/lean/booking_check.py`, D-113): a write passes
  when, since that tool was last refused in the call, a reply of the agent's to a turn of the
  caller's ended (never the greeting or a notice, nor a reply cut before any of it was said) and
  the caller spoke after it: a turn heard after it ended, or one heard before it ended that cut
  it or was said over its played part, a yes over its closing question among them (D-116). It
  reads no words: whether the caller agreed is the model's judgement. A refusal starts it again
  for that tool, so a retry with no new caller turn is refused again. It reads each call's
  `AgentSpeechEnded`, `UserTurnEnded` and `CallEnded`, at most 64 calls kept.
- **The four fixed lines**, each a `ToolError` the model reads: (a) `NOT_YET`, the rail's
  refusal; (b) `NOT_REACHABLE`, the link down before the call, nothing sent; (c) `NOT_CONFIRMED`,
  a write whose end is not known, after which the tool is locked for the rest of the call and
  never sent again (TD-165); (d) `STILL_RUNNING`, a second call while the same tool runs, or a
  call repeating a made write's arguments with no answered reply since, refused at once with
  nothing sent. A tool that failed is told in the pool's words, and a result the server marked an
  error comes back as its `ToolError`.
- **Each call's ledger** (`rail.py`'s `Ledger`): the write tools running, the tools locked and
  the writes made with their arguments; nothing outlives the call.
- **A barge-in never cuts a write** (`on_interrupt="finish"`), and the reply to the cut-in does
  not wait for it. A write keeps the stock progress line (`model_line=False`), since the agent's
  own line was heard as "Saving your note" while the rail still held the write (G22, D-147).
- **Its bounds:** an MCP write within 20 s, its runner's timeout one second over, so a write past
  its bound is told (c) with the tool locked; a mock write its delay plus 5 s.
- **`caller_agreed`** (`CALLER_AGREED`, off): a switch that would add a required boolean to each
  write tool's schema. G9's write replay left it off by its registered rule (a tie with the noise,
  D-142 as built at Block 2); `poe lab-check --caller-agreed` plays it.

An agent answering its own question and acting on it (try 2) is avoided by running gpt-oss-120b
at effort high (D-145), not designed out; the root fix proposed, the hold, is parked, and
[self-answers.md](self-answers.md) holds the investigation and what is left to build.

## Documents an agent searches

Anyone uploads documents into named groups and ticks, in an agent's builder, the groups it may
search through one tool (D-149, plan 013; the owner, 2026-11-29: "I want the users to be able to
upload documents which can be grouped and offered as a tool for the agents"). Every route's body,
answer and refusal, the shapes and the caps are listed once, in `documents_shapes.py`'s
docstring; this section says how the parts fit. Its modules are under `knowledge/`.

- **Groups and documents.** A group has an id (`grp-` and 8 lowercase letters or digits), a name
  (1 to 60 characters, one line, unique in the lab whatever its case) and a description of what
  it holds (1 to 400), which the model reads; a save keeps the last one, with no revision. Groups
  are shared as agents are: everyone sees, edits and deletes every group (TD-170). A document has
  an id (`doc-` and 8), its name as uploaded (a base name of 1 to 120 characters, one line, no
  control or direction-turning character, no `/`, `\` or `:`, unique in its group whatever its
  case), a display string that never reaches a path; its type read from the content, its
  extension matching (`.pdf`, `.docx`, `.txt`, `.md`, `.markdown`); and its status, `uploading`,
  `reading`, `indexing`, `ready`, or `failed` with why in our words.
- **The routes** (`documents_routes.py`): `GET /api/groups` (every group with its documents, the
  counts against the caps and how many saved agents tick each, and `keywords_alone`, the
  sentence the page shows when the search runs on keywords alone); `POST /api/groups`;
  `PUT` and `DELETE /api/groups/{group_id}`; `POST /api/groups/{group_id}/documents`;
  `DELETE /api/groups/{group_id}/documents/{document_id}`; and
  `GET /api/groups/{group_id}/documents/{document_id}/file`. A renamed, re-described or deleted
  group puts its agents again (the registry, above). An id is matched against its pattern before
  any lookup (404 otherwise), every route answers 503 `not_started` until the lifespan opened
  the store, and no log line names a group, a document or a file's name.
- **An upload** is the file as the raw body, sent as `application/octet-stream`, its name in the
  `X-Document-Name` header, percent-encoded UTF-8, never in the address (a proxy's access log
  keeps a query); a type and a header no page on another site sends without a preflight (D-149).
  Before a byte is read: 415 for another type, 411 without a stated length, 413 past 10 MB, 400
  at `name`; then its row is reserved with that size inside `BEGIN IMMEDIATE` against every cap
  (409 `document_name_taken`, `group_full` or `storage_full`), so two uploads at the last free
  slot leave one. The body is streamed to `<document id>.part`, never held whole, and renamed
  once it holds the stated size; one that ends short or runs past is 400, its row and file
  removed (`originals.py`). Then 202, `reading`, and it is indexed in the background.
- **An original** (`.../file`) is served as it was uploaded, its name in its
  `Content-Disposition`: a PDF, a text or a Markdown file shown in the browser (`inline`), a text
  or Markdown one as `text/plain; charset=utf-8` under `Content-Security-Policy: sandbox;
  default-src 'none'`, so nothing in it runs; a Word file downloaded (`attachment`); every one
  with `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and never cached. A
  document still uploading, like one not kept, is 404.
- **The store** (`store.py`, `store_rows.py`, `index.py`, `index_file.py`, `originals.py`):
  `knowledge.sqlite3` beside `agents.sqlite3`, its schema version read before any write, as the
  agents' store's; in WAL mode, a search reading on a connection of its own and the one write
  connection kept for short transactions, so a search never waits on indexing. Its tables: the
  groups, the documents, their chunks (each with its heading path and steps), an FTS5 table over
  the chunks' normalized text, and the vectors, keyed by chunk and embedder, so two embedders'
  vectors never meet in one search. Each original is kept under
  `<storage.var_dir>/agent-lab/documents/<group id>/<document id>`, named by its ids alone, so it
  can be indexed again. The groups' names and descriptions and the documents' names are held in
  memory, read again after each write. At the start: a document left `uploading` removed, its
  part too; index rows and originals no document names removed; the indexing resumed. A delete
  removes the rows at once and the originals once the worker lets go of them (Windows refuses to
  remove a file held open), any left removed at the next start.
- **Indexing** (`jobs.py`), one worker, one document at a time in the order queued; no call and
  no route waits on it. `reading`: the original parsed in a child process (`parse_child.py`: the
  extension its one argument, the bytes on its input, its answer one JSON object), killed past 60
  s and spawned apart from the console's Ctrl+C; PDF by pypdf (refused when it looks scanned, has
  a password or passes 300 pages, before its text is read), Word by python-docx (no external
  entity resolved, its parts at most 100 MB unpacked and `word/document.xml` 20 MB by the zip's
  declared sizes), text and Markdown as UTF-8 or UTF-16 by its mark; every text NFKC-folded;
  pages whose Arabic reads reversed flagged (`parse.py`). `indexing`: chunked by headings, then
  paragraphs, then sentences, to 1,200 to 2,000 characters, a procedure kept whole up to 2,000, a
  table row whole, no overlap (`chunk.py`); each chunk embedded under its heading path
  (`embedded_text`: the path joined by ` › `, a line break, the text; D-149's measurement), 8 at
  a time, its row asked for again before each slice so a delete stops it; then `ready` in the
  one transaction that writes its chunks, keyword rows and vectors. A document left `reading` or
  `indexing` by a stop is queued again from its original once, then failed "It could not be
  read"; one failed by its embedder is tried again at the next start. Each document records the
  chunker's `VERSION` (2) and its embedder: at the start, every `ready` document of another is
  indexed again from its original.
- **The search** (`index.py`, `ranking.py`, `vectors.py`, `normalize.py`, `embedding.py`) runs as
  the measurement kept it (D-T2, the owner's pick of 2026-11-30, `base.py`'s `SHIPPED`): dense,
  the query NFKC-folded and embedded by `AGENT_LAB_EMBEDDER` (`t2`, T2's bge-m3 at
  `EMBEDDING_BASE_URL`, by default; `local`, multilingual-e5-small in the lab's process; `none`),
  ranked by brute force in numpy over the ticked groups' vectors, held in memory by group and
  embedder. The embedding is waited for at most 1.0 s from the search's start; past it, when it
  fails, and with `none`, the search answers from keywords: FTS5's BM25 (`porter unicode61`) over
  the text normalized by the library's `normalize_arabic` and three steps of the lab's, each
  query word quoted, its answer saying why. Hybrid (RRF) is built and measured, not shipped. With
  `t2`, indexing pauses while a call is live ([HOSTING.md](../../apps/agent-lab/HOSTING.md), "The
  documents' embedder").
- **The tool** (`tool.py`, on D-148's options): `search_documents`, one an agent that ticks a
  group, over every ticked group at once, the query its only argument, so the model never narrows
  it; a read, cancelled by a barge-in, 3 s at most, the agent's own working line (D-147) at the
  lab's 1.5 s; at most 5 passages, best first, each read whole (`passage_chars` 2,000). Each
  passage's title is `<group> › <document> › <heading path>` (at most 200 characters, the outer
  headings dropped first) and its source `<group> › <document>`; passages are framed as data and
  are the output guard's evidence (invariant 4), while the ticked groups' names and descriptions
  reach the tool's description unframed (TD-171). The description tells the model to search each
  new question, even when an earlier search did not cover it, and to say it does not know only
  after searching (the owner's try of 2026-11-30). A ticked group not kept when the search runs
  is left out, with no error, so an imported agent's calls start; the builder shows it "Not on
  this server: <name>".
- **A call's readiness:** the prepare route opens the embedder's query connection, loads the
  ticked groups' vectors, and reports each ticked group `ready`, `indexing`, `empty` or
  `missing`; none refuses a call. The watch's line of a finished search carries `titles`, the
  passages' titles whole in rank order, which the call column shows as what was found.
- **The page** (`web/documents.js`, `web/groups.js`, `web/documents.css`): the Documents area, one
  card a group (its name; Upload, Edit and Delete; what it holds clamped with More; its counts as
  chips against the caps; each document a row with its type, size and status, a failed one's
  reason in words), asked for again every 2 s while one is on its way. Upload sends each file
  picked as one request, in turn; files dragged and dropped onto a group's card are uploaded to
  that group the same way, the card lit while they are over it, and a drop anywhere else is let
  go of, never opened in place of the lab. A file past its cap is said and never sent. A
  document's name opens its original in a new tab (PDF, text, Markdown) and its download icon
  saves any type, Word included. A document or a group is deleted only after a question naming
  the agents that tick it. In the builder, the Documents section ticks at most 10 groups, each
  with its state and what it holds.
- **The caps** (the owner's of 2026-11-30, `definition_fields.py`'s `Limits`, which
  `GET /api/defaults` serves and the page shows): 10 MB a file, a PDF of at most 300 pages, 50
  documents and 2,000 chunks a group, 30 groups, and 1 GB of originals in all; each counted and
  refused in our words.

The measurement (plan 013's K1 to K7): held-out hit@5 0.965 on the model's queries against 0.90,
the search's p95 447.9 ms against 400 ms, past by T2's service's own time (D-149).

## The menus

`choices.py`'s `CALL_OPTIONS` is given to the library's runtime (`VoiceRuntime(call_options=)`)
and served at `/voice/choices` with `server.call_choices` on (D-140); the agent a call runs is a
fourth choice, the library's (D-141). The menu lists only the offers whose provider's key the
server holds (D-140, item 3), and a page sends a group only when it is not the server's own.

- **Hear** (per call): `whisper` (Groq's `whisper-large-v3`) or `scribe` (ElevenLabs'
  `scribe_v3`).
- **Think** (per call): `gpt-oss-120b` (Groq, at effort high, D-145), `gpt-oss-120b-medium` (the
  built-in flight agent's, D-146), and OpenAI's `gpt-5.5`, `gpt-6-luna` and `gpt-5.4-mini` at
  effort none, listed although their credit was spent on 2026-11-22 ("Flight's, OpenAI listed").
- **Voice** (the agent's own, saved with it and spoken on its talk page too, D-142 as built at
  Blocks 2b and 2c): Orpheus (`orpheus`, and `orpheus-f` in a woman's voice), ElevenLabs v4 Turbo
  and v4 in the owner's voice, Telnyx's Bayan (Jasem, Reem, and the MSA voices Amir and Salwa) and
  Telnyx Ultra's Huda over REST (D-143), the English of each Telnyx offer Bayan's Michael. All
  nine were measured for their first audio and their words heard back (G20), and each carries a
  note on its first audio, shown when picking (`VOICE_NOTES`: from about 0.2 s for ElevenLabs v4
  Turbo to about 1.7 s for Bayan), Agent Lab's own and never in the library's menu.
- **The defaults** (`DEFAULT`): Scribe, gpt-oss-120b at high and Orpheus, the flight line's but
  for the effort.

The speech-to-text and model offers are the flight line's, copied (TD-167), and
`tests/agent_lab/test_choices.py` holds the lab's high against the flight line's medium.

## The voice profile every agent shares

`voice_profile.py`'s `for_the_lab` sets the library's settings as the lab runs every agent: the
flight line's proven profile, copied with each value's reason (TD-167), each setting only where
the environment does not set it. Settings are one per server, so every saved agent shares them;
its Arabic register alone is set per agent, when it is put.

- **How soon a call answers** (`TURNED_ON`): the warm-up at start, at each join and after a
  cancel, Smart Turn on two threads (D-119); the held transcript started at the detector's stop, a
  turn said over a reply too (D-120); 0.1 s after a progress line's speech before the answer
  (D-118).
- **Each reply in the caller's language** (D-139): the language line at the end of every request
  (`llm.reply_line_always`), a short turn kept in the last plain turn's language
  (`words.hold_reply_language`), an Arabic clause of an English reply in the Arabic voice
  (`tts.voice_by_script`); and a switched turn's note in the caller's own message
  (`llm.switch_note`, D-144), which the flight line leaves off.
- **A call's language follows the caller** (`stt.live_language` detected, D-103; the owner's pick
  after try 5, D-142's amendment of 2026-11-26): each turn of 1.2 s of voiced speech or more is
  also sent naming no language, and a question or request heard in the agent's other language
  moves the call; under D-103's amendment of the same day a turn begun over a reply, or within
  0.3 s after one, is detected too, so an English question said over an Arabic reply stops it and
  is answered in English by the voice's English speaker. A long turn waits for the slower of its
  two answers (run H: p95 1.46 s against 1.10 s). The flight line and Ole5 keep `session`, and a
  text play (`lab-check`) never detects.
- **The output guard** (`GUARD_ON`, `GUARD_SET`): junk clauses, leaked reasoning and calls after a
  question's stop dropped (D-111, D-131); a made-up number or an early claim asked again, twice a
  turn, before the error notice (D-136, D-124); `guard.min_id_digits` 5 where the library has 3
  (open question 6), so a year or a price the model knows is said; `guard.day_month_apart` off
  (D-134).
- **The model** (`LLM_SET`, `EFFORT`): a malformed tool call the provider refused sent once more
  (D-132); 4 requests a turn; gpt-oss-120b at effort high while the model is gpt-oss-120b, and room
  for 2,048 tokens a request for every model (D-145: at medium the model wrote the caller's yes
  after its own question in 18 of 225 resent asks, at high in 0; at 1,024 tokens 18 of 475
  requests at high wrote nothing).
- **The agent's own working line** (`SESSION_SET`, D-147): `session.model_progress_line` on, so
  each call of a tool that reads carries a short line of the agent's own for the caller, said in
  place of the stock line when the guard passes it and its sound is ready in time;
  `session.model_progress_grace_ms` 1,000 where the library has 400, since in try 4 each of the 9
  own lines came late (a whole take on Orpheus 0.45 to 0.70 s warm). Every progress caption is
  shown as its own small line on both pages and kept out of the model's history.
- **A yes said over the end of a question** answered as the caller's turn
  (`interruptions.answer_yes_over_question`, D-116).
- **A Saudi caller** read as Saudi first, with the flight app's nine forms (`words.saudi_first`,
  `words.dialect`, D-123); `words.fixed_register` left unset, since each agent holds its own.
- **The voice:** Groq's Orpheus as the server's own (`tts.provider`), numbers said in the caller's
  register (`tts.spoken_numbers` `by_register`, D-107).
- **The menus** on (`server.call_choices`, D-140), and the test console (`server.dev_page`) under
  `env` dev alone.

Left as the library has them: the two-step interruptions, the 600 ms hold and the 3 s fallback end
of turn, `vary_first_line`, the phrase and clause caches, and the model; and off: streaming
speech-to-text and replies, the yes over a read-back, recording audio, and the actions a day (a
chosen agent declares none). `tests/agent_lab/test_voice_profile.py` holds each value, and that a
setting the environment sets is kept.

## Saad, built in

The flight app's lean agent, Saad, is listed beside the saved agents (`built_in.py`,
`flight_agent.py`; D-146, the owner after try 3: "I want our flight agent as one of the agents in
the agent-lab").

- **Built from the flight app's own composition**, as its server builds it: its flights' deps
  (`lean_deps`), its agent (`declare`: its own tools, prompts written for the day, vocabulary,
  pronunciations and progress lines) and the observers its calls need.
- **Real flights only:** SerpApi live when the server holds `FLIGHT_VOICE_SERPAPI_KEY` and the
  flight settings do not name `recorded`; else the flight app's recorded answers, offline, the day
  pinned to the one they were recorded for (`RECORDED_DAY`, 2026-11-18). Never the mock airline,
  whatever `FLIGHT_VOICE_FLIGHT_DATA` says: a lab caller carries no traveler, so nothing books,
  and off the mock the agent offers neither `book_trip` nor `traveler_profile`; the links to book
  are on its cards. So the lab and its tests run with no key.
- **Its calls** are held in Saudi Arabic (`REGISTER`) and run on gpt-oss-120b at medium, its own
  effort, through the `gpt-oss-120b-medium` offer the page and its talk page send for it; on the
  lab's settings otherwise, so its guard holds numbers from 5 digits (the flight line's from 3),
  and it has no call log and no daily cap.
- **Its observers** (the booking check, the trip book's end of a call, the calendar's watch) see
  its own calls alone (`its_own`, by the runtime's `call_choice`); its flight source is closed as
  the lifespan ends.
- **On the page:** id `flight-lean` (its agent's name, never the saved agents' `lab-` pattern),
  listed first and marked "Built in", shown read only (its title, languages, greetings and its
  tools' names and descriptions), never saved, exported, copied or deleted (409 `built_in`). Its
  voice alone is picked, like a saved agent's, and kept in the store's `meta` as it is picked
  (the owner, 2026-12-03: "Add this option like the rest of the agents"), so his talk page and
  every visitor's calls speak it.
- **Not built**, its reason logged once and the lab starting without it, when
  `AGENT_LAB_FLIGHT_AGENT` is off, the flight settings cannot load, the recorded answers' folder is
  missing or empty, or building it fails.

A change in the flight app can now break the lab's start or tests (D-146's consequences), which
`tests/agent_lab/test_flight_agent.py`, `test_lab_flight_call.py`, `test_routes_built_in.py`,
`test_page_built_in.py` and `test_page_cards.py` show.

## The watch

The watch (`watch.py`, `watch_routes.py`, the page's `web/watch.js`) gives the lab page each
call's tool lines: what each tool call was given, what came back, and its outcome; and the lines
of the call's Nearfield paused or stopped and back (D-161), which the page shows as a line
across the call's dock, red while paused or stopped (with when it tries again), amber once it is
back, kept until the next call starts (the owner, 2026-12-14: the stop's indication on Agent Lab
too).

- **What it observes:** `ToolStarted`, `NearfieldStopped`, `NearfieldResumed` and `CallEnded`
  alone (`WATCHED`); a `ToolFinished` is a `ToolStarted`, told apart by `isinstance`, so each
  finish is kept once; a `NearfieldStopped` is the line `nearfield_stopped` with its `reason`,
  `late_ms` and `back_in_s`, a `NearfieldResumed` the line `nearfield_resumed` with `paused_ms`.
- **What it keeps,** in memory alone on an injectable clock: at most 400 lines a call, each
  argument and result text cut at 2,000 characters with a cut flag (a finished
  `search_documents` line also carries its passages' `titles`, whole), the last 20 calls (past them
  the oldest ended call dropped first, a running one only when none has ended), each dropped 10
  minutes after it ended. Nothing is written to disk, and its logs name a call's ID and
  counts alone.
- **A finish's outcome**, worked out on the server from the writes' fixed lines: `worked`;
  `not_run` for (a), (b) and (d); `unknown` for (c); `failed` for anything else.
- **Who reads a call:** the page that claimed it. `POST /api/watch` mints a secret (a nonce and its
  HMAC under a key made for the process, nothing kept); `POST /api/calls/{call_id}/watch` claims
  the call with it in the `X-Watch-Secret` header (204; 409 `watched` when another secret claimed
  it first; a claim on a call not seen yet binds it); `GET /api/calls/{call_id}/events?after=N`
  gives the lines after the Nth, held up to 20 s while there are none, and `ended` once the call
  ended. One 404 answers a call not known, someone else's, a bad secret and a bad ID, the ID
  matched against the library's own pattern first (GP-20); CORS lets no other origin send the
  header.
- **The page** mints as the call starts, claims once the start resolves, and asks until the server
  says the call ended, at most 5 s after the client's end; a failure only leaves the lines out,
  and the call goes on.

## Lab-check: scenario checks played as text

`uv run poe lab-check` (`checks/`, ported from the friend's scenario tests) plays a
suite of scripted calls on an agent through the library's `TextCall`, on Agent Lab's profile
under `env` test, each scenario its repeats (3) with the real talker; each turn is checked in
code on what the caller heard (`checks/expect.py`), never the text the talker wrote, and by a
judge reading the heard call (`checks/judge.py`); a run reports each scenario by both pass rules,
2 of 3 plays and all of them (`checks/report.py`).

- **A suite** (`checks/suite.py`) is a TOML file under `apps/agent-lab/evals/checks/`, parsed
  strictly: its `agent` (a shipped example's slug or an exported agent's file, built as a saved
  agent is and held in its register, `checks/agents.py`), its `repeats`, its `today`, and its
  scenarios' turns (said once the agent is silent, over its reply, at a tool, or over its closing
  question) with what each turn and the call are expected to do (tool calls and their arguments,
  language, words heard or not, sentence and word counts, a guard block, a failure notice, a
  rubric). The one shipped suite is `writes`.
- **The judge** is calibrated before any rubric verdict counts (`checks/calibration.py`,
  `--judge-check`, on the 12 cases of `judge_cases.toml`): at least 35 of 36 verdicts right and
  every case right in 2 of its 3 repeats, for that judge model and that rubric prompt's SHA-256
  alone; below it a suite's rubrics are not graded unless `--judge-anyway`, then marked
  unverified (G10).
- **The write replay** (`--suite writes --demo-mcp`, G9): six dialogues on `notes_agent.json`, the
  demo server's five tools as the page attaches them, the server served in process for the run
  (`checks/replay.py`), each play's writes watched and counted in code (`checks/write_counts.py`),
  and G9's rule over three passes (`checks/write_rule.py`); `--caller-agreed` plays that switch.
- **Its defaults:** the talker gpt-oss-120b at effort high (D-145) with the agent's own working
  line on (`--model-progress-line off` for the stock lines alone, G22's other arm); the judge
  gpt-oss-120b; a cap of $10 (`--cap-usd`), every request through the library's `PacedChat`, the
  day's requests counted over every app's run history; the keys from `--env-file` and the
  environment alone; `--out` a new folder under the main checkout's `var/`.
- **Refused before anything is sent** (exit 2): the main checkout or a dirty tree as the run's
  tree, an `--out` it may not write, a suite or cases that cannot be read, an agent that cannot be
  built, a judge not verified without `--judge-anyway`, a model with no price or limits, and
  `--caller-agreed` without `--demo-mcp`. A suite past its cap stops before its next play and says
  so.

A play's record is the same on every run of one script on the virtual clock
(`tests/agent_lab/checks/test_determinism.py`, G9's offline count).

## The examples

Three shipped examples (`examples.py`, `examples/`), each in Saudi Arabic and English with short
instructions written for a voice alone, in the wordings the owner kept ("Use the drafts",
2026-11-23):

- `helper`, a plain helper with no tools;
- `clinic`, a family clinic with the mock read `find_slots` (three open times after a second) and
  the mock write `book_slot`, behind the rail;
- `order-desk`, an order desk whose mock read `check_order` fills `{order_id}` from its argument.

They are read once through `upgraded`, never saved, registered, listed with the agents, counted in
`AGENT_LAB_MAX_AGENTS`, edited or deleted: a pick fills an unsaved draft on the page, so only a
save makes an agent of one (`GET /api/examples`). `lab-check` can play one by its slug.

## The limits, by ruling

Each is a debt row in [tech-debt.md](../plans/tech-debt.md), written with plan 012 and kept as
the owner ruled:

- **TD-160:** any MCP address a page gives is called (ruling 7), so a hostile page can make the
  server reach this machine, the private network or a cloud's metadata address. Before a public
  link: each connection's address resolved and pinned, public addresses alone plus an owner
  allowlist.
- **TD-161:** the lab is open, with no access code, no daily limit, and everyone editing every
  agent (rulings 2 and 5): anyone can spend the keys, fill the 100 agents, delete any agent with
  no way back, or use a saved token's authority. Before a public link: per-address limits, a daily
  spend cap, the access code as an option, and earlier revisions kept.
- **TD-162:** saved MCP tokens are plain text in `agents.sqlite3` (ruling 6).
- **TD-163:** the test console's setup panel names the runtime's own agent, not the call's.
- **TD-164:** the phrase files of edited or removed agents are never trimmed.
- **TD-165:** a write whose end is unknown may still have run: the caller hears it could not be
  confirmed, and the tool is locked for the rest of that call.
- **TD-166:** MCP tool names, descriptions and schema text reach the model unframed, and by ruling
  4 a server's result or a mock reply can steer the model to a write; the page says so beside the
  MCP servers.
- **TD-167:** the voice profile and the menus are copies of the flight app's, which can drift;
  the rail's event reading, the cards, the orb and the caption code are copied the same way, each
  file saying from where.
- **TD-168:** after a tool's one working line nothing is said until its answer or its timeout (up
  to about 13.5 s for a slow MCP read, 18.5 s for a write, 8.5 s for a mock tool at its 10 s
  delay).
- **TD-169:** found here, the flight app's: its call log stamps its schema version down on every
  open, which Agent Lab's store never does.

Plan 013 added three, by the same rulings:

- **TD-170:** document groups are open as agents are: anyone uploads to, reads through an agent,
  renames or deletes any group, fills the caps, and loads T2's shared embedding service.
- **TD-171:** a document's text reaches the model inside the data frame alone, and a group's name
  and description reach the search tool's description unframed, as TD-166's MCP descriptions:
  either can steer the model toward a write tool of the same agent.
- **TD-172:** the originals and the chunks are kept in plain files under the lab's folder.

Known and kept as built, each with its source: Saad's differences inside the lab (D-146); the
self-answer avoided at effort high, not designed out, and the flight line at medium (D-145); 2 of
39 writes missed with the agent's own line on, a yes turn whose reasoning ran out of its 2,048
tokens (D-147); and from try 5, a long document's write cut by the same room, a document's address
and ID read aloud, and a failed write's silence (plan 012's future improvement 27).

## Before changing it

- **Copies are tied to their source.** A value the lab restates from the library is tied to it
  by `tests/agent_lab/test_library_copies.py` (GP-20); the names the model sees and the watch's
  call IDs by their own tests; the flight line's copies (TD-167) by the lab's tests against their
  values. Change both sides, or the test says which.
- **Fakes are held to the real seams.** The fake registry and the fake pool pass the same contract
  cases as the library's `runtime.call_agents` and the real pool (`tests/agent_lab/contracts.py`,
  `tests/agent_lab/mcp/pool_contracts.py`, G6), so a change to a seam changes its fake too.
- **Tokens are proven never shown** through every surface `tests/leaks.py` reads
  (`tests/agent_lab/test_tokens.py`, `test_page_tokens.py`, `test_token_pool.py`, G5); a new
  route, log line, event or page text that could carry one gets a case there.
- **Writes keep their rules** in `tests/agent_lab/test_rail.py`, `test_writes.py`,
  `test_write_calls.py`, `test_write_lines.py` and `test_write_pool.py`; a change to the rail or
  the lines is measured on the write replay (G9) before it is kept.
- **Nothing else may move:** with no agent put, the flight, Ole5 and minimal apps' prompts and the
  flight app's menu read byte for byte as before (plan 012's baselines), and every library
  setting the lab turns on is off by default (GP-18).
- **The page** stays within `test_page_files.py`'s rules (above); a test that hangs on real time,
  a port or a thread is run 5 times when it is added or changed, a page test once
  ([WORKING-RULES.md](../../WORKING-RULES.md)).
- **What a chunk is, or what is embedded,** changes with `chunk.py`'s `VERSION`, so every kept
  document is indexed again at the next start; a change of the search's ranking is measured on
  plan 013's set (`poe lab-knowledge`, which still embeds a chunk's text alone, as K1 registered
  it) before it is kept.
- **A new setting of the lab's** is an `AGENT_LAB_` field in `settings.py`, listed in
  `.env.example` by `uv run poe settings-ref` (`tests/agent_lab/test_env_example_app.py`).
