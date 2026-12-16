# Security

The threat model and the invariants of T2 Agentic Voice and the Ole5 Voice Agent built on it.
Proposed by the agent on 2026-10-28 and approved by the owner on 2026-11-01
([D-007](design/decisions.md)).

Each invariant names the test or check that will enforce it. Until the code it protects exists,
an invariant is a requirement on the plan that builds that code: the plan adds the adversarial
tests in the same commit (GP-08). Code and docs cite an invariant as "invariant N"; numbers are
never reused (DOC-REGISTER).

## Trust boundaries

| Boundary | What crosses it | Trusted? |
| --- | --- | --- |
| The browser to the backend | The caller's audio, the join request, data-channel messages | No: anything a caller sends may be crafted, so it is parsed strictly and bounded: each HTTP body under its route's cap in bytes before it is parsed, each data-channel message at most 1024 bytes as the session gets it (the object Pipecat parsed, written back as compact UTF-8 JSON: Pipecat parses the channel's text first, with no bound of ours up to the transport's message size, and holds the messages that come before the call connects, so whitespace past the bound, and a key held twice with its last value, reach a call), and a refusal names only the kinds of problem, never a value it was sent (D-029, D-039). The client's address is the connection's peer, or the one in `X-Forwarded-For` only from a proxy `server.forwarded_allow_ips` lists, no entry wider than /8 for IPv4 or /32 for IPv6, nor wider than /104 where it overlaps an IPv6 range that carries IPv4 addresses (`::ffff:0:0/96`, `::ffff:0:0:0/96`, `64:ff9b::/96`, `64:ff9b:1::/48`, `::/96`) or /24 where it overlaps 6to4's `2002::/16` (D-028). A browser and a backend on one machine still meet over its private network addresses, not loopback: aioice never offers 127.0.0.1 as a candidate, so a backend whose HTTP listens on 127.0.0.1 opens the call's UDP sockets on the LAN addresses, and a browser's `.local` candidates send mDNS on the LAN (plan 003's decision log) |
| The website to the backend | Who the caller is, proved by the website's login or a one-time code (an open question in the roadmap) | Only as a join token the backend verifies; an email typed by the caller is never an identity |
| The backend to Groq | Audio, text, and prompts out; transcripts, model output, and audio back | The output is not: a transcript or a model reply is data, never an instruction |
| The backend to ElevenLabs (speech-to-text, measured beside Groq, D-100) | A caller's turn as WAV audio, the language a request names, and the call's prompt as keyterms out, over HTTPS from `adapters/elevenlabs_stt.py` with the key in its `xi-api-key` header; a transcript, the language heard and its probability back. With `stt.streaming` (plan 010's 5.1, off by default) also each turn's audio from its pre-roll, as it comes, and silence in place of the rest of the call, over one WebSocket a call from `adapters/elevenlabs_live.py` (the key in its handshake's `xi-api-key` header, no proxy variable read, a logger that logs nothing), and each commit's words back | The output is not: a transcript, a language or a score is data, never an instruction. Audio goes only once the owner has turned its training off (D-100); processed in the US, retention as its `DataFlow` says; the key a `SecretStr` setting, never logged (invariant 5), and no failure names the key, the audio or the transcript (`tests/t2_agentic_voice/adapters/test_elevenlabs_stt.py`, `test_elevenlabs_live.py`) |
| The backend to OpenAI (the talker's chat model, behind `llm.provider = "openai"`, D-112) | The talker's requests out (the system prompt, the call's heard words, the tools' schemas and results), over HTTPS from `adapters/openai_chat.py` with the key in its `Authorization` header; the model's text and tool calls back | The output is not: the model's text goes through the output guard and its tool calls through the runner and the yes rule as Groq's do (invariants 1 and 4). The yes rule's check and the uncertain overlap's request stay on Groq (`api/chat_route.py`); processed and kept as its `DataFlow` says; the key a `SecretStr` setting, never logged, and no failure names the key or the answer's body (`tests/t2_agentic_voice/adapters/test_openai_chat.py`) |
| The backend to Speechmatics (speech-to-text, measured beside Groq, D-100) | A caller's turn as WAV audio in one batch job a turn, with its config (the `ar_en` pack), out to the region `speechmatics.region` names (eu1 by default) over HTTPS from `adapters/speechmatics_stt.py`, the key as a bearer token; the job's id and status and its transcript back; each job deleted once read | The output is not: a transcript is data, never an instruction, and the job's id goes into a request's path only when it is letters, digits, `_` and `-`. Audio goes only with its training opt-in left off (its default; D-100); the key a `SecretStr` setting, never logged (invariant 5), and no failure names the key, the audio or the transcript (`tests/t2_agentic_voice/adapters/test_speechmatics_stt.py`) |
| The backend to Cohere (speech-to-text, measured beside Groq, D-100) | A caller's turn as WAV audio and the language named (always one: the model detects none) out, over HTTPS from `adapters/cohere_stt.py`, the key as a bearer token; a transcript back | The output is not: a transcript is data, never an instruction. Audio goes only once the owner has set its Data Controls toggle to Off (D-100); logs kept 30 days, region not stated, as its `DataFlow` says; the key a `SecretStr` setting, never logged (invariant 5), and no failure names the key, the audio or the transcript (`tests/t2_agentic_voice/adapters/test_cohere_stt.py`) |
| The backend to Soniox (speech-to-text, measured beside Groq, D-100) | A caller's turn as WAV audio uploaded as a file, then one async job a turn with its config (the model, the agent's languages as hints, the call's prompt as terms) out, over HTTPS from `adapters/soniox_stt.py`, the key as a bearer token; the file's and the job's ids, the job's status and its transcript with a language tag on every word back; the file and the job deleted once read | The output is not: a transcript or a word's language is data, never an instruction, and an id goes into a request's path only when it is letters, digits, `_` and `-`. Processed in the US, no training on customer audio, as its `DataFlow` says; the key a `SecretStr` setting, never logged (invariant 5), and no failure names the key, the audio or the transcript (`tests/t2_agentic_voice/adapters/test_soniox_stt.py`) |
| The backend to Telnyx (speech-to-text, measured beside Groq, D-100) | With `telnyx.stt_model` `humain/realtime` (the default), a caller's turn as raw 16-bit PCM over one WebSocket a turn to `wss://api.telnyx.com/v2/speech-to-text/transcription` (engine `Humain`, HUMAIN's Arabic engine run through Telnyx), at twice real time, with the language `codeswitch`, then 1.5 s of silence and `CloseStream`; with a batch model, the turn as WAV audio and the language named, over HTTPS to `/v2/ai/audio/transcriptions`; from `adapters/telnyx_stt.py`, the key as a bearer token in the handshake's or the request's header; final transcripts and their confidence back | The output is not: a transcript or a score is data, never an instruction. Telnyx trains on no input audio or output without the customer's written opt-in (its AI Services Terms 2.1, 5.3), but `humain/realtime` is a third-party engine (Telnyx's data-residency page): Telnyx sends the audio to HUMAIN, which processes it under its own terms (2.3), and HUMAIN's training terms are not public. So callers' and testers' audio goes only once the owner has confirmed HUMAIN trains on none of it (D-100's condition 4, not yet recorded: the owner's two golden smoke turns went before it); a batch model, which Telnyx hosts, is under Telnyx's term alone. Where they process and how long they keep audio is not stated (its `DataFlow`); measurement only. The socket takes no proxy variable and logs nothing (websockets' debug log would write the handshake's headers); the key a `SecretStr` setting, never logged (invariant 5), and no failure names the key, the audio or the transcript (`tests/t2_agentic_voice/adapters/test_telnyx_stt.py`, `test_provider_socket.py`) |
| The backend to ElevenLabs and Telnyx (text-to-speech: ElevenLabs the default, Telnyx measured beside it, D-114) | The text the agent says, a clause a request, and the voice `tts.languages` names: to ElevenLabs over HTTPS (`/v1/text-to-speech/{voice}/stream`, the key in its `xi-api-key` header) from `adapters/elevenlabs_tts.py`; to Telnyx over one WebSocket a clause (`/v2/text-to-speech/speech`, the key as a bearer token in the handshake) from `adapters/telnyx_tts.py`; raw 16-bit PCM back, streamed | The output is audio only, played as it comes; it is never read as text. The text sent is the agent's own reply, which may hold what the caller said back to them (a name, a city); ElevenLabs keeps each take in the account's history unless zero retention (Enterprise) is on, and Telnyx keeps its takes in its cache. The socket takes no proxy variable and logs nothing; the keys are `SecretStr` settings, never logged (invariant 5), and no failure names a key or the text (`tests/t2_agentic_voice/adapters/test_elevenlabs_tts.py`, `test_telnyx_tts.py`) |
| The backend to Nabrah (speech-to-text, measured beside Groq, D-100) | A caller's turn as raw 16-bit PCM at 16 kHz over one WebSocket a turn to `wss://api.nabrah.ai/api/ext/stt/ws`, after a config message that carries the key (Nabrah takes it there, not in a header) and the call's prompt's terms as priority words, then `eof`; from `adapters/nabrah_stt.py`; its ready message and final transcripts back | The output is not: a transcript is data, never an instruction. Nabrah is a Saudi company (Riyadh); its privacy policy (updated 04-10-2026) stores data primarily in Saudi Arabia, with some transfers abroad (8), keeps it as the customer's retention controls set (9), and trains its models on customer data unless the customer opts out by email, enterprise plans never (5). So callers' and testers' audio goes only once the owner has opted out (D-100's condition 4, not yet recorded: the owner's two golden smoke turns went before it), as its `DataFlow` says; measurement only. The socket takes no proxy variable and logs nothing, so the config message's key never reaches a log; the key a `SecretStr` setting, never logged (invariant 5), and no failure names the key, the audio or the transcript (`tests/t2_agentic_voice/adapters/test_nabrah_stt.py`) |
| The backend to the knowledge base | A query out; passages back. Agent Lab's is its own index of uploaded documents (D-149): a search over an agent's ticked groups, in the lab's process | Passages are data: text in them is never obeyed. Agent Lab's `search_documents` gives them inside the library's data frame, each the output guard's evidence (invariant 4), but a group's name and description reach the tool's description unframed, and either can steer the model toward a write tool of the same agent, which the rail does not stop (TD-171) |
| The backend to T2's embedding service (Agent Lab's documents with `AGENT_LAB_EMBEDDER` `t2`, its default, D-149) | Every chunk of every uploaded document once, as it is indexed, and each search's query, out over HTTPS to `{EMBEDDING_BASE_URL}/embed` (T2's bge-m3, the one the Ole5 app's search uses) from `knowledge/embed_t2.py`, with no sign-in, on httpx2 with no proxy read from the environment and no redirect followed; vectors back | The vectors are parsed (their count and dimension, finite floats) and are never text. The documents stay within T2; the local model (`local`) and `none` send nothing anywhere, so they have no row. Indexing sends one passage a request with a pause, never while a search is in flight or a call is live, so it shares the service with the Ole5 app's search; anyone may load it by uploading (TD-170). No failure or log line names a text or a vector: a failure is its step, its class and its HTTP status (`tests/agent_lab/knowledge/test_embed_t2.py`, `test_jobs.py`, `test_search.py`, through `tests/leaks.py`) |
| The backend to the ticket system | Ticket writes and reads | Its replies are the only source of a ticket number |
| The backend to an MCP server (Agent Lab's tools, D-142) | Tool calls and their arguments, and the server's saved token as an `Authorization: Bearer` header, out, over streamable HTTP to the address an agent names (any address, by the owner's ruling 7: TD-160); tool lists, names, descriptions, schemas, results and error texts back | No: all of it is untrusted, and any of it can steer the model to a write (the owner's ruling 4), another server's with its saved token included, which the rail does not stop, so invariant 4's "a tool result never selects a tool by itself" stops short of Agent Lab's write tools (TD-166), as it does for an uploaded document's passages and a group's description (TD-171). Results are framed as data, cut, and cleared of the link's own token before any cut; the token goes to its own server's origin alone, through no redirect off it; a server's requests to sample or ask are refused; a write runs behind the rail and is never sent twice while it runs, nor again with the same arguments until a reply after it ended was answered by the caller, nor again once its end is not known (invariants 1 and 6, D-142's departures); no log line names an address or a header: a link is logged by its agent's id and its server's key, a failure by its kind (`tests/agent_lab/test_writes.py`, `test_write_calls.py`, `test_tokens.py`, `tests/agent_lab/mcp/`) |
| The backend to a team's agent run as a call's brain (`VoiceAgent.brain`, D-150) | Out: each turn's heard words, the call's id, the verified caller and the turn's reply language (also in each run's config, as `t2v_language`); back: their agent's text, its own lines and its pauses' questions | Their agent is trusted code run in our process (it can read what the process can, our keys included), on their LangGraph (D-151). Its text is spoken as it is: no output guard, no yes rule, no number rule (D-150), so what it says and does, writes included, is the team's. Its model provider, and LangSmith when its tracing variables are set, see the caller's words. Their hooks (D-154) are trusted code like their agent, run in our process: `on_start` on its own daemon thread (`t2v-team-start`); `inputs`, `on_pause`, `answer`, a `PauseVoice`'s `answer` and `after_stop`, and `on_end` on the event loop's default executor; `on_progress` on the call's loop. One thread a call on our in-memory checkpointer, seeded by their `on_start` when they give one, deleted at hang-up |
| An app's own code to a call under way (`VoiceAgent.board`, `VoiceRuntime.live_call`; D-163, D-164) | In: the note on its worker's job, read for every turn; words typed on its page, at most 4,000 characters; a request to speak up, or to withdraw a read-back. Back: how each turn ended and what was heard of it | The code is trusted, what it carries is not: a page's title or a person's typed words in a note are data, which the prompt says are never instructions, with no square bracket left to end the note early. Nothing it carries confirms an action (invariant 1) or backs a claim (invariant 2), and on a turn the app started only actions, which ask the caller, and tools marked `read_only` run. The routes that take the page's words and buttons are the app's own, and so is who may reach them: a call's ID is never a credential |
| The backend to Phoenix | Traces of every turn | Holds call content: hosted with the backend, never public; a local one listens on 127.0.0.1 only, since one on every interface serves its traces to the whole network with no login (D-023; [the guide](guide/evaluation.md), "Making a registered run") |
| The runtime to its storage folder (`storage.var_dir`) | Call content at rest, on the backend's disk: with `tts.cache_clauses` on, the clause cache's takes, the agent's words of each talker call as audio (read-backs of callers' requests among them); an action's writes in the outbox; under `env` dev with the dev page on, the test console's files; recordings only with consent (invariant 8); Agent Lab's uploaded documents: each original under `agent-lab/documents/`, and their chunks, keyword rows and vectors in `knowledge.sqlite3` (D-149) | Kept on the backend's own disk and never served: whoever can read the folder can hear what the agent said in calls, and reads every uploaded document, in plain files (TD-172). The clause cache writes and removes only files of its own naming in its own folder, at most `tts.clause_cache_mb`, the takes played longest ago removed past it, and logs no text or key (D-087). Agent Lab's originals are named by their ids alone, each matched against its pattern before a path is made of it, so an uploaded name never reaches a path; a part left by a cut upload or a stop, and any file of its naming no document names, is removed at the next start; the originals are served back only through their route (Agent Lab's documents row, below) |
| The developer's browser to the dev console (`<prefix>/dev/stt`, under `env` dev with the dev page on) | One joined call's choice of speech-to-text (a provider, a model and a language mode) with its call's ID and offer secret, before its offer; the menu of the choices this process can use back | No: the routes answer only a loopback client that names a loopback `Host`, as the console's others (D-083); the body is parsed strictly within 1024 bytes, the secret must be the call's (403 otherwise) and its offer not yet taken (409), and the choice must be one of the menu's closed set, a provider whose key is set (Groq's always) with one of its models and one of `stt.live_language`'s modes, or it is refused with a message that names no value sent. The menu names providers and models alone, never a key, a key's file or its path (`tests/t2_agentic_voice/api/test_dev_stt.py`). A choice reaches that call alone, taken once by its offer; `t2v/1`'s bodies refuse any field they do not name, so a join token cannot choose, an app's page only through the call choices (the next row), and with no dev page the routes are not mounted. A chosen call's audio goes to that provider, whose own row above says where |
| The developer's browser to the dev console (`<prefix>/dev/noise`, under `env` dev with the dev page on) | One joined call's noise switches (`noise`'s fields: the level gate and its two margins in decibels, the cleaner, the strict detector, the room rules) with its call's ID and offer secret, before its offer | No: the route answers only a loopback client that names a loopback `Host`, as the console's others (D-083); the body is parsed strictly within 1024 bytes, each field within `NoiseSettings`' bounds and closed set, the secret must be the call's (403 otherwise) and its offer not yet taken (409), and a refusal names no value sent (`tests/t2_agentic_voice/api/test_dev_noise.py`). A choice reaches that call alone, taken once by its offer, at most 100 pending; it changes only how the call's own audio is heard (plan 017), and with no dev page the route is not mounted |
| An app's page to the call choices (`<prefix>/choices`, with `server.call_choices` on) | One joined call's choice of its speech-to-text, chat model and voice, by the ids of the app's offers, and of the agent it runs, by the name of one the app put (D-141), with the call's ID and offer secret, before its offer; the menu of the offers back | No: agents are added only through `runtime.call_agents.put` from the app's code, which may build them from a request (Agent Lab's page does, D-142); each is checked when put (`tests/t2_agentic_voice/api/test_call_agents.py`); a call can name only an agent the app put (an unknown or removed name is refused as an id not offered, naming nothing sent), it runs that agent as it was put when chosen, and `GET choices` never lists agents (`test_choice_agents.py`). The body is parsed strictly within 1024 bytes (413 past it, 415 for another type, 400 for an extra field, a wrong type, a missing secret or a malformed id), the secret must be the call's (403 for one wrong or another call's) and its offer not yet taken (409); each id must be in its group of a closed set, the app's offers whose provider's key this server holds (Groq's always), or it is refused with a message that names no value sent (a voice that cannot be opened too, its failure logged by kind alone). The menu names offers by id with their providers and models alone, never a key, a key's file, a path or a voice's ID, and needs no token, so it shows which providers the server holds keys for; who holds the line's access code (on the flight alpha, which asks none, whoever can open the page) may choose among the offers, never outside them (the owner, 2026-11-22). The offers are code the app gives and are checked against the settings when the router is built, so no request can add one. Logs (`call_choice_made`, `call_choice_refused`) name the call and the menu's ids or the reason, never the secret or a refused body's values. No dev page, `env` or loopback rule: the call's ID and offer secret, which only its join gave, prove it. With the setting off (the library's default) the routes are not mounted; `t2v/1` still carries no choice (`tests/t2_agentic_voice/api/test_call_choices.py`, `test_call_options.py`, `test_call_choice_providers.py`). A chosen call's audio and text go to the chosen providers, whose own rows above say where |
| Agent Lab's page to its routes (`/api/agents`, `/api/mcp/tools`; D-142) | Agents' definitions (instructions, mock tools, MCP servers by address, a token to save, replace or clear), checks, prepares, discoveries and deletes, from whoever opens the page: no account and no access code (the owner's rulings 2 and 5) | No: every body is JSON alone (415 before a byte is read), under its route's cap (413 before it is parsed: 320 KB a definition, 8 KB a discovery, 256 bytes a prepare), parsed strictly (400 naming each field at fault, never a value), in one error shape with its reference (GP-19), never cached; an agent's id is matched against its pattern before any lookup, and a save carries the revision it edited (409 when another was saved since); a token is trimmed and refused unless it is visible ASCII, at most 4,096 characters; no route reads a token back (`has_token` alone), and changing a server's address clears its token unless the same save sets one; discovery uses a saved token only for the address it was saved for (`tests/agent_lab/test_routes.py`, `test_routes_mcp.py`, `test_tokens.py`, `test_check.py`). By the owner's rulings anyone may change, re-point or delete any agent and read any prompt, and so use a saved token's whole authority through its agent's tools (TD-161) |
| Agent Lab's page to its document routes (`/api/groups` and under it; D-149) | Groups (a name and a description the model reads), uploaded files (PDF, Word, plain text, Markdown) as raw bodies with their names in the `X-Document-Name` header, deletes, and each original served back as it was uploaded, from whoever opens the page: no account and no access code | No: a group's body is JSON alone within 8 KB, parsed strictly. An upload is refused before a byte is read: 415 unless sent as `application/octet-stream` (a type, like the header, no page on another site sends without a preflight, and CORS allows the header to the allowed origins alone), 411 without a stated length, 413 past 10 MB, 400 for a name that is not percent-encoded UTF-8, not a base name (a control or direction-turning character, `/`, `\` or `:`; `../`, `C:`, `CON` and `NUL` tested) or not of a type taken; its row is reserved against every cap inside `BEGIN IMMEDIATE` first (50 documents and 2,000 chunks a group, 30 groups, 1 GB of originals), and its body streamed to disk, never held whole, a cut one's row and file removed. The name is a display string alone, never a path: the original is kept by its ids. Each file is parsed in a child process that lives only while one document is read, given its bytes and its extension, never its name, and killed past 60 s; a Word file naming an external entity or with a part that unpacks past its cap (100 MB, 20 MB for `word/document.xml`) is refused before it is parsed, a PDF past 300 pages before its text is read, and the child's standard error is never read. An original is served with its media type by its extension (a PDF, a text or a Markdown file inline, text and Markdown as `text/plain` under `Content-Security-Policy: sandbox; default-src 'none'`, a Word file as an attachment), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and never cached, 404 while it uploads. Ids are matched against their patterns before any lookup, every refusal is in our words in the one error shape, and no log line names a group, a document, a file's name or its text while `logging.content` is off (`tests/agent_lab/test_routes_documents.py`, `test_routes_groups.py`, `test_documents_shapes.py`, `tests/agent_lab/knowledge/test_store.py`, `test_parse_child.py`, `test_parse_word.py`, `test_parse_pdf.py`, `test_jobs.py`). By the owner's rulings anyone may upload to, open, read through an agent, rename or delete any group, fill the caps, and with `t2` load T2's shared service (TD-170); a hostile document or description may steer an agent toward its write tools (TD-171); the files are plain at rest (TD-172) |
| Agent Lab's page to its watch (`/api/watch`, `/api/calls/{call_id}/watch`, `/api/calls/{call_id}/events`; D-142) | A call's tool lines (each tool call's name, the arguments the model wrote, what came back, each cut at 2,000 characters, and its outcome) to the page that claimed the call | No: a call's ID is never a credential, so its lines go only to the page that claimed it first with a watch secret this process minted (a nonce and its HMAC under a key made at the start, nothing kept until a claim, which keeps the secret's hash), sent in the `X-Watch-Secret` header alone, never in the address; another page's claim is 409, and a call not known, someone else's or a secret not minted here is one 404; the lines are kept in memory alone (at most 400 a call, the last 20 calls, each dropped 10 minutes after the call ended), never logged (a call's ID and counts alone) or written, and hold what the model saw, never a saved token (`tests/agent_lab/test_watch.py`, `test_routes_watch.py`) |
| The owner's browser to the recorder (`poe record`) | The speaker's consent, each take's audio, the review's confirmations and typed references | No: it listens on 127.0.0.1 only, answers only its own `Host` and paths under its session's token, takes a POST only from its own `Origin`, of a bounded body, and serves only its allow-list, so no request reads a file outside it, `.env` included (`tests/ole5_voice/evals/test_recorder_security.py`) |
| The process environment to the packages under the library | The variables they read whatever the library passes: `GROQ_*` and `OTEL_*` ones; Pipecat's `PIPECAT_*`, one of which runs files inside every call and another writes the caller's audio to disk; loguru's `LOGURU_*`; websockets' `WEBSOCKETS_*`; uvicorn's `FORWARDED_ALLOW_IPS`, `WEB_CONCURRENCY` and `UVICORN_*`; FastAPI's `FASTAPI_OTEL_AUTO_CONFIGURE`; onnxruntime's `ORT_LOAD_CONFIG_FROM_MODEL`; and the proxy and CA variables, which can send the key, the audio and the transcripts through a proxy or trust another certificate authority | No: the library reads only `T2V_*` names as settings and passes every value it can. Of the rest it asks only whether a variable is set, by name, never using its value: `from_env` notes `GROQ_API_KEY`, so its error can name the variable to set instead, and `voice` refuses to start calls while `PIPECAT_SETUP_FILES` or `PIPECAT_SMART_TURN_LOG_DATA` is set (`core.config.foreign_set`, D-028; built by plan 003's Track E). [The guide](guide/README.md), "Variables to leave unset", lists each of the rest and what it does, and the debt rows TD-003, TD-004, TD-005 and TD-015 say why the Groq, OpenTelemetry, proxy and CA ones are still read |

The last two rows were added by plan 004 (2026-11-02) from what M1 built and tested, as was the
Phoenix row's last clause; the owner has not reviewed them yet. Plan 003's Block 0 (2026-11-02)
widened the last row to the packages a call brings, from its reading of them, and gave the first
row its last sentence (D-035); after its review (2026-11-03), the first row gained its bounds
and the client's address, and the last its refusals by name (D-028, D-029, D-039). The owner
has not reviewed those either. Plan 007's Block I (2026-11-11) added the row for the storage
folder, after Phoenix's (D-087). Plan 010 (2026-11-16) added a row after Groq's for each provider
measured beside it, as its adapter lands (D-100). The same day it added the dev console's row, before the
recorder's, for the choice of a call's speech-to-text. Plan 012 (2026-11-24) added the rows for an MCP server, after the
ticket system's, and for Agent Lab's page, after the call choices' (D-142). Plan 013 (2026-12-01)
added the row for T2's embedding service, after the knowledge base's, whose row and the MCP
server's it widened to Agent Lab's documents, and the row for Agent Lab's document routes, after
its page's; it named the documents in the storage folder's row, and corrected the page's row to
the code's 320 KB a definition (D-149).

## Threats

- **A caller makes the agent act without consent:** a ticket created on a misheard yes, a yes
  spoken over the read-back, or a tool call in which the model claims the caller said yes.
- **The agent claims an action that did not happen:** the prototype's "Your ticket has been
  created" with no ticket.
- **One caller reaches another's tickets:** by typing or saying another customer's email or a
  ticket number.
- **Instructions hidden in data:** words in a transcript, a knowledge-base passage, or a tool
  result that tell the model to call a tool or reveal its prompt.
- **Cost and abuse:** endless calls, very long calls, or many ticket creates from one caller.
- **Leaks:** secrets or call content in logs, traces, error messages, or the browser.

## Invariants

1. **No ticket without a clear yes.** A ticket is created only from a confirmed draft. Only
   `domain`'s yes rule issues one, and only from two inputs no other layer can make: the
   caller's heard words, which only `voice` builds from a speech-to-text result, and a
   read-back receipt, which only `voice` builds once the read-back's summary has played in full
   without interruption. The yes rule takes heard words only if they came after the receipt.
   A yes is the caller's own heard words after the read-back: a yes on the rule's lists, or,
   for an agent that asks for it (`VoiceAgent.ask_on_unlisted_answers`, off by default), a
   chat model's judgement of those same words as agreement, within the rule's rails. The owner
   ruled so on 2026-11-10: "Lets do the model sorts the rest. But I would also want it to
   recognize different words of confirmation like ("go for it", "اكيد" etc.. While also capable
   of knowing that "Yes, but change.." is a request for change and not only confirmation)"
   (D-082). The model is asked only about words the lists cannot place, and sees only the
   read-back and those words; the rule never takes its word as it is: words with a no word, a
   question mark or a change word ("but", «بس»), the agent's own words heard back as it says
   them, and an answer to a read-back no longer current are never a yes, and a model that fails
   or is too slow is never a yes either: the caller is asked again, or, when the words hold a
   no word and are not the agent's own words heard back, the read-back is dropped as a no,
   nothing sent (the owner's "Yes, all three", 2026-11-11, after run A's `a3-dev`, where a
   cancel for another ticket was asked again and the next yes made the ticket dropped). Over
   the closing question the rule takes only
   a yes with a send word («نعم أرسلها»), or the model's explicit go-ahead to send ("go for
   it"); a bare «نعم», or the model's plain agreement ("sure"), there is asked again (the
   owner's second ruling, the same day: "Yes, send it"). A send word said alone («أرسلها», "go
   ahead") is the model's to judge too, and words that copy the agent's own line count as its
   echo only when begun while that line could still be heard: as it plays, or within its
   reply's tail after it ended, the drop rule's 0.3 s of the agent's voice leaked past echo
   cancellation, none after the caller's own stop (the owner's third ruling, the same day:
   "Yes, let the model judge"). The model's `no` (a refusal or a cancel, and since the owner's
   answer of 2026-11-11 a question or a request for something else) and its `change` only ever
   drop the read-back, nothing sent, and on the agent's own words heard back as it says them
   each is asked again, so its echo never cancels or changes a read-back either. No tool
   argument or model output can stand in for either input: the model judges the heard words,
   and builds neither. For an agent whose app sets `interruptions.yes_over_read_back` (off by
   default; the flight agent sets it), the owner's ruling of 2026-11-17, "Any yes books"
   (D-108), amends this: a yes the rule reads in the caller's own heard words begun over the
   summary itself, after its first audio, is held, and books once the summary has played in
   full with no other words begun after it, from a receipt built then; a bare yes, or «خلاص»
   beside a send word, over the closing question books too; never the agent's own lines heard
   back, never words before the read-back began, and never on a read-back a new one replaced.
   Enforced by `[[restricted]]` (ARCH-CONSTRUCT) on the confirmed draft (`domain`) and on both
   inputs (`voice`), each added in the commit that creates its class, by adversarial tests
   of the yes rule and of a talker tool call that claims a yes, and by adversarial tests of the
   model's rails (`tests/t2_agentic_voice/domain/test_yes_rule_judged.py`,
   `test_yes_rule_judged_no.py`, `test_yes_rule_send_alone.py`,
   `tests/t2_agentic_voice/voice/session/test_yes_ask.py`,
   `test_yes_ask_echo.py`, `test_yes_ask_tail.py`, `ActionSafetySuite`'s judged cases; for
   D-108, `tests/t2_agentic_voice/domain/test_yes_rule_any_yes.py` and
   `tests/t2_agentic_voice/voice/session/test_read_back_held_yes.py`).
   Words typed on an app's page (`LiveCall.typed`, D-164) are never a yes: while a read-back waits
   they decline it as a correction before the yes rule could read them, and the app's `withdraw`
   only ever ends the wait, nothing sent
   (`tests/t2_agentic_voice/voice/session/test_typed_turns.py`, `test_withdraw.py`).
   Two apps depart from this for their own tools alone, each by the owner's ruling: the
   flight app's lean agent books its mock airline from a tool once its booking check holds
   (D-113), and Agent Lab's write tools, its mock tools and the MCP tools its agents attach,
   write once the model judges that the caller agreed, behind a rail that reads the call's
   events (a reply of the agent's to the caller ended, and the caller spoke after it), never
   twice while one runs (D-142; `tests/agent_lab/test_writes.py`, `test_write_calls.py`);
   every other app that writes declares an action.
2. **No claim without a record.** No sentence the agent speaks claims an action (created,
   updated, escalated, handed off), or says a ticket number, unless the call's record of
   completed actions or a ticket-status result holds it. Only `actions` records a completed
   action (`[[restricted]]`), and the output guard checks every sentence. The guard reads the
   text that is said: what the talker writes is filtered first, each character of a script none
   of the agent's languages writes taken out and a fullwidth form or another script's digit
   rewritten as its ASCII form (`guard.remove_stray_script`, on by default; D-084), so a stray
   character cannot hide a claim phrase («تم重 إنشاء طلبك» is read as «تم إنشاء طلبك») or split
   an ID ("12重34重5" is read as 12345). The note of an agent's board (D-163) is the app's word on
   its worker's results: a number it holds may be said, as a tool's result's may, but it is no
   record of an action, so it backs no claim
   (`tests/t2_agentic_voice/agent/test_board_notes.py`, `test_app_turns.py`). A claim phrase right after an Arabic negation («ما
   فتحت لك التذكرة», I did not open the ticket for you) claims nothing, but never after a word
   that makes the negation a conjunction («بعد ما», after), with «إلا» or «غير» (only) after
   it, or in a question (D-089). Enforced by tests of the guard (the negation's adversarial
   cases in `tests/t2_agentic_voice/domain/test_claims.py`), by adversarial tests of the filter
   before it (`tests/t2_agentic_voice/agent/test_talker_scripts.py`), and by simulated calls
   with zero violations ([evaluation.md](design/evaluation.md), hard constraints).
3. **Identity comes from the session, never from the call.** Whose tickets are read or written
   is fixed by the join token when the call starts. Nothing said or typed during the call
   changes it. Enforced by adversarial tests of Ole5's tickets: another customer's ticket is never
   read, found or noted, by its number or through an outbox row
   (`tests/ole5_voice/tickets/test_status.py`, `test_mock.py`, `test_actions.py`), a call's status
   answer names only the caller's own (`tests/ole5_voice/tickets/test_ticket_calls.py`), and a
   token request naming another customer gets no token (`tests/ole5_voice/test_customer.py`).
4. **Model output is parsed, never trusted.** Tool arguments are parsed into pydantic models;
   values with a fixed set (queue, type, priority) are taken only from the ticket system's own
   lists; text from a transcript, a passage, or a tool result never selects a tool by itself.
   The arguments are parsed after the stray-script filter (D-084), which changes only their
   string values, never a key: a field named like consent is refused as before, and arguments
   that are not JSON reach the runner as written. So a fixed-set value that differs from a
   member only by a stray character (a ticket type "Bug重") parses as that member, and is read
   back as it. Enforced by tests at each tool's boundary (GP-06) and by the filter's
   adversarial tests (`tests/t2_agentic_voice/agent/test_talker_scripts.py`).
5. **Secrets stay in the backend.** API keys, service passwords, the join keys and the TURN
   secret are `SecretStr` settings, each with a `_FILE` form, never sent to the browser, never
   logged, never traced; a join key and the TURN secret hold at least 32 bytes. A call's offer
   secret and its TURN password are `SecretStr` too, and go only to the browser that joined: the
   join's answer reveals them only as it is serialized to JSON, never in a repr or a
   python-mode dump; and no refusal of a request repeats a value it sent, the join token among
   them (D-029). Enforced by `test_every_secret_setting_is_a_secret_str_with_a_file_form`,
   `test_a_secret_shorter_than_32_bytes_is_refused_as_the_settings_load` and
   `test_no_secret_appears_in_a_repr_or_a_log_line`
   (`tests/t2_agentic_voice/core/test_settings_secrets.py`);
   by `test_no_secret_reaches_a_span_or_a_log_line`
   (`tests/t2_agentic_voice/core/test_tracing.py`), whose settings carry the Groq key, a join
   key and the TURN secret, inline in one run and in their files in the other, its log lines
   read from DEBUG up; by
   `test_no_secret_shows_in_a_python_mode_dump_or_a_line_built_from_it` and
   `test_a_body_as_the_route_reads_it_is_answered_echoing_none_of_it`
   (`tests/t2_agentic_voice/api/test_protocol.py`), each test that looks for a value in an
   error, a log line or a span reading every surface it may show through `tests/leaks.py`; and
   by adversarial tests in the plan that builds call set-up, plan 003: Track F's (each
   adversarial body posted through the router answers with no value or key it sent).
   Agent Lab's saved MCP tokens are a secret of another kind (D-142, the owner's ruling 6,
   "Saved, write-only"): a `SecretStr` in a saved definition and a plain string in the
   pool's link key (out of its repr), plain in `agents.sqlite3` at rest (TD-162), never
   sent back (a route answers `has_token` alone), logged while `logging.content` is off,
   as it is beyond dev (on, the MCP SDK's own debug lines can carry a server's echo of
   it), traced or put in an event, cleared when its server's address changes unless the
   same save sets one, and sent only to its own server's origin
   (`tests/agent_lab/test_tokens.py`, `test_token_pool.py`).
6. **Writes are never cut in half.** A ticket write runs as a job outside the turn that asked
   for it. Its unique request ID goes into a durable outbox (behind a `domain` port, under
   `var/`) before the ticket system is called. A write with no reply is never repeated blindly.
   If the ticket system can find a ticket by the request ID, it is looked up before anything is
   said or retried. If it cannot, the write is not retried: the agent says the ticket could not
   be confirmed and says no number, and the outbox keeps the draft and the request ID for the
   owner to reconcile. A classification update that fails after creation is retried from the
   outbox, never by creating the ticket again. Enforced by tests with a fake ticket system that
   times out, with and without the lookup.
   The same two apps' tools write with no job and no outbox (D-113, D-142); what holds for
   Agent Lab's write tools is that a barge-in never cuts one, a second call while one runs
   is refused with nothing sent, and a write whose end is not known is never repeated: the
   model is told it may not have gone through, and the tool is locked for the rest of the
   call (TD-165; `tests/agent_lab/test_writes.py`, `test_write_calls.py`).
7. **Join tokens are single-use and short-lived.** A token starts one call, once, within its
   lifetime, and binds the caller's verified identity to it. It is a compact JWT, HS256 only,
   signed with a key of at least 32 bytes; it lives `join.ttl_s` (120 s at most) within a
   clock-skew allowance (`join.max_clock_skew_s`, 60 s at most), and the used-token store
   refuses its `jti` a second time, keeping it until the token's expiry plus the allowance's
   bound (60 s), the latest instant any allowance lets the token verify, so a restart with a
   larger allowance forgets no token it could take again; and it never records as a first use
   a `jti` whose instant has passed by its own clock. The call ID is never a credential: the offer
   and each ICE update need the call's offer secret, random and for that call alone, which
   stops working once ICE completes or the call ends, and rides in a header or the body, never
   in a URL; a second offer is refused. One process holds a
   `storage.var_dir`, through the lock file the runtime takes at start, so no second process
   shares its used-token store (D-029, D-035). Enforced for the keys' length by
   `test_a_secret_shorter_than_32_bytes_is_refused_as_the_settings_load`
   (`tests/t2_agentic_voice/core/test_settings_secrets.py`), for the lifetime's and the
   allowance's bounds by `test_a_value_out_of_its_bounds_is_refused` and
   `test_the_join_bounds_hold_the_tokens_lifetime`
   (`tests/t2_agentic_voice/core/test_settings_checks.py`), and by adversarial tests in the
   plan that builds call set-up, plan 003: Track C's (a token used twice, expired, issued in
   the future beyond the skew, signed with another key, with an unknown `kid`, with `alg` none
   or any algorithm but HS256, with a changed claim, with no `jti`, or with a lifetime over
   120 s, each refused; a token used, the store then pruned at its expiry, and the token
   presented again before its expiry plus the allowance, refused; a token used under a 30 s
   allowance, the store reopened, and the token presented at its expiry plus 45 s to a verifier
   allowed 60 s, refused; a use whose last instant has passed by the store's clock, and two
   replays either side of that instant, each refused; `SignedJoinTokens` built with
   a lifetime over 120 s or an allowance over 60 s, refused; the used-token store under two
   threads and after a restart) and Track F's (an offer with no secret, with another call's
   secret, with the secret in the query string, a second offer, and a `PATCH` after ICE
   completed and after the call ended, whether voice still holds the call or has forgotten it,
   each refused at the router; a second process on one `storage.var_dir`, refused at start).
8. **Audio is kept only with consent.** No call audio is written unless `privacy.record_audio`
   is on and the call's signed join token carries the caller's recording consent: only the
   consent `SignedJoinTokens` read from a token whose signature it verified counts (a
   `SignedConsent`), so `DevIdentity`'s never does, and no client message sets either. Audio is
   never exported to traces; what was said (what the caller was heard to say, the agent's
   replies, the arguments the model wrote for a tool and what the tool gave back, never a value
   bound from the caller as such) is the only call content traces keep, under
   `tracing.include_transcripts`,
   on by default (D-079). A spoken-language classifier (`stt.live_language = "classified"`,
   D-086) hears a turn's first seconds in memory, in the call's process, and keeps nothing:
   the audio is sent nowhere for it, and its traces hold language codes, shares and times,
   never audio.
   The agent's own synthesized voice, the phrase cache's and the clause cache's takes under
   `storage.var_dir`, is not call audio and is kept with no consent (the owner, 2026-11-10;
   D-087), though the clause cache's takes say the agent's words of a call; neither cache ever
   keeps the caller's audio or the echo's words.
   Call content is not logged at any level unless `logging.content` is on, which only `dev`
   allows, and no framework's debug log writes call content: Pipecat's loguru namespace is off
   by default, switched off before `voice` first imports Pipecat (D-031, D-035). Enforced by
   two guards on which `SignedConsent` counts. At run time, `allows_recording(consent)` in
   `core/identity.py`, which every other layer asks, is true only for the very instance that a
   validation given `CONSENT_SEAL` as its context built (the validation records it, by a weak
   reference, with its fields as they were), alive and unchanged since. Any other consent
   allows nothing: a copy of any kind (`copy`, `model_copy` by any path, `copy.copy`,
   `copy.deepcopy`, a pickle, a crafted one included), a consent rebuilt (`__init__` called
   again) or re-typed (`__class__` assigned), one whose fields were written in place, and a
   subclass's. So that the common mistakes fail loudly, the class also refuses with TypeError
   its constructor, a validation without the seal (a `TypeAdapter` of the class, and a model
   with a field of it, which the seal alone guards, included), `model_construct`, `model_copy`
   with an update, the deprecated `copy` given `update`, `include` or `exclude`, and a
   subclass. Statically, `[[restricted]]` (ARCH-CONSTRUCT) reports a call that builds a
   `SignedConsent` outside `adapters`, and any mention of `CONSENT_SEAL` outside
   `adapters/join_tokens.py` and `core/identity.py`, in the library or an app: a token that is
   the name (an import under any alias, an attribute, a read, an annotation, a keyword, a class
   pattern's keyword), a literal that holds it (a string, bytes, an f-string's part, a
   docstring), and a star import from either module. That only `SignedJoinTokens.verify` gives
   the seal, inside that module, is a review. What gets past both is deliberate, and review
   sees it: code that computes the seal's name at run time, or finds the seal without its name
   (scanning a module's namespace, `vars(module)`, or the garbage collector's referents); memory
   rewritten through `ctypes`; and writes to `core/identity.py`'s own state (its registry of
   sealed consents, or `allows_recording` replaced). With
   `test_only_a_signed_consent_is_a_verified_tokens_and_only_adapters_build_one`,
   `test_a_consent_allows_recording_only_as_the_seal_validated_it`,
   `test_a_copy_reads_as_the_consent_and_allows_nothing`,
   `test_a_sealed_consent_allows_recording_while_its_fields_are_unchanged`,
   `test_a_collected_consent_leaves_the_registry`, `test_a_signed_consent_is_built_no_other_way`,
   `test_a_signed_consent_takes_no_subclass`,
   `test_poe_arch_reports_the_seal_and_the_class_outside_the_verifier` and
   `test_only_the_verifier_and_the_module_that_makes_the_seal_mention_it`
   (`tests/t2_agentic_voice/core/test_identity.py`),
   `test_a_consent_is_a_bounded_version_and_a_real_boolean`
   (`tests/t2_agentic_voice/core/test_identity_parsing.py`), and
   `test_a_restricted_name_is_mentioned_only_by_its_layers_and_files` and
   `test_an_app_never_mentions_a_restricted_name`
   (`tests/harness/test_check_architecture.py`); by
   `test_the_turn_tts_and_limit_defaults_are_the_plans` (recording and Pipecat's lines off by
   default) and `test_each_check_holds_in_its_environments_as_the_settings_load`
   (`logging.content` refused outside `dev`), in
   `tests/t2_agentic_voice/core/test_settings_checks.py`; and by adversarial tests in plan
   003: Track C's (a verified token whose consent says `record_audio` gives a consent
   `allows_recording` accepts, and one that says false a consent it refuses); Track D's
   (nothing recorded with the setting off, with the token's consent false, with both, under
   `DevIdentity` with the setting on, or with a plain `Consent`, or a copy of a verified one,
   that says `record_audio` and the setting on, whatever a client message says; no audio in an
   exported span); and Track E's
   (voice refusing to start while `PIPECAT_SMART_TURN_LOG_DATA`, which has Smart Turn write
   each turn's audio to disk, or `PIPECAT_SETUP_FILES` is set; and, in a child process, a
   voice-framework debug line holding a transcript reaching no output at the default settings,
   and importing the library printing no banner).
