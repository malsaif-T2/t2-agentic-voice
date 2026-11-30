# Hosting Agent Lab openly

What the hosting step needs to serve Agent Lab to anyone with its address: the page and its
calls, no access code, no daily limit, and every visitor able to edit every agent, as the owner
ruled on 2026-11-23 (D-142). The hosting is its own plan, for when the company server is
available; plan 012 leaves the lab so that plan only configures it. Nothing is deployed: the lab
runs on this laptop, on 127.0.0.1 alone. The flight assistant's
[HOSTING.md](../flight-voice-agent/HOSTING.md) has the same shape, and this file points to it
where the two are the same; [serving.md](../../docs/guide/serving.md) says how the library serves
calls in general.

## Before a public link

The owner's rulings make the lab open by design. Each opening is a debt row with its proposed fix,
and the hosting plan settles them before the address is given to anyone (plan 012's open
question 10):

- **Any MCP address (TD-160).** The server calls whatever `http` or `https` address a page gives,
  so a visitor can make it reach the server itself (the test console's and the flight app's
  loopback-only routes, other local services), the company's private network, or a cloud's
  metadata at 169.254.169.254. The fix: each connection's address resolved and pinned, public
  addresses only plus an allowlist in a setting for the company's own servers, checked again at
  each reconnect.
- **Open, and everyone edits (TD-161).** With no access code and no daily limit, any visitor
  spends the keys below; anyone may fill the 100 agents, change, re-point or delete any agent with
  no way back (only the latest revision is kept), and use a saved token's whole authority through
  its agent's tools. The fix: limits per address on calls and saves, a daily spend cap, the
  library's access code as an option, and earlier revisions kept with a restore.
- **Tokens in plain text at rest (TD-162).** A saved MCP token is never shown, logged, traced or
  put in front of the model, but `agents.sqlite3` holds it as written, so whoever reads the folder
  or its backups reads every token. The fix: tokens encrypted with a key from a secret setting, or
  the system's keyring.
- **The owner's agents, and their Google.** The owner's 16 saved agents are in
  [saved-agents/](saved-agents/), each as the page's Export writes it, with no token (the owner,
  2026-11-29: "push everything excepts the private tokens, I will set them up on the host agent
  lab page once it is up"). On the host they are imported (the page's Import, or each file posted
  to `/api/agents`), and the owner enters each MCP server's token on the page: Zapier's for
  "Google Mail and Calendar" and "Web-Search Agent", Tavily's for "Web-Search Agent". The server
  starts from an empty folder, never a copy of this laptop's `agent-lab` folder, whose
  `agents.sqlite3` holds the tokens (TD-162). Zapier's token reaches the owner's personal Google:
  it finds, reads, drafts and sends mail and finds and adds calendar events (plan 012's Block 6,
  no lab code). On an open lab every visitor could call that agent and use those tools with the
  owner's token, so it is entered only once the hosting plan settles who may call it. Every
  user's own Google waits for that plan too (accounts, each user's tokens, and a provider for
  them). "Notes helper" names the demo server on 127.0.0.1:7864, which a host does not run.
- **Saad's searches.** With `FLIGHT_VOICE_SERPAPI_KEY` on the server, each flight search a
  visitor asks for spends one on the SerpApi key, and the lab has no daily cap where the flight
  line mints at most 200 join tokens a day (D-146's known differences).
  `AGENT_LAB_FLIGHT_AGENT=false` leaves Saad out; with no key he answers from the flight app's
  recorded flights.

## What the open lab accepts

The owner's rulings of 2026-11-23 (plan 012, "The owner's decisions"; D-142), recorded as they
are and not hardened past them:

- **"no access code needed. and without daily limits."** The token route is the library's, open
  and keeping no daily count (`AccessCodeGuard(tokens_per_day=None)`, D-141); each token names a
  new caller of its own, which nothing said in a call changes.
- **"Everyone edits all."** One shared playground with no accounts: anyone reads any prompt and
  changes, re-points or deletes any agent, and sees every agent's MCP addresses. Kept: a save
  carries the revision it edited, and a stale one is refused with 409, so no save is lost unseen.
- **"Saved, write-only."** A token is never returned by any route, and changing a server's
  address clears it; but anyone may attach any tool that server lists (discovery reuses the saved
  token for that address), mark it a read and call it by voice.
- **"Writes, model judges yes."** A tool marked "changes things" runs once the model judges that
  the caller agreed, behind the rail (a reply of the agent's ended and the caller spoke after it):
  a departure from invariants 1 and 6 of [SECURITY.md](../../docs/SECURITY.md) for the lab's
  tools alone. A server's result or a mock tool's reply can steer the model to a write (TD-166).
- **"Any address now."** TD-160 above. Only `http` and `https` addresses are taken, and no local
  command ("MCP servers by URL, Mock tools").
- Agents that share an MCP address and token share that server's one MCP session, a stateful
  server's state included.

## What the server needs

- **A server with a public address** and a DNS name for it, with the process on the host itself,
  not behind a container's NAT, as for the flight host (a call's audio is WebRTC).
- **HTTPS in front of it.** A browser gives a page the microphone only on `https://` (or on
  `localhost`). The page asks for it with `Permissions-Policy: microphone=(self)` (the library's
  `page_headers`, in `agent_lab/server.py`), which every proxy and load balancer in front must
  pass unchanged ("Behind the company's proxy").
- **A TURN server** for callers behind NAT ("TURN").
- **Python 3.12 and [uv](https://docs.astral.sh/uv/).** `uv sync --all-packages` installs the lab
  with the library and the flight app, which the lab imports for Saad alone (D-146).
- **Outbound HTTPS** to Groq and ElevenLabs; with their keys, to OpenAI, Telnyx and SerpApi; to
  every MCP server an agent names (Zapier's, a team's own), which TD-160's guard limits once
  built; and with `AGENT_LAB_EMBEDDER=t2`, to T2's embedding service on ds.t2.sa ("The documents'
  embedder").
- **A disk that persists** for `<storage.var_dir>/agent-lab` ("What is kept"), and with
  `AGENT_LAB_EMBEDDER=local` the model's two files in it ("The local model's folder").

## Settings

The lab reads its settings from the environment and from the `.env` file `poe lab` names, the
environment winning (`agent_lab/settings.py`); [.env.example](../../.env.example) lists them all.
The library refuses to start, naming the setting, when one of the first four is wrong (D-028;
`core/settings/loading.py` for the three staging and prod refuse):

| Setting | For the open lab |
| --- | --- |
| `T2V_ENV` | `staging` or `prod`, never `dev`: off dev the test console is not mounted, `DevIdentity` is refused, and the page offers no demo MCP server (`agent_lab/server.py`). Required, with no default (D-028); `test` is refused for serving |
| `T2V_SERVER__DEV_PAGE` | `false`: refused while on off dev. The lab turns it on under dev alone (`voice_profile.py`), so only a `.env` that sets it needs it changed |
| `T2V_LOGGING__CONTENT` | `false`: refused while on off dev, since those lines name MCP addresses and may hold a server's echo of its token (D-142) |
| `T2V_LOGGING__LEVEL` | `INFO` (the default) or above: staging and prod refuse `DEBUG` |
| `T2V_JOIN__KEYS`, `T2V_JOIN__CURRENT_KID` | a new signing key for the server, e.g. `{"k1": "<40+ random bytes>"}` and `k1`. The lab refuses to start without `CURRENT_KID`, since its token route signs every join token with that key (`agent_lab/settings.py`), and a key under 32 bytes stops the start |
| `T2V_SERVER__PUBLIC_URL` | the published address, as the flight host sets it; no route of the lab or the library reads it today (it is checked as the settings load) |
| `T2V_SERVER__ALLOWED_ORIGINS` | the published origin, scheme, host and port only, e.g. `["https://lab.example.com"]`: the lab's CORS answers these alone. The page calls its own origin, so this matters only to a page on another origin |
| `T2V_SERVER__FORWARDED_ALLOW_IPS` | the proxy's address, e.g. `["127.0.0.1"]`: uvicorn trusts `X-Forwarded-For` from these alone, none by default, so a limit per address (TD-161) would see each caller's own |
| `T2V_SERVER__ICE_SERVERS`, `T2V_SERVER__TURN_SECRET` | the TURN server's URLs and its shared secret ("TURN") |
| `T2V_STORAGE__VAR_DIR` | a folder on a disk that persists (default `var/` in the checkout); the lab keeps its files in `agent-lab/` under it, apart from the flight line's `flight/` |
| `AGENT_LAB_MAX_AGENTS` | the most agents saved at once, 100 by default |
| `AGENT_LAB_FLIGHT_AGENT` | `true` by default, Saad built in; `false` leaves him out |
| `AGENT_LAB_EMBEDDER` | `t2` by default, the search dense on it; `local`, or `none` for keywords alone ("The documents' embedder") |
| `EMBEDDING_BASE_URL` | for `t2`, T2's service's base: `https://ds.t2.sa/text_embed/v1` |

Leave the rest unset: the lab sets the voice profile the flight line proved on every setting the
environment does not set, the menus (`server.call_choices`) included (`voice_profile.py`).

**The keys**, given to the server's manager the company's way for secrets and written into the
server's own `.env` (never committed); each may be a new key made for the server, so the laptop's
stay the laptop's:

| Variable | What it serves | Without it |
| --- | --- | --- |
| `T2V_GROQ__API_KEY` | the model (gpt-oss-120b), Whisper, the Orpheus voices (the lab's own voice) and the library's short checks, which stay on Groq whatever model a call picks | the start stops, naming it |
| `T2V_ELEVENLABS__API_KEY` | Scribe, the library's default speech-to-text (`T2V_STT__PROVIDER`), and the two ElevenLabs voices | the start stops while speech-to-text is Scribe; with `T2V_STT__PROVIDER=groq` calls hear on Whisper and no ElevenLabs offer is listed |
| `T2V_OPENAI__API_KEY` | GPT-5.5, GPT-6 Luna and GPT-5.4 mini in the Think menu | not listed |
| `T2V_TELNYX__API_KEY` | the Bayan voices (Jasem and Reem, Amir and Salwa in MSA, Michael in English) and Huda | not listed |
| `FLIGHT_VOICE_SERPAPI_KEY` | Saad's live flights, one search spent a day searched | Saad on the flight app's recorded answers for 18 November 2026, offline |

Each `T2V_` key may be given as its `_FILE` form instead. A menu lists an offer only when the
server holds its provider's key, and never shows a key (`agent_lab/choices.py`, D-140). OpenAI's
credit was spent on 2026-11-22; a server that holds that key with no credit lists its models, and
they answer every turn with the error notice (plan 012).

## Behind the company's proxy

The owner's friend's repository (Voice Agent Interface) wrote down what publishing on the company
server taught it, in its `deploy/nginx/voice-agent-interface.conf`; plan 012 takes these as facts
("What we take from the friend's repository", Hosting), never their publication with no
password:

1. **The load balancer's microphone policy.** The load balancer in front of ds.t2.sa replaced
   `Permissions-Policy` with `microphone=()` on 2026-10-15, so the browser refuses the page's
   microphone and every call breaks there, whatever the app sends, until it is changed at the load
   balancer too. The hosting plan asks for the lab's `microphone=(self)` to pass unchanged, and
   checks it from a browser outside the company network.
2. **A sub-path.** Their app is published under a sub-path beside other apps, the prefix stripped
   by the proxy and sent as `X-Forwarded-Prefix`. Every URL the lab's two pages use is relative:
   `fetch("api/...")`, the library's client at `./voice/client/1/t2v-client.js` with its base
   `voice`, the talk page at `talk?agent=<id>` and its link back at `./`. So the lab serves under
   any prefix, and its server reads no prefix header: with the prefix stripped, it serves as at
   `/`. `tests/agent_lab/test_page_files.py` reads the page files and holds every URL in them
   relative (`test_every_url_the_scripts_use_is_relative`, and the talk page's test beside it).
   The page needs its final slash: at `/agent-lab` without it, the relative URLs resolve against
   `/` and miss the lab, so the proxy redirects to `/agent-lab/`.
3. **Relative redirects.** Behind a load balancer that ends TLS the proxy sees plain HTTP, so a
   redirect written whole sends the browser to `http://`; it is written relative.
4. **No buffering, a long read timeout.** `proxy_buffering off`, and a read timeout above the
   longest request the lab holds open: the watch's poll of a call's tool lines, held up to 20 s
   (`watch_routes.py`'s `HOLD_S`); a prepare, answered within 20 s (`routes.py`'s
   `PREPARE_ANSWER_S`); and a call's choice, which waits for its voice's first opening on a new
   server (8 to 46 s, measured on 2026-11-22, once a voice) and then up to 30 s for an agent's
   phrases on it (the library's `PREPARE_WAIT_S`).
5. **The published origin** in `T2V_SERVER__ALLOWED_ORIGINS`.

A call needs no WebSocket: its set-up is HTTP, then its audio and messages go over WebRTC
(serving.md, "The protocol `t2v/1`"). The page cannot be shown in another page's frame
(`frame-ancestors 'none'`). The largest body the lab takes is an agent's definition, 320 KB
(`routes.py`), under nginx's default `client_max_body_size` of 1 MB. As a commented shape for the
hosting plan, never run, its names and numbers examples:

```nginx
# Agent Lab under /agent-lab/ beside other apps, behind a load balancer that ends TLS.
absolute_redirect off;                        # 3: nginx's own redirects relative

location = /agent-lab {
    return 301 /agent-lab/;                   # 2: the page's URLs need its final slash
}

location /agent-lab/ {
    proxy_pass http://127.0.0.1:7863/;        # 2: the trailing slash strips /agent-lab
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Prefix /agent-lab;   # as theirs; the lab reads none
    proxy_buffering off;                      # 4
    proxy_read_timeout 90s;                   # 4: above the longest held request
    # 1: the page's own Permissions-Policy, microphone=(self), passes as nginx gets it;
    # nothing here or at the load balancer may replace it.
}
```

## TURN

As for the flight host: the flight [HOSTING.md](../flight-voice-agent/HOSTING.md)'s "TURN
(coturn)" has the coturn file, the ports to open (UDP and TCP 3478, TCP 5349, UDP 49152-65535)
and the test with Trickle ICE. The lab takes the same two settings, `T2V_SERVER__ICE_SERVERS` and
`T2V_SERVER__TURN_SECRET` (at least 32 bytes), and its page gets each call's TURN user name and
password from `/voice/join`, valid for `T2V_SERVER__TURN_TTL_S` (an hour by default; D-128).
The flight file's coturn checks every credential against its one `static-auth-secret`, so one
coturn serves the flight line and the lab when both servers are given that secret. Without TURN
a call needs a direct UDP path between the browser and the server, which a strict NAT, or an
office network that lets only web traffic out, does not give.

## One process, one folder

As it starts, the runtime takes the operating system's lock on
`<storage.var_dir>/agent-lab/runtime.lock` (`api/lockfile.py`, D-029), so one process serves the
folder: a second process on it stops at its start with a FIX line, and uvicorn runs one worker
(`agent_lab/server.py`). Every call, and the watch's tool lines, live in that process's memory
(`watch.py`), so a restart ends every call in progress. The flight line, in `flight/` under the
same `T2V_STORAGE__VAR_DIR`, runs beside it. A store saved by a newer Agent Lab stops an older
one's start with its FIX, the file untouched (`store.py`). The lab needs no nightly restart: each
agent's calendar is written on Riyadh's day at its first request (`dated.py`, D-135).

## The documents' embedder

Plan 013 gives the lab knowledge bases from uploaded documents (D-149): an agent searches the
groups ticked for it by an embedding, dense, and on keywords alone when the query's embedding is
late (past 1 s) or fails, the arm plan 013's measurement kept (D-T2, on T2's service, by the
owner's ruling of 2026-11-30). `AGENT_LAB_EMBEDDER` picks the embedding: `t2`, T2's bge-m3
service, the default; `local`, multilingual-e5-small in the lab's own process, which sends
nothing anywhere; or `none`, the search on keywords alone. A change of the setting indexes every
document again from its kept original. Until plan 013 routes the search, the lab uses neither
setting, but it checks both at its start: an embedder not listed, or a base that is not an
`https://` address with a host, stops the start, naming the setting and never its value.

- **With `t2`:** `EMBEDDING_BASE_URL`, the service's base over HTTPS (the owner's,
  `https://ds.t2.sa/text_embed/v1`), and outbound HTTPS to ds.t2.sa. The lab posts to
  `{EMBEDDING_BASE_URL}/embed` with no sign-in, as the Ole5 app does: every chunk of every
  uploaded document once, as it is indexed, and each query as it is searched, so the documents'
  text goes to T2's service, within T2. Indexing sends one passage a request with a 0.25 s pause
  between, so that it shares the service with the Ole5 app's live search. Unset, `t2` is not
  offered and the search runs on keywords alone.
- **With `local`:** the model's two files on the server's disk and the memory they add to the
  lab's process ("The local model's folder").

## The local model's folder

With `AGENT_LAB_EMBEDDER=local` the lab reads two files, and nothing else, from
`<storage.var_dir>/agent-lab/models/multilingual-e5-small/` (by default the checkout's
`var/agent-lab/models/multilingual-e5-small/`, ignored by git with `var/`): `model.onnx`,
470,217,848 bytes (448.4 MB), and `sentencepiece.bpe.model`, 5,069,051 bytes (4.8 MB). Their
SHA-256, as `sha256sum` prints them (saved as a file in the folder, `sha256sum -c` checks both):

```text
66219065728d57a857f015a803d0df3ff2f0082110f5f25fafeafe9abaa3d5f3  model.onnx
cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865  sentencepiece.bpe.model
```

`model.onnx` is multilingual-e5-small exported to ONNX with its mean pooling and L2
normalization inside the graph (inputs `input_ids` and `attention_mask`, output `embedding`, 384
dimensions), run by onnxruntime; `sentencepiece.bpe.model` is its tokenizer's model, from the
same HuggingFace snapshot, read by sentencepiece. The export's `tokenizer.json`,
`reference_texts.json` and `reference_vectors.npy` may sit beside them; the lab never reads them.
The repository holds neither file, and the lab never fetches one: it contacts no model hub.

**How they reach a host**, one of two ways:

1. **Copied from the lead's export**, the usual way: the two files from the main checkout's
   `var/agent-lab/models/multilingual-e5-small/` on the laptop they were exported on, or from
   wherever the team keeps them, into the server's folder, each checked against the hashes above
   before the lab starts (`sha256sum model.onnx sentencepiece.bpe.model`, or
   `Get-FileHash -Algorithm SHA256` on Windows).
2. **Exported again**, only when no copy is at hand, by the commands in plan 013's progress log
   (the local model's export, 2026-11-29), in a scratch virtual environment outside the
   workspace: torch is never installed in the lab's environment nor named in `uv.lock`
   (`harness.toml`'s torch rule). torch 2.15.0+cpu (`uv pip install --no-deps torch==2.15.0`,
   then its dependencies), transformers 5.20.1 and `tokenizers` 0.23.3, about 623 MB used for
   the export alone; the model from the HuggingFace snapshot
   `614241f622f53c4eeff9890bdc4f31cfecc418b3`; the export's script, `export_onnx.py eager patch`
   (torch's legacy exporter at opset 17 with dynamic axes, and a one-line patch so that it needs
   no `onnx` package), then `place_model.py <its output> <the snapshot> <the folder>`, and the
   snapshot's `sentencepiece.bpe.model` copied beside the model. The scripts are the lead's, not
   in the repository: they travel in the model's folder, under `export/` (`export_onnx.py` with
   its `common.py`, `place_model.py`, and `sp_parity.py`, which checks sentencepiece's token ids
   against `tokenizers`' and the vectors against torch's). A new export is used only when both
   its hashes match those above: the lab refuses any other, and a model of other hashes is a new
   model, measured again before it is kept.

**The memory it adds** to the lab's process, as plan 013's probe measured it on this laptop (an
i5-1135G7 at 0.6 to 2 GB free throughout, so its numbers are noisy): after the load about
0.97 GB committed (971 MB, psutil's `private`) and a 763 MB working set, with a peak working set
of 1.13 GB (1,126 MB) during the load, which can page on a host short of memory; and about
900 MB while indexing in batches of 4 with onnxruntime's arena on, from printed runs whose
measure was not recorded. Windows was trimming working sets then, so the working set understates
what the model holds. Plan 013 measures it again in the lab's own process (K3). At the lab's
start, off the loop, each file is hashed and the model loaded once; until it is loaded the
search answers on keywords alone.

**When a file is missing or its hash differs**, the lab refuses the local embedder and starts
all the same, the documents' search on keywords alone, as a flight setting that cannot load
never stops it: its log line says why and names this section, and the page says why. No document
is indexed again then; only a change of `AGENT_LAB_EMBEDDER` does. Put the two files in place,
checked against the hashes above, and start the lab again.

Backups may leave the folder out: its files come again from the export, checked by their hashes.

## What is kept

Under `<storage.var_dir>/agent-lab`:

- `agents.sqlite3`: every saved agent at its latest revision, and in a table of its own every MCP
  token in plain text (TD-162), the file made readable by its owner alone where the system allows
  (`store.py`). A delete is real.
- The runtime's own folder: the used join tokens; every agent's phrase files, never trimmed
  (TD-164); and the clause cache, the agents' spoken clauses as audio, at most 512 MB
  (`tts.clause_cache_mb`), so whoever reads it can hear what the agents said in calls
  (SECURITY.md's storage row).
- `models/multilingual-e5-small/`, with `AGENT_LAB_EMBEDDER=local`: the local model's two files
  ("The local model's folder"), which backups may leave out.

No call audio is recorded (the page's join tokens ask for none, `web/ready.js`, and
`privacy.record_audio` is off by default: invariant 8), and there is no call log (plan 012's
future improvement 3). When `T2V_TRACING__ENDPOINT` names a collector, its traces hold each
turn's heard words and tool results while `tracing.include_transcripts` is on, its default
([tracing-and-logs.md](../../docs/guide/tracing-and-logs.md)). Back the folder up, and keep it and
its backups to the team: they hold every prompt and every token.

## Run

```bash
git clone <the repository> t2-agentic-voice
cd t2-agentic-voice
uv sync --all-packages
uv run poe lab
```

`poe lab` runs `python -m agent_lab.server --env-file .env` on 127.0.0.1:7863, arguments after it
passed to the server (`uv run poe lab --port 7870`). Behind a proxy on the same server it keeps
127.0.0.1; `--host 0.0.0.0` is for a proxy on another machine, with the port open to that proxy
alone. Run it as a service that restarts it on failure (systemd, NSSM or the Task Scheduler). It
refuses to start when a setting is missing or refused, logging `server_not_started` with the
reason, which names the setting and never its value; it starts without Saad, saying why in its
log, when his flight settings cannot load. `uv run t2v doctor --env-file .env` checks the keys
and the clock first, on the library's settings as the file gives them.

Plan 012 closes with a boot under `T2V_ENV=staging` on 127.0.0.1 on this laptop, by its lead (the
owner's pick of 2026-11-29; the result goes in its progress log). The hosting plan boots it so again
on the server before its proxy opens the address.

## Checks after starting

1. From outside the company network, open the published address with its final slash: the page
   lists the saved agents (none on a new folder) and Saad, marked "Built in" (unless left out).
2. `voice/dev/console` under that address answers 404, and the page shows no link to it.
3. New, the Helper example, Save and talk: the browser asks for the microphone and the agent
   greets. A microphone refused with no question asked is the policy of lesson 1.
4. The agent's talk page ("Open talk page") calls it too.
5. From a phone on mobile data, call again: it connects through TURN.
