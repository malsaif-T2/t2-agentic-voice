# Agent Lab

The third app built on T2 Agentic Voice (D-142): a page where anyone makes a voice agent of their
own and talks to it at once. An agent has a title, the languages it speaks (one Arabic, Saudi
Najdi or formal MSA, held for the whole call, or none, and English if ticked), a greeting in each,
its instructions, its voice, and its mock tools, whose answers the user writes; it is saved on
the server. Each call picks its agent, which speaks in its own voice, and its speech-to-text and
model from two menus, so two people talk to two different agents at the same time, with no
restart (D-141: a call's agent is chosen among the agents the app registers while it runs).
Every agent runs on the library's public API with the voice settings the flight agent proved, so
the page is a test bench of the package as much as a playground. Beside the saved agents it shows
the flight app's own agent, Saad, built in (D-146): the one app it imports, and no app imports it.
Why it is built so is D-142, in [decisions.md](../../docs/design/decisions.md); it is built by
plan 012.

## What is here

| Path | What it holds |
| --- | --- |
| `src/agent_lab/definition.py`, `definition_fields.py`, `definition_mcp.py`, `definition_format.py` | An agent's definition, parsed strictly, with every limit (`GET /api/defaults` serves them), its MCP servers and tools and whether each tool changes things (each optional, so a definition saved before them reads and dumps as it did), and its file format's number: a definition of a newer format is refused, an older one upgraded in memory and never written back. |
| `src/agent_lab/check.py`, `hints.py` | A draft checked as it is typed, with nothing saved: each problem at its field's path in our words, never a value; the hints beside each tool (a short description, a parameter with none, a name that says it changes things), which never block a save; the counts; and what the model is told in each language. |
| `src/agent_lab/compose.py`, `dated.py`, `mock_tools.py`, `bridge.py`, `starter.py` | The library's `VoiceAgent` built from a definition, with no IO: its instructions written for the day, opened by a short calendar (today and each day to the end of next week, each with its weekday, in the reply's language, D-135), its tools line, its Arabic register, its mock tools (each waits its delay, then answers its reply, `{name}` filled from the arguments); and the runtime's own agent, which answers only a call that chose none. |
| `src/agent_lab/store.py`, `registry.py` | The saved agents, in one SQLite file (`agent-lab/agents.sqlite3` under `T2V_STORAGE__VAR_DIR`, its MCP tokens in a table of their own), each save carrying the revision it edited (409 when someone saved since); the runtime's registry kept in step, each saved agent put at start and on a save, prepared in the background, removed on a delete. |
| `src/agent_lab/examples.py`, `examples/` | The three shipped examples (a helper, a family clinic, an order desk), each in Saudi Arabic and English; never saved, listed or edited: a pick fills an unsaved draft. |
| `src/agent_lab/choices.py`, `voice_profile.py`, `settings.py` | The menus' offers (the flight line's speech-to-text and models, gpt-oss-120b at effort high where the flight line has medium (D-145) and beside it at medium, `gpt-oss-120b-medium`, the built-in flight agent's, OpenAI's listed, and the candidate voices), the voice profile every agent shares, and the settings (`AGENT_LAB_MAX_AGENTS`, 100, and `AGENT_LAB_FLIGHT_AGENT`, on, beside the library's `T2V_*`; the flight agent's flight settings read under the flight app's own names, `FLIGHT_VOICE_*`). |
| `src/agent_lab/built_in.py`, `flight_agent.py` | The agents built in (D-146): the flight app's lean agent, Saad, built from the flight app's own composition (its flights' deps, its agent, its prompts, vocabulary, pronunciations and progress lines, and the observers its calls need, given its own calls alone), on real flights only: SerpApi live when the server holds `FLIGHT_VOICE_SERPAPI_KEY`, else the flight app's recorded answers on the day they were recorded for (18 November 2026), offline; never the mock, so nothing books. Its calls are held in Saudi Arabic at gpt-oss-120b medium, on the lab's settings otherwise (its guard holds numbers from 5 digits where the flight line's holds them from 3; no call log, no daily cap). Listed first, marked "Built in", shown read only, never saved, exported, copied or deleted; `AGENT_LAB_FLIGHT_AGENT=false` leaves it out, and the lab starts without it, saying why in its log, when its recorded flights are missing or its settings cannot load. |
| `src/agent_lab/routes.py`, `answers.py`, `views.py`, `server.py` | The routes (`/api/agents`, newest first, its check, prepare, the examples and the defaults), JSON alone, each body under its cap, one error shape; the open token route (no access code, no daily count); the library's router under `/voice`; the page's files with the library's page headers. |
| `src/agent_lab/watch.py`, `watch_routes.py` | The watch: each call's tool lines (what each tool call was given and what came back, cut at 2,000 characters, and whether it worked, was not run, is not confirmed or failed), kept in memory for the last 20 calls, each 10 minutes after it ended, and given only to the page that claimed the call with a watch secret, in a header (`/api/watch`, `/api/calls/{call_id}/watch`, `/api/calls/{call_id}/events`, a poll held up to 20 s); never logged or written. |
| `src/agent_lab/mcp/`, `demo_mcp.py`, `demo_notes.py` | MCP tools: the pool of links (one per address and token, shared by the agents that name it, opened at prepare or the first call, never by a join; a lost session reopened at once, a failed connect tried again after 1, 2, 4, then every 5 s; closed after 10 minutes unused), a call's bounds (15 s a read, 20 s a write) and outcomes, a server's tools discovered with their hints and the names the model sees, results as the model reads them, cleared of the token; and the demo notes server (`uv run poe lab-mcp`, on 127.0.0.1:7864), its notes kept in a file. |
| `src/agent_lab/writes.py`, `rail.py`, `store_tokens.py`, `discovery.py`, `lifespan.py` | The tools that change things, an MCP tool's or a mock one's, run behind the rail (a reply of the agent's ended and the caller spoke after it), each outcome told in one of four fixed lines, never sent twice; the saved tokens, write-only; the discovery route; and the lifespan that opens the store, imports the MCP SDK, opens the pool and puts the agents. |
| `web/` | The page, plain HTML, CSS and JavaScript on the library's client, in English, every URL relative, a light workbench and the call a dark stage in the talk page's look: the saved agents (New from a blank agent, an example or a copy; Export, Import, Duplicate; Delete after its question), the builder in titled sections (Agent, Instructions with "What the model is told", Tools, MCP servers; each problem at its field, Save at its foot, off until none is left), and the call (one heading naming the agent; Hear, Think and the agent's own voice, saved with it, folded under Options, whose summary names the three picks; the readiness lights; the captions filling the column, each tool call folded under its turn, `watch.js`; then the dock under them: Call or Save and talk, the "Open talk page" button beside it, Hang up and Mute during a call, the setup locked meanwhile). Every text is our own (`texts.js`) and set as text. |

Its tests are in `tests/agent_lab/`, the page's on the suite's fake browser (`test_page_*.py`,
under Node):

```bash
uv run pytest tests/agent_lab
```

## Running it

The settings it needs are the library's, in `.env` ([.env.example](../../.env.example) lists
them all): `T2V_ENV`, the join keys (`T2V_JOIN__KEYS`, `T2V_JOIN__CURRENT_KID`) and the Groq key,
and the key of each other provider whose offers the menus should list (ElevenLabs, OpenAI,
Telnyx). Then:

```bash
uv run poe lab
```

It serves on `http://127.0.0.1:7863/` (`--host` and `--port` are passed on to the server). Under
`T2V_ENV=dev` the library's test console is at `http://127.0.0.1:7863/voice/dev/console`, and the
page links to it once a call starts; it follows every call with its turns, step timings, tool
calls and model usage. Its runtime keeps its files in `agent-lab/` under `T2V_STORAGE__VAR_DIR`,
apart from the flight app's, so both servers run at once on one `.env`. A voice's first opening
in that folder takes 8 to 46 s, once a machine; after it, a call's phrases come from its files.

Each saved agent also has a talk page of its own, `http://127.0.0.1:7863/talk?agent=<its id>`,
which the lab opens in a new tab from the "Open talk page" button beside Call once the agent is
saved and no call runs:
`web/talk.html`, with `talk.css`, `talk.js`, `talk_texts.js` and `orb.js`, the flight page's
look copied (the orb moving with the sound, one round button to call and end, Mute, the
conversation folded). It calls that agent on its saved voice and the server's own speech-to-text
and model, in its languages, and shows nothing of the builder; an address with no agent, or one
that cannot be called, says so in one sentence and links back to the lab. The built-in flight
agent's is `talk?agent=flight-lean`: it calls him at his medium offer and shows the cards his
calls send (his flights, each with its link to book, and the trip's), `web/cards.js`, copied from
the flight page's; the lab page's own call column shows no cards.

## Not built yet

Plan 012 builds the rest in its later steps: the rest of the page's own call panel (each turn's
words and timings, interruptions, guard blocks and the call's report), so a call is watched with
no test console; and the lab ready to host openly (`HOSTING.md`). Nothing here is deployed, and
the server listens on this machine alone.
