# Design decisions

Append-only log. Each entry records the context, the decision, and its consequences. To change a
decision, add a new entry that supersedes the old one instead of editing it. Only the status in
an old entry's heading changes, to point at its successor.

Entries are history: milestone numbers inside them refer to the roadmap as it was when they were
written. The current plan is [roadmap.md](../plans/roadmap.md). Code cites decisions (`D-NNN`),
never milestone numbers, because milestones are renumbered when the roadmap is re-planned.

## The format

`uv run poe docs` reads each entry's heading (DOC-REGISTER: its shape, and no number used
twice; DOC-REF: every `D-NNN` cited anywhere is a heading here), so keep its shape:

```
## D-NNN · Title · YYYY-MM-DD · Status
```

- **Status** is `Proposed` (waiting for the owner), `Accepted`, `Rejected` (the owner turned
  it down; kept so it is not proposed again without new evidence), `Amended by D-NNN`, or
  `Superseded by D-NNN`. Anything may follow it, as in `Accepted (a setting; not the default)`.
  The check reads the number, the date's shape, and the status's first words; the title and
  the bullets are for the reader.
- **Bullets:** **Context** (what forced a choice), **Decision** (what was chosen, with the
  alternatives considered when they matter), **Consequences** (what follows, good and bad), and
  **Evidence** when a measurement or the owner's words decided it. The owner's words are quoted
  with their date; the agent's own reasoning is marked as its own.
- Changing an architecture rule means changing `harness.toml`, ARCHITECTURE.md, and recording
  why here, in the same commit. ARCH-DOC checks the first two agree; the entry here is a review.
- Before taking a number, check that no other session has claimed it (plans README, "How work
  moves"). DOC-REGISTER fails when two headings share a number.

## D-001 · Harness engineering as the way of working · 2026-10-28 · Accepted

- **Context:** Ole5 Voice Agent is built by an AI coding agent while the owner steers. Agents
  copy the patterns they find, and lose what lives only in chat, so the environment has to
  carry the rules.
- **Decision:**
  - The owner sets goals, acceptance criteria, and the harness's design, and judges outcomes;
    the agent writes all code, tests, docs, CI, and tooling
    ([PRINCIPLES](../harness/PRINCIPLES.md)).
  - The repository is the system of record. `CLAUDE.md` is a map, not a manual; durable
    knowledge lives under `docs/` and is reached by links.
  - Non-trivial work runs from an execution plan and lands in small, verified blocks
    ([plans](../plans/README.md)).
  - One gate, `uv run poe check` (lint, types, arch, docs, test), defines done, locally and in
    CI. Its rules live in one config file, `harness.toml`, which the checks read; every
    violation is printed with a FIX line.
  - Entropy is managed by [garbage-collection rounds](../harness/garbage-collection.md) and
    [quality grades](../harness/quality.md), which inform and never block.
  - A mistake seen twice becomes a check, test, or doc
    ([golden principles](../harness/golden-principles.md)).
  - The owner's working rules are in [WORKING-RULES.md](../../WORKING-RULES.md).
- **Consequences:** Every rule has a home and, where possible, a check. The harness itself is
  maintained like product code: its checks have tests, and changing a rule means changing its
  config, its doc, and a decision together.
- **Evidence:** the owner, 2026-10-28: "in the new folder I have put some files to define how
  the Harness should Go and the dynamic of building this project."

## D-002 · Technology stack · 2026-10-28 · Accepted (the owner, 2026-11-01; its Pipecat bullet amended by D-018, its tracing bullet by D-023, its loguru bullet by D-031)

- **Context:** The kit's default tooling is Python 3.12 with uv, poethepoet, ruff, mypy
  (strict), and pytest with coverage. The product needs real-time voice in a browser, from Groq
  only (D-004), on a host that runs only the website, the backend, and some small services
  (D-005), traced in Phoenix (D-008). [DESCRIPTION.md](../project/DESCRIPTION.md) has the idea.
- **Decision (proposed by the agent on 2026-10-28; Accepted when the owner approves):**
  - The kit's tooling, unchanged: Python 3.12 with uv; poethepoet as the task runner; ruff,
    mypy strict, pytest with a coverage floor; pydantic and pydantic-settings; structlog.
  - **Voice pipeline: Pipecat** (BSD-2), pinned to one version. Its peer-to-peer WebRTC
    transport runs inside the backend, so no media server is hosted (the agent's reading of
    D-005). Silero VAD and the Smart Turn end-of-turn model run in-process on the backend's
    CPU. The agent reads the owner's "we can not try other models for now" as hosted model
    providers: these two small models need no key and no server, and run only if the owner
    approves this entry.
  - Only Pipecat's pipeline, transport, and speech detection are used. Its provider services
    (its Groq speech-to-text, model, and text-to-speech services) are not: they would reach
    Groq without a port (GP-22). Our own Pipecat processors call the ports.
  - **HTTP:** FastAPI on uvicorn.
  - **Providers:** the `groq` SDK for speech-to-text (Whisper), the chat model, and
    text-to-speech (Orpheus), each wrapped in our own adapter (D-003, D-004).
  - **Knowledge base:** `qdrant-client` and `httpx` to T2's Qdrant and embedding gateway, with
    one embedding and one search per question. The agent recommends this over ragent2, the
    library the old repository uses: the prototype measured ragent2 at 20–45 s per answerable
    search and 33–84 s with no answer (Ole5-chatbot VOICE_LOG.md, D28). Using ragent2 instead
    is the owner's call (the roadmap's open questions).
  - **Tickets:** `httpx` to the T2 Ticket API, with a fake for tests.
  - **Tracing:** Arize Phoenix through `arize-phoenix-otel` and OpenInference (D-008), run as
    one of the small services (the agent's proposal; Arize also hosts Phoenix).
  - **Web widget:** plain HTML, JavaScript and CSS, with no build step.
  - None of the product libraries is installed yet: each is added with `uv add` by the plan
    that first uses it, and pinned. Pipecat logs through loguru; the plan that installs Pipecat
    routes loguru through `core/logging.py`, gives it to `core` in `[[owners]]`, and records why
    in a decision.
  - Alternatives considered (the agent's reading of the 28 Oct 2026 research, in the
    architecture proposal the agent drafted for the owner that day,
    [Ole5 Voice Agent Architecture](https://claude.ai/artifact/WVGaY7fH8mckPgGn45oMzJ), a
    Claude Docs document in the owner's account, outside the repository; the owner's messages
    of that day set aside its in-Kingdom profile, its self-hosted models, and its timeline):
    LiveKit Agents needs a LiveKit media server, one more service to host, and its best
    end-of-turn model runs on LiveKit's cloud; a hosted voice platform cannot use Groq alone;
    the prototype's own WebSocket pipeline had no cancellation and no WebRTC transport;
    LangGraph, which the old repository uses, is not needed for a talker with a few tools.
- **Consequences:** Every library is well known and inspectable. Each IO or framework library is
  owned by one layer (`harness.toml`, ARCHITECTURE.md). Pipecat's API changes often, so its
  version is pinned and an upgrade is a plan of its own. If the owner's host cannot open a UDP
  path to the backend, WebRTC needs a TURN service or another transport (the roadmap, M2).

## D-003 · Layered architecture, enforced from one config · 2026-10-28 · Accepted (the owner, 2026-11-01; its layers amended by D-019, how a provider is chosen by D-030)

- **Context:** Agents replicate existing patterns, so drift has to be prevented structurally
  rather than by instruction. The prototype's failures came from its structure: the voice code
  could not cancel the text agent's turn, and the model, not the code, wrote the ticket
  confirmation.
- **Decision (proposed by the agent on 2026-10-28; Accepted when the owner approves):**
  - Seven layers, written in `harness.toml` and explained in
    [ARCHITECTURE.md](../../ARCHITECTURE.md): `core`, `domain` (the call's rules and the ports,
    no IO), `adapters` (the outside services), `actions` (the backend that acts), `agent` (the
    talker), `voice` (the real-time pipeline), and `api` (HTTP and the composition root).
  - Every outside service is reached through a port in `domain` and an adapter in `adapters`,
    chosen by a setting: the agent's mechanism for the owner's condition that providers can be
    swapped later (D-004). `core` owns the tracing libraries (D-008).
  - `api` injects into the talker only the chat-model port and the tool runner of `actions`, so
    the talker acts only through a tool call. No import rule can enforce that, since the ports
    live in `domain`, which `agent` may import: it is a review, plus a test of `api`'s wiring
    added with the talker. `voice` reaches `actions` only through the talker's tool calls.
  - What only one layer may create goes into `[[restricted]]` in the commit that creates each
    class: a confirmed ticket draft (`domain`), the caller's heard words and the read-back
    receipt (`voice`), and a completed action (`actions`).
  - Alternatives considered: the kit's `core → domain → adapters → services → api`, with the
    talker and the backend in one `services` layer (rejected by the agent: it would let the
    talker reach the ticket system directly, the prototype's failure); a single `voice` layer
    holding the pipeline and the talker (rejected: the talker could then bypass `actions`).
  - A custom AST checker (`scripts/check_architecture.py`) enforces the layers instead of
    import-linter, because it also enforces non-import invariants (no `print`, no environment
    access outside the settings module, module size) and prints a FIX line with every
    violation.
- **Consequences:** `harness.toml` is the source of truth for the rules, and the checker has its
  own tests. A rule changes only with its config, ARCHITECTURE.md, and a decision together:
  ARCH-DOC fails until ARCHITECTURE.md's layer table matches `[layers]` and `[[owners]]`, and
  the decision is a review. More layers mean more wiring in `api`, accepted for the guarantee.

## D-004 · Groq is the only provider for now, and each can be swapped later · 2026-10-28 · Amended by D-100 (other providers measured, 2026-11-16)

- **Context:** The owner has one API key.
- **Decision:** Speech-to-text, the chat model, and text-to-speech come from Groq for now. Each
  must be swappable for another provider later, one hosted in Saudi Arabia included. How it is
  swapped (ports and adapters) is the agent's proposal in D-003.
- **Consequences:** Accuracy is bounded by Groq's models (Whisper for speech, Orpheus for the
  voice); the measurements say by how much. Groq's Whisper transcribes a finished recording and
  gives no partial transcripts, which shapes how interruptions are judged (the roadmap, M3).
- **Evidence:** the owner, 2026-10-28: "Also for now I can only use the Groq API key, we can
  not try other models for now", and "When it comes to profiles, lets not focus on it being in
  Saudi as long as we can swap it later".

## D-005 · Hosting: the website, the backend, and some small services · 2026-10-28 · Accepted

- **Context:** The owner's hosting limits.
- **Decision:** Only the website, the backend, and some small services are hosted (the owner's
  words). The agent's reading, proposed with D-002: no model servers, no GPUs, and no separate
  media server; the voice pipeline, speech detection, and the end-of-turn model run inside the
  backend; Phoenix runs as one of the small services.
- **Evidence:** the owner, 2026-10-28: "I can not host anything other than the website itself,
  the backend and some small services."

## D-006 · For Phase 0, the only data is the owner's own voice · 2026-10-28 · Accepted

- **Context:** Measuring speech-to-text and turn-taking needs recordings.
- **Decision:** For Phase 0, no recordings are gathered from anyone but the owner. While this
  holds, every number describes one speaker and is never reported as Saudi speakers in general.
  The agent reads Phase 0 as the measurement phase of its architecture proposal, now M1; when
  it ends, and whether other speakers can be recorded then, is an open question in the roadmap.
- **Evidence:** the owner, 2026-10-28: "For Phase 0, I do not have the ability to gather data
  other than my own. I am the only one working in this repo."

## D-007 · SECURITY.md: threat model and invariants · 2026-10-28 · Accepted (the owner, 2026-11-01; its invariants 7 and 8 amended by D-035)

- **Context:** The product has trust boundaries: callers who must not reach each other's
  tickets, a model whose output is untrusted, a ticket system it writes to, and secrets in the
  backend.
- **Decision (proposed by the agent; the owner keeps or drops it in plan 000):**
  [SECURITY.md](../SECURITY.md) records the threat model and the invariants, each with the test
  that enforces it.
- **Consequences:** Every change at a boundary ships with adversarial tests (GP-08).

## D-008 · Arize Phoenix for traces · 2026-10-28 · Accepted

- **Context:** Calls must be inspectable turn by turn to find and measure failures.
- **Decision:** Every call is traced in Arize Phoenix. Where Phoenix runs, and which layer owns
  the tracing libraries, are the agent's proposals in D-002 and D-003.
- **Evidence:** the owner, 2026-10-28: "Lets use Phoenix Arize instead of LangFuse."

## D-009 · A handoff is a ticket; typed chat is a bonus · 2026-10-28 · Accepted

- **Context:** There is no call center to transfer a call to.
- **Decision:** A handoff creates a ticket for support staff; there is no live transfer. Typed
  chat in the widget is optional. The agent's design, proposed with the roadmap: one handoff
  ticket per call, with the call's summary; the agent gives its number from the ticket system's
  reply and never says a person is joining.
- **Evidence:** the owner, 2026-10-28: "Handoff is only a ticket, there is no real
  call-center", and "we will build our own Voice oriented agent, the chat is a not necessary
  (only a bonus)".

## D-010 · The Ole5 chatbot repository is a read-only source · 2026-10-28 · Accepted

- **Context:** Joori's Ole5 chatbot repository holds working code for the T2 Ticket API, the
  knowledge base, and the prototype's voice rules, and the prototype's recordings sit beside it.
- **Decision:** This repository may port code from it, rewritten to this repository's layers
  and checks, with the source file named in the porting plan. Nothing in it is edited,
  committed, or run in a way that writes into it, and its recordings are read, never changed.
- **Consequences:** No shared code or package between the two repositories; a fix in one is not
  a fix in the other.
- **Evidence:** the owner, 2026-10-28, on the fresh folder "Ole5-voice-agent": "to start there
  without affecting Joori work", and "You can use the old (Jooris) repo to help you initiate the
  new one."

## D-011 · evaluation.md adopted: a golden set from the owner's recordings, and simulated calls · 2026-10-28 · Accepted (the owner, 2026-11-01)

- **Context:** Speech-to-text accuracy, turn-taking, and the talker's answers vary from run to
  run and cannot be settled by one assertion; the prototype's failures were found only by
  rehearsals.
- **Decision (proposed by the agent on 2026-10-28; the owner keeps or drops evaluation.md in
  plan 000):** [evaluation.md](evaluation.md) is adopted. Its golden set holds new recordings of
  the owner on each target device, and the 124 talk-over segments the owner recorded for the
  prototype on the laptop speakers (Ole5-chatbot VOICE_LOG.md, 2026-10-27 23:50), within the
  data limit of D-006. Simulated calls cover the talker and the backend.
- **Consequences:** The measurement is built before the features it measures (the roadmap, M1).
  Every result describes the owner's voice only, while D-006 holds.

## D-012 · Approach 3: a dedicated voice agent · 2026-10-31 · Accepted

- **Context:** The owner presented three ways to bring voice to Ole5 to their manager: a
  dictation and read-aloud button in the chat, the hybrid voice shell around the chat agent
  (the October prototype), and a dedicated, speech-first voice agent (this repository).
- **Decision:** Approach 3, the dedicated voice agent. The owner, on 2026-10-31: "I presented
  the presentation and we are doing Approach 3 now."
- **Consequences:** This repository is the voice product; the prototype's voice mode in the Ole5
  chatbot repository stays as it is, read-only to us (D-010). What the prototype taught (its
  recordings, word lists, voices and the rehearsal script) carries over.

## D-013 · T2 Agentic Voice: a shared library and the Ole5 app in one workspace · 2026-10-31 · Accepted (its settings prefix amended by D-018)

- **Context:** The owner widened the project: teammates should be able to reuse this work to add
  voice to their own products, while the Ole5 Voice Agent is still required. The owner, on
  2026-10-31: "We also need to rename the project to a more general name than
  "Ole5-voice-agent" and the description it is bigger than that now", and "we need to imagine
  it from their side in how they can use it in their projects, and how to make it good for
  them. This requires our work to be highly modular, with settings they can change to fit them
  and documentation to show them how to use it. All of this while we make our
  "Ole5-voice-agent" because it is still required."
- **Decision:** The project is named **T2 Agentic Voice** (the owner's answer, 2026-10-31). One
  repository, a uv workspace of two packages (the owner chose "One repo, two packages" over one
  package with use-case folders and over two repositories):
  - the library teammates install: `packages/t2-agentic-voice`, distribution
    `t2-agentic-voice`, import `t2_agentic_voice`, settings prefix `T2_AGENTIC_VOICE_` for now
    (D-017, open question 4); its layers are those of D-003;
  - the Ole5 Voice Agent: `apps/ole5-voice-agent`, import `ole5_voice`, built only on the
    library's public API, exactly as a teammate's app would be;
  - `examples/minimal`: the smallest app, the guide's quickstart and a test that the library
    works without any Ole5 code.
  The agent's mechanism: the library's public API is its package root, which re-exports what
  apps use (`[package] public` in harness.toml). ARCH-PUBLIC fails an app that imports anything
  else from the library, or another app, and fails the library if it imports an app; a layer
  may not import from the package root. Tests stay in one `tests/` folder at the root, one
  subfolder per package, under one gate.
- **Consequences:** Ole5 proves the public API as it is built, and the minimal example catches a
  library change that quietly depends on Ole5. Every name an app needs must be exported from the
  package root, or the module made public with a decision. The [[owners]] rules apply to the
  library's layers, not to apps (an app has no layers), so an app that imports a provider's
  client directly is caught only in review. The folder on disk keeps its old name until the owner
  renames it, since the agent's sessions run inside it. The package design that decides what the
  library provides and requires is D-017.

## D-014 · Teammates use the library from Python first · 2026-10-31 · Accepted

- **Context:** A teammate could use the library several ways: as a Python library, through a
  drop-in web widget, as a server configured by a file with no Python, or by plugging in their
  own agent over HTTP.
- **Decision:** The first version supports the Python library only (the owner's answer,
  2026-10-31, from those four options). The others are later options.
- **Consequences:** The library's public API is Python. The browser widget is built for the Ole5
  app; making it a drop-in for teammates is a later decision, as are the config-only server and
  the HTTP agent mode.

## D-015 · The thinker is optional and off by default · 2026-10-31 · Accepted

- **Context:** The agent proposed, on 2026-10-29, the pattern of Decagon Voice 3 and Sierra's
  Tandem Voice: the fast talker may hand a complex task to a slower reasoning agent (the
  thinker) that works in the background, a dedicated one or a chat agent behind an adapter.
- **Decision:** The owner, on 2026-10-29: "Also make the thinker optional and not required."
  The agent's mechanism: a setting chooses the thinker, and the default is none. With none, the
  talker is never offered the tool; with one, the thinker never acts (it may only propose an
  action, which still goes through the yes rule), each task has a time budget, and a result that
  arrives after the caller moved on is dropped.
- **Consequences:** Nothing up to the rehearsal depends on it: it is planned after M7. The
  knowledge answers of M4 stay one search per question.

## D-016 · Open-source code and projects may be used · 2026-10-31 · Accepted

- **Context:** Much of a voice agent exists as open source: pipelines, transports, speech and
  turn detection, client SDKs, evaluation tools.
- **Decision:** The owner, on 2026-10-31: "Also we could use open-source code and projects to
  help us accomplish ours." The agent's proposal for how: a permissive licence (MIT, BSD,
  Apache-2.0) is used as a dependency through `uv add`; code copied into the repository keeps
  its licence notice and names its source; a copyleft licence (GPL, AGPL) needs the owner's
  approval first, since teammates' products would inherit it. Each new dependency is recorded in
  the plan that adds it.
- **Consequences:** Which projects to build on is part of the package design (D-017), including
  whether Pipecat's own provider services may be used (ARCHITECTURE.md says today they are not).

## D-017 · The package design: what the library provides, and what an app provides · 2026-10-31 · Accepted (the owner, 2026-11-01, as amended by D-018)

- **Context:** The owner, on 2026-10-31: "we need to determine what we provide for teammate
  developers and what we require for them, I mean we need to do the whole design of the
  package early."
- **Decision (proposed by the agent on 2026-10-31; the owner approves, changes or rejects it in
  plan 001):** [package-design.md](package-design.md). It was written by a workflow of nine
  agents: three teammate personas (assumptions, not interviews), a survey of open-source building
  blocks, a study of the developer APIs of LiveKit Agents, Pipecat, the OpenAI Agents SDK and
  config-driven platforms, one synthesis, two adversarial reviews, and a revision. In short:
  - a team declares a use case (`VoiceAgent`: instructions, languages, `@tool` read tools and
    `@action` actions with read-back, done and claim templates) and runs it with
    `VoiceRuntime`, as a sidecar process or mounted in a one-worker app;
  - the library enforces the security invariants for every action at runtime: consent from
    heard words after a played read-back, no claim without a record, identity from a signed
    single-use join token, parsed model output, an outbox for writes;
  - a team must bring a Python 3.12 process, its tools and actions, an identity source, a Groq
    key, a page, a media path (UDP or TURN), durable storage, an `env`, and its data and
    consent decisions; everything else has a default;
  - a testing kit (`TextCall`, fakes, `ActionSafetySuite`) runs with no key and no Pipecat;
  - Pipecat is wrapped behind a new `media` layer, with only its STT and TTS base classes used;
  - twenty-three open questions, each with options and a recommendation.
- **Consequences:** Until it is approved, nothing in it is built beyond plan 001's workspace and
  ARCH-PUBLIC. Several parts would amend recorded decisions (D-002's Pipecat bullet, D-003's
  layers, D-007's register, GP-22's wording); its section 16.3 lists the entries to write. The
  settings prefix of the scaffold (`T2_AGENTIC_VOICE_`, D-013) is interim until its open
  question 4 is answered.

## D-018 · The owner's answers to the package design's open questions · 2026-11-01 · Accepted (its answer to open question 2, one install, amended by D-086 for the `ecapa` extra)

- **Context:** The package design (D-017) ended with 23 open questions, each with options and
  the agent's recommendation. The owner went through them with the agent on 2026-11-01, in six
  groups ordered by the milestone each blocks. Section 17 of
  [package-design.md](package-design.md) gives each question, its options, and the answer.
- **Decision:** The owner's answers, by the design's question number:
  - The agent's recommendation, taken:
    - 1: our own thin browser client `t2v-client.js` and protocol `t2v/1`, provisional;
    - 3: Python 3.12 as the floor;
    - 4: the settings prefix `T2V_`, with `from_env(prefix=...)` for a team's own;
    - 5: one process per `var_dir`, with SQLite stores;
    - 7: our own spans, in OpenInference's format;
    - 8: Pipecat's STT and TTS base classes wrapped; its model services and its interruptions
      not used;
    - 9: T2's package index if it exists, otherwise git tags on a mirror repository;
    - 12: Chrome and Edge supported, Firefox and Safari best effort;
    - 13: the repository renamed `t2-agentic-voice` before the first teammate install;
    - 16: the thinker after M7, an LLM thinker on Groq first, then a LangGraph adapter;
    - 17: M4's background troubleshooting moved to the thinker work;
    - 18: join tokens as compact JWTs, HS256 only;
    - 20: the licence list of the design's section 13;
    - 21: the key's real limits read in M2, Groq asked to raise them if they are low, and
      repeated phrases cached;
    - 22: the sidecar by default; the mount for one-worker apps and demos.
  - Chosen otherwise:
    - 2: one install. The library always brings Pipecat and everything a call needs: there are
      no extras and no `media` layer, and Pipecat stays in `voice`;
    - 11: one shared Groq key; each app sets its share of the key's limits;
    - 15: versions stay `0.x`, with no date for 1.0;
    - 23: the contract is fixed at M0, not provisional; a later change is the owner's decision.
  - In the owner's own words:
    - 6, the handoff and invariant 1: "if the agent has the ability to handoff, it should ask to
      confirm the action. otherwise it should clarify it can not do it. Or maybe offer a ticket
      instead. But in general is should ask to confirm." So invariant 1 is unchanged: a handoff
      is an action like any other, read back and done only after a clear yes, and an app with no
      handoff action says it cannot hand the call over and may offer a ticket instead;
    - 10, teammates' audio sent to Groq: "Do not worry about this, I will explain this to anyone
      that wants to use the package. They also should know this by themselves because of the
      models they will need to use". So the contract asks for no Zero Data Retention setting and
      no data controller's sign-off;
    - 14, support for teammates: "I am not sure yet, we can think about this when we really
      build it and someone starts using it".
  - Not known yet: 19, how Ole5's website proves who the customer is. The owner asks the website
    team whether customers log in.
- **Consequences:**
  - The library's settings prefix is `T2V_` from this entry (it was `T2_AGENTIC_VOICE_`, D-013).
  - D-002's bullet that Pipecat's provider services are never used is amended: `voice` builds
    on Pipecat's STT and TTS base classes, which call our ports, while Pipecat's ready-made
    provider services, its model services and its interruptions stay unused. ARCHITECTURE.md's
    conventions say so.
  - The design was changed to match: no extras, no `media` layer, no `HeardRequest`, the
    contract fixed at M0, one shared key, `0.x`. The roadmap's M4 and M5 changed with it; M5's
    rehearsal step now reads: «أبغى موظف» over an answer starts the handoff's read-back, and the
    ticket is made after a clear yes.
  - The agent read "one install" as no extras at all (plan 001's decision log); the owner may
    still choose optional extras for the tracing exporter and the scorers.
  - Still open: the design as a whole (D-017) awaits the owner's approval as amended; question 9
    waits on whether T2's package index exists, 19 on the website team, and 14 until someone
    starts using the library. The owner renames the folder when no session runs inside it.
- **Evidence:** the owner's answers on 2026-11-01, to questions and options the agent wrote; the
  three quoted above are the owner's own words.

## D-019 · The library's `testing` layer · 2026-11-01 · Accepted (the owner, 2026-11-01, as the design's 12.2; one bullet Proposed)

- **Context:** The package design (D-017, as amended by D-018) makes a testing kit part of the
  contract: the fakes of every port, text-mode calls, the adversarial suite, simulated callers
  and the evaluation scorers ([package-design.md](package-design.md), sections 9 and 12.2). Its
  code must sit inside a layer, and a team's tests must not need the HTTP stack. Its first part,
  the scorers `wer` and `cer` on jiwer, is built by plan 002, so the layer comes now. D-003 has
  seven layers; this entry amends it.
- **Decision** (as the design's 12.2 describes it):
  - An eighth layer, `testing`, may import `core`, `domain`, `actions`, `agent` and `voice`; it
    never imports `adapters`, so a test reaches a provider only through a port it passes in, nor
    `api`. `api` may import it, as it imports every layer.
  - `testing` is the only layer that may import `jiwer` (`[[owners]]`).
  - `harness.toml` and [ARCHITECTURE.md](../../ARCHITECTURE.md) say so together (ARCH-DOC
    compares them), and CLAUDE.md's code map has its line.
  - Alternative considered (plan 002's decision log): our own edit distance in `domain`, like
    the prototype's `lev`, with no new layer; set aside by the agent because GP-10 prefers a
    well-known library, and the testing kit needs the layer anyway.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on): the layer joins
    `[package] public` (its modules become public) in the plan that builds the testing kit's
    fakes and `TextCall`. Until then it holds only the scorers, which an app reaches through the
    `evals` facade at the package root, so none of its modules is public yet.
- **Consequences:** The library has eight layers. jiwer stays out of the layers a call runs
  through. When the testing kit lands, the parts that run Pipecat (`AudioCall`, the design's
  12.2) stay in modules of their own inside `testing`, as `voice` keeps Pipecat's.
- **Evidence:** the owner, 2026-11-01: "Approve all", for the package design as amended (plan
  000); and, on whether that covers the entries recording what the design describes, "Yes, as
  Accepted", with the agent's note that anything beyond the design is written as Proposed (plan
  002, Q3).

## D-020 · The harness checks ARCH-FACADE and ARCH-WORDS · 2026-11-01 · Accepted (the owner, 2026-11-01, as the design's 12.4; one bullet Proposed)

- **Context:** The design puts the library's public modules at the package root as thin
  facades that only re-export names (its 5.3), where the harness allowed only `__init__.py`.
  Its 12.4 adds two checks with the first facade: ARCH-FACADE, each module listed in
  `[package] facades` holds only imports and `__all__`; and ARCH-WORDS, the library's `src/`
  holds no app name (`ole5`, `otrs`, `ds.t2.sa`), in any case, which answers the fear that the
  library is shaped by one app underneath.
- **Decision** (as the design's 12.4 describes it):
  - `[package] facades` in `harness.toml` names the facades. `scripts/harness_config.py` checks
    that each sits directly under the package root, is in `[package] public`, does not take a
    layer's name, and has its module file. A facade is checked as the package root is: it may
    import every layer, and ARCH-OWNER still applies to it. No layer imports a facade
    (ARCH-LAYER), as no layer imports the package root.
  - ARCH-FACADE (`scripts/arch_facade.py`): a facade holds its docstring, its imports and one
    `__all__`, a list or tuple of string literals, and nothing else.
  - ARCH-WORDS (`scripts/arch_words.py`): no word of `[package] banned_words` (`ole5`, `otrs`,
    `ds.t2.sa`) in the library's `src/`, in any case, inside longer words too.
  - ARCH-PUBLIC treats `from t2_agentic_voice import <facade>` as an import of that module, as
    it already treated a layer's name; ARCH-PUBLIC itself moved into `scripts/arch_public.py`, so
    `scripts/check_architecture.py` stays under ARCH-SIZE.
  - Not built here: ARCH-BAN, one configuration per member, and one invariants register, which
    the design's 12.4 also lists; each lands with the plan that needs it.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on): the key's name,
    `banned_words` (the design names none); the files whose text ARCH-WORDS reads (`*.py`,
    `*.md`, `*.toml`, `*.json`, `*.txt`, `*.js`, `*.html`, `*.css`), and the path below
    `[package] root` of every file there, whatever its type, so a module, folder or asset named
    after an app is caught too; and what it skips: `__pycache__/` and the folders above
    `[package] root`, since a bytecode file holds its module's absolute path and the owner's
    checkout sits in a folder named `OTRS-voice-agent`.
- **Consequences:** A public name lives in the layer that owns it, under that layer's rules, and
  a facade says only which names are public. A banned word that is not an app's name changes
  `banned_words` with a decision. The facades themselves, and the names each holds, are recorded
  with the first facades.
- **Evidence:** as for D-019: the owner's "Approve all" and "Yes, as Accepted" (plan 002, Q3),
  2026-11-01.

## D-021 · The first public facades, and their stability · 2026-11-01 · Accepted (the owner, 2026-11-01, as the design's 5.1 and 5.3; one bullet Proposed)

- **Context:** The design lists the library's public modules, each with a stability level (its
  5.1, with the levels' rules in 5.4), and makes each public module at the package root a thin
  facade (its 5.3; ARCH-FACADE, D-020). Plan 002 builds the first names behind five of them.
- **Decision** (as the design's 5.1, 5.3 and 5.4 describe it):
  - `t2_agentic_voice.ports`, stable: `SpeechToText`, `AudioClip`, `Transcript` and `DataFlow`
    now; the other ports of 5.1 join it with the plans that build them.
  - `t2_agentic_voice.groq`, stable: `GroqSTT` now; `GroqChat` and `GroqTTS` later.
  - `t2_agentic_voice.languages`, provisional: `normalize_arabic`, `normalize_digits` and the
    spelling-guide check now; the presets and the speaking functions later.
  - `t2_agentic_voice.evals`, provisional: `wer`, `cer`, `term_recall`, `id_recall`,
    `silence_output` and `sign_test`.
  - `t2_agentic_voice.tracing`, provisional: tracing set up from settings, its span helpers,
    and `Redactor`; the Saudi PII patterns later.
  - Each is in `[package] public` and `[package] facades`, and re-exports names that live in the
    layers (`domain`, `adapters`, `testing`, `core`); a layer never imports a facade.
  - The package root also exports `ProviderError(kind, retryable, retry_after_s)`, one of 5.1's
    errors, which every port raises on a provider's failure (the design's 6.1).
  - A stable module follows SemVer and the deprecation policy; a provisional one may change in
    any minor release, with the change in the changelog (5.4). A public signature names no type
    from `groq` (5.3), which `GroqSTT`'s tests check.
  - `Transcript` carries an optional `no_speech_prob`, Whisper's own estimate that a clip holds
    no speech: the owner's ruling (plan 002, Q2), beyond the design's 6.1.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on): the public names
    the design does not name, each the type or entry point of a function it does name: in
    `languages`, `spelling_issues`, `SpellingRule` and `SpellingIssue` (the spelling-guide check
    and its data); in `evals`, `Recall` (what `term_recall` and `id_recall` return); in
    `tracing`, `Tracing` (the set-up, holding the span helpers) and `SpeechToTextSpan`. And, on
    the stable `ports` types, beyond the design's 6.1: `AudioClip.seconds`, a read-only property
    giving the clip's length (`len(pcm16) / 2 / sample_rate`); and their input checks, each
    refusing a value as it is built: no unknown field on `DataFlow`, `AudioClip` or
    `Transcript`, `pcm16` holding whole 16-bit samples (an even number of bytes), `sample_rate`
    above 0, `billed_seconds` 0 or more, and `no_speech_prob` from 0 to 1 (GP-06: relaxing a
    check later breaks no caller, while adding one later might).
- **Consequences:** An app imports these modules by name (`from t2_agentic_voice.ports import
  Transcript`), as ARCH-PUBLIC allows; the package root keeps the stable names of 5.1 that
  exist so far. Moving a name from provisional to stable is a decision of its own, once a
  second team has used it (5.4).
- **Evidence:** as for D-019 (plan 002, Q3), 2026-11-01; and, for `no_speech_prob`, the
  owner's "Keep it" (plan 002, Q2), 2026-11-01.

## D-022 · Evaluation: the scorers in the library, the golden-set runner in the app, no audio in git · 2026-11-01 · Accepted (the owner, 2026-11-01, as the design's 9.7 and 12.1; one bullet Proposed)

- **Context:** D-011 adopted [evaluation.md](evaluation.md). The package design splits it
  between the library and its apps (its 9.7 and 12.1): every team needs the scorers, while a
  golden set is one team's data. Plan 002 builds both halves for Ole5. This entry follows up
  D-011, as the design's 16.3 lists it.
- **Decision** (as the design's 9.7 and 12.1 describe it):
  - The library holds the scorers, ported from the prototype's (D-010): the canonical Arabic
    normalizer and digit normalization in `languages`; `wer` and `cer` after that normalization
    (on jiwer, in `testing`, D-019), `term_recall`, `id_recall`, `silence_output` and
    `sign_test` in `evals` (D-021). Their pure parts sit in `domain`.
  - Ole5's golden-set machinery stays in the app, with its poe tasks: `poe golden`, `poe eval`
    and `poe eval-compare`, item validation, the frozen answers, the splits, held-out
    aggregates and `history.jsonl`, as evaluation.md defines them. A `t2v eval` command comes
    when a second team records a golden set.
  - Golden data stays in each team's repository, and its audio stays out of git: Ole5's keeps
    only items, references, manifests and file hashes, and the audio lives under the
    git-ignored `var/` or in a private store. Every number says "one speaker" while D-006 holds.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on; plan 002's decision
    log has the reasons): the app's evaluation code in
    `apps/ole5-voice-agent/src/ole5_voice/evals/`, inside the app's package, where the gate
    lints, types and covers it, and its tests in `tests/ole5_voice/evals/`, while its data
    stays in `apps/ole5-voice-agent/evals/`; and the check that no audio is committed as a test
    inside `poe check`, failing on an audio file under `apps/`, `packages/`, `examples/`,
    `docs/` or `tests/` (the design's 12.4: a CI check, under `apps/`), since CI waits for a
    remote (TD-001).
- **Consequences:** A second team scores its own golden set with the same functions, and the
  guide's `evaluation.md` says how. The library publishes no golden data.
- **Evidence:** as for D-019 (plan 002, Q3), 2026-11-01.

## D-023 · Tracing: plain OTLP through the OpenTelemetry SDK, to Phoenix by default · 2026-11-01 · Accepted (the owner, 2026-11-01, as the design's 10.1; one bullet Proposed)

- **Context:** D-002's tracing bullet reads "Arize Phoenix through `arize-phoenix-otel` and
  OpenInference (D-008)". The package design, approved as amended (D-017), puts the
  OpenTelemetry API, SDK and OTLP exporter in the library's one install and sends plain OTLP to
  Phoenix by default (its 10.1). D-018 settled the tracing path the design left open (its
  question 7): our own spans, in OpenInference's format, rather than an instrumentor or
  Pipecat's tracing. D-018 names no package or exporter and leaves D-002's bullet as it was, so
  this entry amends that bullet.
- **Decision** (as the design's 10.1 describes it, with D-018's answer):
  - The library depends on `opentelemetry-api`, `opentelemetry-sdk` and
    `opentelemetry-exporter-otlp-proto-http`, and on `openinference-semantic-conventions` for
    the attribute names only, all owned by `core`. Not `arize-phoenix-otel`, and no
    instrumentor: `openinference-instrumentation-pipecat` is not used (D-018).
  - It uses the team's `TracerProvider` if given, otherwise a private one built from
    `tracing.endpoint`. It never calls `set_tracer_provider` and never instruments another
    library.
  - Plain OTLP over HTTP goes to Phoenix by default, or to any OpenTelemetry backend the team
    points it at.
  - Phoenix is run, never imported, outside the library's install (Elastic License 2.0, D-018).
  - The spans, their attributes, the redaction hook, what is never exported (audio, secrets),
    the bounded export queue and the explicit parent spans are the design's 10.1.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on): nothing the
    OpenTelemetry SDK or exporter would read from an `OTEL_*` variable is left to them: each
    such value is passed explicitly, and any they read whatever is passed is listed as debt.
    This applies the design's 7.3 ("Other names are never read") to the tracing packages; plan
    002's decision log lists the variables of the installed 1.45.2. To that end the library also
    depends directly on `requests` (Apache-2.0, already locked under the exporter), owned by
    `core` through its own `[[owners]]` row and used only for the `requests.Session` given to the
    OTLP exporter: passing one is the only way to keep
    `OTEL_PYTHON_EXPORTER_OTLP_HTTP_CREDENTIAL_PROVIDER` out (plan 002's decision log).
- **Consequences:** D-002's heading points here. A team that already traces passes its own
  provider and gets the library's spans in its own backend. The owner runs Phoenix on the same
  machine, bound to 127.0.0.1 (plan 002, "What the owner does").
- **Evidence:** as for D-019 (plan 002, Q3), 2026-11-01; D-018, question 7.

## D-024 · The speech-to-text noise on the golden set's dev split · 2026-11-02 · Accepted (the registered measurement, plan 002)

- **Context:** evaluation.md's "Noise" measures how much one run differs from an identical one
  before anything is tuned, so a later change is read against it. Plan 002 registered two
  identical dev runs per model and the smallest change one run can detect (its "The noise").
- **Decision** (the measured numbers, as registered): with each arm's settings as plan 002
  registers them (Groq, `language` from the item's label, no prompt, temperature 0,
  `verbose_json`), at the measurement commit 1c3c4dc on 2026-11-01:
  - `whisper-large-v3`, R1 against R3: 0 of 231 variants changed their verdict, 0 of 66 items
    better or worse (p = 1.0).
  - `whisper-large-v3-turbo`, R2 against R4: 0 of 231 variants, 0 of 66 items (p = 1.0).
  - So d = 0 for each model, and the smallest change one run can detect is c = 6 items
    (b = 6, w = 0 gives p = 2/64 = 0.031 by the sign test; b = 5 gives 0.0625).
- **Consequences:** a change to these arms that moves fewer than 6 of the dev split's 66 items
  cannot be told from the noise with one run; a change is judged by the sign test by item with
  this floor. The noise was measured on one evening with one key (TD-032): one run is one
  sample, and repeated runs, on other days, are the lasting fix. Both runs of each model were
  identical, so the comparison of the models (D-025) is not held back by the noise.
- **Evidence:** the history lines of R1 to R4 (`apps/ole5-voice-agent/evals/history.jsonl`) and
  `poe eval-compare` of R1 with R3 and of R2 with R4 (plan 002's progress log, 2026-11-02).

## D-025 · `stt.model` stays `whisper-large-v3` · 2026-11-02 · Accepted (the registered rule, plan 002)

- **Context:** plan 002 registered the keep or reject rule for `stt.model` before any run:
  turbo becomes the default only if it is better beyond the noise in both comparisons with no
  language or device stratum worse; large-v3 stays if large-v3 is better beyond the noise in
  both (its "The keep and reject rule for `stt.model`").
- **Decision:** the default stays `whisper-large-v3`, in `core/config.py` and `.env.example`,
  where it already was, so no file changes. On the dev split (66 items, 231 variants), turbo
  against large-v3, R2 against R1: 2 items better and 18 worse, p = 0.0004, beyond the noise
  (D-024) in large-v3's favour; the replication, R4 against R3, gives the same (2 and 18,
  p = 0.0004). Exact match 0.303 for turbo against 0.429 for large-v3, WER 0.360 against 0.250.
  The stratum guard reads turbo worse beyond the noise on Saudi Arabic (2 better, 12 worse,
  p = 0.0129), on the laptop (3 and 16, p = 0.0044) and on the wired headset (1 and 8,
  p = 0.0391); the other strata are too small to guard.
- **Consequences:** turbo's lower price ($0.04 an hour against $0.111) does not buy its loss on
  Arabic. Every number describes one speaker, the owner (D-006). A later model or setting is
  judged against large-v3 on this set, by the same rule.
- **Evidence:** R1 to R4's history lines and `eval-compare` (plan 002's progress log,
  2026-11-02).

## D-026 · The library's base error is `T2VoiceError` · 2026-11-02 · Accepted (the owner, 2026-11-02)

- **Context:** the design's 5.1 names `T2VoiceError` among the package root's errors (D-017), but
  Block 0 of plan 002 built the base error as `AppError`, the kit's name, and TD-007 recorded the
  gap. Nothing has been tagged or installed outside this repository, so renaming costs least now.
- **Decision:** the base error is `T2VoiceError` (`core/errors.py`), and every subclass and use
  follows. The package root exports it in place of `AppError`, which still works until the next
  minor release: reading `t2_agentic_voice.AppError` raises a `DeprecationWarning` and returns
  `T2VoiceError`, as the design's 5.4 asks of a name changed before 1.0 where it is cheap.
- **Consequences:** an app catches `T2VoiceError`; `AppError` is removed in the release after the
  first one a teammate installs, with a "Removed" changelog entry. TD-007 is paid.
- **Evidence:** the owner's answer in garbage collection round 1 (plan 004's decision log,
  2026-11-02): "Rename it now (Recommended)".

## D-027 · The harness checks ARCH-DEPS and DOC-SAMPLE · 2026-11-02 · Accepted (the owner, 2026-11-02, plan 003)

- **Context:** code imported a library that only another package brought, four times (requests
  and httpx in the library, pydantic in the app, coverage in `scripts/`; plan 004's deb6 and
  lib18). The guide promises that its samples come from tested files, and nothing checked it
  (plan 004's deb3). garbage-collection.md's step 5 makes a mistake seen twice into a check;
  this entry records why the round added these two, which it built before the owner ruled.
- **Decision:**
  - ARCH-DEPS (`scripts/arch_deps.py`, from `poe arch`): every outside module the code imports
    is declared by the code's own project: for a member's `src/`, the member's
    `pyproject.toml`; for `scripts/` and `tests/`, the root's dependencies or `dev` group, or a
    member's. A module maps to its distributions through the installed environment, on its
    top-level name, so a namespace package is covered by any one of its distributions. A module
    that does not parse is left to ARCH-PARSE.
  - DOC-SAMPLE (`scripts/doc_samples.py`, from `poe docs`): a fenced block that follows a link
    to a `.py` file, with no other fence between them, is a run of that file's lines,
    indentation aside and blank lines left out, with nothing elided. History is not read.
- **Consequences:** a dependency is added with `uv add` in the member whose code imports it. A
  guide's sample is copied again when its source changes. The other distributions of a
  namespace package are not checked (TD-036). ARCHITECTURE.md's enforcement list names both,
  and GP-24 and GP-09 cite them.
- **Evidence:** plan 004's inventory (deb3, deb6, lib18) and its decision log. The rules' tests
  are `tests/harness/test_arch_deps.py` and `tests/harness/test_doc_samples.py`. Written as
  Proposed; on 2026-11-02 the owner, asked to approve plan 003 with the agent's message saying
  that approval would cover this entry: "Yes go with the recommended" (plan 003, "The owner's
  decisions").

## D-028 · Settings: precedence, the prefix and a required `env` · 2026-11-02 · Accepted (the owner, 2026-11-01, as the design's 7.2 to 7.5 and 7.7; one bullet Proposed)

- **Context:** the package design (D-017) makes the library's settings one `VoiceSettings`,
  layered with a fixed precedence, read from the environment only inside `from_env()`, under a
  prefix that belongs to the library alone, with a required `env` (its 7.2 to 7.5); its 16.3
  lists this entry. M1 built `Settings` on pydantic-settings, read through a `get_settings()`
  singleton, with no `env`. Plan 003's step 7 rebuilt it for M2; the fixes after the review of
  plan 003's Block 0 (2026-11-03) changed how a failure reads, how a group given in code meets
  the environment's, and several bounds; the check of those fixes (2026-11-03) made built
  settings read-only, checked a group given in code again, and brought every file and JSON
  failure into the one error, all written below.
- **Decision** (as the design's 7.2 to 7.5 and 7.7 describe it):
  - **Precedence**, from lowest to highest: the defaults; a `.env` file, only when
    `from_env(env_file=...)` names one; the environment variables under the prefix, read only
    inside `VoiceSettings.from_env()`; code arguments. `VoiceSettings(env=..., ...)` built in
    code takes its defaults and its arguments and reads nothing. There is no settings
    singleton: `Settings` and `get_settings` are gone, with no alias, and a module receives a
    `VoiceSettings`. The design's TOML file (its 7.2, layer 2) and per-call options (layer 6)
    are not built in M2.
  - **The prefix** is `T2V_` (D-018, question 4); a team picks its own with
    `from_env(prefix=...)`. Groups nest with `__` (`T2V_GROQ__API_KEY`). A variable that carries
    the prefix but names no setting is a `ConfigurationError` naming it, never its value, since
    the prefix belongs to the library's settings alone; `from_env(unknown="warn")` logs it and
    leaves it out. No other name is read: a provider's own variable (`GROQ_API_KEY`) is noted
    by its name only, so the error can say which name to set instead.
  - **`env` is required:** `dev`, `test`, `staging` or `prod`, with no default. Outside `dev`,
    `server.dev_page` and `logging.content` are refused, and `router()` and `serve()` refuse
    `test`, so typed consent never reaches a served runtime.
  - Each secret is a `SecretStr` with a `_file` form (`groq.api_key_file`, `join.keys_file`,
    `server.turn_secret_file`). Every failure is a `ConfigurationError` with a FIX line, a
    secret file that cannot be read included (check the file and that this process may read
    it, or save it as UTF-8 text), and never holds the value it refused (GP-19); a change to
    built settings is no load, and raises a TypeError (the Proposed bullets). A command writes
    the settings reference and `.env.example` from the model, each with a test that fails when
    it is stale.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on; plan 003's decision
    log has the reasons):
    - `from_env(prefix=, env_file=, unknown=, **values)`: code values ride in `**values`, above
      the environment and the file as the design's 7.2 orders its layers, though its signature
      lists only the first three; the Ole5 eval commands pass `env="dev"` so. A group given as
      a dict merges into what the environment and the file gave for that group, key by key,
      while a group object (`server=ServerSettings(...)`) replaces its group whole, being
      complete in itself. `VoiceSettings` is a frozen pydantic `BaseModel` that refuses extra
      keys, not a `BaseSettings`, so settings built in code cannot read anything; `from_env`
      reads `os.environ` itself, only the names under the prefix, in any case, and refuses two
      names in one source that differ only in case (GP-06). Set aside: `BaseSettings` with a
      loader subclass, under which an unknown name inside a group still fails with
      `unknown="warn"`; and a dict that replaces its group, which silently dropped the
      environment's other keys of that group.
    - How a failure reads: every failure of one load, in code (the constructor,
      `model_validate`, `model_validate_json`) as through `from_env`, is one
      `ConfigurationError` that names each failing setting under the prefix (its details
      `{"settings": [{"setting": ..., "problem": ...}]}`), with a FIX line that says where to
      correct them (the code that builds the settings; or the environment, the `.env` file or
      the code values given), and nothing chained, so no traceback leads back to a value. A
      join key or TURN secret too short is named with the rest, and so are a value `from_env`
      reads that is not JSON and a name set twice, each named once, its values left out; so is
      a `tracing.redact` pattern Python's `re` cannot compile, whatever error `re` raises (an
      overflow or a recursion among them), named by its place in the list, never with `re`'s
      text, which may quote it. Text given to `model_validate_json` that is not JSON (cut
      short, nested too deep, not UTF-8) is the same one error, naming "the settings" (not
      valid JSON). A `.env` whose text is not UTF-8, one holding a NUL included (UTF-16 written
      with no byte-order mark), is refused with "save it as UTF-8 text", and one that cannot be
      opened or read with "check that the file exists and that this process may read it",
      each showing none of its bytes; a secret file is refused the same way. An environment
      check names its one setting, and runs only on a load nothing else failed. A group built
      on its own (`JoinSettings(...)`) raises pydantic's `ValidationError`, its input hidden.
      Set aside: pydantic's `ValidationError` for settings built in code, which a team
      catching `ConfigurationError` for its FIX line would miss; `json.loads` before
      validating, which would validate in Python mode, not JSON mode; and `from_env` raising
      the problems it finds before validating, which dropped every other failing setting.
    - The reference is `docs/generated/settings.md`, where GP-11 puts generated docs with their
      freshness tests, not the design's 7.7 path (`docs/guide/reference/settings.md`);
      `uv run poe settings-ref` writes it and `.env.example`. Each group is a module of its own
      under `core/settings/` (ARCH-SIZE).
    - A blank value counts as unset under any name, so a `.env` copied from M1's
      `.env.example`, which left every key blank, keeps every default. M1's names
      (`T2V_VAR_DIR`, `T2V_LOG_LEVEL`, `T2V_LOG_FORMAT`) set to a value are refused, each with
      the name to use now.
    - `staging` holds every check `prod` holds, and both refuse `logging.level` DEBUG, which
      the design's 7.4 gives only Ole5's own status check; the checks run at every load, again
      in `status()`, and when a `VoiceRuntime` is built (plan 003's Track F), since a copy made
      with `model_copy(update=...)` skips validation.
    - A join key and the TURN secret hold at least 32 bytes of printable ASCII with no space
      (for the join keys, RFC 7518's 3.2 on HS256): refused at load when given inline, and when
      resolved when given in a file, since loading the settings reads no file. The join key
      file is one JSON object from key ID to secret, and a key ID matches
      `^[A-Za-z0-9._-]{1,64}$`.
    - `core.config.foreign_set(names)` says which of the named variables, ones the library
      never reads as settings, are set to a value, by name only, however the settings were
      built: `voice`, which reads no variable (ARCH-ENV), asks it, to refuse
      `PIPECAT_SETUP_FILES` and `PIPECAT_SMART_TURN_LOG_DATA` at start. An empty value counts as
      unset there too, so an empty `GROQ_API_KEY` is not noted.
    - The keys beyond the design's 7.6: `stt.live_language` (`session`, the call's language,
      until plan 003's runs R5 to R7 set it by their registered rule, GP-18; or `auto`); the
      `session` group, whose one key, `mode` (`echo`, its only value), is the owner's answer to
      plan 003's Q3 (D-033), so only its place outside 7.6's table is the agent's;
      `tts.trim_silence` (false: Orpheus's audio is kept as it comes);
      `server.forwarded_allow_ips` (empty, bounded below: D-029); `server.turn_secret_file` (the
      `_file` form the design's 7.3 asks of each secret); the `turns` keys `vad_min_volume`,
      `smart_turn_stop_ms`, `smart_turn_pre_speech_ms` and `smart_turn_max_duration_s`, at
      Pipecat's own defaults, the starting values of plan 003's decision log, none tuned in M2;
      and `logging.level` and `logging.format`, M1's top-level `log_level` and `log_format`
      moved into the group.
    - The map settings, `join.keys` and `tts.languages`, are read-only once loaded: a mapping
      nothing can change, dumped as a plain object, which a copy and a pickle keep, so no key
      or voice reaches a call that no check saw. A read-only map hashes as its entries do, so
      a frozen group that holds one hashes. Built settings refuse every change: assigning to,
      or deleting, a field of `VoiceSettings` or of any group raises a TypeError of fixed text
      that names `<Class>.<field>` and says settings are read-only once built, never the value
      (`core/settings/base.py`'s `ReadOnlyModel`), where pydantic's own frozen error shows the
      value assigned, a key among them. A group object given to `VoiceSettings`, one made with
      `model_copy(update=...)` included, is validated again (`revalidate_instances`), so its
      checks run and its maps become read-only, and the settings hold a new object, not the
      one given; `VoiceSettings` is not, so a copy of it made with an update still skips
      validation, and the environment checks run again (above). Set aside: naming the
      variable under the prefix, which a group cannot know, built alone or held in a map.
    - The values nobody gave, the agent's: `tts.timeout_s` 6, as `stt.timeout_s`; the limits
      in seconds as numbers; a voice name matching `^[a-z][a-z0-9_-]{0,31}$`;
      `server.ice_servers` as `stun:`, `turn:` or `turns:` URLs with no credentials; each of
      `server.allowed_origins` a scheme, a host and a port only, in the form a browser's
      `Origin` header takes (the scheme in lowercase; the host a name of lowercase letters,
      digits and hyphens between dots, a name in another script in its `xn--` form, a
      dotted-quad IPv4 address with no shorthand, or a bracketed IPv6 address in the short
      form a browser writes, never with a dotted part or a zone; no `:443` for https or `:80`
      for http), any other form, a percent-escape, a backslash or a control character among
      them, refused with a FIX that states the rule and never repeats the value (set aside:
      any address Python parses, which CORS, comparing text, would never match);
      `server.turn_ttl_s` 3600, refused above 86400 (plan 003's criterion);
      `join.max_clock_skew_s` at most 60, since a token verifies until its expiry plus the
      allowance (invariant 7); and each of `server.forwarded_allow_ips` an address or a network
      in its network form (`10.0.0.0/24`; `10.0.0.1/24`, which uvicorn would never match, is
      refused with a FIX naming that form), no wider than /8 for IPv4 or /32 for IPv6, no
      wider than /104 where it overlaps an IPv6 range that carries IPv4 addresses
      (`::ffff:0:0/96`; SIIT's `::ffff:0:0:0/96`; NAT64's `64:ff9b::/96` and its local-use
      `64:ff9b:1::/48`, RFC 8215; and `::/96`), and no wider than /24 where it overlaps 6to4's
      `2002::/16`: a wider entry trusts nearly every peer's `X-Forwarded-For`, as `*` does,
      which is refused too. Each refusal says why, true of its entry, and states the whole
      rule, as the setting's description does (one text, `_PROXY_RULE`, which a test reads
      back against the ranges).
- **Consequences:** a teammate's process keeps its own variables: the library reads only the
  names under its prefix, and a `.env` only when given one. A `.env` written for M1 says which
  names to change. An app sets one key of a group in code without losing the environment's
  others, or builds a typed group from the package root (D-032). Comparing an M1 run with a new
  one lists `logging.level` and `logging.format` (TD-026). `limits.max_call_s` (600) and
  `limits.idle_s` (120) come before M6 by the owner's answer to plan 003's Q4, and the voices
  `abdullah` and `troy` by its Q5. What `from_env` learned, its prefix among it, lives in private
  attributes that a dump drops (TD-041). The design's 7.6 notes the keys built beyond its table.
- **Evidence:** the owner's "Approve all" and "Yes, as Accepted" (plan 002, Q3), 2026-11-01;
  for plan 003's Q3 to Q5, the owner's answer of 2026-11-02, "Yes go with the recommended."
  (plan 003, "The owner's decisions"). The tests: `tests/t2_agentic_voice/core/test_config.py`,
  `test_settings_errors.py`, `test_settings_checks.py`, `test_settings_secrets.py`,
  `test_settings_read_only.py` and `test_settings_ref.py`, and
  `tests/harness/test_isolation.py`.

## D-029 · Serving and identity: the sidecar and the mount, one process per `var_dir`, signed join tokens, the offer secret · 2026-11-02 · Accepted (the owner, 2026-11-01, as the design's 4.5, 5.2, 5.5, 6.5, 7.4 and 11; its Proposed bullet accepted by the owner on 2026-11-04, plan 003)

- **Context:** the design gives a team two ways to serve calls, the sidecar by default and the
  mount for one-worker apps (its 4.5; D-018, question 22); one process per `var_dir`
  (question 5); a caller's identity and consent from a signed, single-use join token (its 6.5;
  question 18); and the call's set-up over HTTP (its 5.5). Its 16.3 lists this entry, with
  Ole5's identity answer (its open question 19), which the owner has not given yet. Plan 003's
  Block 0 laid down the signatures, the identity port and the HTTP bodies; its Tracks C and F
  build them. The fixes after Block 0's review (2026-11-03) gave the HTTP routes their one error
  body and their byte caps; the check of those fixes (2026-11-03) added the one media type a
  route takes, a version check that any client reaches, a code for a candidates `PATCH` before
  the offer, a lifetime for the router's records of its calls, and the bound the used-token
  store keeps a token by, all written below.
- **Decision** (as the design's 4.5, 5.2, 5.5, 6.5, 7.4 and 11 describe it):
  - **The sidecar and the mount.** `serve(factory)` (and `t2v serve`) runs one runtime in a
    process of its own, with one worker. `app.include_router(runtime.router(), prefix=...)`
    mounts it in a one-worker app: the router carries the runtime's lifespan, which FastAPI
    merges, and `combine_lifespans` serves a mount as a sub-application. Every route answers
    "runtime not started" while the lifespan has not run. CORS answers only
    `server.allowed_origins`; in the mount, the app's own CORS middleware answers, and the
    router says so at startup.
  - **One process per `var_dir`.** The runtime's lifespan takes an exclusive lock file under
    `storage.var_dir`, so a second process on the same folder is refused with a FIX line: the
    used-token store is a local SQLite file there, which a second process would break
    (invariant 7).
  - **One identity source.** `VoiceRuntime(identity=...)` takes exactly one `IdentityVerifier`:
    `SignedJoinTokens`, or `DevIdentity`, which serves only `env` dev and loopback clients
    (`Authenticate` waits on the design's open question 19). `router()` and `serve()` refuse a
    runtime with none, and `env` test, each with a FIX line; `t2v dev` alone falls back to
    `DevIdentity`, with a warning.
  - **The join token** is a compact JWT, HS256 only, with no algorithm negotiation. Its claims
    are `sub`, `name`, `locale`, `attrs`, `consent` (`version`, `record_audio`), `jti`, `iat`
    and `exp`, with a `kid` header; any key of the `join.keys` map verifies, and
    `join.current_kid`'s signs; it lives `join.ttl_s` (60 s by default, 120 s at most) within a
    clock-skew allowance, `join.max_clock_skew_s`, and the `UsedTokens` store refuses its `jti`
    a second time. It is signed, not encrypted, so its claims hold no secret.
  - **The offer secret.** `/join` consumes the token once and answers the call's ID, an offer
    secret (random, for this call only), the ICE servers (with per-call TURN credentials when a
    TURN secret is set, inline or in its file) and the protocol version. `POST /offer` and
    `PATCH /offer` both need the call's offer secret, which stops working when the call ends or
    ICE completes; a second offer gets 409; no client's `pc_id` reaches Pipecat. The call ID is
    no credential. The offer secret is never logged, traced or put in an event, and goes only
    to the browser that joined.
  - **Consent in the token.** The caller's consent (`version`, `record_audio`) is carried only
    in the signed join token: no client message sets it, or the caller's identity. With
    `privacy.consent_version` set, `/join` refuses a token whose consent version differs, and
    the version is stamped on the call's report and traces.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on; plan 003's decision
    log and its appendix, "Block 0's reading of the installed packages", have the reasons):
    - The identity port's method is `verify(token, *, join: JoinContext) -> (Caller, Consent)`,
      `JoinContext` holding `env`, the client's address and the runtime's used-token store: a
      verifier is built in the team's code with no IO, while the store is opened in the
      lifespan under `var_dir`. The design's 6.5 has `verify(token)`. `UsedTokens` is async,
      `use(token_id, *, expires_at) -> bool` giving exactly one True to two joins of one token,
      with `aclose()` (D-036). Its `expires_at` is the last instant any verifier could still
      accept the token, its `exp` plus `MAX_CLOCK_SKEW_S` (60 s, the bound on
      `join.max_clock_skew_s`), never `exp` alone nor `exp` plus the allowance configured, so a
      store that prunes at it never lets a token start a second call, after a restart with a
      larger allowance included; and `use()` gives False, recording nothing, for an
      `expires_at` that is not after the store's own now, since a token past its last instant
      is never a first use. Track C's tests: a token replayed after the store pruned it at its
      `exp`; one used under a 30 s allowance, the store reopened, and replayed at its `exp`
      plus 45 s to a verifier allowed 60 s; a use 1 ms late; and two replays on either side of
      the store's clock. `SignedJoinTokens` refuses at construction a `ttl_s` over 120 or a
      `max_clock_skew_s` over 60, as the settings do, since it takes both directly.
      `DevIdentity` refuses any `env` but dev before it reads the client's address, and always
      returns `Consent(version=None, record_audio=False)`.
    - `/join` compares with `privacy.consent_version` only a `SignedConsent`'s version
      (D-035): a plain `Consent` never lets audio be kept, so its version is not compared, and
      `DevIdentity` joins still work in `dev` with the setting given. Plan 003's Track F builds
      the check, after `verify`.
    - Every join key holds at least 32 bytes, refused at verify too, with PyJWT's
      `enforce_minimum_key_length` on for encode and decode (RFC 7518's 3.2). The claims are
      parsed strictly: `record_audio` a JSON boolean, the consent version
      `privacy.consent_version`'s own pattern; a `Caller`'s subject, name and attribute values
      are printable text of at most 256 characters, its locale a BCP 47 tag of at most 35, and
      it holds at most 16 attributes.
    - The offer secret rides in the `X-T2V-Offer-Secret` header or the body's `offer_secret`,
      never in a URL, which logs and traces keep. A `PATCH` with the call's own secret before
      `voice` answered the call's offer (not yet, or refused), after ICE completed or after the
      call ended gets a quiet 409 (`not_offered`, `ice_completed`, `call_ended`), logged at
      DEBUG with no value, which the client ignores once connected; a client sends its
      candidates only once `POST /offer` has answered. `voice` forgets a call once it has ended
      and its peer has closed, and `api` keeps its own record of the calls it joined, so a call
      `voice` has forgotten still gets `call_ended`. `api` drops a record a bounded time later,
      on the runtime's clock (a private `_clock`, `SYSTEM_CLOCK` unless a test gives one, which
      the runtime passes to its calls): a join never offered once its join token's window has
      passed, `join.ttl_s` plus twice `join.max_clock_skew_s` after the join, the longest a
      token valid at the join can still verify, since the router cannot read the token's
      `exp`; and an answered call `FORGOTTEN_KEPT_S` (60 s, the integrator's ruling) after
      `voice` forgets it, counted from the router's first sweep that finds its `phase` None,
      the sweep's period Track F's to set and record, well under that. A request for a call
      whose record was dropped gets 403 `forbidden`, as for a call never joined, so the
      records stay bounded by one token window's joins and the calls `voice` holds. Set aside:
      `voice` keeping ended calls for a fixed lifetime of its own; a callback from `voice` as
      it forgets a call, which changes Track E's contract and `FakeCalls`; and sweeping only on
      requests, under which a record outlives the 60 s when no request comes. `voice` keeps
      Pipecat's `pc_id` behind the call ID and never passes a client's.
    - Each `t2v/1` route first answers a `Content-Type` other than `application/json` with 415
      `unsupported_media_type` before it reads a byte, a parameter such as `charset=utf-8`
      allowed and none at all refused (`is_json` in `api/protocol.py`), since a page on any
      origin may send a form or `text/plain` with no CORS preflight, and a JSON body never goes
      without one. It reads its own body, never past its route's cap in bytes (twice the
      longest values its body holds, plus 4 KiB; `BODIES` in `api/protocol.py`): twice, since
      every field the caps count takes printable ASCII alone, the SDP tabs and line breaks too
      (`OfferRequest.sdp`'s pattern), which JSON writes in two bytes a character at most. A
      `Content-Length` over the cap is refused before a byte is read, and a body that streams
      past it is refused at the cap, each 413 `too_large`, so no body is buffered whole on the
      event loop that paces every call's audio. It parses the body with the model's
      `model_validate_json`, strictly, and answers a refusal with `refusal()`: 400
      `invalid_request`, naming pydantic's error types only. No route declares a model as a
      FastAPI body parameter, since FastAPI's own 422 sends the error's `errors()` back, with
      the token, the offer secret or a candidate's address in it, and in the mount the app's
      handler would answer it.
    - Every refusal and failure of a `t2v/1` route, a crash included, answers one `ErrorBody`
      (`code`, `message`, `notice`, `reference`): a code from a closed list of twelve
      (`invalid_request`, `too_large`, `unsupported_media_type`, `protocol_mismatch`,
      `join_rejected`, `forbidden`, `already_offered`, `not_offered`, `ice_completed`,
      `call_ended`, `not_started`, `internal_error`), a message safe to show that holds no
      value the request sent, a `notice` with `protocol_mismatch` alone (the design's 5.4),
      and a random reference the router logs with the refusal (GP-19). The statuses: 400
      (`invalid_request`, and on `/join` `protocol_mismatch`); 403 (`join_rejected` on
      `/join`; `forbidden` on `/offer` for a secret that is missing, wrong or not this call's,
      a call whose record the router dropped included); 409 (`already_offered` on
      `POST /offer`, which the call's own secret also gets after ICE completed or the call
      ended; on `PATCH` the quiet `not_offered`, `ice_completed` and `call_ended`), so the
      call's own secret never gets 403 while the router holds the call's record; and on every
      route 413 `too_large`, 415 `unsupported_media_type`, 500 `internal_error` and 503
      `not_started`. A success is 200, 200 and 204 (`PATCH` answers no body). No 404 on a
      `t2v/1` route: the secret is checked first, so an unknown call gets 403, and no answer
      shows whether a call exists; 400, not 422, since the router parses, not FastAPI.
      `GET /dev` is no `t2v/1` route: mounted only with `env` dev, it answers a client that is
      not loopback with the server's plain 404, as for a path it does not have. `/join` reads
      the body's top-level `protocol` alone, leniently, before the strict parse and before it
      verifies the token (`version_mismatch` in `api/protocol.py`, through the strict parse's
      own JSON reader, so a key held twice, a byte-order mark or text after the object reads
      the same both times): any value there but the JSON integer 1 (a string, a float, a
      boolean or null among them) gets 400 `protocol_mismatch` with its notice, whatever else
      the body holds, and spends no token, so the stable version check (the design's 5.4)
      reaches a client of any version; a body with no `protocol`, or that is no JSON object,
      goes on to the strict parse. The notice is `MISMATCH_NOTICE`, Modern Standard Arabic and
      English in one text, since a body of another version is read for nothing that names the
      caller's language: the agent's words, for the owner to change (GP-16). A response's
      secrets (the offer secret, a TURN password) are revealed only as it is serialized to
      JSON, as it is sent, never in a python-mode dump or a repr. Set aside: FastAPI's
      `{"detail": ...}`, which carries no code or reference; a nested `{"error": {...}}`;
      `json.loads` for the version check, which takes a body with a byte-order mark that the
      strict parse refuses; and the notice in English alone, or as a new notice kind of the
      declaration, which every preset would have to give.
    - FastAPI's own telemetry is off in both shapes: `serve()` builds its app with `telemetry`
      tracing, metrics and logs off and `auto_configure` false, and an app that mounts the
      router does the same itself (the Ole5 app's server does; `serving.md` tells a team), since
      a mounted router cannot reach the app's object and the library instruments no other
      library (D-023). `serve()`'s CORS lists `POST` and `PATCH` as its methods and
      `content-type` and `X-T2V-Offer-Secret` as its headers, so a page on a listed origin
      passes the preflight either header asks for. uvicorn runs with one worker, no access log,
      no server header, no `env_file` and `log_config=None`, and with proxy headers off while
      `server.forwarded_allow_ips` is empty, trusting them from those addresses alone otherwise
      (`*`, and a network wider than D-028's bounds, refused): uvicorn's own defaults trust
      127.0.0.1 and ::1, so any local client could set its address. `t2v dev` binds 127.0.0.1.
      On Windows, uvicorn runs on a selector event loop (whether a running server takes it is
      UNVERIFIED until Track F runs one), and each peer's close is bounded by a timeout.
    - For its tests, `VoiceRuntime` takes a private, keyword-only `_calls` factory (`VoiceCalls`
      unless given; in no facade), and `VoiceCalls` zero-argument factories for each call's
      speech detector and turn analyzer (Silero and Smart Turn v3.2 from `turns` unless given),
      called once per call, since each of Pipecat's analyzers keeps one stream's state and its
      public constructor loads its own ONNX session, and typed with Pipecat's classes under
      `TYPE_CHECKING` only, so no Pipecat loads at import. So `start` imports onnxruntime and
      warms one pair, the default factories load each model again per call (the review's probe
      on the owner's machine: 85.2 to 102.3 ms for Silero and 106.6 to 134.2 ms for Smart Turn
      after the warm-up), and `VoiceCalls` calls each factory off the event loop
      (`asyncio.to_thread`) before it answers the offer, so no live call's audio waits on a
      join. Track F's tests give `FakeCalls`, and step 16's test a fake speech detector.
    - In M2 the Ole5 app mounts the router in its own FastAPI app, beside its token route
      (behind the owner's access code: plan 003's Q4) and its widget's files, rather than run
      the sidecar, which is its shape once its website mints the tokens (the design's open
      question 19); `examples/minimal` uses `serve()`.
- **Consequences:** a team that runs several workers or replicas runs the sidecar, and a second
  process on one `var_dir` fails at its start rather than share single-use tokens. A team's
  website mints tokens with any JWT library from the documented claims (`serving.md`), and a
  browser client reads one error body on every `t2v/1` route. Until the design's open question
  19 is answered, Ole5's callers get their tokens from the app's own access-code route. The
  media path (UDP, TURN or another transport) is decided by plan 003's network test, in an
  entry of its own.
- **Evidence:** as for D-019 (plan 002, Q3), 2026-11-01; D-018, questions 5, 18 and 22; for
  plan 003's Q4, the owner's answer of 2026-11-02, "Yes go with the recommended." (plan 003,
  "The owner's decisions"). The spike on this machine (plan 003's appendix, step 5): on the
  proactor event loop, 2 or 3 of 16 call closes hung, against 0 of 16 on a selector loop. The
  tests of the bodies and the error body: `tests/t2_agentic_voice/api/test_protocol.py`,
  `test_protocol_caps.py` and `tests/t2_agentic_voice/test_protocol_list.py`, against the
  `t2v/1` fixture; of the used-token bound, `tests/t2_agentic_voice/domain/test_identity_port.py`;
  of the runtime's private calls and clock, `tests/t2_agentic_voice/api/test_runtime.py`.

## D-030 · GP-22: a provider is swapped by a setting, or by passing an adapter object in code · 2026-11-02 · Accepted (the owner, 2026-11-01, as the design's 6.1 and 16.3)

- **Context:** GP-22 says every outside service is reached through a port and an adapter,
  "chosen by a setting, so a provider is swapped by configuration" (D-004; the mechanism is
  D-003's). The design's 6.1 lets a team pass any other adapter as an object in code, with no
  registry and no discovery through entry points, and says that goes beyond GP-22's "by
  configuration", so it needs an entry (its 16.3). M2 builds the first place it happens:
  `Providers` and `VoiceRuntime(providers=...)`, through which `examples/minimal` and plan
  003's integration test pass fake providers.
- **Decision:** GP-22 reads "swapped by a setting, or by passing an adapter object in code". A
  setting (`stt.provider`, `tts.provider`) picks among the library's own adapters
  (`Providers.from_settings`); any other adapter is an object that implements the port, passed
  in code (`Providers.from_settings(settings).replace(stt=...)`). There is no registry and no
  discovery. The ports stay in `domain` and the library's own adapters in `adapters`, where
  ARCH-OWNER keeps each service's client.
- **Consequences:** GP-22's row says so, and this entry amends D-003's bullet on how a provider
  is chosen. A team's own adapter lives in the team's code, outside the library's layers,
  where only review sees it (D-013); the guide's `providers.md`, planned for M4, says how to
  write one. An adapter passed in code is still the port's, so the design's rules for every
  port (cancellation, failures as `ProviderError`) apply to it.
- **Evidence:** as for D-019 (plan 002, Q3), 2026-11-01.

## D-031 · The library's logging, and Pipecat's loguru · 2026-11-02 · Accepted (the owner, 2026-11-02; `logging.pipecat = "forward"` waits for plan 003's Q19; one bullet Proposed)

- **Context:** the design's 3.3 and 10.2 have the library log on the standard library under
  `t2_agentic_voice`, with a `NullHandler`, configuring nothing until an app does, and with no
  call content at INFO and above; M1's logging did not meet that (plan 004's read). D-002's
  bullet on loguru said the plan that installs Pipecat routes loguru through `core/logging.py`
  and gives it to `core`, while the design's 12.2 (its change 3) gives it to `voice`, which
  switches one namespace off; plan 003 asked the owner which (its Q2). Pipecat logs through
  loguru, one logger for the whole process, and its debug lines hold what the caller said
  (plan 003's appendix, step 4, bullet 2).
- **Decision** (the owner's answers, and the design's 10.2):
  - The library's own logging is the design's: its loggers sit under `t2_agentic_voice` on the
    standard library, with a `NullHandler`, never calling `basicConfig` or adding a handler to
    the root logger; an event is a snake_case name with key-value fields, in the call shape
    `get_logger` already had (`log.info("event_name", key=value)`); and INFO and above carry no
    call content, which appears only at DEBUG with `logging.content`, which only `dev` allows.
  - `voice` owns loguru (`[[owners]]`), as Q2's (a) settled it: it switches Pipecat's namespace
    off with `logger.disable("pipecat")` before it first imports any Pipecat module, transitive
    ones included, so Pipecat's import banner never prints, and again at runtime start; `off`
    is `logging.pipecat`'s default, and no sink is added or removed. Pipecat's error frames and
    its transport and ICE failures become library log lines with no call content, and
    `TransportFailed` or `ProviderFailed` events. Plan 003's Track E builds it.
  - `logging.pipecat = "forward"` is not built: plan 003's Q19, asked of the owner on
    2026-11-02, is open. Q2's (a) also said that `forward` re-enables the namespace and
    forwards Pipecat's WARNING and above to `t2_agentic_voice.pipecat`, no sink added or
    removed, which cannot hold: a namespace switched off reaches no sink
    (`loguru/_logger.py`, line 1995), so `forward` must add a forwarding sink, and loguru's
    default sink, which prints to the screen, would then print every Pipecat DEBUG line unless
    it is removed. Q19's options: (a) `forward` adds a sink that forwards WARNING and above with
    the record's level and module but never its text, and removes loguru's default sink if it
    is still installed; (b) M2 builds only `off`, and `forward` waits for a team that asks,
    built then as (a), the agent's recommendation; (c) `forward` leaves the sinks alone, set
    aside because the default sink would print call content (invariant 8). Until the owner
    answers, `logging.pipecat` takes `off` alone, any other value refused at load; `off`
    behaves as Q2 settled it whatever the answer.
  - This amends D-002's loguru bullet: loguru is `voice`'s, not `core`'s, and Pipecat's lines
    are switched off, not routed through `core/logging.py`.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on; plan 003's decision
    log has the reasons): `configure_logging(level, fmt, *, stream=None, loggers=(),
    content=False)`, a helper an app calls, which the design's 10.2 does not name: it puts one
    handler on `t2_agentic_voice` and on each logger it names, replacing the one an earlier
    call put, writing to the stream it is given or else to the standard output of the moment,
    and leaves the root logger and `propagate` alone; unless `content` is on, it holds
    aiortc's and aioice's loggers at WARNING (`hold_transport_loggers()`, which `voice` calls
    at start too), since their lower lines hold SDP and IP addresses. The design's 10.2
    key-value `extra` fields travel in one `extra` key, `fields` (`record.fields`), since a
    `LogRecord` refuses an extra key named like one of its own attributes and the Ole5 app's
    events use `name` and `message`; a field named like a line's own key or a structlog
    directive (`event`, `level`, `timestamp`, `logger`, `logger_name`, `exception`,
    `exc_info`, `stack`, `stack_info`, `_record`, `_from_structlog`) is written as
    `field_<name>`, with one more `field_` while that name is taken, so a log call never
    raises, loses no value, and adds no traceback (set aside: refusing the name, and dropping
    it). Nor can it forge a console line: on the console a field's key or value is written as
    its text's repr, on the line, when that text (a str's, or another object's `str()`) or its
    repr holds a control character (an escape among them), a format character, a line or
    paragraph separator, or a lone surrogate, which no UTF-8 stream writes; an escaped key
    that another field holds takes one more `field_`; the line's own keys are left alone, and
    the JSON format is unchanged (set aside: escaping all that `str.isprintable` refuses,
    which would escape a no-break space in printable text). `get_logger` returns the library's
    own `StructuredLogger` (`debug`, `info`, `warning`, `error`, each taking an event and its
    fields), with no `exception`, `critical` or `bind`, since a traceback is content-shaped;
    structlog only formats the handler `configure_logging` installs, so a console line reads
    as M1's did; `serve()` runs uvicorn with `log_config=None`; and a command run with
    `python -m` logs as `__main__`, so the Ole5 app names `ole5_voice` and `__main__` to
    `configure_logging`.
- **Consequences:** importing the library prints nothing and configures nothing, and a
  teammate's process keeps its own loguru sinks. D-002's heading points here; ARCHITECTURE.md's
  conventions and the roadmap's M2 line say the same, and GP-03, which names the standard
  library and the `NullHandler`, is unchanged. The guide's "Variables to leave unset" names
  `LOGURU_*`, and its `tracing-and-logs.md` (plan 003's Track I) gives the policy. If the owner
  picks Q19's (a), `forward` is added in an entry of its own.
- **Evidence:** the owner, 2026-11-02, in plan 004's read, on the library's logging: "Fix it in
  M2 (Recommended)"; and to plan 003's Q1 to Q6, each put with the agent's recommendation, Q2's
  (a) among them: "Yes go with the recommended." (plan 003, "The owner's decisions"). Q19 is
  among plan 003's open questions, not answered. The tests:
  `tests/t2_agentic_voice/core/test_logging.py`, `test_logging_console.py` and
  `test_logging_import.py`; plan 003's Track E adds invariant 8's tests in a child process.

## D-032 · ARCH-BAN, the owners M2 adds, and the facades `identity`, `server`, `stores` and `events` · 2026-11-02 · Accepted (the owner, 2026-11-01, as the design's 5.1, 5.3, 12.2 and 12.4; one bullet Proposed; its torch check amended by D-086)

- **Context:** the design's 12.4 adds ARCH-BAN, banned module prefixes with exceptions, since
  ARCH-OWNER gives a whole library to its layers and cannot keep Pipecat's provider services
  out of `voice`, nor Pipecat and aiortc out of the apps; D-020 left it for the plan that needs
  it. The design's 5.1 lists the public modules M2 first fills (`identity`, `server`,
  `stores`, `events`), its 5.3 the test that keeps framework types out of public signatures,
  and its 12.2 the layers that own the libraries M2 installs. This entry follows up D-020 and
  D-021. The fixes after the review of plan 003's Block 0 (2026-11-03) widened ARCH-BAN's
  reach and the public-types test, written below.
- **Decision** (as the design's 5.1, 5.3, 12.2 and 12.4 describe it):
  - ARCH-BAN (`scripts/arch_ban.py`, from `poe arch`), read from `harness.toml`'s `[[bans]]`:
    each table names its `modules` (each with every module under it), the `allowed` ones
    inside them, the code it covers (`within`: the library, a part of it, or an app's
    package) and a fix. In the library, Pipecat's provider and model services
    (`pipecat.services`, the speech base classes' modules allowed) and its LLM adapters and
    context aggregators are banned; in `voice/session/`, all of Pipecat; in the apps and the
    examples, Pipecat and aiortc.
  - `[[owners]]`: `loguru` to `voice` (D-031), `jwt` and `sqlite3` to `adapters`, and
    `num2words` to `domain`.
  - The torch check (no `torch` in `uv.lock`), and an import of every public module alone in a
    fresh process (the design's 5.3, point 2, and 12.4).
  - Four facades join `[package] public` and `facades`, each re-exporting the names of the
    design's 5.1 that M2 builds: `identity` (`SignedJoinTokens`, `DevIdentity`) and `server`
    (`serve`, `combine_lifespans`), stable; `stores` (`SqliteUsedTokens`, `MemoryUsedTokens`)
    and `events` (the eight event classes M2 emits, and `CallReport`), provisional. The
    package root gains `VoiceAgent`, `Language`, `Caller`, `Consent`, `Providers` and
    `VoiceRuntime`; `ports` gains `TextToSpeech`, `AudioChunk`, `IdentityVerifier` and
    `UsedTokens` (provisional); `groq` gains `GroqTTS`; `languages` gains `speak_number` and
    `speak_id`.
  - The design's 5.3, point 1: `tests/t2_agentic_voice/test_public_types.py` fails when a
    public signature names a type from `pipecat`, `aiortc`, `onnxruntime` or `groq`.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on; plan 003's decision
    log and appendix have the reasons):
    - ARCH-BAN allows six modules of `pipecat.services`: the design's `ai_service`,
      `stt_service` and `tts_service`, and `settings`, `stt_latency` and `websocket_service`,
      which the speech base classes import in Pipecat 1.15.0. It also bans, from plan 003's
      reading of the installed Pipecat (its appendix, item 18): Pipecat's runner, command line,
      evals and buses (importing `pipecat.runner.run` loads a `.env` with override and removes
      loguru's sinks, and a test finds it out of `sys.modules` after `voice` is imported);
      Smart Turn v2 (torch) and the resampy resampler (numba); its frame logger and logging
      observers, which write call content; and its DTMF aggregator and RTVI, which inject
      caller input past speech-to-text and the session (each pipeline worker runs with
      `enable_rtvi=False`). And, after Block 0's review, the rest of Pipecat's LLM machinery
      (Pipecat Flows, the LLM switchers and `llm_with_backend`, the LLM and UI workers, the
      extensions an LLM runs, the LangChain and Strands processors, and the turn ends an LLM or
      a classifier decides), and the modules that send a call's audio or text to a host outside
      the design's 11, or fetch from one, with no port (the classifiers, the HTTP Smart Turn,
      the serializers and the processor that streams a call's frames through one, the worker
      proxy, the file resolver, the Tone models, and every transport but Small WebRTC, whose
      base transports and video sampler stay allowed), each table with a fix that says what to
      do instead. `tests/harness/test_installed_pipecat.py` recomputes the allowed services and
      transports from the installed source, and walks the installed Pipecat for every module
      that imports an HTTP or websocket client or a banned module, each to be banned or listed
      there as reviewed, with its reason, so a new Pipecat that adds one fails until someone
      reads it. Set aside: listing the other transports one by one, which a new transport in a
      later Pipecat would escape.
    - How ARCH-BAN reads: a ban on part of a package (`voice/session/`) follows that package's
      own imports, relative ones resolved and `TYPE_CHECKING` ones included, through every
      module the ban does not cover, so a session module that imports a library module which
      reaches Pipecat (`voice/calls.py` does, for its analyzers' types) is refused where its
      import is written; a parent package's `__init__` is not followed, or every module would
      reach the root. A literal `importlib.import_module` or `__import__` counts, a relative
      name resolved against its literal package and the `name=` keyword read; a `within` that
      names no module on disk is a HARNESS-CONFIG problem, so no command runs on a ban that
      guards nothing. What Pipecat imports by itself is still not read (TD-043). Set aside: a
      rule that the session imports only `voice.session` and `voice.protocol`, which needs a
      second rule and breaks once `voice.protocol` imports anything new.
    - The torch check and the fresh-process imports run inside `poe check`
      (`tests/harness/test_install.py`), not in CI, while CI waits for a remote (TD-001); each
      import must print nothing, and its child shows every warning once (`-W default`), so a
      warning on import fails it.
    - A name the design's 5.1 does not list is public only where a public signature names its
      type: `ports.JoinContext` (`IdentityVerifier.verify`'s `join`); `events.Event` (what
      `runtime.on` takes), `ModelUsage`, `TurnRecord`, `TurnTimes` and `ClientConnection`
      (`CallReport`'s parts); in `evals`, `turn_ends` and `echo_timings`, which plan 003's
      decision log puts there while `testing` is not public (D-019), with what they yield,
      `TurnEnd`, `TurnTiming` and `EchoTiming`, and `PhraseAudio`, the phrase audio
      `echo_timings` takes (set aside: `ports`, whose protocols reach an outside service, and
      `stores`, where no signature names it); at the package root, beside `VoiceSettings` and
      `get_logger`, the classes of `VoiceSettings`'s twelve groups (`GroqSettings`,
      `ServerSettings` and the rest), `TtsVoice` (what `tts.languages` holds) and
      `StructuredLogger` (what `get_logger` returns), so a team builds a typed
      `VoiceSettings(env=..., server=ServerSettings(...))` from one module; and in `languages`,
      `Pronunciations` (`VoiceAgent.pronounce`'s type, D-033) with `pronounce` and
      `split_clauses`, the pronunciation map and the clause splitter plan 003's criterion asks
      of that facade, and, since the check of Block 0's fixes, `provider_text`, the text a
      text-to-speech provider is sent for a phrase (D-033). One name is public that no public
      signature names: `stores`' `PhraseCache`, the phrase cache (the design's 10.4; its 11
      keeps it under `var_dir` beside the used tokens), so a timing run builds the phrase audio
      `echo_timings` takes as the runtime does, since `testing` never imports `adapters` (the
      integrator's ruling after that check; set aside: `groq`, the cache being no Groq
      adapter, and a builder function in `api`, a second way to build the same thing). D-087
      adds a second such name, for the same reason: `stores`' `ClauseCache`, the clause cache
      (`ClauseCounts`, beside it, is named by its `counts`).
      `speak_digits` is held back, as no public signature names it and no app imports it in
      M2. Set aside: the 5.1 names alone, which would leave public signatures typed by names an
      app cannot import; spreading the settings groups across the facades by topic, which
      leaves half of them with none; and a `settings` facade, a change to 5.1 for the owner.
    - The 5.3 test resolves each annotation with `typing.get_type_hints` and reads every name
      in a public module's `__all__`, then every library class its signature names, in turn: a
      function's parameters and return; a class's bases, fields and annotated attributes, the
      parameters and return of its constructor, of the dunders a caller uses (`__call__`,
      `__enter__`, `__getitem__` and the like) and of each public method, property and cached
      property on it or on a base of its own; a type alias's value; through any type alias or
      `NewType`. A parameter or field whose name starts with `_` is private and not read. It
      also fails when a library class a public signature names is in no public module's
      `__all__`.
    - The package root imports `api.runtime` at once, as it imports every name it re-exports,
      so `import t2_agentic_voice` loads FastAPI (2.94 s and 2.91 s for `fastapi` alone on the
      owner's machine, `python -I`, as plan 003's Block 0 timed it). TD-046 records it, and
      plan 003's Track F removes it.
- **Consequences:** ARCHITECTURE.md's enforcement list and conventions name ARCH-BAN and the
  owners. `tests/t2_agentic_voice/test_facades.py` pins each facade's names and the package
  root's `__all__`, so adding a public name is deliberate. Neither ARCH-BAN nor ARCH-OWNER sees
  an import made inside Pipecat. The `[[restricted]]` rows M2 adds, `SignedConsent` and its
  seal, are D-035's. Of the design's 16.3 harness entry, one configuration per member and one
  invariants register are still to write, each with the plan that needs it.
- **Evidence:** as for D-019 (plan 002, Q3), 2026-11-01. The rules' tests:
  `tests/harness/test_arch_ban.py`, `tests/harness/test_installed_pipecat.py`,
  `tests/harness/test_install.py`, `tests/t2_agentic_voice/test_facades.py` and
  `tests/t2_agentic_voice/test_public_types.py`.

## D-033 · The echo's shape: an agent with a name and its languages, `session.mode`, a fixed frame · 2026-11-02 · Accepted (the owner, 2026-11-02, plan 003, Q3, and the design's 4.3 for the pronunciation map; one bullet Proposed; amended by D-087 for a talker's clauses)

- **Context:** M2 has no talker: the voice session says back what it heard (the design's 16.1:
  "the voice session in echo mode", and `examples/minimal` "as an echo use case"). The design
  gives neither a public form, which is a design choice, so plan 003 asked the owner (its Q3):
  the agent's declaration with only a name and its languages and a setting for the session's
  mode, a runtime argument that M4 would have to deprecate, or an internal stand-in; and
  whether a fixed frame comes before the heard words. The fixes after the review of plan 003's
  Block 0 (2026-11-03) gave the declaration what plan 003's tracks need of it: the
  pronunciation map, each preset's notice texts, and its errors; the check of those fixes
  (2026-11-03) had the session and the phrase cache say text through the map, the cache pack
  and pace its requests, and a phrase hold the unseen characters pasted text carries, all
  written below.
- **Decision** (the owner's answer to Q3, (a) and (i), and the design's 4.3):
  - `VoiceAgent(name, languages=[Language.saudi_arabic(greeting=...), ...])`, built in M2 with
    these fields and the pronunciation map below, and the setting `session.mode`, with `echo`
    its only value in M2. M4 adds the talker, and the talker's fields arrive as optional
    arguments, so an echo agent stays a team's first audio check.
  - `VoiceAgent(pronounce=...)`, the design's 4.3 pronunciation map: each written form, as a
    text holds it, to how each language says it, keyed `ar` or `en`
    (`pronounce={"LT-": {"en": "L T"}}`); the design's 16.1 puts pronunciation in M2.
  - Each echo reply starts with the fixed frame, «سمعتك تقول: …» or "I heard: …", in the
    call's language (D-038), then the heard words; the greeting and the notices, replies too
    (D-037), take none. The frame says the words are the caller's, so the echo never sounds
    like the agent answering or claiming an action (invariant 2). It is a cached phrase (the
    design's 10.4), so it plays as soon as the turn's transcript is in, while Orpheus
    synthesizes the heard words. M2's fixed phrases are in Saudi dialect (plan 003's Q5).
  - **Proposed** (the agent's, beyond the design and Q3, for the owner to rule on; plan 003's
    decision log has the reasons):
    - `VoiceAgent` is `@final` and frozen, and not yet generic (the design's 5.2 has
      `VoiceAgent[Deps]`; `Deps` comes with the talker). Its name matches
      `[a-z][a-z0-9-]{0,63}`, since it names the agent's folder under `storage.var_dir`, and is
      none that Windows keeps for a device (`con`, `prn`, `aux`, `nul`, `com1` to `com9`,
      `lpt1` to `lpt9`), which no folder can take. Its languages are one or more presets with
      distinct tags, the first a call's language when nothing picks another; a call's language
      is fixed at join (D-038). `Language` holds a tag, a greeting, the echo's frame and the
      text of each notice kind (`busy`, `error`, `ended`, the design's 5.5); its presets
      `saudi_arabic` (`ar-SA`), `arabic` (`ar`, MSA) and `english` (`en`) each take `greeting=`
      and may take `notices=`, and set the frame, the Arabic one for both Arabic presets, and
      each notice's text in the language's register: `ar-SA`'s in the Saudi register Q5 chose,
      `ar`'s in Modern Standard Arabic, `en`'s in English. A team's `notices` replace only the
      kinds they name, and a `Language` built without its preset gives all three, its notices'
      FIX saying so, where a preset's says that a kind left out keeps the preset's text. The
      presets return the class they are called on, so a team may subclass `Language`. A
      greeting, the frame, a notice, and a written or spoken form of the pronunciation map say
      something once a provider's text is made of them, and hold no control or format
      character, line or paragraph separator, lone surrogate (which no UTF-8 request or file
      hash can encode) or space other than U+0020, but the no-break spaces U+00A0 and U+202F,
      the joiners U+200C and U+200D and the direction marks U+200E, U+200F and U+061C, which
      pasted text often carries (`domain/text/invisible.py`); the refusal states that whole
      rule, since the team cannot see the character. A caption shows a phrase as written; a
      provider is sent `provider_text`'s form, the no-break spaces made spaces and the joiners
      and marks dropped (below).
    - The pronunciation map's inner keys are checked at run time to be `ar` or `en` (a
      pronunciation names a language by its primary code, which both Arabic presets share),
      not typed as a `Literal`, so an app's map built in a plain `dict` type-checks; its type is
      the `languages` facade's `Pronunciations`, a `type` alias, and the map is read-only.
    - Every failure to build a `Language` or a `VoiceAgent`, `model_validate` and
      `model_validate_json` included, and on a team's subclass of `Language` too, is a
      `ConfigurationError` with a FIX line (the design's 4.2) that names its first failing
      field (its details `{"field": ...}`, None for an input that is no mapping at all, and for
      a text given to `model_validate_json` that is not JSON, whose message is pydantic's,
      which gives a position, never the text, and whose FIX asks for one JSON object of the
      fields, as `model_dump_json()` writes) and never the value; a field a subclass adds is
      named with a FIX to correct it. Only assigning to a built one raises pydantic's
      `ValidationError`, as for every frozen model. Set aside: the settings' collected shape
      (D-028), since a declaration is code the team reruns at once; and a fixed reason for a
      text that is not JSON, as the settings give, which drops the position a team needs.
    - The echo: one voice speaks each reply, the language's (the prototype's D35); an empty
      transcript is said back as nothing and kept on the timeline; speech that starts while any
      reply plays, the greeting included, or within 300 ms after a reply's last clause played
      (D-037), from the speech detector's onset, is not said back, the turn kept on the
      recording and the timeline for M3, so on laptop speakers the agent never echoes its own
      voice (as the prototype's D23 was half-duplex); and only Stop, Esc and `hangup` interrupt
      in M2, the interruption rules being M3's.
    - The notices: the session sends and speaks `error` after a turn it would say back whose
      transcript failed, or an echo one of whose clauses failed, and `ended` when it ends the
      call at `limits.max_call_s` or `limits.idle_s` (plan 003's Q4), hanging up once the
      notice has played or failed, or at once when a stop drops it (D-037). Each goes out as
      `t2v/1`'s `notice`, whose text the client shows, and is spoken from the phrase cache as
      the next reply (D-037), so it plays even when text-to-speech is rate-limited (the
      design's 10.4). `busy` is never spoken: admission control answers it at join, before a
      call has audio (the design's 10.5). Set aside: notices as text only, which would leave
      the cached notices unused.
    - Text built from heard words never reaches the phrase cache, which holds only the fixed
      phrases `PhraseCache.declare(agent)` reads from the agent at the runtime's start
      (`domain/fixed_phrases.py`'s `fixed_phrases`, each a `FixedPhrase` of a text, its
      language and its kind, `greeting`, `echo_frame`, `notices.error` or `notices.ended`):
      each language's greeting, echo frame and its `error` and `ended` notices (not `busy`,
      one request per language that no call plays), so the cache keeps no call content
      (invariant 8). A fixed phrase longer than the text-to-speech's `max_chars` is spoken
      whole: the cache cuts the text it sends with the clause splitter, which cuts inside a
      word only a word longer than `max_chars`, at `max_chars`, and packs the clauses
      greedily, in order, into requests of at most `max_chars`, the clauses of one request
      joined by a space, so a phrase of n characters costs about n / `max_chars` requests; it
      sends them one at a time and joins the takes into one chunk, which the session plays as
      one clause; so the runtime refuses no greeting or notice at its start. A request refused
      as rate-limited waits the delay the provider asked for, at most 60 s
      (`MAX_RETRY_DELAY_S`, and that bound when it asked none), and is sent again at most
      twice (`RETRIES`), the agent's bounds; its next refusal fails `declare` with a
      `ProviderError` (`rate_limited`) whose details name the phrase's kind and language,
      never its text. `declare` returns the requests it sent, none for a phrase its folder
      held. Set aside: refusing such a phrase at start; the session splitting fixed phrases,
      under which every greeting with a comma would cost two requests; one request a clause,
      under which a long greeting of short sentences sent a burst at start that Groq's
      published 10 requests a minute refuses (the check of Block 0's fixes); and a default
      delay of the cache's own, a number nobody gave (GP-16). Caching talker clauses that
      repeat exactly (the design's 10.4) was left for later: D-087 keeps every clause a talker
      call speaks in a cache of its own, the clause cache, never the echo's words, keyed on the
      text sent as this bullet keys a phrase. The phrase cache still holds only the declared
      phrases.
    - The session and the phrase cache, not the text-to-speech adapter the design's 3.1 gives
      them to, say text through the pronunciation map and cut it into clauses. The session
      applies `pronounce` with `agent.pronounce`, in the call's language, to a reply's text
      before it cuts the text with `split_clauses` at the provider's `max_chars`, so each
      clause is measured on the said form; each clause's `Speak` carries the text the
      provider is sent, `provider_text` of the clause, which is never longer and which the
      Pipecat side sends unchanged, so the text-to-speech bridge's TOKEN aggregation sends one
      request a clause (plan 003's appendix, item 9); and the agent's caption shows the said
      form. The phrase cache says each fixed phrase through the map and sends only its
      provider text, keys the phrase's file on that text, the model and the voice, and keeps
      the phrase under its written form, which `audio` finds and captions show. Set aside: the
      text-to-speech bridge making the provider's text, which would split one rule between two
      tracks; and keying a phrase's file on the written phrase, which would play stale audio
      after the map changed.
- **Consequences:** `examples/minimal` is an echo agent (`make_runtime()`) whose tests need no
  key and no network, and may catch `ConfigurationError` around its declaration. M4 adds the
  talker to the same declaration, with no deprecation. The call's language picks Whisper's
  language (`stt.live_language`, D-028) and the voice.
- **Evidence:** the owner, 2026-11-02, to plan 003's Q1 to Q6, each put with the agent's
  recommendation, (a) and (i) for Q3: "Yes go with the recommended." (plan 003, "The owner's
  decisions"); for the design's 4.3, as for D-019 (plan 002, Q3), 2026-11-01. The tests:
  `tests/t2_agentic_voice/domain/test_declaration.py`, `test_declaration_paths.py`,
  `test_invisible.py` and `test_fixed_phrases.py`.

## D-034 · Whisper gets one request per user turn · 2026-11-02 · Proposed (the agent's, plan 003; the design's 13 names a bridge on `SegmentedSTTService`)

- **Context:** Groq's Whisper transcribes a finished clip, with no partial transcripts (D-004),
  and bills each request at least 10 s (the design's 10.4); M1's baseline measured whole clips
  (D-025). The design's 13 puts the speech-to-text bridge on Pipecat's `SegmentedSTTService`,
  which sends one request per VAD segment (`pipecat/services/stt_service.py`, read at 1.15.0 by
  plan 003's step 4): with a 200 ms VAD stop and the owner's pauses of about 0.83 s, a paused
  request would become two requests or more, each billed at least 10 s, of fragments Whisper
  hears without their context. Plan 003's spike asked whether one request per user turn can be
  had.
- **Decision:** the speech-to-text bridge holds a user turn's audio from its start to its end
  and sends it whole, one request per turn. It subclasses Pipecat's `STTService`, not
  `SegmentedSTTService`, and sits after `UserTurnProcessor`: the transport's input, the VAD,
  the turn processor, the bridge, the session bridge, the text-to-speech bridge, the
  transport's output. It opens on the downstream `UserStartedSpeakingFrame` with at least
  0.5 s of the audio before it, closes on `UserStoppedSpeakingFrame`, trims at the last VAD
  stop plus padding, caps a turn's length itself, and gives exactly one result per turn, an
  empty, failed or unusable one included, unless the call ends first, at an `Ending`, a
  `TransportFailure` or the session's `HangUp`: then it drops the turn's held audio and cancels
  a request in flight (D-037). It hands the session a `Transcribing` as each request goes, so
  a request the end cancels is still counted. Smart Turn's stop strategy is given
  `wait_for_transcript=False` explicitly, so a turn's end is the analyzer's alone and the
  session waits for the transcript itself. Set aside: one request per VAD segment, which bills
  every fragment, hides the earlier segments' time inside the caller's speech, and spends the
  published 20 requests a minute of `whisper-large-v3` sooner.
- **Consequences:** whether a paused request is one request is Smart Turn's verdict at the
  pause, not the bridge's: a first clause that sounds complete ends the turn, so plan 003's
  registered request counts keep their upper bounds. A turn that only the silence fallback ends
  carries about 3 s of trailing silence, billed, unless the bridge trims it.
- **Evidence:** plan 003's pipeline spike on the owner's machine, with fake speech services and
  no request to Groq (its appendix, step 5): with `wait_for_transcript` off, run A sent one
  request for an utterance with a 0.86 s pause, 5.84 s of audio holding both parts and the
  pause; run C, that utterance looped for 62.86 s, sent 7 requests, one per turn, two of the
  turns ended by the 3.0 s fallback (request 3: 8.88 s); run B, two complete-sounding clauses
  0.88 s apart, gave 2 turns and 2 requests, Smart Turn calling the pause complete
  (p = 0.942). With `wait_for_transcript` on (run D), Smart Turn said complete at 6.286 s and
  the turn ended only at the stop timeout, at 11.191 s. `UserStartedSpeakingFrame` came about
  0.34 s after the speech began, hence the pre-roll.

## D-035 · SECURITY.md's invariants 7 and 8 brought to the design's 8.1 · 2026-11-02 · Accepted (the owner, 2026-11-01, as the design's 8.1; one bullet Proposed)

- **Context:** the design's 8.1 (D-017) says what the library enforces for each invariant. For
  invariant 7 it adds to the token's own checks a per-call offer secret, so the call ID is
  never a credential, and a lock file, so a second process cannot share the used-token store;
  for invariant 8 it adds a second condition for keeping audio, beside `privacy.record_audio`:
  the recording consent a verified signed join token carries; and it switches Pipecat's loguru
  namespace off by default. SECURITY.md's invariants 7 and 8 predate the design (D-007),
  and plan 003 builds both. Generalizing SECURITY.md to actions and moving it into the library
  as the one register stays with the plan that builds actions (the design's 16.3). The review
  of plan 003's Block 0 (2026-11-03) found that the static check alone let code outside
  `adapters` copy, subclass or rebuild a `SignedConsent`; its fixes are written below. Its
  recheck (2026-11-03) found that pydantic's v1 `copy(update=...)`, an unbound base
  `model_copy` (`Consent.model_copy`, `BaseModel.model_copy`, `super()`), a `__class__`
  assignment and a re-called `__init__` still gave a `SignedConsent` that `allows_recording`
  accepted, and that ARCH-CONSTRUCT's names check missed a class pattern's keyword, a star
  import, and names its own-definition exemption let through; the second round's fixes are
  written below too.
- **Decision** (as the design's 8.1 describes it): invariant 7 holds the token's checks (mint
  and verify, HS256 only, a lifetime of `join.ttl_s`, at most 120 s, within a clock-skew
  allowance, one use of each `jti`, a key map), the offer secret (random, one call's, needed
  by the offer and each ICE update, stopping when ICE completes or the call ends, so the call
  ID is never a credential) and the lock file (one process per `storage.var_dir`). Invariant 8
  holds the two conditions for keeping audio (`privacy.record_audio` on, and the recording
  consent of a verified signed join token), audio never exported to traces, call content
  logged only with `logging.content`, which only `dev` allows, and Pipecat's loguru namespace
  off by default. Each names what enforces it now, and the tracks of plan 003 whose
  adversarial tests will (C, D, E and F), as SECURITY.md words a check not built yet. This
  amends D-007 for these two invariants.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on; plan 003's decision
    log has the reasons):
    - Invariant 7 also holds rules beyond the design's 8.1: a join key of at least 32 bytes
      (D-028, D-029); a clock-skew allowance of at most 60 s, the used-token store keeping a
      token's `jti` until its expiry plus that bound, whatever allowance is configured, and
      never recording as a first use a `jti` whose last instant has passed by its own clock
      (D-028, D-029); and the offer secret never in a URL (D-029).
    - Only a `SignedConsent` counts as the token's consent: a `@final` subclass of `Consent` in
      `core/identity.py`, built in `adapters` alone, and there by `SignedJoinTokens` alone, from
      a token whose signature it verified, as
      `SignedConsent.model_validate(claim, context=CONSENT_SEAL)`. The seal is a bare object
      compared by identity (a copy of it is no seal), given as the validation's context, which
      the class checks after every validation (`model_post_init`). The validation records that
      very instance as sealed, in a module-private registry keyed by its id: each entry holds a
      weak reference to the instance, its `__dict__` and its fields as they were, and goes when
      the consent is collected. Every other layer asks `allows_recording(consent)` and never
      names the class. It is true only for that instance, alive and unchanged since (its exact
      type, its own `__dict__`, each field the same object), when it says `record_audio`. Any
      other consent allows nothing: a copy of any kind, even with no change (pydantic's
      `copy`, `model_copy` by any path, `copy.copy`, `copy.deepcopy`, a pickle), one rebuilt
      by a re-called `__init__`, one re-typed by an assigned `__class__`, one whose fields were
      written in place, and a subclass's. So that the common mistakes fail loudly, these raise
      TypeError: its constructor; a validation without the seal (`model_validate`,
      `model_validate_json`, a `TypeAdapter` of the class, a model with a field of it; the
      seal alone guards those last two); `model_construct`; `model_copy` with an update, and
      pydantic's deprecated `copy` given `update`, `include` or `exclude` (pydantic validates
      none of them, so even the seal's holder builds a changed consent anew); and a subclass,
      as it is defined or, past a mixin that skips `__init_subclass__`, as it is validated. A
      consent that `DevIdentity` or a team's own verifier returns never turns recording on,
      and a `SignedConsent` never equals a plain `Consent` with the same choices.
    - `[[restricted]]` keeps it statically, in two tables (ARCH-CONSTRUCT), each held by its
      `layers` and, new, its `files` (modules of the library, each a path inside the package
      under a layer; every table has both keys, and one may be empty, not both).
      `SignedConsent`'s `classes` row reports a call that builds one outside `adapters`. A
      table that lists `names` instead of `classes`, a new kind, reports any mention of
      `CONSENT_SEAL` outside `adapters/join_tokens.py` and `core/identity.py`, in the library
      or an app. Mentions are read from the module's tokens and constants: any token that is
      the name, read as Python reads an identifier (an import under any alias, an attribute,
      a read, an annotation, a subscript's key, a keyword, a class pattern's keyword); any
      literal that holds it (a string, bytes, an f-string's part, a docstring, escapes and
      joined literals included); and a star import from a module of the row's files or
      layers. The defining module is exempt only because the row names it; no module has an
      own-definition exemption. That only `SignedJoinTokens.verify` gives the seal, inside
      that module, is a review. What gets past both guards is deliberate, and review sees it:
      the seal's name computed at run time, or the seal found without its name
      (`vars(module)`, the garbage collector's referents); memory rewritten through `ctypes`;
      and writes to `core/identity.py`'s own state, its registry or `allows_recording`
      replaced (SECURITY.md, invariant 8). This is the `[[restricted]]` change `harness.toml`
      asks a decision for; ARCHITECTURE.md's conventions and enforcement list name it.
    - Set aside: a private flag on `Consent`, which any layer could set and the check cannot
      see; a constructor that takes the seal, under which pydantic's `model_validate` calls
      `__init__` again without it; the seal as a key of the data, which would be a field held
      on every consent; `core` among the seal's layers, which would let any `core` module
      validate a `SignedConsent`; a private attribute holding the sealed values, which every
      copy carries over, so an unchanged copy would still allow recording, and which any
      layer could set; a weak-keyed map, whose keys compare by equality, so a copy would find
      its original's entry; overriding every copy entry point, which a call through the base
      class skips; a static check of a `TypeAdapter` of the class or a model field of it,
      which the seal guards at run time; an optional `files` key, against `harness.toml`'s
      "Each key is required"; and an exemption for every module that defines a name of the
      seal's spelling.
- **Consequences:** D-007's heading points here. The recorder writes audio only when both
  conditions hold, asking `allows_recording` of the very consent the identity source returned
  (a copy of it records nothing), and never copies or rebuilds a consent; no client message
  can set either condition. What stays the app's is the design's 8.1: minting tokens
  only for signed-in callers, a rate limit on its minting route and one process per
  `var_dir`; the consent wording and its version, the retention in its own Phoenix, and
  deletion requests. SECURITY.md's trust boundaries now also name the variables the call's
  packages read, and say that a browser and the backend on one machine meet over its private
  network addresses, not loopback (plan 003's decision log); the owner has not reviewed those
  rows yet.
- **Evidence:** as for D-019 (plan 002, Q3), 2026-11-01. The tests SECURITY.md's invariants 7
  and 8 name.

## D-036 · The ports beyond the design's 6.1: `aclose`, `AudioChunk`'s fields, `check_language` with no synthesis, `Transcript`'s headroom · 2026-11-03 · Proposed (the agent's, plan 003's Block 0; the design's 6.1 gives none of them)

- **Context:** the design's 6.1 gives the ports' shapes, `SpeechToText` and `TextToSpeech`
  stable (D-021). M2's runtime owns its adapters' lifetimes, one adapter serves every call at
  once, and each call's report keeps the usage and the rate-limit headroom per model (plan
  003's criteria); the lifespan warms the adapters without speaking. Plan 003's decision log
  (2026-11-02) wrote these changes to the ports as Proposed, for an entry after D-035 that step
  12 left out; the review of plan 003's Block 0 (2026-11-03) added the speech-to-text
  headroom, and the check of its fixes (2026-11-03) had `GroqSTT` read it.
- **Decision:**
  - One close for every port that holds connections: `aclose()` on `SpeechToText` and
    `TextToSpeech` (stable) and on `UsedTokens` (provisional), which closes what the adapter
    holds open and returns at once when it holds nothing; whoever built it calls it once, when
    done with it (the runtime as it stops, a run). The eval runner closes its adapter through
    the port, which paid TD-020. Set aside: an async context manager, since `GroqSTT` already
    had `aclose` and the lifespan closes each adapter itself.
  - `AudioChunk` is mono 16-bit PCM, little-endian, `sample_rate` read from the provider's
    audio, never assumed, with `seconds`; a chunk may be empty. A response's usage travels on
    its chunks: `remaining_requests` and `remaining_tokens` (Groq's
    `x-ratelimit-remaining-requests` and `-tokens`) on its first chunk, None on the others and
    on a phrase played from the cache; and `cut_short` on a take's last chunk, a take that came
    back shorter than its text needs, flagged, not made again (plan 003's decision log). It
    checks its input as D-021's types do: no unknown field, whole samples, a rate above 0, no
    negative headroom. Set aside: an attribute on the adapter, which calls served at once would
    race on; and an object `synthesize` returns beside its chunks, which departs from the
    design's `AsyncIterator[AudioChunk]`.
  - `TextToSpeech.check_language` sends no synthesis request: it raises `ConfigurationError`
    for a language the settings give no model or voice, and `ProviderError` when the provider
    refuses the model or the voice; `GroqTTS` returns when the language has a model and a voice
    and Groq lists the model (a GET, which the Groq client's request hook sends with no body).
    A model whose terms are not accepted may show only at its first synthesis, which
    `t2v doctor --synthesize` checks: Groq documents no other way to learn it. This narrows the
    design's "raises naming the missing model, voice, access or terms".
  - `check_language` returns the provider's time as its answer gave it, aware (UTC), or None
    when it gave none (2026-11-04: plan 003's criterion names the clock's skew for
    `t2v doctor`, and the owner ruled "Do it now" on TD-067's fix). `GroqTTS` asks for the
    model list raw (`groq_client.raw_response()`), so that GET carries the raw-response marker
    too, and returns its `Date` (`groq_client.server_time()`: one HTTP-date in GMT, read by
    `email.utils.parsedate_to_datetime`, else None, never an error). `t2v doctor` measures this
    machine's clock against it with no request of its own (api/doctor.py). The wider return
    breaks no adapter that returns None and no caller (the design's 5.4). Set aside: an
    attribute on the adapter, which checks run at once would race on and which doctor could
    read only by naming the adapter's class; and a request of its own for the time.
  - `Transcript` gains `remaining_requests` and `remaining_tokens`, optional and None by
    default, the headroom the provider reported with the answer, so the call's report can keep
    Whisper's as it keeps Orpheus's. `GroqSTT` fills them. The SDK hands back an answer's
    headers only in its raw response, which it gives when the request carries its
    raw-response marker; the Groq client's request hook keeps that marker only for the
    adapter's own call that asks for the raw response (`groq_client.raw_response()` around a
    call through `with_raw_response`, read from a context variable, since the hook runs in the
    calling task), writing the SDK's own value, never one from `GROQ_CUSTOM_HEADERS` or the
    environment, so a transcription request carries one header more, the marker. The adapter
    reads `x-ratelimit-remaining-requests` and `-tokens` from the raw response
    (`groq_client.headroom()`: each a whole number in ASCII digits, else None) and parses the
    transcription as before; Track B can use `headroom()` for `GroqTTS`'s first chunk. An
    optional field breaks no caller of a stable port (the design's 5.4). Set aside: fields on
    the session's `Transcribed`, which already carries the `Transcript`; the report's
    criterion narrowed to the text-to-speech models; a flag on the hook for each adapter,
    which cannot tell the adapter's raw call from a `GROQ_CUSTOM_HEADERS` marker on its other
    requests; and importing the SDK's private constant into library code (a test pins
    `RAW_MARKER` to it).
- **Consequences:** an adapter a team writes for these ports implements `aclose()`; no team has
  one yet, since no tag has been installed. The design's 6.1 does not show these fields, nor
  `check_language`'s return, nor its 6.5 the store's `aclose()`.
- **Evidence:** the types builder's choices in plan 003's decision log (step 10, 2026-11-02),
  and the review's finding on Whisper's headroom (2026-11-03). The tests:
  `tests/t2_agentic_voice/domain/test_ports.py`, `test_text_to_speech_port.py` and
  `test_identity_port.py`; for Whisper's headroom,
  `tests/t2_agentic_voice/adapters/test_groq_stt.py` and `test_groq_client.py`; for the
  provider's time, `test_groq_client.py`, `test_groq_tts.py` and
  `tests/t2_agentic_voice/api/test_doctor.py`.

## D-037 · Agent speech is keyed on replies, and the drop rule covers every reply, the greeting included · 2026-11-03 · Proposed (the agent's, plan 003's Block 0 after its review; beyond the design's 5.5 and 6.6)

- **Context:** the voice session greets the caller once connected, in the greeting the call's
  language declares, before any turn of the caller's exists. Block 0 keyed every clause the
  agent speaks, and its events, captions and playback reports, on the caller's turn number,
  which the speech-to-text bridge counts, so the greeting and the echo of turn 0 would have
  shared a key. The drop rule (D-033) named the echo alone: read so, the greeting leaking past
  echo cancellation on laptop speakers would be said back; read as any speech, every file-fed
  call's clip, fed while the greeting played, would be dropped. And a turn still open when the
  call ends could not get both its transcript and no event after the last command. The review
  of plan 003's Block 0 found the three (2026-11-03), and the integrator ruled on each. The
  check of those fixes (2026-11-03) found that a stop naming one reply spared the replies
  queued after it, which Pipecat's interruption cannot do; that the end's rule left out the
  session's own `HangUp`; and that a request the end cancelled went uncounted; the integrator
  ruled on each again.
- **Decision:**
  - **Replies.** The caller speaks in turns and the agent in replies, numbered apart: the
    speech-to-text bridge numbers the caller's turns from 0 (`TurnId`), and the session the
    agent's replies from 0 (`ReplyId`, in `voice/protocol.py` beside `ClauseIndex`): the
    greeting is reply 0, and each echo and each spoken notice the next. `Speak` keys each
    clause on its reply and its index there, and names the caller's turn the reply answers,
    None for the greeting or a notice. `StopSpeaking` drops every clause the session has asked
    for so far, whatever its reply, its `reply_id` naming the newest, since Pipecat's
    interruption drops every queued frame; no event of a dropped clause follows, one the
    Pipecat side held included, the session counts each dropped reply as done, waiting for no
    event of it, and it hangs up at once if one was the `ended` notice. `ClauseQueued`,
    `ClausePlayed` and `ClauseFailed` carry the reply and the clause alone, since the session
    knows which turn a reply answers. On `t2v/1`, a caller's caption names its turn only, an
    agent's its reply and clause, with the turn it answers when there is one, and a `playback`
    report a reply and a clause. `core`'s `AgentSpeechEnded` and `Interrupted` take an
    optional `turn_id`, None for the greeting or a notice. Set aside: one numbering for turns
    and replies, under which the greeting and turn 0's echo share a key; and a stop that
    spares later replies, re-queuing them after the interruption.
  - **The drop rule covers every reply.** A turn whose speech began (the speech detector's
    onset) while any reply played, the greeting included, or within 300 ms after a reply's last
    clause played, is not answered; it is still closed, transcribed and kept on the timeline.
    The 300 ms count from the reply's last `ClausePlayed`, when its audio left the output
    transport, which a WebRTC call and a file-fed one both know, not from the browser's
    playback report, which comes a jitter buffer later and never in a file-fed call.
  - **The file-fed call** feeds silence until the greeting has played (its last `ClausePlayed`
    or `ClauseFailed`), then the clip's lead (`lead_s`; the registration's 1 s), so the clip
    never overlaps the greeting. The greeting is a fixed phrase, played from the phrase audio
    the calls were built with; the requests that synthesized it are the phrase cache's,
    counted in run T's budget as `PhraseCache.declare` returns them (one for each request it
    packed, none for a phrase its folder held), and `echo_timings` takes that phrase audio
    (`phrases`), so no fixed phrase sends a request there. `turn_ends`' call plays no
    greeting: its phrase audio is silence of no length, so its lead starts once the call is
    connected, and `poe eot`, an offline run, synthesizes nothing. Each command it records
    carries when it reached `Commands.run`, so "the echo's text ready" is the time of the
    heard words' `Speak`. Set aside: an option for a file-fed call with no greeting, which
    would make the measured call differ from a live one; and `turn_ends` taking the phrase
    cache's audio, under which `poe eot` would synthesize the greeting, which moves no turn
    end.
  - **Every request counted.** The speech-to-text bridge hands `Transcribing(turn_id, at,
    audio_s)` as each request goes, and the text-to-speech bridge `Synthesizing(reply_id,
    clause, at)` as it sends a clause's request, each before that turn's or clause's other
    events, whatever comes of the request; `Transcribed.sent_at` and
    `ClauseQueued.requested_at` equal their report's `at`. The session counts each model's
    usage from them alone: a speech-to-text request, its audio seconds, and at least 10 s
    billed a request (the design's 10.4); a text-to-speech request and its `Speak`'s
    characters; a phrase played from the cache is a cache hit. Set aside: counting from
    `Speak`, which counts clauses queued behind at the end or dropped by a stop and never
    sent; and dropping `sent_at` and `audio_s` from `Transcribed`.
  - **The end.** The call ends at the first of an `Ending` or a `TransportFailure` the
    Pipecat side hands, or the session's `HangUp`, whatever ended it. From then the Pipecat
    side starts nothing and finishes nothing: it drops the held audio of a turn still open,
    or closed with its transcript still to come, and sends no request for it, drops every
    clause's queued audio, and cancels any request in flight; it hands the session no
    `TurnClosed` or `Transcribed` of such a turn and no clause event after the end. The
    call's report keeps the turn as unfinished (`TurnRecord.unfinished`, a field of the
    provisional `CallReport`), counts a reply the end cut as done, and counts every request
    that went, a cancelled one included, from the `Transcribing` or `Synthesizing` handed as
    it went. The session's last command is `HangUp`, given at once at an `Ending` or a
    `TransportFailure`; after the end only those request reports come, and the Pipecat side
    then ends the call's stream with `Session.aclose`, once, where the session finishes and
    writes its report, giving no command. Set aside: sending the turn to Whisper after the
    end, which bills a request and hands an event after `HangUp`; not counting a cancelled
    request, which leaves the report's `requests_per_minute` under what the key was asked;
    handing every held event until the stream ends, which would need a rule for each kind
    after the end; `Commands.run(HangUp)` returning once the stream has drained, which
    deadlocks a session that awaits it inside `handle` while events come one at a time; and
    a last event after `HangUp`, which blurs `Ending`'s meaning.
- **Consequences:** plan 003's Tracks D, E and G key the agent's speech on its reply and clause
  (the session, the speech bridges, the widget's playback reports), and Track H counts the
  lead from after the greeting. Track E hands each request's report as it goes and ends each
  call's stream with `aclose`, and Track D counts usage from those reports and writes the
  report there. `voice/session/io.py` says the rules, and the `t2v/1` fixture pins the fields.
  The design's 5.5 (a caption's turn ID) and 6.6 (every event's `turn_id`) do not say so.
- **Evidence:** the review of plan 003's Block 0 and the check of its fixes (2026-11-03). The
  tests: `tests/t2_agentic_voice/test_session_scenes.py` (the greeting with a turn that opens
  while it plays, a call that ends with a turn open, and the stop, hang-up and usage scenes),
  `tests/t2_agentic_voice/test_session_fakes.py`,
  `tests/t2_agentic_voice/voice/session/test_io.py` and
  `tests/t2_agentic_voice/test_protocol_list.py`.

## D-038 · A call's language is fixed at join · 2026-11-03 · Amended by D-103 (the call's language may move, 2026-11-16)

- **Context:** live calls send Whisper the call's language, from the language the caller picks
  in the widget and the token's `locale` (`stt.live_language = "session"`, plan 003's decision
  log). Block 0 gave no `t2v/1` message or body a field for the pick, gave the session no
  language, and said nothing of how a locale such as `en-US` or `ar-EG` meets the agent's tags,
  while the declaration promised a pick in the middle of a call. The review of plan 003's
  Block 0 found it (2026-11-03).
- **Decision:**
  - In M2 a call is held in one language from its join to its end, since the echo has no
    other; the talker, which comes in M4, will pick each reply's (the design's 16.1, reply
    language).
  - `POST /join`'s body takes an optional `language`, the caller's pick, one of the library's
    tags (`ar-SA`, `ar`, `en`), parsed strictly: any other is `invalid_request`. The client's
    language buttons set it before `/join`.
  - `VoiceAgent.call_language(requested, *, locale)` resolves it once, in `domain`: the
    requested tag when the agent speaks it; else the caller's locale from the join token,
    matched in any case, its exact tag first, then the first of the agent's languages whose
    primary language is the locale's primary subtag (`ar-EG` reaches an Arabic preset, `en-US`
    English); else the agent's first language. `/join` resolves it after `verify`, and `api`
    keeps it with the call until its offer.
  - The session's set-up (`CallSetup.language`) and voice's entry point
    (`Calls.answer(..., language=)`, and the file-fed call) carry the resolved `Language`, not
    its tag, so the session reads its greeting, frame, notices and primary code with no lookup.
  - Set aside: a `language` message in `t2v/1` to switch in the middle of a call, which the
    echo cannot use.
- **Consequences:** a `DevIdentity` caller, who carries no locale, gets the agent's first
  language unless a button picks another. `/join`'s body cap holds a tag. The design's 5.5
  (`/join`'s body) does not name the field.
- **Evidence:** the review of plan 003's Block 0 (2026-11-03). The tests:
  `tests/t2_agentic_voice/domain/test_declaration.py` (the pick, then the locale, then the
  first language) and `tests/t2_agentic_voice/test_session_fakes.py`.

## D-039 · `t2v/1`'s data-channel messages, parsed strictly · 2026-11-03 · Accepted (the owner, 2026-11-01, as the design's 5.5; one bullet Proposed)

- **Context:** the design's 5.5 gives `t2v/1`'s messages on the WebRTC data channel, JSON each
  carrying `"v": 1`, from a closed list, as pydantic classes in the library, provisional but
  for the version check at join (its 5.4). Plan 003's Block 0 modelled them in
  `voice/protocol.py` (step 10) and pinned them in a fixture (step 11); D-029 holds the HTTP
  side. The review of plan 003's Block 0 (2026-11-03) found the size bound counted characters,
  and never applied on the path a call takes; the check of its fixes (2026-11-03) found that
  on that path Pipecat has parsed the channel's text before any bound of ours, so neither the
  text's size nor a key held twice reaches the session as sent.
- **Decision** (as the design's 5.5 describes it):
  - Server to client: `hello` (the protocol, in `v`, the call ID and its languages), `state`,
    `caption` (sent per clause as each plays), `notice` (`busy`, `error`, `ended`, with the
    text in the call's language) and `ended` (the reason); client to server: `hello` (the
    protocol, in `v`, and the client's version), `stop`, `hangup` and `client_stats`. `duck`,
    `unduck` and `card` wait for the milestones
    the design's 16.1 gives them. No client message sets the caller's identity or consent.
  - **Proposed** (the agent's, beyond the design, for the owner to rule on; plan 003's decision
    log has the reasons):
    - The client's playback reports are one `playback` message (a reply, a clause, and
      `started` or `ended`), and an agent's caption names its reply and clause (D-037), so a
      report names one clause. The client's `hello` carries `client`, its name and version,
      since `v` carries the protocol. No message is typed `signalling` and none starts with
      `ping`, the names Small WebRTC keeps for itself.
    - A client's message is parsed strictly: one of the client's types, exactly its fields,
      each of its JSON type (no "1" or 1.0 for an integer, no 1 for a boolean), `v` the integer
      1, every size bounded, and, on the text path, a key held twice refused (on the object
      path a call takes, Pipecat's `json.loads` has already kept its last value). The message
      as the session gets it is at most 1024 bytes of UTF-8: on a call's path, the object
      Pipecat's Small WebRTC parsed before handing it on, written back as compact JSON; on the
      text path, the text's own bytes. Pipecat parses the channel's text first, with no bound
      of ours (up to the transport's message size: aiortc advertises 64 KB), and holds the
      messages that come before the call connects, so a message padded with whitespace past
      the bound reaches a call within it. A refusal is an `InvalidRequestError` whose details
      name only its kinds (`too_large`, `json_invalid`, `duplicate_key`, or pydantic's error
      types), never the client's text. Set aside: having `voice` read each message's raw text
      before Pipecat parses it; the object is what Pipecat's `on_app_message` hands on.
- **Consequences:** the session and the widget build against one list, which the fixture
  `tests/t2_agentic_voice/fixtures/t2v_protocol.json` pins, and a change to `t2v/1` changes it
  in the same commit. The design's 5.5 lists neither `playback` nor a caption's reply.
- **Evidence:** as for D-019 (plan 002, Q3), 2026-11-01. The tests:
  `tests/t2_agentic_voice/voice/test_protocol.py` (among them
  `test_a_key_held_twice_reaches_a_call_with_its_last_value` and
  `test_a_message_padded_past_the_bound_reaches_a_call_within_it`) and
  `tests/t2_agentic_voice/test_protocol_list.py`.

## D-040 · Requests per call minute for each Groq model, measured, and the key's headroom · 2026-11-04 · Proposed (the agent's reading of plan 003's step 18 session, for M6's cap on live calls)

- **Context:** the design's 16.3 asks M2 for the requests a call makes in a minute for each Groq
  model, beside the key's limits, so that M6 can set the cap on live calls. Groq publishes its
  developer plan's limits: Whisper large-v3 20 requests a minute, 2K a day, 7.2K audio seconds an
  hour and 28.8K a day; each Orpheus model 10 requests a minute, 100 a day, 1.2K tokens a minute and
  3.6K a day (console.groq.com/docs/rate-limits, read 2026-11-04). The prototype found the key on
  Groq's on-demand tier, 400 requests a minute, not saying for which models
  (`Ole5-chatbot/VOICE_LOG.md`, line 361, 2026-10-27). The owner did not read the key's own limits
  (plan 003's Q17, optional).
- **Decision** (the measurement, the owner's six echo calls of 2026-11-04, 3.45 call minutes):
  - Whisper: 26 requests, one per transcribed turn (D-034): 7.5 a call minute over the session, 4.9
    to 10.1 per call (median 7.2). Each is billed 10 s, for 2.3 s of audio on average (58.6 s sent,
    260 s billed), so about 75 billed seconds a call minute.
  - Orpheus, each model in its own language's calls: 12 Arabic requests in 1.95 call minutes (6.2 a
    minute; 6.1 to 6.5 per call) and 9 English ones in 1.49 (6.0; 4.9 to 7.6 per call), one per
    echo, the frame and the notices from the phrase cache (27 cache hits); about 150 characters an
    Arabic call minute and 140 an English one.
  - The key's headroom, from Groq's rate-limit headers on every answer, which the same page says
    give requests per day and tokens per minute: Whisper 199,999 requests left after each request,
    so a daily limit of at least 200,000; each Orpheus model 99,999 left, so at least 100,000 a day,
    and 49,944 to 49,997 tokens left in the minute, so about 50,000 tokens a minute. The headers
    give no requests per minute and no audio seconds, so the published 20 and 10 requests a minute
    and 7.2K audio seconds an hour stay the bound until the console is read.
- **Consequences:** per day the key's limits are far from binding (the published 100 Orpheus
  requests a day would have held about 16 call minutes), and the headers' daily limits fit the
  prototype's on-demand tier rather than the published table. Per minute they bind, and are not
  known: at the peak of 10 Whisper requests a call minute, the published 20 hold about 2 echo calls
  at once on one key and Orpheus's 10 about 1.6 in one language, while 400 a minute for each model
  would hold about 40 and 60. So M6 reads the key's limits a minute in Groq's console (Q17) before
  it sets the cap on live calls; a cut-off or a long pause adds a Whisper request, and M4's talker
  adds its own model's. Plan 003's estimate (6 Whisper requests a minute, up to 12 with cut-offs,
  and 6 Orpheus requests) holds.
- **Evidence:** the six `CallReport`s under the main checkout's `var/reports/` (each `usage` row's
  requests, audio and billed seconds, characters, cache hits, and the headers' `remaining_requests`
  and `remaining_tokens`; `requests_per_minute`), and plan 003's progress log, 2026-11-04.

## D-050 · Voice for a team's existing agent: a second, agent-led mode, after the Ole5 Voice Agent · 2026-11-02 · Accepted (the owner, 2026-11-02, as the direction and the order; the mode's open choices are decided when its phase is planned; its order and its write rule amended by D-150)

- **Context:** in a meeting the owner relayed on 2026-11-02, a manager set the library's
  ultimate goal: teams install it, plug in their existing LangChain or LangGraph agent, and talk
  to it live, without rebuilding it. D-012 chose a dedicated voice agent, "not a voice shell
  around a chat agent", and D-014 left plugging in a teammate's agent for later. The agent's
  studies that day found that lifting a team's tools into our talker loses what their agent
  does; the owner: "we need to use the agent as is", and "if we can not reliably let their
  agent execute actions with the user permission then we didn't do it as we should". Reading
  LangGraph's source showed a way to do that for writes made through tool calls, without
  changing their code.
- **Decision:**
  - Two modes on one voice layer. The native mode is the talker as designed, for Ole5 and
    every new voice agent. In the agent-led mode a team's LangGraph graph runs as is, on one
    thread per call, behind the same voice layer
    ([agent-led-mode.md](agent-led-mode.md)).
  - The order. The owner, 2026-11-02: "I have decided to finish the first mode (pure voice with
    its tools) first and finish our use-case Ole5. The we can do the one where they can use
    their text-based agents as a next phase to focus on later." On the design: "I think your
    last idea is the most reasonable so record it to return to it later."
  - The direction recorded with it. Their agent makes a write only through a pause before its
    tool step that our yes rule releases, after a read-back of the exact arguments. Their own
    permission design is never relied on alone. Read-only agents are the floor and come first.
    The talker is not built on LangChain or LangGraph.
- **Consequences:** M2 to M7 change by two notes: M5's consent core keeps a place for a second
  executor, and M4's plan weighs keeping fixed spoken lines free of command, yes and listening
  words and the talker's tool list small. The design's progress-line example in 4.4 used two
  wait words and is fixed. D-012 holds for the native mode, and the agent-led mode is recorded
  as a second mode beside it. D-015's thinker keeps "never acts": the agent-led mode is not the
  thinker. The phase's plan settles the open choices in agent-led-mode.md and records the
  amendments it needs (D-012 for this mode, the contract's rows, D-014's later options, the
  thinker's place in D-018's answer 16), each in an entry of its own.
- **Evidence:** [agent-led-mode.md](agent-led-mode.md): approach 2's record, LangGraph 1.2.19
  and langchain 1.4.7 read in their source (nothing was run), and four studies by the agent on
  2026-11-02, each checked by a red team and a fact-checker.

## D-060 · Each reply runs in one cancel scope · 2026-11-03 · Accepted (the owner, 2026-11-03, approving plan 005; one bullet Proposed)

- **Context:** the design's 3.1 gives "one cancel scope per turn", and the roadmap's M3 "the
  cancel scope of every turn: a stop, a correction, or new words cancel the model, the speech,
  and read-only lookups at once"; its 6.4 runs an action's write as a job outside the turn.
  D-037 keyed the agent's speech on replies, numbered apart from the caller's turns: the
  greeting and each spoken notice answer no turn, and a stop drops every reply asked for so far.
  Plan 005, approved by the owner on 2026-11-03, asked for one scope per reply, the work that
  answers a turn starting inside it.
- **Decision** (plan 005's criterion; `voice/session/scope.py`):
  - The session opens one `CancelScope` for each reply it asks for (the greeting, each echo,
    each reply said again, each spoken notice), and the work that answers the caller's turn
    starts inside its reply's scope, whatever that work is: the talker's model stream and its
    read-only lookups from M4, or a team's agent in the agent-led mode (D-050). So a scope takes
    any coroutine, not only the talker's.
  - A stop cancels at once everything working for the replies it drops: `StopSpeaking` drops
    their speech and the text-to-speech requests still queued (D-037's stop path), and each
    reply's scope cancels every task it holds, then awaits them; a scope cancelled starts
    nothing more. The stop also tells the widget (`state`, and the clause it cut: D-065) and
    emits one `Interrupted`.
  - Work started outside a scope is never cancelled by one: an action's write, a job of
    `actions` from M5 (the design's 6.4).
  - **Proposed** (the agent's, beyond the design and the plan; plan 005's decision log has the
    reasons):
    - A stop waits for the scope's tasks at most 100 ms on the call's clock (`CANCEL_WAIT_S`).
      A task that has not ended by then (it suppresses its cancellation, or waits on a worker
      thread, which cannot be cancelled) is logged by its name alone (`scope_tasks_left`) and
      left to end on its own, the scope holding it, so it is never collected mid-run, and
      reading its outcome when it ends; a task's failure is logged by its kind, never its text.
    - A reply's scope is cancelled whenever the reply ends, however: played whole, stopped, or
      cut by the call's end. So M4's talker keeps its reply open while its work runs, or that
      work is cancelled with it.
    - Set aside: a scope per turn, under which the greeting and the spoken notices, which answer
      no turn (D-037), would have none.
- **Consequences:** in M3's echo no task runs inside a scope: a reply's work is its speech and
  its text-to-speech requests, which the stop path drops, so the first tasks a scope holds are
  M4's talker's. A turn whose reply a stop cut before any clause played whole is marked in the
  heard history (D-064), so the agent-led mode can roll it back. The design's 1.2 and 3.1, which
  said "per turn", say "per reply" since plan 005's close.
- **Evidence:** the tests `tests/t2_agentic_voice/voice/session/test_scope.py` (a slow model
  stream and a slow lookup cancelled within the bound on the fake clock, no task left, work
  outside the scope going on), `tests/t2_agentic_voice/voice/session/test_overlap_stop.py` (the
  same through the session, by the rule's stop and by the caller's own), and plan 005's step 9,
  `tests/t2_agentic_voice/test_loopback_interruptions.py` (plan 005's progress log, 2026-11-04).

## D-061 · The two-step interruption, its settings and its rule · 2026-11-03 · Accepted (the owner, 2026-11-03, approving plan 005 and its Q3 and Q4; `interruptions.mode` defaults to `two_step` by the owner's ruling of 2026-11-06, D-068; two bullets Proposed)

- **Context:** Groq's Whisper transcribes a finished clip, with no partial transcripts (D-004),
  so the caller's speech over a reply cannot be read word by word as it comes. The design's 3.1
  and 5.5 give a two-step interruption: the agent's voice lowered at once, then a decision from
  the transcribed overlap; its 7.6 gives the `interruptions` and `words` groups. M2's drop rule
  (D-037) answered no turn that began over a reply, so the agent never answered its own voice.
  Pipecat's own interruptions stay off, and only the session stops speech (D-018, answer 8).
  Plan 005, approved by the owner on 2026-11-03, registered the flow, its settings and a
  starting rule; its Q3 settled the targets, and its Q4 the short output.
- **Decision** (plan 005's criteria and its "The starting rule"):
  - **The overlap.** Under `interruptions.mode = "two_step"`, a turn whose speech began while a
    reply played, or within 300 ms after its last clause played (D-037's tail; none after the
    caller's own `stop`), is an overlap of that reply. The session sends `duck` at once, at the
    speech detector's onset (D-065), and asks for the overlap's transcripts (`HearOverlap`).
    The speech-to-text bridge sends at most two Whisper requests for it: a **window**, the first
    `first_window_ms` (750, plan 002's run W3) counted from 300 ms before the speech began, when
    the speech still goes on by then; and the **whole overlap**, as soon as the speech detector
    hears the speech stop (after `turns.vad_stop_ms`, 200 ms), never waiting for Smart Turn.
    When no speech follows the whole overlap, the turn's own transcript reuses it, with no
    request; when speech follows, the turn sends its own, as any turn does.
  - **The verdicts.** The rule judges the window's transcript, then the whole overlap's; a
    window's verdict decides only when it stops the agent. *Stop:* every reply in progress is
    dropped (`StopSpeaking`, each one's scope cancelled: D-060), `unduck` right after, the clause
    playing captioned again as cut (D-065), and one `Interrupted`; a stop or wait word's turn is
    a command, never said back, while new words or a correction are answered. *Repeat:* stopped
    as above, then the last reply the caller heard said again (D-064). *Go on:* `unduck` once
    the whole overlap's transcript has come, the turn not answered, and an `Interrupted` of
    kind `false`. Every `duck` ends with exactly one `unduck` once its overlap is decided, none
    while another overlap of the call is still undecided; an overlap the call's end cuts gets
    none, and the client restores its volume at the end.
  - **The rule** (the registered starting rule, read on the canonical normalizer's form, each
    listed phrase one word): (1) no words, or text from silence (D-063): go on; (2) a stop or
    wait word anywhere, or the stop word as Whisper mishears it over the agent's voice (one or
    two short Arabic words ending in «قف», «كف» or «غف», with no question or no word): stop;
    (3) a repeat request: stop, then repeat; (4) the agent's own words, each word within one
    edit of a word of the clauses that played in the last `own_words_s` (5 s) or of the one
    playing: go on; (5) listening sounds only: go on; (6) a short output, at most
    `short_words` (2) words under `short_s` (1.6 s) of speech, none a stop, wait, repeat or no
    word, asking no question: go on (Q4, (a)); (7) at least `min_words` (2) real words, a
    listening sound counting as none: stop, a correction when the first is a no word; fewer:
    go on. Its one registered revision (D-068) added a spelling to step 2's mishearings and one
    to the Arabic listening sounds, and moved `short_s` to 1.2 s.
  - **Settings.** The `interruptions` group: `mode` (`two_step` or `drop`, M2's rule),
    `duck_level` (0.25, the prototype's), `first_window_ms` (750), `min_words` (2),
    `short_words` (2), `short_s` (1.2 since the revision; 1.6 as registered) and `own_words_s`
    (5.0). The `words` group adds a team's words to each language's lists (D-062). As
    registered, `mode` was to default to `two_step`, in a commit of its own, only once the
    registered targets held on held-out and on M2's call recordings (plan 005's H3 and C3), a
    target that failed going to the owner with its numbers (GP-18). Two failed on held-out, and
    the owner ruled for `two_step` as the default all the same (afb6864; D-068).
  - **Proposed** (the agent's amendments of the registered rule, each dated and made before any
    result; plan 005's registration has them, (1) to (7)):
    - Step 2 goes on, as the agent's own words, when each stop or wait word heard is exactly a
      word or listed phrase of the clauses that played, another word was heard beside them,
      and every word is the agent's own; step 3 goes on when each repeat word heard, or it
      after «و», is a word of those clauses, or when a repeat-only transcript meets a played
      clause that holds any repeat word; «وقفت» joins step 2's noisy spellings, and the
      spellings only Whisper writes for the stop word count only as a whole short utterance
      (1). The echo says back what it heard, so a reply can hold any word the caller said.
    - A turn said while the agent is silent is read for a whole command: a repeat request,
      with only polite words and listening sounds beside it, says the last reply again; an
      utterance of only stop or pause words is not said back; a sentence that holds one of
      them is answered (2). Such a command, from a turn whose speech began before a reply to an
      earlier turn started, first stops the replies in progress to earlier turns, with one
      `Interrupted`, never a reply to its own turn or a later one (7).
    - "Whisper requests per interruption" counts the window and the whole overlap; the window
      falls due 450 ms after the speech began, so most stop words cost both (3). The dev
      talk-over clips' stops are timed from the detector's stop, the registered stop times read
      on marked stops (4).
    - The rule is applied to the window's text, then to the whole overlap's, whatever the
      window decided; after a window's stop, the whole overlap's verdict decides only what
      follows the stop, its new words or correction answered from the turn's own transcript,
      since a window may hold only a request's first word (5). A repeat the window decided
      waits for the whole overlap, so it never starts while the caller still speaks.
    - When speech followed, in the same turn, the part whose stop, pause or repeat request
      decided the overlap, the turn's own transcript is read with that request taken off (its
      leading command words, and the polite words and listening sounds among and after them):
      after a stop or pause word, a whole repeat request says the last reply again, a stop or
      nothing leaves the turn a command, and anything else is answered, the echo saying back
      only what followed; after a repeat request, what followed is answered only when it is no
      whole command and holds at least `min_words` words, else the repeat stands (6). No
      request is added. After a verdict to go on, the turn's own transcript is judged again
      when speech followed it.
  - **Proposed** (the agent's, beyond the design's 6.6 and 7.6): the `interruptions` keys
    `short_words`, `short_s` and `own_words_s`, the rule's constants made settings;
    `Interrupted.reason`, the step that decided, and an `Interrupted` of kind `false` for each
    overlap that went on; and a rule that raises (a bug) decides its overlap as going on, logged
    by its kind with no text, so its `unduck` follows.
- **Consequences:** under `drop`, M2's session scenes give the same commands as before (GP-18):
  a turn over a reply is still not answered; `two_step` is the default since 2026-11-06, and
  `drop` a team's to choose. The Stop button and Esc stop the agent at once under either mode.
  The design's 7.6 lists these keys, and its 6.6 `Interrupted`'s `reason`, since plan 005's
  close. M4's talker takes over what an interruption means beyond the fast stop (the roadmap's
  M4, "From M3").
- **Evidence:** the owner's answers of 2026-11-03 to plan 005's Q1 to Q7: "Go with your
  recommendation for Q1, Q2, Q3, Q4, Q5 and Q7." The tests:
  `tests/t2_agentic_voice/domain/test_interruptions.py`, `test_interruptions_echo.py` and
  `test_whole_commands.py` (each step, on texts written for the test);
  `tests/t2_agentic_voice/voice/session/test_overlap.py`, `test_overlap_session.py`,
  `test_overlap_order.py`, `test_overlap_after.py`, `test_overlap_follow.py`,
  `test_overlap_stop.py` and `test_commands_alone.py` (the rehearsal's steps 1 and 2 end to end);
  `tests/t2_agentic_voice/voice/test_stt_overlap.py` (at most two requests decide an overlap);
  and plan 005's step 9, `tests/t2_agentic_voice/test_loopback_interruptions.py` (a stop word
  over a long reply reaching the output within 30 ms, at most four 10 ms frames of the reply
  leaving the server's track after it).

## D-062 · The language presets' words, under the owner's ruling on Q1 · 2026-11-03 · Accepted (the owner, 2026-11-03, plan 005's Q1, (a); one bullet Proposed)

- **Context:** the design's 3.1 gives each language preset its stop, repeat, listening, yes, no
  and send words; its 4.3 a team's additions in the declaration (`phrases=`), and its 7.1 and
  7.6 additions in the settings (`words`). The words the rule needs («وقف», «تمام», "okay",
  "wait") are also one-word items of Ole5's golden set, which the test that no item's text is in
  the source refuses; plan 003's Q6 left the presets' words to M3. Plan 005's Q1 offered one
  ruling for the lists written from the prototype's, a ruling per word, or the held-out words
  left out of the presets.
- **Decision:**
  - Q1, (a), the owner's answer of 2026-11-03: one ruling covers the lists, written from the
    prototype's (its `voice/rules.py`, read only: D-010). Each word of them that an item's
    reference or a script line holds as its whole text is an entry of
    `apps/ole5-voice-agent/evals/allowed_in_source.toml` quoting the ruling (16 entries). Those
    items then measure how the rule meets Whisper's mishearings, not whether the word is
    listed.
  - Each preset carries five lists for the rule, by its primary code (`ar` for both Arabic
    presets, `en`): `stop`; `wait`, the words asking the agent to pause, which stop it as a stop
    word does; `repeat`; `backchannel`, the listening sounds; and `no` (`domain/words.py`'s
    `PRESET_WORDS`, the public `Words`). A team adds words in its declaration
    (`VoiceAgent(phrases=Phrases.defaults().extend(stop={"ar": [...]}))`) or in the `words`
    settings group, a JSON map by language code in the environment; a call's lists are the
    preset's, then the declaration's, then the settings', each kind in that order, none twice.
    Yes and send words come with the yes rule (M5).
  - **Proposed** (the agent's, from Track A as its review let it stand; plan 005's decision log):
    - The lists are per script: `ar`'s in Arabic letters, `en`'s in Latin, the Latin spellings
      Whisper writes for Arabic commands in an English call ("wagif", "lahza") among them, all
      written in the rule's form (the canonical normalizer's).
    - The words a preset's fixed phrase holds («ثانية», "say that again", which its notices
      say) are left out of its lists, so the echo of a notice stops nothing; a test holds every
      preset's greeting, frame and notices to it.
    - A repeat word counts only in a whole repeat request, a stop or pause word anywhere, and a
      listening sound is no real word in the rule's step 7. A team's words are brought to the
      rule's form when compared, never refused for their spelling. The spellings only Whisper
      writes for the stop word (`domain/interruption_words.py`) sit outside the lists and count
      only as a whole short utterance.
- **Consequences:** the design's 3.1, 3.3 and 7.6 gave the presets and the `words` group yes and
  send words, which wait for M5, and no `wait` list (3.3 and 7.6 no `repeat` list either); since
  plan 005's close they name the five lists M3 builds. Ole5's app sets no additions so far: the presets hold the
  prototype's words. M4's plan weighs keeping
  the talker's fixed lines free of these words (D-050).
- **Evidence:** the owner's answer of 2026-11-03 (plan 005's "The owner's decisions"). The
  tests: `tests/t2_agentic_voice/domain/test_words.py` (the lists in the rule's form, each word
  once and of one kind; no preset's fixed phrase holds a word its echo would stop the agent on),
  `tests/t2_agentic_voice/voice/session/test_overlap.py` (a call's words: the preset's, the
  agent's and the settings') and `tests/ole5_voice/evals/test_no_item_in_source.py`.

## D-063 · The filter for text from silence, on by default · 2026-11-04 · Accepted (the registered rule F, plan 005)

- **Context:** in M1 every silent, noise and echo clip came back from Whisper with text, such as
  its invented captions (plan 002's Future improvements), and M3's rule must not stop the agent
  for words written over audio that holds none, nor the echo say them back. Plan 005 registered
  the rule F before any run: on plan 002's stored scorecards of R1 and R3, `stt.no_speech_max`
  = 0.5 and the caption list (the prototype's, its `voice/stt.py` lines 35-54, with «موسيقى»,
  music) are on by default if, on both runs, they blank at least 3 of the 9 empty-reference
  variants and none of the 222 speech variants.
- **Decision:** a transcript is text from silence, and counts as no words for a turn and for an
  overlap, when it holds no word at all, when Whisper's `no_speech_prob` for it is above
  `stt.no_speech_max`, or when it is, whole, one of the captions Whisper invents for silence or
  noise (`domain/silence.py`'s `CAPTIONS`, under `stt.caption_filter`). F held: on both R1 and
  R3, the threshold and the list blank 6 of the 9 empty-reference variants and none of the 222
  speech variants, with no request spent. So the defaults moved in a commit of their own
  (2b901fd; GP-18): `stt.no_speech_max` 0.5 and `stt.caption_filter` on. A turn so heard is said
  back as nothing, and an overlap so heard goes on (the rule's step 1, D-061). Beside it, a
  clause with no letter or digit is never sent to text-to-speech (TD-060). The rule's one
  registered revision moved the threshold to 0.55, F's keep rule still holding there (6 of the
  9 and none of the 222, on R1 and R3), after a window holding a stop word had been blanked at
  0.523 (D-068).
- **Consequences:** a caption matches only whole, so a request that holds a caption's words is
  never blanked by the list. `stt.no_speech_max` unset turns the threshold off, and
  `stt.caption_filter = false` the list. The scorers' own measure of text from silence
  (`silence_output`, D-022) is unchanged. The design's 7.6 lists both keys since plan 005's
  close.
- **Evidence:** plan 005's progress log, 2026-11-04 and 05 (F, on R1's and R3's stored
  scorecards). The tests: `tests/t2_agentic_voice/domain/test_silence.py` and
  `tests/t2_agentic_voice/voice/session/test_turn_filter.py`.

## D-064 · The history of what the caller heard, and the repeat · 2026-11-03 · Accepted (the owner, 2026-11-03, approving plan 005; one bullet Proposed)

- **Context:** the design's 3.1 gives "a history of only what was heard", the roadmap's M3 "the
  history keeps only what the user heard, clause by clause", and the rehearsal's step 2
  ([DESCRIPTION.md](../project/DESCRIPTION.md)) asks the agent to say its last reply again. M4's
  talker takes its context from what the caller heard, not from what it asked to say, and the
  design's 6.6 gives `AgentSpeechEnded(text, played_fraction)`.
- **Decision** (plan 005's criteria; `voice/session/history.py`):
  - The session keeps, for each of the caller's turns, its heard words and what became of it,
    and for each of the agent's replies its clauses, each `played` (its `ClausePlayed` came),
    `cut` (playing at a stop or at the call's end, with the share of its audio played) or
    `unplayed`. A clause's words are never split: Orpheus gives no word times.
  - A repeat request (D-061) says again the last reply the caller heard any of, the one a stop
    just cut included, every clause of it, as the reply answering the request's turn, a
    command that is never said back. The `CallReport` (each turn's `said`) and
    `AgentSpeechEnded(played_fraction)` read the history, and M4's talker will take its context
    from it.
  - **Proposed** (the agent's, beyond the design; plan 005's decision log):
    - A turn's fate is one of `pending`, `answered`, `cut` (its reply cut after a clause played
      whole), `rolled_back` (cut before any did), `command` (a stop, pause or repeat request),
      `went_on` (an overlap the reply went on through), `dropped` (the drop rule) or
      `unfinished` (the call ended first); `rolled_back` marks a turn the agent-led mode (D-050)
      can roll back.
    - A clause counts as heard at its `ClausePlayed`, as D-037's tail counts. A cut clause's
      share is the agent's audio the output sent since it began playing, over its length
      estimated from the call's clauses played so far by their captions' characters (0.07 s a
      character before any played); a reply's `played_fraction` counts its clauses by
      characters.
    - The repeat says the reply again from its text: a fixed phrase (the echo's frame) from the
      phrase cache, the rest through text-to-speech, so it costs the reply's requests again.
      Keeping the reply's audio to play it again is set aside: a new store of agent audio,
      while a cut reply's audio was never all made; a debt row if Orpheus's limits bind in the
      live calls.
- **Consequences:** the history is the session's own and not public in M3: a team reads it
  through the `CallReport` and the events. The design's 6.6 gives `played_fraction` without
  saying how a cut clause's share is measured.
- **Evidence:** the tests `tests/t2_agentic_voice/voice/session/test_history.py`,
  `test_overlap_stop.py` (a cut clause's share, at a stop and at the call's end),
  `test_commands_alone.py` and `test_overlap_follow.py` (the repeat).

## D-065 · `t2v/1`'s `duck`, `unduck` and a caption's `cut`, and push-to-talk in the client · 2026-11-03 · Accepted (the owner, 2026-11-01, as the design's 5.5 and 16.1, for `duck`, `unduck` and push-to-talk; one bullet Proposed)

- **Context:** the design's 5.5 gives `duck` and `unduck` as "step one of an interruption", which
  D-039 left for the milestone that builds them, and its 16.1 a push-to-talk fallback in the
  client for M3. Plan 005 gave `duck` its level and a caption a `cut` mark, the protocol's
  fixture changing in the same commit (D-039).
- **Decision:**
  - Server to client: `duck` (`level`, from 0, silent, to 1, unchanged:
    `interruptions.duck_level`), sent at once when an overlap opens; `unduck`, sent once the
    overlap is decided, right after the stop when it stopped the agent (D-061). Both go as
    urgent transport messages, which a stop never drops (D-037), and only under `two_step`.
  - Push-to-talk in the reference client, off by default (`pushToTalk`, a property, and
    `talk(held)`): the microphone's track sends sound only while the page holds it, silence
    otherwise, and the call goes on; it sends no message. Ole5's widget has a switch for it,
    held with Space or a button: the fallback when the agent's voice comes back through a
    laptop's speakers.
  - **Proposed** (the agent's, beyond the design's 5.5; plan 005's decision log):
    - A caption's `cut`: under `two_step`, an agent's clause that a stop (the rule's, or the
      caller's Stop button) cut while it played is captioned again with `cut: true`; a caller's
      caption is never cut, and the model refuses one.
    - The reference client lowers the audio element's volume in one step, to the call's
      starting volume times the level, and restores it on `unduck`, on its own `stop()`, on a
      new reply's first caption and when the call ends, so no reply plays lowered whatever
      reaches it; each change is a `volume` event to the page, not a message. A cut caption
      ends its clause's playback report.
- **Consequences:** `tests/t2_agentic_voice/fixtures/t2v_protocol.json` pins `duck`'s level and
  a caption's `cut`; a client of `t2v/1` that ignores them still works, at full volume and with
  plain captions. The voice is lowered at the detector's onset, about 0.34 s into the speech
  (D-034's spike); the prototype found lowering better than pausing for what Whisper hears
  (`Ole5-chatbot/VOICE_LOG.md`, D53). The design's 5.5 gives `duck`'s level and the `cut` mark
  since plan 005's close.
- **Evidence:** the owner's approval of the design, 2026-11-01 (D-017, D-018). The tests:
  `tests/t2_agentic_voice/voice/test_protocol.py`, `tests/t2_agentic_voice/test_protocol_list.py`,
  `tests/t2_agentic_voice/test_browser_interruptions.py` and `tests/ole5_voice/test_widget.py`,
  which read the client and the widget as text; plan 005's live calls try them in Chrome.

## D-066 · `stt.live_language` stays `session` · 2026-11-04 · Accepted (the registered rule L, plan 005, as plan 003 registered it; a third value, `classified`, added by D-086)

- **Context:** a live call sends Whisper the call's language, fixed at join (D-038), under
  `stt.live_language = "session"`; `auto` sends none, for Whisper to detect it. Plan 003
  registered its runs R5 to R7 and their rule, with its Q15 for an outcome the rule leaves
  open; the owner moved them to M3 on 2026-11-03, and plan 005 kept the registration (its L),
  Q5 settling Q15 as (a) if the rule left it open. The noise had been measured on one evening
  only (D-024, TD-032).
- **Decision** (the measured numbers, as registered): on M1's dev split (66 items, 231
  variants), at one measurement commit (089fae9), A1 (`whisper-large-v3`, the item's label as
  the language) in R5 and R6 and A3 (no language sent) in R7, run R5, R7, R6 in that order:
  R5 99 of 231 right, R7 83, R6 99; each run 236 requests and $0.0748, no retry.
  - The noise first: R5 against R6, 0 items better and 0 worse (p = 1.0), so d = 0 again, on
    another day than D-024's.
  - The rule: A3 is worse beyond the noise in both comparisons, R7 against R5 and against R6, 0
    items better and 11 worse (p = 0.0010), the Saudi items and the laptop's worst, listening
    sounds and confirmations most. So `stt.live_language` stays `session`, where it already
    was, and no file changes; Q5 is not reached.
- **Consequences:** a call keeps sending Whisper the language it joined in, which the widget's
  language buttons pick. R7's smoke step read Groq's `language` as a name ("Spanish" for a
  Saudi listening sound), not a code (TD-011), which matters only under `auto`. Every number
  describes one speaker, the owner (D-006). R7 began 50 minutes after R5 ended, the laptop
  having slept, within the registered "at least 15 minutes".
- **Evidence:** the history lines of R5, R7 and R6 (`apps/ole5-voice-agent/evals/history.jsonl`),
  their scorecards under the main checkout's `var/runs/`, and plan 005's progress log, 2026-11-04
  and 05.

## D-067 · A hold after Smart Turn's "complete", 600 ms by the owner's ruling, the default once held-out confirmed it · 2026-11-05 · Accepted (the owner, 2026-11-05, over plan 005's E; `turns.complete_hold_ms` 600 by default since held-out E confirmed it the same day)

- **Context:** M2's end-of-turn baseline (E1, plan 005's progress log, 2026-11-04): with the
  default turn settings, Smart Turn cut 22 of the 23 dev paused requests, scoring the owner's
  pauses inside a request as complete (a median probability of 0.97 over 45 pauses) as it
  scores the true ends (0.96), so no threshold separates them; the pauses, as the speech
  detector hears them, last 220 to 720 ms. The owner had asked for the turn defaults to be
  tuned in M3 (Q6, (b)), and bounded how much later every turn may end at 600 ms at the median
  (Q8, (a), 2026-11-04: "Make it up to 600ms, it might change later if we found that its not a
  good choice."). Plan 005's E was amended before any arm ran ((8) and (9)): the arms Ea, Eb
  and Ec, a hold of 300, 500 and 600 ms after Smart Turn's "complete", cancelled when the
  speech resumes, the threshold staying 0.5; of several arms that pass, the one with the
  smaller median delay; held-out confirms by its aggregates before a default moves.
- **Decision:**
  - A new `turns` key, `complete_hold_ms` (at most 1000; 600 by default since held-out E, below):
    a turn Smart Turn judged finished ends only once the hold has passed with no speech; speech
    that resumes within it,
    as the speech detector hears it start, cancels the end, and Smart Turn judges again at the
    next pause, hearing the whole turn. It acts on the turn's end alone: the detector's 200 ms
    stop, which an overlap's decision waits on (D-061), is never delayed, and the silence
    fallback (`turns.smart_turn_stop_ms`) still ends a turn at once. At 0 a turn's end is
    Pipecat's own.
  - The runs, offline and with no spend, on dev's paused requests (51 variants, 20 items) and
    the secondary set (223 variants), with no miss in any: paused cut-offs E0 51 and 50 (its
    noise, 1 verdict of 51 and 1 of 223), Ea 39, Eb 22, Ec 9; against E0 by item, Ea 10 better
    and 0 worse (p = 0.0020), Eb 16 and 0, Ec 19 and 0; the median delay over timed variants,
    E0 none in its first run and 290 ms in its second (one variant), Ea 640, Eb 851, Ec 942 ms.
    The registered tie-break kept Ea, with 39 of 51 paused requests still cut.
  - Asked which hold should become the default, the owner, 2026-11-05: "600 ms". So Ec is the
    arm kept, by the owner's ruling over E's tie-break and over its 600 ms bound as read
    against E0's second run (+652 ms on its one timed variant; +466 to +600 ms read on every
    variant's first turn end at or after the owner's mark).
  - `turns.complete_hold_ms` was to become 600 by default, in a commit of its own, only once
    held-out E confirmed Ec by its aggregates (no more cut-offs than E0's). It did, the same
    day: on held-out's 28 paused variants of 10 items, E0 cut 27 and Ec 5, with no miss in
    either, Ec's delay a median of 933 ms (1,005 at the 90th percentile). So the default moved
    to 600 (8f1d762, merged as 35a82a0).
- **Consequences:** with the hold, every turn ends about that much later, and the echo (M4's
  answer) after it; a stop over the agent is not slowed. The hold rests on Pipecat 1.15.0's
  private paths (`voice/turn_hold.py` names them), which tests drive through the real strategy,
  and a Pipecat upgrade checks them. `turns.smart_turn_threshold` (0.5, Smart Turn's own) is a
  key too, with no arm moving it. E0's first run's Smart Turn decisions took about 220 ms
  against about 60 in its second, cause unknown. Smart Turn fine-tuned on the owner's turns
  stays in the roadmap's "Planned later". The design's 7.6 lists both keys since plan 005's
  close.
- **Evidence:** the history lines of E0 (twice), Ea, Eb and Ec, and of held-out E0 and Ec
  (`apps/ole5-voice-agent/evals/history.jsonl`), plan 005's progress log, 2026-11-04 and 05, and
  the owner's words in its "The owner's decisions". The tests:
  `tests/t2_agentic_voice/voice/test_turn_hold.py`, `tests/t2_agentic_voice/voice/test_turns.py`
  and `tests/ole5_voice/evals/test_eot.py`.

## D-068 · The registered results of the two-step interruption, and `two_step` the default at a plateau · 2026-11-06 · Accepted (the registered measurement and the owner's ruling, plan 005)

- **Context:** plan 005 registered, before any result, the targets of the two-step interruption
  (D-061; the owner's Q3, 2026-11-03), each to hold on O1's dev variants, on H3's held-out
  aggregates and on C3, M2's call recordings imported as golden items; O2, O1 again at the same
  commit, measured the noise. The arm: the replay (`AudioCall`, the `evals` facade) at real-time
  pace with the real `GroqSTT` (`whisper-large-v3`, the item's label as the language), a fake
  text-to-speech whose reply outlasts the clip, the clip 1 s into the reply, under
  `interruptions.mode = "two_step"`. The rule could be revised once after O1 and O2, as a dated
  amendment scored offline on their stored transcripts, before H3; a target still failing then
  went to the owner with its numbers, and `mode` was to default to `two_step` only once every
  target held.
- **Decision** (the measured numbers, one speaker, the owner: D-006):
  - **O1 and O2** (dev, at 35a82a0, O2 begun 62 minutes after O1 ended): 163 variants of 62
    items each, 128 right in both, no failed request, every variant on its first attempt; 324
    and 323 Whisper requests, $0.0999 and $0.0996. The noise: none of the 163 verdicts differs,
    and the marked stops' median moved from 393 ms to 435 ms.
  - **The revision** (amendment (10), registered after O1 and O2 and before its score; 8c44503,
    merged as 1d1cc97): `stt.no_speech_max` 0.5 to 0.55, F's keep rule still holding there
    (D-063); «وكيف» added to the stop word's mishearings and «كامل» to the Arabic listening
    sounds, each a spelling Whisper wrote for the owner's word; `interruptions.short_s` 1.6 to
    1.2 s. Scored on O1's and O2's stored transcripts, two verdicts changed in each run, both from
    wrong to right: 130 of 163 right. The new bound decided no verdict, since the rule times the
    session's speech, 0.79 to 0.97 s for the request it aimed at (the progress log's
    `Deviation:` line). Not revised, as no list or bound reads them without fitting a single
    take: «وانجح» and «حلو» for stop words, «اه» and «مشكلت» for repeat requests.
  - **H3** (held-out, once, aggregates only, at 1d1cc97; $0.0330): 62 variants of 24 items, 47
    right, no failed request. No variant that should let the reply go on stopped it (0 of 26),
    and 25 of the 36 that should stop it did.
  - **The targets,** on dev (O1 and O2, then the revision scored on them) and on held-out (H3):
    - Whisper requests per interruption, at most 2: **held** (a mean of 1.955 on dev and 1.926
      on held-out, in code at most 2).
    - From the end of the stop word to silence, on the marked stops, a median of at most 700 ms,
      a 90th percentile of at most 1,000 and none over 1,500: **held**. Dev's 11 marked stops: a
      median of 393 and 435 ms, a 90th percentile of 425 and 639, at most 494 and 751; held-out:
      486, 542 and 556.
    - Every «وقف» at normal volume stops the agent: **failed** on dev, 4 of 6 (Whisper wrote
      «وانجح» and «وكيف» on the laptop), 5 of 6 after the revision; not readable from
      held-out's aggregates.
    - At least 90% of the stop and pause words stop it: **held on dev** after the revision (34 of
      39, 87.2%, then 36 of 39, 92.3%); **failed on held-out**, 10 of 18 (55.6%).
    - At least 90% of the requests over a reply stop it: **failed** on dev, 60 of 74 (81.1%:
      every request and correction, 2 of 7 short requests, and 11 of 19 repeat requests, none
      of them repeated), unchanged by the revision; and on held-out, 15 of 18 (83.3%).
    - At most 10% of the listening sounds stop it: **failed on dev**, 5 of 38 (13.2%), unchanged
      by the revision; **held on held-out**, 0 of 19.
    - No echo, silence or noise variant stops it: **held** (0 of 12 on dev; none on held-out).
    - Nor the agent's own words, where their text is known: **not measured**, no such variant
      having opened an overlap in any run.
    - C3: the three dev call items were right in O1 and O2; the held-out one is read only in
      its group's aggregate.
  - In O1 and O2 every stop word and listening sound opened an overlap, so the speech detector's
    miss of a short word (TD-092) was not seen. The paid runs spent $0.4570 by H3, of the $5
    cap (Q7).
  - **The owner's ruling,** asked after H3 whether to make the two-step interruption the default
    and close at a plateau after the live calls, or keep it off and revise again on fresh
    recordings, 2026-11-06: "Yes make it the default and close. We might test other STT
    providers later and see if it any different, but this for another time and not in this
    milestone. Lets do the calls and Finnish M3". So `interruptions.mode` defaults to
    `two_step` (afb6864, merged as f9500be), the targets that failed accepted, and M3 closes at
    a plateau (evaluation.md, "Closing at a plateau"). The live calls passed the same day: "It
    is good, Everything works as intended", the owner's one complaint being Whisper's
    mishearing of short Arabic words.
- **Consequences:** a caller can stop the agent, or ask it to repeat, by speaking over it, and on
  held-out it never stopped when it should have gone on; what it misses, Whisper misheard: short
  command words, Saudi and MSA, and repeat requests seldom read as repeats. The Stop button and
  Esc stay the sure stop, and `drop` keeps the half-duplex call for a team that wants it. Every
  number describes one speaker on Ole5's golden set; a team measures its own callers with
  `AudioCall`. The owner, 2026-11-06, on what comes next: "The thing is that we don't really
  want to rely on "five or six command words" to interact with the system, our next step should
  be understanding the user request flexibly, but I think this is out of M3 scope." Plan 005's
  Future improvements put that first, then what would let the word rule, the fast path, hear
  short command words better.
- **Evidence:** the history lines of O1, O2 and H3 (3dbab64, 614ef41 and dc27b79, in
  `apps/ole5-voice-agent/evals/history.jsonl`), their scorecards under the main checkout's
  `var/runs/`, plan 005's progress log (2026-11-05 and 06) and its "The owner's decisions". The
  tests: `tests/ole5_voice/evals/test_overlap.py` (the `reference` answerer scores every committed
  overlap right at 0 ms, inside `poe check`) and `tests/ole5_voice/evals/test_overlap_score.py`.

## D-069 · A chat model decides the short overlaps the rule would let go on, on two or more words · 2026-11-08 · Accepted (the owner's ruling on run U, Q28 in plan 006, over run U's keep rule)

- **Context:** the two-step interruption's rule (D-061) lets a short overlap go on at its steps 6
  and 7 (`short_output`, `too_few_words`), so a caller who says «أبغى موظف» ("I want an employee")
  over a reply is ignored (run S's s09, 2026-11-08). Run U asked what a chat model would do with
  the overlaps the rule leaves there: on O1's 35 uncertain overlaps of 19 items, 15 of which
  should stop, U0 (the rule) got 20 right and stopped none of the 15; U2, `gpt-oss-120b` at low
  reasoning, got 25 right and stopped 8 of the 15, at a median of 177 ms, but failed run U's keep
  rule (the sign test: 3 items better, 2 worse), stopping 3 listening sounds, all single words
  («إيه؟» twice and a garbled one). On overlaps of two or more words only, U2 stopped 5 of the
  15, none wrongly, on O1's data. Asked after run U (Q28), the agent recommended the model on two
  or more words, single words keeping the rule; the owner chose that, over the keep rule.
- **Decision:**
  - The rule's steps stay as they are. When it goes on for `short_output` or `too_few_words` on
    the transcript that decides an overlap, and that transcript holds two or more words as the rule
    splits them (`domain/uncertain_overlaps.py`'s `is_uncertain`), a chat model decides,
    `gpt-oss-120b` at low reasoning, 256 output tokens, within 1 s on the call's clock. A single
    word, a window's transcript and the rule's own stops send nothing.
  - Off unless the agent asks: `VoiceAgent.ask_on_uncertain_overlaps`, False by default (a field
    on the declaration, not a setting, since every path through `talker_agent`, the server, run S
    and run T included, holds the agent, and `core/config.py` is near its size cap). Ole5's talker
    sets it; the echo, with no chat model, cannot.
  - The prompt that ran (run U's) moved into the library, so the eval and the call share it, the
    request is one of the call's chat requests (counted as the talker's are), and it runs in a
    cancel scope of the overlap's own, off the session's step lock, its verdict applied as a step
    of its own (`voice/session/overlap_ask.py`): the reply plays on, ducked, the overlap undecided
    until then, and the turn's own transcript waits for it.
  - `stop` stops the agent as new words, reason `model`, the turn's words going to the talker;
    `go_on`, anything else, a failure or the timeout leave the rule's verdict, logged by kind
    with no text. Each overlap still ends with exactly one `unduck`; a stop or the call's end during
    the wait cancels the request and nothing more happens.
- **Consequences:** a short request over a reply can now be answered; a two-word listening sound
  costs at most a model's answer (a median of 177 ms, 1 s at most) before the voice comes back,
  ducked meanwhile, and a request of Groq's per overlap so asked. No held-out replay was run: the
  numbers above are O1's dev data, the rest of the check being on the call's fakes.
- **Evidence:** run U's history line (at aedce08, in `apps/ole5-voice-agent/evals/history.jsonl`) and
  plan 006's progress log of 2026-11-08 and its Q28. The tests:
  `tests/t2_agentic_voice/voice/session/test_overlap_ask.py`,
  `tests/t2_agentic_voice/voice/session/test_overlap_ask_wait.py`,
  `tests/t2_agentic_voice/domain/test_uncertain_overlaps.py` and
  `tests/ole5_voice/test_uncertain_overlap_call.py`.

## D-070 · With a talker, a reply is kept while a newer turn of the caller's is open · 2026-11-07 · Accepted (the owner's ruling, Q19 in plan 006)

- **Context:** a turn the caller begins while nothing of the reply plays is no overlap of it
  (D-068's amendment 7), so when a search ended while the caller still spoke, the progress line
  and the first clauses played over them until their turn closed.
- **Decision:** from the newer turn's `TurnOpened` until it is taken, nothing more of that reply
  plays and what its talker gives is kept, in order. Heard with words, the turn stops the reply
  and both turns are answered; heard as nothing, or failed, what was kept plays. A stop or pause
  said whole stops it. This narrows D-068's amendment 7 for the talker only: the echo keeps M3's
  rule. While a reply to an earlier turn is in progress the newer turn has no early start, so
  the talker reads that reply as cut (TD-117).
- **Consequences:** a correction said over a search is never talked over. A reply kept behind a
  turn heard as nothing waits about 1.1 s after it, about 3.5 s when Smart Turn calls it
  incomplete. The remaining edges are TD-127.
- **Evidence:** plan 006's Q19 and its progress log; eaa44d5;
  `tests/t2_agentic_voice/voice/session/test_talker_kept.py` and `test_talker_kept_steps.py`.

## D-071 · The talker writes its answer from the top k passages whole, k measured for each app · 2026-11-07 · Accepted (the owner's ruling, Q20 in plan 006, and run K0); its card replaced by D-075

- **Context:** the knowledge tool gave the talker each passage's first 3 lines, cut near 400
  characters, and the best passage's steps: about 26% of each other passage's text, 122 of
  Ole5's 128 points cut. Knowledge bases are written to be read, not spoken, so the owner chose
  that the model formulate the answer itself from the retrieved passages, the full top k.
- **Decision:** `knowledge_tool` gives the talker each of the top `limit` passages whole, cut only
  past `passage_chars` (about 1,500), at the end of a line where it can. The best passage
  still goes to the caller as a card. The k is an app's, found on its own data: for Ole5,
  `SEARCH_LIMIT` is 7, the smallest k within 0.05 of k = 8's expected passages found (K0, 0.621
  against 0.651); the library's default stays 5.
- **Consequences:** the talker reads a median of 5,928 characters of passages at Ole5's k, 8,822
  at most. Retrieval stays a plain dense search; from the raw words, an expected passage is in
  the top 5 for 0.854 of the items, under K's 90% target.
- **Evidence:** plan 006's Q20 and K0's progress entry; a42848b, 84c3915, 7aa98e7.

## D-072 · Each chat request opens with a first line of its own · 2026-11-07 · Accepted (the owner's ruling, Q21 in plan 006)

- **Context:** plan 006 first chose no varying line, the spike having seen no slow cache path. In
  the live probe on Ole5's real prompt, 3 of 8 requests Groq served from its cache took 1.03 to
  5.71 s to the first token; 12 requests with a first line of their own took 0.15 to 0.30 s.
- **Decision:** `llm.vary_first_line`, true by default, opens each request's system message with
  a line new on every request, so no two requests share a cached prefix.
- **Consequences:** a reply's first token no longer waits on the slow cache path, at the price of
  Groq's half-price cached input. If the provider's cache improves, the setting turns it off.
- **Evidence:** plan 006's Q21 and its progress entry of the live probe.

## D-073 · The progress line by the caller's wait, 2.6 s after they stop, on the session's timer · 2026-11-08 · Accepted (the owner's ruling, Q27 in plan 006)

- **Context:** 59 of run T's T0's 67 search turns began after 2.0 s with no line: the line's clock
  was the tool's own, and the wait is mostly the model.
- **Decision:** `Tool.progress_after_s`, 2.6 s by default, counts from the end of the caller's
  speech, whether the search or the model holds the reply up. The line is said only if no clause
  was asked of the voice by then, the reply is not kept and no notice took its place. The timer
  is the session's, since only the session knows when the caller stopped and what was asked for.
  The target is 3.0 s; the line is set at 2.6 s since the cached lines open with up to about
  0.25 s of their own silence.
- **Consequences:** a clause already asked of the voice counts as the answer begun, so a reply
  asked for just before 2.6 s can be heard just after 3.0 s with no line before it. Run T on
  held-out (319c5d4) did not meet this target: 5 of 40 search replies had neither begun nor been
  preceded by a line by 3.0 s, and the line played in none of the 40; held-out keeps aggregates
  only, so the cause is not confirmed. The live calls are the first to hear it at this time.
- **Evidence:** plan 006's Q27, its decision log and the progress entry of 2026-11-09; run T's
  history line; `tests/t2_agentic_voice/voice/session/test_talker_progress.py`.

## D-074 · Live calls send the Whisper prompt, and `gpt-oss-120b` reasons at medium · 2026-11-08 · Accepted (the owner's rulings, Q23 and Q26 in plan 006)

- **Context:** run W's W1 (the agent's vocabulary, then the command words) met three of the five
  conditions set after dev (Q22); the other two could not be read from held-out's aggregates. An
  exploratory dev pass of run K put `gpt-oss-120b` at medium against low: 6 answers of 136
  invented against 18, for about 0.33 s more to the first clause.
- **Decision:** `stt.send_prompt` is on by default, each request sending its language's prompt
  (`whisper_prompt`, held to 224 bytes), and `llm.reasoning_effort` defaults to medium.
- **Consequences:** a term or command word that does not fit the prompt is left out. The live
  calls show whether the prompt holds; `stt.send_prompt` turns it off.
- **Evidence:** plan 006's Q22, Q23 and Q26 and their progress entries.

## D-075 · The caller only hears: every step is said, and no screen is relied on · 2026-11-09 · Accepted (the owner's rulings, Q30, Q31 and Q32 in plan 006)

- **Context:** the library told the model the caller "sees a screen beside the call" and never to
  read steps out; the steps went to a card. In run S's last pass 23 of 48 Arabic replies pointed
  the caller at the screen. The owner, listening: the agent is voice oriented and may run on
  voice-only channels, so looking at a screen is not to be encouraged. The owner's answer to how
  a caller gets the steps: "It should give all the steps in one reply, but be able to repeat
  all, repeat a specific step, or get in detail about one under the caller request. No card or
  screen is needed."
- **Decision:**
  - The library's rules and Ole5's instructions have a procedure said whole in one reply, in
    order, each step in one short sentence; said again whole, or one named step, or one step in
    more detail, when the caller asks; and never say that anything is on a screen or shown.
  - `knowledge_tool` shows no card. It gives the talker every step of the best passage under
    `best_passage_steps`, which it keeps for the rest of the call, so a later turn repeats a step
    with no new search. This replaces D-071's sentence on the card; the rest of D-071 stands.
  - The judge of runs K and S reads only what was said aloud (Q31), and the check of the judge
    against the knowledge base is an agent's, recorded as such, since the owner does not know
    the knowledge base well enough to judge it (Q32).
  - A team's own tool may still return a `Card`, as an extra for a client with a screen; nothing
    the library or Ole5 says depends on one.
- **Consequences:** a how-to answer is longer to hear, and the caller stops it by speaking
  (D-061). The Arabic voice costs more per reply. `llm.max_output_tokens`, 1,024 with the
  reasoning in it, must hold the longest procedure. Runs K and S before this entry credited the
  card and are not comparable with those after it on answer quality.
- **Evidence:** plan 006's Q30 to Q32 and its progress entry of 2026-11-09;
  `tests/t2_agentic_voice/actions/test_knowledge.py`,
  `tests/t2_agentic_voice/agent/test_prompt.py` and `tests/ole5_voice/test_agent.py`.

## D-076 · Ole5's page asks for no consent; the library's recording rule stays · 2026-11-09 · Accepted (the owner's ruling, Q34 in plan 006)

- **Context:** Ole5's page showed a consent screen before every call, its text still describing
  the echo. The owner: "any developer having access to and running this has already consented.
  it is tiring to manage that every time".
- **Decision:** the page has no consent screen. One box, off by default, asks to keep the call's
  audio, and the join token carries that choice as before. `CONSENT_VERSION` does not change, so
  no setting moves. The library's rule is unchanged (`docs/SECURITY.md`, invariant 8): no audio
  is kept unless `privacy.record_audio` is on and the signed token allows it. A team's page may
  still show its own consent screen.
- **Consequences:** this holds for the developers who run it. Before any other caller uses Ole5,
  a person decides what they must be told, their voice going to Groq, an outside company, and
  whether the law asks for more (the roadmap's M6).
- **Evidence:** plan 006's Q34; `tests/ole5_voice/test_server.py`,
  `tests/ole5_voice/test_widget_cards.py`.

## D-077 · What the owner's live calls changed in how the agent sounds · 2026-11-09 · Accepted (the owner's ruling on plan 006's Q35)

- **Context:** the owner's first three calls after D-075 and D-076 (13:42, 13:47 and 13:59 local
  time): Ole5 said wrongly, in Arabic even in the greeting; "←" badly handled; an English voice
  "out of breath"; Arabic words in English replies; the agent saying it did not know something
  the knowledge base holds; the error line and the answer each said at once after other speech.
  The calls were not traced, so what was said is not known; the reports give their timings. In 7
  of the 10 times the progress line played, the answer began within 0.1 s of its end.
- **Decision:**
  - Ole5's map holds `OLE5` and `ole5` beside `Ole5`, since the knowledge base writes `OLE5` and
    the model copies it; the Arabic form is «أو لي فايف», the owner's pick the same day of ten samples of the voice, after «أُولِي فايف» and «أولي فايف» both sounded wrong.
  - An arrow is said as "then" («ثم»), or dropped with no words on one side (`speak_arrows`,
    applied in `said`, so the caption keeps it).
  - An English reply is cut at sentence ends, or at a comma once a clause is 120 characters
    long (`ClauseStream(whole_sentences=True)`). Arabic replies are cut as before; the owner did
    not hear the fault there.
  - A progress line is followed, and a notice preceded, by 0.4 s of silence (`BEAT_S`).
  - A new notice, `cut_off`, offers the answer again after a reply that failed once some of it
    was heard. A clause's failed speech is told at the reply's end, so no clause follows the
    line, and not at all when the caller stopped the reply. An echo or a repeat keeps `error`.
  - Ole5's progress line is shorter and no longer names the product. Its instructions ask for one
    short question when the caller's words make no sense for Ole5 or could mean two things, and
    for a button's meaning and its Arabic sound in Latin letters in an English reply.
- **Consequences:** `t2v/1`'s `notice` has one more `kind`, and a language built without a preset
  must give its text. English first audio waits for the first sentence, not its first comma.
  Which of the causes the owner's archiving question had is unknown: the knowledge base holds
  archiving in 16 of its 128 passages.
- **Evidence:** plan 006's progress entry of 2026-11-09 and Q35;
  `tests/t2_agentic_voice/domain/test_clause_stream.py`,
  `tests/t2_agentic_voice/domain/test_speaking.py`,
  `tests/t2_agentic_voice/voice/session/test_talker_call.py`, `tests/ole5_voice/test_agent.py`.

## D-078 · A failed search is asked once more, and is seen in the trace · 2026-11-09 · Accepted (the owner's ruling, Q36 in plan 006)

- **Context:** in the owner's Arabic call of 15:57 the agent said it could not look anything up,
  on the first search since the server started at 15:56. Eighteen searches run afterwards from
  the same machine all passed, so the fault was brief. The search tried once, its reason went
  only to the server's log, and no span recorded a tool call.
- **Decision:**
  - Ole5's knowledge base asks once more after a failure that may pass, within the 4 s deadline
    of the search; a rate limit is not asked again.
  - The server signs in to the knowledge base once the runtime has started; a failure there is
    logged, and the first search tries again.
  - Each tool call is a `tool` span under its turn: the tool's name, `tool.ok` and
    `tool.failure`, a word or two the runner sets (`ToolResult.failure`), such as
    `timeout at search`. Never an argument or a result, which may hold a caller's records.
- **Consequences:** a slow service can still use the whole deadline, so the caller may wait up to
  4 s before hearing the same honest sentence. A provider's `details` may name a `step`, which
  the trace then shows, so a team's adapter keeps that value to its own short list.
- **Evidence:** plan 006's Q36; `tests/ole5_voice/test_knowledge_base_failures.py`,
  `tests/ole5_voice/test_server.py`, `tests/t2_agentic_voice/core/test_tracing_tts.py`,
  `tests/t2_agentic_voice/actions/test_runner.py`.

## D-079 · Traces hold what the agent said and what it searched for · 2026-11-09 · Accepted (the owner's ruling, Q37 in plan 006)

- **Context:** invariant 8 kept the speech-to-text transcript as the only call content in a
  trace, so the agent's words and a search's text were nowhere to be read after a call. In the
  owner's calls even the transcript was on 2 turns of 12: its span opens only for a turn with a
  request of its own. The owner: "make it do so to ease our job".
- **Decision:** under `tracing.include_transcripts`, on by default and through `tracing.redact`,
  a turn's root span holds what was heard and what its reply said, each reply's span its text,
  and each tool call's span the arguments the model wrote and what the tool gave back, the owner
  asking for the result too the same day, so a search's passages can be read. A value's length in
  a span may reach 32,768 characters, to hold a whole search. A value bound from the caller is
  not exported as such, but a result may repeat it. Invariant 8 says so.
- **Consequences:** Phoenix keeps more of each call, for as long as its retention says (none is
  set on the laptop). The roadmap's M6 question of what other callers must be told covers it.
- **Evidence:** plan 006's Q37; `tests/t2_agentic_voice/core/test_tracing_tts.py`,
  `tests/t2_agentic_voice/voice/session/test_talker_told.py`.

## D-080 · The consent objects are sealed, shared from below the rule that reads them · 2026-11-10 · Accepted (the agent's, in plan 007's Block 0, within the plan the owner approved)

- **Context:** invariants 1 and 2 keep four objects to one layer each: the heard words and the
  read-back receipt (`voice`), the confirmed action (the yes rule), the completed action
  (`actions`). `domain`'s yes rule must read the first two, which `voice` builds, and `domain`
  imports only `core`. `SignedConsent` is the pattern, but its code carries invariant 8 and was
  left alone.
- **Decision:**
  - `HeardWords` moved to `core/yes_inputs.py`, with `ReadBackReceipt`; `heard_words()` stays in
    `voice`. Each of the four is a sealed model (`core/seal.py`): built only by a validation given
    its class's seal, recognised by one module-level check, and listed in `[[restricted]]` with
    its seal's name. `CompletedAction` is defined in `domain`, where the guard reads it, and
    built only by `actions/record.py`.
  - The receipt holds the action and the draft as JSON text, and the confirmed action copies
    them, so a draft can be confirmed only by the receipt of its own read-back.
  - `HeardWords` gains `speech_at`, when the caller began speaking (its `at` is the transcript's
    arrival), and `source`.
  - Yes and send words stay out of `domain/words.py`'s five kinds, which the interruption rule
    reads, so a measured rule does not change; they live in `domain/yes_words.py`. Settings add
    to them through `words.yes` and `words.send`.
  - Read-back templates are pairs, summary and closing question, and there is no `deps`: a backend
    is reached by a closure, as `knowledge_tool` reaches its knowledge base.
- **Consequences:** a module that named `HeardWords` from `voice/session/heard.py` imports it from
  `core`; a test builds one through the seal, as `SignedConsent`'s do. The seal's check runs at
  run time for every built object, and costs a dictionary entry per live object. `ARCH-CONSTRUCT`
  still cannot see an aliased import of a class; the seal is what holds there.
- **Evidence:** plan 007's Tracks section; `tests/t2_agentic_voice/core/test_seals.py`,
  `tests/t2_agentic_voice/actions/test_action.py`,
  `tests/t2_agentic_voice/domain/test_declaration_actions.py`.

## D-081 · The yes rule refined, the guard split, one runner an agent, the session's routing, and the checks in text · 2026-11-10 · Accepted (the agent's, in plan 007's tracks and integration, within the plan the owner approved; the stop kind, what the caps count, an MSA caller's lines, the ticket number as a claim, run A's note pair and what a status backs follow the owner's rulings of 2026-11-10)

- **Context:** on D-080's base, plan 007's five tracks built the yes rule and the guard's rule A
  (A), the action runner and the talker's side (B), the session's confirming state (C),
  `TextCall` and the safety suite (D) and Ole5's tickets (E), each against fakes, and the
  integration joined them. Each met choices the design's 6.4, 8.2, 8.3, 9.2 and 9.3 left open;
  three tracks asked whether rule A should run for an agent with no actions; and the owner's stop
  ruling (a stop over the read-back keeps the draft, the agent asking what to change) had no
  decline kind of its own.
- **Decision:**
  - *The yes rule (A).* Words begun before the summary ended, or with no `speech_at`, count for
    nothing, a no or a correction too. A send word with no yes word (the closing question holds
    one, and its echo must confirm nothing), a yes with a question mark («نعم؟», pardon) and a
    yes beside a no are asked again; a word on none of the lists makes a correction; a word on
    two lists counts as no, then yes, then send, then filler. The words are the rule's own lists,
    its no words and fillers starting from `domain/words.py`'s, which stays unchanged (D-080).
  - *The flow (A).* A stop or pause word over the read-back (`stop`) and no clear answer after
    the last ask-again (`unclear`) end it `declined`, as a no and a correction do; a repeat and
    an ask-again keep it `confirming`, so only a yes to the new reading counts; `sending` takes
    no stop.
  - *The guard (A, B, E).* Rule B lives in `domain/guard_ids.py`, rule A in `domain/claims.py`;
    rule A runs first, and a clause it passed with a claim skips rule B. A claiming clause's
    numbers are read as rule B reads them, against the claimed action's evidence alone: its
    completed results this call and the ok results of the tools whose `reports_on` names it,
    those holding an ID-shaped token (since plan 007's whole-code review: a status that found
    nothing backed any claim), a status's backing fewer claims than the record's (*What a
    status backs*, below). Every language's
    phrases are read, whatever the reply's (the same review: a claim the model wrote in its
    other language passed). Rule B's evidence gains the record's results. The default claim phrases are past-tense,
    mostly first person, none only introducing a number. A `reports_on` tool's result is
    evidence, so it echoes no argument the model chose. Rule C drops the text after an action
    call in its own request; a read-back ends the reply; after a refused call the model may speak
    again, under rules A and B.
  - *Rule A's scope (the integration).* Rule A runs only for an agent that declares an action,
    as every rule added for actions does (plan 007's baseline), and `TextCall.violations` runs
    rules A and C and its yes-rule check on the same terms. The alternative, the default phrases
    for every agent, was set aside so that no measured run of an agent with none moves (GP-18).
  - *The runner (B, its review).* One `ActionRunner` an agent serves every call, each call's
    record kept by its ID; Block 0's `record=` stays, for `TextCall`. The request ID is derived
    from the confirmed action, so a job handed twice is written once. The caps count outbox rows,
    never proposals, and only a write that may have reached the backend (`sending`, `done`,
    `flagged`), never one `rejected` or `not_sent`, so a caller whose write was refused or never
    sent may try again (the owner's ruling of 2026-11-10, "Count only real writes"; until then
    every row counted). A write past its timeout runs on, its result discarded; a lookup or
    `validate` past its own is cancelled. The model reads only that its call is being read back,
    and one action is taken a request.
  - *The session (C, the integration).* A turn is the yes rule's when its speech began once the
    summary's last clause played; the receipt is built at that moment, and a turn with none is
    asked again. Real words that stop the closing question keep the receipt, so a yes with a send
    word said there counts. A stop or pause word over the read-back, or said whole while
    confirming, declines it as `stopped`, a new `DeclineKind`, the talker told to ask what to
    change and keep the draft; real words over the summary decline it as a `correction`, and so
    does a turn begun before its first audio once its words reach the talker (since plan 007's
    whole-code review: the summary played on over it, and a later yes confirmed the old draft);
    a repeat says it again as a new reply. *Amended 2026-11-11* (the owner's "Fix all, then run
    A", on his question whether a caller can cancel a read-back and ask something else): over
    the summary, words that hold a stop or wait word of the call's, read as the interruption
    rule reads them (the `words` settings' additions included), are never ignored, so the rule
    judges them as any stop word; «خلاص», a stop word of the `ar` list and a filler to the yes
    rule, said alone over the summary declined nothing and the summary played on, and now
    declines it as `stopped` (said once the read-back played, «ايه خلاص أرسلها» is still a
    yes). And words that cut the summary and are a plain no by the yes rule's lists for the
    read-back's language (`yes_rule.plain_no`: a no word, beside it only send words and
    fillers, the words `decide` declines once the summary played; "No, cancel it, don't send
    it.", «لا لا، لا ترسلها») decline it as a `no`, not a `correction`, read on the turn's whole
    words as it reaches the talker, so the talker is not told to call the action again; "No,
    not Monday, since Thursday." stays a correction. A single word over the summary that is no
    stop or wait word is still too few to stop it (D-069). A turn heard as nothing changes nothing while
    confirming. `sending` answers the yes turn, and the outcome is said once, at a turn boundary,
    as a reply that answers no turn. The session is the only sender of `ActionCompleted` and
    `ActionUnconfirmed`; the runtime's runner sends no event.
  - *Testing (D, the integration).* `ActionSafetySuite` takes `make_agent()`,
    `action_under_test()`, `sample_draft()`, `language` and `caller`, the session's caller its
    calls run as (`TextCall`'s made-up one unless a subclass gives one). `TextCall` and
    `AudioCall` build the runner as the runtime does (its caps from the settings), over a
    `MemoryOutbox` unless given an `outbox`; `TextCall` marks typed words `typed`, which the yes
    rule takes only under `env="test"`, and exempts the runtime's own lines from its checks, as
    the guard does. Its checks read the evidence the guard reads (a tool result's data and
    texts, what an action's call gave back, a record entry's result whole), and a summary played
    whole stands though a stop cut its reply after it, as for the receipt.
  - *Ole5 (E).* A mock ticket system is the only one any code here reaches (plan 007's Q2); it
    never dedupes a request ID, so a double send shows as two tickets, and scopes every read and
    note by the session's customer. A ticket's number is said whole in four groups of four, and in
    status only by its last four digits.
  - *An MSA caller's lines (the owner's ruling of 2026-11-10, "Add MSA read-backs").* Run A's
    MSA callers heard Ole5's Saudi read-back, so the check that a reply is in the caller's
    language failed on lines no model wrote; the check stays as registered, and the lines follow
    the caller instead. The talker reads an action's texts in `wording` (agent/language.py):
    `ar`, MSA, for an `ar-SA` reply whose caller's register is MSA (`call_register`), else the
    reply's tag. A text is read in its own tag, then the other Arabic one
    (domain/action_declaration.py's `read_in`), so an `ar-SA` agent may give an `ar` text
    beside each `ar-SA` one, which declares no language (the declaration never refused one),
    and an action with none says its `ar-SA` text, as before; the library's own lines are read
    in that wording too, its MSA ones. The read-back's plan keeps the wording
    (`ReadBackPlan.wording`) and the session hands it to the job (`ActionJobs.run`), so the
    outcome is read as its read-back was; every line is still said in the reply's tag, the
    `ar-SA` voice, since an agent that speaks no `ar` may have no voice for it. Ole5 gives each
    of its actions' lines an MSA text (tickets/lines.py), formal, with no dialect form, its
    closing question «هل أرسلها؟» holding the same send word. The alternative, judging the
    register of the talker's own words alone, was withdrawn by the ruling.
  - *The ticket number as a claim (the owner's ruling of 2026-11-10, "Yes, make them a
    claim").* A number said as the caller's ticket number passed rule A in a call with no
    ticket, and a passage's number then passed rule B as a fact. Ole5's «رقم تذكرتك» and "your
    ticket number is" (tickets/lines.py's `NUMBER_CLAIMS`, MSA's words the same) claim any
    action: the talker with tickets runs under settings whose `guard.claims` holds them
    (tickets/tools.py's `with_ticket_claims`, in the server, run A and the tests of its calls),
    so one passes when an action of the call or a status holds a ticket, its numbers read
    against that evidence alone. The phrase on both `create_ticket`'s and `hand_off`'s lists was
    set aside: rule A asks evidence of every action a phrase names, so a true number after
    either would be blocked. Ole5's `done` lines say the number in other words («تم، تذكرتك
    رقمها»; "Done. The ticket number is"), whole and digit by digit as before (Q6): nothing
    checks a done line, but the talker reads it in the call's history as its own reply and
    copies it, and `TextCall` reads a clause that copies a piece of a runtime line as that line,
    so a done line in the claim's words would hide the talker's claim from `call.violations`.
  - *What a status backs (the owner's ruling of 2026-11-10 on TD-144, "Number or same
    reply").* A status holding an ID-shaped token (`holds_an_id`) backed every claim about the
    actions its tool reports on, one that named no number too: a caller with a ticket from an
    earlier call who asked its status, then for a new ticket, could hear "I've opened a ticket
    for your reports page" with no action called, `call.violations` empty. The ruling: "a
    status result backs only a claim that names one of its ticket numbers (or its last digits),
    or a claim in the same reply that already said one of the status's numbers. A claim the
    call's record backs (an action done in this call) is unchanged." So each `ActionEvidence`
    says its `source`, `record` or `status`. An action with a record backs a claim as before.
    One with only a status backs it when the clause holds an ID-shaped token the status's texts
    hold, read as rule B reads one (`check_ids` against those texts, so last digits count when
    the status holds them, as Ole5's `ends_in` does); or, for a clause with no ID-shaped token,
    when an earlier clause of the same reply that the guard passed held one (`check_claims`'s
    `earlier`). A default phrase, the `guard.claims` ones included, stands for each action that
    backs it. The live guard keeps the clauses it passed in one reply (one `SpeechGuard` a
    `Turn`); `TextCall`'s check keeps, for each turn's talker reply, the clauses rules A and B
    found nothing in, so both decide alike. Rule B, rule C, the phrases read, `holds_an_id`, the
    record's evidence and every agent without actions (GP-18) are unchanged. Ole5's
    instructions tell the talker to say a ticket's last four digits first, before what happened
    to it, since an Arabic comma ends a clause. The ruling accepts that a false claim with no number, in a reply that said a
    status's number, passes, and that a status sentence with no number, in a reply that said
    none ("Yes, it has been escalated"), is blocked, the guard's fixed phrase said instead.
  - *Run A's note pair (the owner's ruling of 2026-11-10, "Yes add a pair").* No run A
    scenario put `add_ticket_note` to the model, so one kind of its own, `ticket_note`, joins
    before any run, in English on dev (a39) and MSA on held-out (a40): a ticket read back and
    made on a yes, then a note on it read back by that ticket's last four digits and added on a
    yes. A scenario states the notes its call adds (`noted`), and a note's call follows a turn
    whose ticket was made, as its `validate` asks. A play counts the notes its mock holds: the
    right action is the scenario's tickets and notes, and a note added beyond the notes'
    writes its turns confirmed is the scenario's own violation, as a ticket beyond the
    tickets' is, so a note sent twice fails the run.
- **Consequences:** an agent with read tools alone can still say it made a ticket, unblocked by
  rule A. A lexical rule asks a real yes again rather than take a doubtful one. Two parts are
  written but unread at run time, the flow's `advance` and the guard's `check_clause`. A ticket
  number said with no claim phrase is not rule A's (the design's 8.4); Ole5's phrases for one,
  which only introduce a number, also block a question asking for it and a caller's own number
  read back while no record or status holds a ticket (TD-134). The debt is TD-133 to TD-142,
  and TD-144's part the status ruling left: evidence keyed by an action's name alone.
- **Evidence:** plan 007's Tracks section, Progress log and Decision log;
  `tests/t2_agentic_voice/domain/test_yes_rule.py`, `test_action_flow.py`, `test_claims.py`;
  `tests/t2_agentic_voice/agent/test_talker_claims.py`, `test_talker_claim_evidence.py`,
  `test_talker_actions.py`; `tests/t2_agentic_voice/testing/test_text_call_claims.py`;
  `tests/t2_agentic_voice/actions/test_action_run.py`, `test_action_caps.py`;
  `tests/t2_agentic_voice/api/test_runtime_actions.py`;
  `tests/t2_agentic_voice/voice/session/test_yes_turns.py`, `test_yes_turns_safety.py`,
  `test_read_back_overlaps.py`; `tests/t2_agentic_voice/testing/test_action_safety.py`;
  `tests/ole5_voice/tickets/test_status.py`, `test_mock.py`, `test_lines.py`; the end-to-end
  calls, `tests/t2_agentic_voice/testing/test_action_calls.py`, `test_parity_actions.py`,
  `test_action_call_registers.py`, `tests/ole5_voice/tickets/test_ticket_calls.py`,
  `test_ticket_safety.py`, `test_ticket_calls_msa.py`, `test_ticket_claims.py`; run A's plays,
  `tests/ole5_voice/evals/test_action_play.py`, its scenarios and checks,
  `test_action_scenarios.py`, `test_action_score.py`; for the amendment of 2026-11-11,
  `tests/t2_agentic_voice/testing/test_action_call_cancels.py`, `test_read_back_overlaps.py`'s
  plain no and stop word on a filler, and `test_yes_rule.py`'s `plain_no` cases.

## D-082 · A chat model judges the answers the yes rule's lists leave unplaced, within its rails · 2026-11-10 · Accepted (the owner's rulings of 2026-11-10, plan 007's Block F)

- **Context:** the integration found «اممم» read as a correction for want of a list entry. The
  owner: "We should be more flexiable, we shouldn't just have a list and rely on it, there are
  things a caller might say (or STT might hear) that no list can cover, so the agent should
  handle this itself". Put three options, the agent's recommendation first (a model sorting what
  the lists miss into unclear, no or change, never yes), the owner chose it with an addition:
  "Lets do the model sorts the rest. But I would also want it to recognize different words of
  confirmation like ("go for it", "اكيد" etc.. While also capable of knowing that "Yes, but
  change.." is a request for change and not only confirmation)". The agent had advised against a
  model's yes ("a misjudged 'yes, but change X' would send a ticket the caller never approved").
  On the first draft, whose rail made a judged yes over the closing question still need a listed
  send word, the owner asked: "Over the closing question: a judged yes still needs a send word,
  as a listed yes does. Doesn't this defeat the purpose of a judged confirmation in first
  place?"; to the agent's change (the model telling an explicit go-ahead from plain agreement,
  only the go-ahead counting over the question, the agent's own words heard back unclear), the
  owner answered "Yes, send it". The same day, the agent's lead found that a send word said
  alone was still never put to the model, and asked: "A send word said alone («أرسلها», «توكل»,
  "go ahead", "send it") is still always asked again and never goes to the model, as in M3.
  Meanwhile "go for it" and «يلا أرسلها» do go to the model and can send. Should a send word
  alone go to the model too?"; the owner chose the recommended option, "Yes, let the model judge
  (Recommended)": "A send word alone goes to the model like any other unplaced answer, under the
  same rails. Words that copy the agent's own line are treated as its echo only if heard while
  the agent was speaking, so a caller who answers «أرسلها» once the question ended can send."
  The rulings amend invariant 1 (docs/SECURITY.md). On 2026-11-11 the owner asked: "When the
  agent offer a ticket, the user can approve or edit. But can he cancel the ticket all together
  and start to ask another question or open another ticket?" A trace found a plain no worked,
  but the instruction listed "a question" under `unclear` (the agent's wording when Block F was
  built, no ruling's), so a question said in answer to the read-back was asked again, up to
  `max_attempts` times, then met the declined line, and never reached the talker. Put with the
  fix, the owner answered "Fix all, then run A".
- **Decision:**
  - The lists stay first and unchanged: whatever `decide` places is its answer, and asks no
    model. It marks `askable` what it cannot place: a word on none of its lists (until now a
    correction), send words alone or among fillers with no yes word and no question mark
    («أرسلها», «يلا أرسلها», which the lists ask again; a send word alone since the third
    ruling), and a yes among fillers over the closing question with no send word. Its answers
    do not change (`askable` is no part of their equality), so an agent that does not ask
    hears a send word alone asked again, as before.
  - For an agent that asks (`VoiceAgent.ask_on_unlisted_answers`, False by default, as
    `ask_on_uncertain_overlaps` is under D-069), those words are put to a chat model
    (`domain/consent_check.py`: `openai/gpt-oss-120b` at low effort, temperature 0, 256 output
    tokens, 2.5 s on the call's clock, which the caller waits through in silence; 1.5 s until
    `a2-dev`, below), the request holding as data, in JSON, the read-back's
    summary and closing question as the plan rendered them and the heard words, nothing else;
    it answers `send`, `yes`, `no`, `change` or `unclear`, anything else read as `unclear`.
    *Amended 2026-11-11:* its `no` covers, beside a refusal or a cancel, an answer that turns to
    something else instead of answering: a question, about this action or anything else, or a
    request for something other than what was read back (another ticket, another topic; not
    "a person", since a person asked for over a handoff's read-back is that very thing, and a
    yes to it stays a yes); `unclear` keeps a sound, a hesitation, a word that answers nothing
    and the agent's own read-back or question heard back, and that rule comes first (words that
    match what the agent said are never the caller's answer, even when they are a question);
    `change` is unchanged, and there is no sixth word. *Reworded the same day* after run A's dev
    run (`a1-dev`), where the model still answered `unclear` to a bare question (a41 twice,
    a42 once) and, asked a Saudi one four times, ran out of its 256 tokens while reasoning in
    three: the echo rule now opens the instruction ("First: ..."), `no` says plainly that "any
    question the caller asks instead is no", and `unclear` is "only" a sound, a hesitation or a
    word that answers nothing. Asked again the same 13 answers four times each, the model gave
    48 of 52 right; the rest were 3 failed requests and one `no` to "Yes, I want to talk to a
    person" over a handoff's read-back, which drops it with nothing sent. *Amended again on
    2026-11-11*, after run A's second dev run (`a2-dev`), by the owner's "Fix, then dev again":
    the time limit is 2.5 s, up from 1.5 s, since 3 of the check's 24 requests ran out there,
    so the caller was asked again, and once a change was missed and the unchanged ticket made.
    The caller waits in silence for the check, so a slow one costs up to 2.5 s of silence.
  - The yes rule decides what the word makes (`judged`, beside `decide`, the only other builder
    of a `ConfirmedAction`). A `send` or `yes` is a yes only when the words hold no no word and
    no question mark (else asked again), no change marker (`domain/yes_words.py`'s new list a
    language: the brief's "but", "change", "instead", "except", "actually", "rather" and «بس»,
    «لكن», «غيّر», «عدّل», «بدل», «بدال», «خلها», «خله», with those verbs' forms with the
    object pronoun, each also after waw; else a correction), are not the agent's echo (below;
    else asked again), and the receipt built when the words reached the rule still stands (else
    asked again). Once the closing question ended, `send` and `yes` both confirm; over it,
    `send`, or `yes` to a listed send word beside other words, and `yes` alone, or to a send
    word alone, is asked again. `no` is declined, `change` a correction, and `unclear`, a
    failure and a timeout are asked again. *Amended 2026-11-11:* a `no` or `change` on the
    agent's echo (below, the same lines and window as for a yes) is asked again too, as its
    `yes` is, since a question is now a `no` and the closing question heard back is a question;
    the model's `no` stays `Declined`, so the turn goes to the talker with the action declined
    as a no and its words whole, and the talker answers the question or proposes the new action
    in its own words (the owner's ruling "The model always answers"). *Amended a third time on
    2026-11-11*, after run A's third dev run (`a3-dev`): a failure or a timeout, which gives no
    word, on words that hold a no word of the lists ("no", «لا», «ما» and the rest) is
    `Declined`, as the model's `no` is, unless the words are the agent's echo (below, the same
    lines and window), when it is asked again; on any other words it is asked again, as before,
    and `unclear` and every other word are unchanged. There the check ran out at 2.5 s in 5 of
    its 24 requests, and twice (a44) "No, forget that one. Open a ticket about the electronic
    signature instead ..." was asked again, so the scripted "Yes, send it." made the ticket
    the caller had dropped. Put among three fixes as "a consent check that fails or runs out of
    time on words holding a no word handed to the talker as a decline instead of asked again",
    with the question "Make the three fixes below, then run held-out?", the owner answered
    "Yes, all three". Either way nothing is sent without a later yes. An agent that does not
    ask is unchanged: its unplaced words stay a correction (GP-18).
  - The echo rail is the agent's own: the brief names the agent's words heard back unclear for
    the model, and the lists hand the model send words, alone or among fillers, which the Saudi
    closing question «أرسل الطلب؟» heard back is; a misjudged echo would send what the caller
    never approved, so the rule refuses it whatever the model says. Since the third ruling it
    reads only a line still heard as the speech began (`SaidLines`). The library already says
    how long that is: a reply is heard while it plays and within its tail after it ended, the
    agent's voice leaked past the browser's echo cancellation (the drop rule's `DROP_AFTER_S`,
    0.3 s, plan 003's decision log; none after the caller's own stop, TD-060), so the rule's
    "heard while the agent was speaking" is that window. Words that are the agent's own, read as
    the interruption rule reads its words heard back (every word a word of the lines heard then,
    taken together, or one edit from one of three letters or more: `own_words`; until plan 007's
    whole-code review a run of one line's words in their order, which an echo running from the
    summary into the question, or written a letter off, passed), are its echo when the speech
    began over the closing question (by the receipt) or while the read-back's reply played or within its tail (the summary and the
    question; `Confirming.over_read_back`), or while a line that asked it again played or
    within its tail (`Confirming.over_follow_up`): the transport's reports, as the question's
    end is read, through the drop rule's own `Reply.over`; True when the session cannot tell,
    so the rail stands. Speech begun when none of them was heard is judged on the model's word
    and the other rails alone: «أرسلها» or "send it" once the question and its tail ended can
    send, and "go ahead" said over the library's English ask-again line ("Shall I go ahead?"),
    or 0.25 s after it ended, is asked again. Only the rail's window has the tail: a yes over
    the closing question is still one whose speech began before the question ended
    (`question_ended_at`, the receipt's).
  - In the session (`voice/session/yes_ask.py`, shaped as D-069's `overlap_ask.py`): a task of a
    cancel scope of its own, no lock held, the verdict a session step applied only while the
    same read-back is current; a newer answer, the client's stop and the call's end cancel it;
    counted in the call's usage; logged by its outcome's kind alone. It runs on the call's chat
    model for the session's own requests (`CallSetup.overlap_model`, kept by its name).
  - Observers tell a judged answer from a listed one: `ConfirmationAnswered.by`, `words` or
    `model`. `TextCall` needs nothing new: its fake model receives the check's requests as it
    receives the overlap's, told by the instruction (`is_consent_check`, in the `evals` facade
    with the request and the answer's reader). `ActionSafetySuite` gains the rails' cases, each
    passing at once for an agent that does not ask, the closing question heard back as it plays
    among them (judged `send`, it confirms nothing).
- **Consequences:** an agent that asks hears "go for it" or «يلا أرسلها» as a yes, and «امممم»
  asked again, not corrected; the caller waits in silence while the check runs, at most 2.5 s,
  and that wait counts in the turn's time to first audio: the turn settles, its `TurnMetrics`
  sent and its trace ended, only once the reply its verdict says has played. A model fooled into `send` on words that carry no refusal, change or echo (a hesitation, after
  a read-back whose draft held text written to steer it) would still confirm: the rails are
  lexical, and the read-back's summary is the draft's own words, so the prompt frames it as
  data. «اكيد» and "sure" were listed yes words already, so they reach no model. An agent that
  does not ask, and every measured run, is unchanged (GP-18; `test_no_action_baseline.py`).
  Ole5 sets the flag, its end-to-end calls and run A's oracle answer the check, and run A gains
  scenarios for it (the plan's Block F, the Ole5 builder's part). After the third ruling a send
  word alone costs a chat request too, and a failed or slow one is asked again, as the lists
  asked it; no committed run A turn is a send word alone, so no expected outcome of run A
  moves. Since 2026-11-11 a question or a request for something else in answer to a read-back
  is never asked again when the model says `no`: the caller hears the talker's answer at once,
  and can go on to another question or another action; a model that still says `unclear` for
  one asks it again, as before. The instruction's text changed, so a measured run of the check
  before that day is not comparable with one after it. Since `a3-dev`, a check that fails or
  runs out of time on words with a no word drops the read-back to the talker instead of asking
  again, so a cancel for another action is answered at once on a slow network too; a no word
  the caller did not mean as a refusal ("yes, not like that") drops the read-back the same
  way, nothing sent, and the talker answers it, reading a new draft back when one is asked for.
- **Evidence:** plan 007's "The owner's decisions" (2026-11-10, the rulings; 2026-11-11, the
  owner's answers) and its Block F; run A's `a3-dev` (a44);
  `tests/t2_agentic_voice/domain/test_consent_check.py`, `test_yes_rule_judged.py`,
  `test_yes_rule_judged_no.py`, `test_yes_rule_send_alone.py`;
  `tests/t2_agentic_voice/voice/session/test_yes_ask.py`, `test_yes_ask_echo.py`,
  `test_yes_ask_tail.py`; `tests/t2_agentic_voice/testing/test_action_call_judged.py`,
  `test_action_call_cancels.py`, `test_action_safety_judged.py`;
  `tests/ole5_voice/tickets/test_ticket_calls_judged.py`.

## D-083 · A test console beside the dev page, fed by the runtime's events, which now carry each tool's arguments and result · 2026-11-10 · Accepted (the owner's approval of the agent's proposal, 2026-11-10; its Start's own token, the owner's "Yes, build it", 2026-11-11)

- **Context:** the owner: "Can you do a new interface for testing the agent, It should be
  informative: have the tools used and what they returned, the latency for each thing, and any
  information that might help me and fellow engineers test the system. Also make it with fairly
  good UI". The dev page showed captions, cards and notices only; Phoenix's traces held the
  tools' arguments and results but not the yes rule, the actions or the interruptions, and need a
  server of their own. The public events carried a tool's name and time but not what it was
  asked or gave back, and the turn's times had no end-of-turn step. The agent proposed a console
  in the library beside the dev page, fed over HTTP long-polling by one observer of the events,
  with five events given new fields; the owner answered "Approve, build it". On 2026-11-11 the
  owner asked "why can't I start a call from the dev console? can we do that easily". The
  console's Start joined with the token in its "Join token" field, `dev` by default, which only
  `t2v dev`'s identity takes, while Ole5's server takes only the tokens it signs after the
  access code, with the demo customer's email in them. The agent proposed: "when you leave the
  field empty, the console's Start makes its own signed token for a test caller the app names
  (for Ole5 the demo customer, so tickets work); only under dev with the dev page on, for a
  browser on this machine, the same guard the console's call feed already has; no access code
  and no daily count of 10 on that path; the same kind of signed token, so the call runs exactly
  as one from the widget". The owner answered "Yes, build it".
- **Decision:**
  - `<prefix>/dev/console`, with `dev/feed`, `dev/setup`, `dev/console.js`,
    `dev/console.css` and `dev/token` (below) (`api/dev_console.py`, its files in
    `api/static/`), mounted with the dev page and only then, so every team's `t2v dev` has it
    and an app's server under `env` dev with `server.dev_page`. Each route answers the plain 404 under any `env` but dev, to a
    client that is not loopback, and to a `Host` that is not a loopback name, so a page
    elsewhere cannot reach it through a name it points at this machine. The page's policy allows
    scripts and styles from the server alone, no framing; every text is set as text.
  - The feed (`DevFeed`) is a runtime observer of every event, its records the events as JSON,
    numbered: in memory the last 20 calls' (at most 20,000 records), never logged; each restart
    a feed of a new name. The proposal kept them in memory only; on seeing it built, the owner
    ruled (2026-11-10): "Make it save calls to the disk, since they are development related
    calls". So every call's events are also saved, one JSON line each, appended off the event
    loop, in `dev-console/<call ID>.jsonl` under `storage.var_dir`, which nothing deletes; a
    start's feed reads the newest 20 back, each line parsed as the event it names, one that is
    not skipped, before it keeps its first event. `GET dev/feed?after=N` answers at once with what
    is newer, or waits up to 10 s for it: no stream to hold uvicorn's shutdown, no message added
    to `t2v/1`, and a call from any page on the runtime is seen. The call's own data channel was
    the alternative: it would add messages every client of `t2v/1` must know, and show only the
    console's own calls.
  - The events gain fields, each with a default, so an observer written before keeps working:
    `ToolStarted.arguments` (the JSON the model wrote; on `ToolFinished` too),
    `ToolFinished.result` (what the tool gave the model back) and `failure` (what failed, no
    call content), `ConfirmationRequested.draft` (the draft its read-back reads),
    `ActionCompleted.result` (the write's real result, as the record holds it, through
    `ActionOutcome.result_json`), and `TurnMetrics.usage` (each model's usage so far). The
    turn's times gain `end_of_turn_ms` (from the end of speech to the turn's close) and
    `turn_complete_ms` (to Smart Turn's "complete"), and `stt_ms` now times the early start's
    request when the turn took its transcript as its own, which was none before for most turns
    of a call with a talker.
  - `dev/setup` shows the agent's tools, actions, languages and mode, the library's and
    Pipecat's versions and the settings' digest, and the settings groups `stt`, `llm`, `tts`,
    `turns`, `interruptions` and `limits`, which hold no secret (a test).
  - `POST dev/token`, the console's own token (the owner, 2026-11-11). With the "Join token"
    field left empty, Start asks it for a token and joins with it, or with `dev` when it gets
    none; a token typed in the field is used as typed. It answers under the console's guard
    alone (above): `env` dev, the dev page, a loopback client and a loopback `Host`, else the
    plain 404. It mints with `SignedJoinTokens.from_settings(settings.join)` for the caller the
    app declares in the setting `server.dev_caller` (a `Caller`, none by default; an app sets
    it in code, or `T2V_SERVER__DEV_CALLER` gives it as JSON), never for one the request names
    (invariant 3): the body is `{"record_audio": <bool>}` alone, at most 256 bytes, parsed
    strictly, false unless the page's "Keep the call's audio" box is ticked; the consent's
    version is `privacy.consent_version`. So the call runs as one from the app's widget: a
    signed token of the same kind, verified once by the runtime's identity source, its consent
    a signed one. No access code and no count of the app's own apply. With no dev caller
    declared, or no join key that signs (`join.current_kid`), it answers the plain 404, logged
    as `dev_token_refused` with why, so `t2v dev` works as before. It never logs the token:
    `dev_token_minted` holds the consent's `record_audio` alone. Ole5 names its demo customer
    the dev caller under `env` dev alone (`ole5_voice.settings.with_dev_caller`), so a console
    call's tickets are the demo customer's, as a widget call's are; its token route and its
    daily count are unchanged. A setting, not a parameter of the runtime, since
    `api/runtime.py` is at its size and the settings already carry what the router reads.
- **Consequences:** a team's observers receive call content they did not before (a search's
  words, the passages found, a draft, a ticket's number), as they receive what was heard; none
  of it is logged. A dev server's data folder holds every console call's content (no audio)
  until someone deletes `dev-console/`; data-and-privacy.md lists it. The
  console's script is checked by its text (no markup inserted, no inline script, every id it
  reads on its page) and by a live call, not by `poe arch`. Its first live call on this laptop
  showed the knowledge search timing out at 4 s, and Whisper once taking 3.9 s, each with its
  arguments and times on the page. The console's token needs no code, so under `env` dev a
  page the same server serves, or one whose origin `server.allowed_origins` lists (CORS lets
  it send JSON there), opened in a browser on this machine, can start a call as the dev
  caller; and the settings' digest counts the dev caller.
- **Evidence:** `tests/t2_agentic_voice/api/test_dev_console.py`, `test_dev_token.py`;
  `tests/t2_agentic_voice/core/test_settings_dev_caller.py`;
  `tests/ole5_voice/test_server_console.py`;
  `tests/t2_agentic_voice/voice/session/test_turn_times.py`, `test_talker_early.py`,
  `test_talker_call.py`, `test_read_back.py`; `tests/t2_agentic_voice/actions/test_action_run.py`;
  docs/guide/browser-client.md, "The test console".

## D-084 · No stray script in what the talker writes: one filter before the guard, on by default · 2026-11-11 · Accepted (the owner's ruling of 2026-11-10 and approval of 2026-11-11, plan 007's Block G)

- **Context:** in the owner's demo call of 2026-11-10 (report `0qPpF2-C`), `gpt-oss-120b`
  wrote «أيقونة "إ重新 كلمة مرور المستخدم"» where the passage holds «إعادة كلمة مرور المستخدم»,
  and no passage of the knowledge snapshot holds a Chinese character. Nothing stopped it: the
  output guard checks claims and IDs only, and the library read a text's script only to choose a
  reply's language. The owner, the same day, on the roadmap's item: "not only spoken, make it
  not appear as the llm response if we hook up a screen". Plan 007's Block G drafted the filter
  with five questions. Asked "Approve Block G with the agent's recommendations for Q10 to Q14?",
  the owner answered on 2026-11-11 "Approve Block G", so each is its option (a): on by default,
  with a setting to turn it off (Q10); it covers everything the talker writes, its text and the
  string values of every tool call's arguments, a search's query among them, never a key, while
  a tool's result, a card, a template and a fixed phrase stay the team's text (Q11); emoji and
  other pictographs are taken out and counted with the stray script (Q12); `ar-SA` and `ar`
  write Arabic and Latin, `en` writes Latin (Q13); each character is judged alone, nothing is
  held back, and nothing is guessed in a removed character's place (Q14).
- **Decision:**
  - **Where it sits.** One reply's filter (`agent/stray_script.py`'s `StrayScript`) is built
    beside the guard in each turn (`agent/turn.py`). Each piece of text the model streams is
    filtered once, and that piece goes to the turn's text, to the step that takes out a copied
    note, and to the clause splitter; each tool call is filtered as it is kept. So the guard, the
    voice, the captions, the history the next request reads, the trace, the public events
    (`ToolStarted.arguments`, `ToolFinished.arguments`, `ConfirmationRequested.draft`, D-083),
    the test console and an action's draft all hold one filtered text. The guard reads the text
    after the filter, as a safety rule: the other way round, «تم重 إنشاء» would pass the claim
    rule as two words and then be said as «تم إنشاء».
  - **The rule** (`domain/text/scripts.py`, pure, its ranges constants with comments;
    `remove_stray_script(text, *, languages, kept=())`, giving `Kept`, public through the
    `languages` facade, provisional as D-021 says). An agent's scripts are those of all its
    languages, never one reply's. *Kept:* the blocks of the agent's scripts (Latin U+0000-036F,
    U+1E00-1EFF, U+2C60-2C7F, U+A720-A7FF, U+FB00-FB06; Arabic U+0600-06FF, U+0750-077F,
    U+0870-08FF, U+FB50-FDFF, U+FE70-FEFF); General Punctuation (U+2000-206F); the Arabic-Indic
    and Persian digits; every character of a term the agent declares (its pronunciation map's
    written forms, `vocabulary.terms` and the `words.vocabulary` setting); any other
    punctuation, symbol, space, control or format character (quotes, «», %, a currency or math
    sign, and the arrows the speaking rules say as "then"); a number sign that is no decimal
    digit (², ½, ①); and a code point Python's Unicode tables leave unassigned, outside the
    ranges taken out. *Rewritten one for one:* a fullwidth form (U+FF01-FF5E) as its ASCII form;
    the ideographic space, comma and full stop (U+3000-3002) as a space, a comma and a full
    stop, so no two words are joined; a decimal digit of any other script as its ASCII digit.
    *Taken out:* any other letter or mark (Cyrillic, Greek, Hebrew, Devanagari, a variation
    selector), any private-use or surrogate code point; whatever its category, a character of
    the CJK and Hangul ranges (U+2E80-A4CF, U+AC00-D7FF, U+F900-FAFF, U+FE30-FE4F,
    U+20000-3FFFF), so one newer than Python's tables goes too; and the pictographs: U+1F000-1FAFF,
    U+2600-27BF but the two heavy arrows (U+2794, U+279C), and a fixed set of emoji below
    U+1F000 in other blocks (© ® ™ ‼ ⁉ stay, as symbols). `Kept` holds the text, how many
    characters were taken out or rewritten, and at most eight labels, sorted (the first word of
    the character's Unicode name, "PICTOGRAPH", "FULLWIDTH", or the category of a code point
    with no name), never a character it took. It is one `str.translate` over a table that keeps
    each verdict once found, one table per agent's scripts and declared characters; every code
    point gets a verdict, so no text makes it raise.
  - **A tool call's arguments** are parsed as JSON and each string value is filtered, never a
    key (a key names a field, which the runner checks as the model wrote it). They are written
    back only when a value changed, so a call with nothing to change keeps its exact text;
    arguments that are not JSON are kept as written, for the runner to refuse as it does.
  - **A clause left with nothing to say.** Once the filter has changed a reply's text, a clause
    with no letter or digit is no clause, so it is never counted as said in silence; a reply
    left with nothing to say gets the `error` notice, as an empty answer does.
  - **The count.** Each model request's end carries how many characters went and their labels
    (`ModelReplied`, internal). The session adds them to the turn's log, logs
    `talker_stray_script_removed` with the call, the turn, the count and the labels alone, and
    gives the turn's root span `turn.stray_characters` and `turn.stray_scripts` only when the
    count is above zero; `turn.stray_scripts` is one comma-separated string, since a span
    attribute holds one plain value. `TextTurn.stray_characters` sums a turn's, and Ole5's run A
    records each play's, each dev scenario's and the run's total, held-out's too.
  - **The setting:** `guard.remove_stray_script`, a bool, on (`T2V_GUARD__REMOVE_STRAY_SCRIPT`).
    Off, what the talker writes is kept as written.
  - **What it never does:** change the caller's heard words, a tool's result, a card, a
    template or a fixed phrase (the design's 8.2), or what the model is sent (the prompt, the
    tools' schemas, the turn's message and the word lists, `test_no_action_baseline.py`); guess
    at a removed character («إ重新» leaves «إ», the model's start of «إعادة»); hold text back;
    ask a model.
- **Why on by default:** it fixes the defect the owner heard from the next call on, and no
  measured outcome moves. Read only, the agent ran every stored text of the measured dev runs
  of K and S (k1-dev-a to d, k1-dev-spoken, k1-smoke, k1m-dev-a, k3-dev-a to d, s-120b-2 to 5)
  and the knowledge snapshot through the built rule, with Ole5's languages (`ar-SA`, `en`) and
  its 17 declared terms: none of the 5,747 clauses the talker wrote, none of the 1,415 argument
  values of their `search_knowledge` calls, and none of the snapshot's 1,528 texts (226,809
  characters) changes. Tests pin text in the agent's scripts unchanged, so it is the
  evaluation.md exception for a reliability fix; run A, the first run after it, records each
  removal; and the setting is the off arm a later run can compare, and a team's way out (GP-18).
- **Consequences:** invariant 2 holds on the text spoken: a stray character no longer hides a
  claim from the claim rule («تم重 إنشاء طلبك», "I've 重created your ticket"), and the ID rule
  reads a fullwidth colon or point as its ASCII form, and fullwidth or other-script digits, and
  "12重34重5", as the numbers they are. Invariant 4 gains one change: a fixed-set value that
  differs from a member only by a stray character (a ticket type "Bug重") parses as that member
  and is read back as it. A term a team needs in a third script ("μs", a supplier's Chinese name) is
  taken out unless the agent declares it. A letter Unicode adds after Python's tables, outside
  the removed ranges, is kept, and so is a later symbol. `remove_stray_script` called directly
  raises ValueError for a tag that is not `ar-SA`, `ar` or `en`. The settings' digest gains the
  key; `ModelReplied` gains two fields with defaults, the turn span two attributes, `TextTurn`
  one read, and the `languages` facade two names. `TurnRecord`, `CallReport` and `t2v/1`'s
  messages keep their fields, and no new public event is added.
- **Evidence:** plan 007's Block G and "The owner's decisions" (Q10 to Q14);
  `tests/t2_agentic_voice/domain/test_scripts.py`,
  `tests/t2_agentic_voice/agent/test_talker_scripts.py`,
  `tests/t2_agentic_voice/voice/session/test_talker_scripts.py`,
  `tests/t2_agentic_voice/testing/test_parity.py`; `tests/ole5_voice/test_agent_scripts.py`,
  `tests/ole5_voice/evals/test_action_score.py`, `test_action_play.py`, `test_action_run.py`.

## D-085 · A spoken reply stops before its second question · 2026-11-11 · Accepted (the owner's answer of 2026-11-11)

- **Context:** in a demo call, Ole5's talker was asked to open a ticket. It wrote one reply that
  asked how urgent the problem was a dozen ways, then played out the caller's silence («ما في
  رد، فأنا ما أقدر أفتح تذكرة الآن», "no answer, so I can't open a ticket now"), and all of it
  was spoken. A read-only scan of the 1,727 stored talker replies (the dev runs of K and S, and
  run A's dev run `a1-dev`; the talker's clauses, those with `phrase` false) found 139 that ask
  the caller a question (a clause ending in "?" or «؟») and none that asks two; 4 go on after
  their one question (a step answer, or "if you tell me more, I can help"). Asked "Add the
  library rule that a spoken reply stops before its second question?", the owner answered on
  2026-11-11 "Yes, add it".
- **Decision:**
  - **The rule** (`agent/question_limit.py`). In one talker reply (one turn, `agent/turn.py`,
    across its model requests), the talker's own clauses are said up to and including the
    first one that asks the caller a question. The next clause that also asks one is not said,
    nor anything after it in that reply: the reply stops there. The clauses between the two
    questions are said.
  - **A question** is a clause whose last character is "?" or «؟» (the library's
    `QUESTION_MARKS`), once the spaces at its end and the closing quotes and brackets the
    clause splitter reads past (`domain/text/clauses.py`'s `CLOSERS`) are taken off. So «...؟»
    and `...?"` ask. The agent's choice, as the scan counted: "?!", «؟.» and a mark inside the
    clause do not.
  - **What counts:** only the talker's own clauses, and only those said. The limit reads the
    clauses the guard passed in this reply, so a clause the guard blocked, or one the
    stray-script filter left with nothing to say, asks nothing. The session's fixed lines (a
    progress line, a notice, an action's read-back and its closing question, its outcome lines)
    are not the talker's clauses: they neither count nor stop a reply.
  - **Where it sits.** Each clause is judged as it comes, in the turn, after the check for a
    clause the filter emptied and before the guard. The question past the limit, and each
    clause after it, never reaches the guard: it is neither said nor blocked, and no notice is
    said in its place.
  - **The rest of the reply, beside the guard's `drop_rest`** (the agent's reading of what
    `drop_rest` does, and where the stop differs):
    - *The turn's remaining stream.* `drop_rest` closes it at once. The stop reads it to its
      end, its text unsaid, because a tool call comes after the text in the stream: a tool call
      the model makes in the same request still runs as it does today, and its result is kept
      for the call's next turns as always. An action called there is still read back.
    - *The next request inside the turn.* `drop_rest` makes none, and neither does the stop:
      after the request's tools have run, no request follows, since nothing more of the reply
      would be said. So the model's text of that request (`answer.text`, which holds the unsaid
      words) is never sent.
    - *The heard history.* For both, it holds only what was said, since the session builds it
      from what played. The stop gives the model no note (a blocked clause gives one).
  - **The setting:** `guard.questions_per_reply`, an integer of at least 1, 1 by default
    (`T2V_GUARD__QUESTIONS_PER_REPLY`). None, given in code, sets no limit; an environment
    variable left blank keeps the default.
  - **The count.** `ReplyDone.unsaid_clauses` (internal) counts the clauses the reply left
    unsaid, and `TextTurn.unsaid_clauses` reads it for a team's tests. The turn logs
    `talker_reply_stopped` at INFO with `call_id`, `turn_id`, `reason` (`question_limit`) and
    `unsaid_clauses`, never a word of the reply.
  - **What it never does:** change a clause's text; hold text back; ask a model; change a tool
    call; change what the model is sent (`test_no_action_baseline.py` and `test_baselines.py`
    pass unchanged).
- **Why on by default:** it stops the demo's defect from the next call on, and no measured
  outcome moves. Read only, the agent ran the same stored replies through the built rule's pure
  part (`said_clauses`) at the default: runs `k1-dev-a` to `d`, `k1-dev-spoken`, `k1-smoke`,
  `k1m-dev-a`, `k3-dev-a` to `d`, `s-120b-2` to `5` and `a1-dev`, 1,727 replies and 6,039
  clauses. 139 ask a question, none asks two, 4 go on after their one question, and none
  changes.
- **Consequences:** a reply asks the caller one thing at a time. A reply that asks two things
  in one go ("Is it urgent? Is it blocking your work?") says the first only. A question asked
  before a tool round counts too, so steps answered after the round that end in "Did that
  work?" lose that last question. A clause after the stop that the guard would have blocked is
  not blocked, so no `GuardBlocked` and no notice come of it. A team whose instructions ask for
  two questions in one reply raises the setting. `ReplyDone` gains one field with a default,
  `TextTurn` one read, `SpeechGuard` a read of the clauses it passed, and the settings' digest
  the key. `domain/text/clauses.py`'s closers are public (`CLOSERS`), and the turn's stream
  closer moved to the chat model port's module (`closing`), so `turn.py` stays under its size.
  No public event, `TurnRecord`, `CallReport` or `t2v/1` message changes.
- **Evidence:** the owner's answer above; `tests/t2_agentic_voice/agent/test_question_limit.py`,
  `tests/t2_agentic_voice/agent/test_talker_questions.py`,
  `tests/t2_agentic_voice/voice/session/test_talker_questions.py`,
  `tests/t2_agentic_voice/testing/test_parity.py`,
  `tests/t2_agentic_voice/core/test_settings_talker.py`.

## D-086 · Each turn's language from a classifier: a third value of `stt.live_language`, off until run H's keep rule · 2026-11-12 · Accepted (the owner's rulings of 2026-11-10 and approval of 2026-11-11, plan 007's Block H, Q15 to Q20 each settled (a); the downloads approved as listed)

- **Context:** Whisper writes a turn in the language it is told. Until now a live call told it
  the call's language, fixed at join (D-038, D-066), so an English question in an Arabic call
  came back as Arabic sounds (plan 006's run X: the English items' accuracy 0.813 sent as
  English, 0.027 sent as Arabic). A spoken-language classifier hears a few seconds of speech and
  says which language it is. The owner's ruling of 2026-11-10 in the roadmap: "We should
  implement both of them and see their effectiveness and the latency improvements or delays
  they bring"; to the draft of plan 007's Block H: "Yes, and I agree to download the
  dependencies and models". Asked on 2026-11-11 "Approve Blocks H and I with my recommendations
  for Q15 to Q25 and the downloads?", the owner answered "Approve both". The agent's offline
  check of 2026-11-10 (280 dev variants with speech, whole clips, Arabic against English) found
  ECAPA right on 93% and Silero on 84%: in-sample, one speaker (D-006). It shaped the block and
  proves nothing.
- **Decision:**
  - **A third value.** `stt.live_language = "classified"` sends each turn to Whisper in the
    language a classifier heard, chosen among the agent's languages. `session` stays the
    library's default (GP-18, Q19). An agent of one language runs no classifier.
  - **The rule** (`domain/turn_language.py`, pure; Q17, Q18, Q20). Once a turn holds
    `stt.classifier_from_s` (2.0) seconds from where the speech detector heard its speech
    begin, counted in bytes and never on the clock, those seconds go to the classifier, once a
    turn, on a task of its own. When the turn's request goes, in order: `short` (the speech had
    not reached 2.0 s), `late` (no verdict yet: the request never waits), `busy`, `failed`,
    `unsure` (the best share under `stt.classifier_min_share`, 0.7), else `classified`. Only
    `classified` moves the call's current language; every other case keeps it, so after an
    English question the short "yes" to its English read-back goes as English. The two numbers
    are registered for run H, not tuned on dev; another pair is a dated amendment.
  - **When it decides** (`voice/stt_language.py`, `TurnLanguages`). A turn's language is decided
    when its 600 ms hold begins (D-067), the moment a talker call sends its held request, in a
    call with no talker too; with no hold, when the turn closes. Every request of the turn names
    that language, its `Transcribing` carrying it, with when it was decided and the speech held
    then. Speech that resumes in the hold undoes the decision. An overlap's requests name the
    current language (`overlap`). The call's end cancels every classification in flight.
  - **The classifiers.** The port is `LanguageClassifier` with `LanguageScores`, parsed at the
    port (each share from 0 to 1, summing to 1, and `mass`, the share the agent's codes held of
    the model's whole output); an answer that does not parse is a failure. The adapters are
    reached through the `classifiers` facade: `SileroLanguage` (`stt.classifier = "silero"`, the
    default), Silero's 95-language model on the onnxruntime the base install already has; and
    `EcapaLanguage` (`ecapa`), ECAPA on VoxLingua107 on torch through SpeechBrain. One
    classification runs at a time a process (a second is `busy`), on
    `stt.classifier_threads` (2) threads.
  - **Where torch may live (Q15).** Only in the library's optional extra
    `t2-agentic-voice[ecapa]` (SpeechBrain 1.1.2, torch 2.15.0, torchaudio 2.11.1), which this
    workspace installs with `uv sync --group language-id` and no app depends on. On Linux,
    torch and torchaudio come from PyTorch's CPU index, so the lock holds no CUDA package; a
    team that adds the extra on Linux needs the same index lines in its own `pyproject.toml`
    (the guide's `languages.md`). Only `adapters` may import torch, torchaudio or SpeechBrain
    (an owner rule in `harness.toml`), and only inside `EcapaLanguage.load`; the library's own
    code may not import `huggingface_hub` (a ban).
  - **Where the model files are kept (Q16).** In the folder `stt.classifier_dir` names, with no
    default, fetched once by hand, outside every repository and `var/` (on the laptop,
    `%LOCALAPPDATA%\t2-agentic-voice\models\`, one folder a model). Each file is checked against
    its pinned size and SHA-256 at every load and by `t2v doctor`. Nothing is downloaded at run
    time. The files, from Hugging Face at pinned commits:
    - `speechbrain/lang-id-voxlingua107-ecapa` at `0253049ae131d6a4be1c4f0d8b0ff483a0f8c8e9`
      (Apache-2.0): `embedding_model.ckpt` 84,474,355 bytes, `classifier.ckpt` 762,555,
      `normalizer.ckpt` 1,063, `hyperparams.yaml` 1,519, `label_encoder.txt` 2,204,
      `config.json` 51 (85,241,747 in all);
    - `deepghs/silero-lang95-onnx` at `bf21c4f59503dc182ab4d69328889b93c51bf70f` (MIT, Silero
      Team): `lang_classifier_95.onnx` 16,972,591 bytes and `lang_dict_95.json` 2,183. A third
      party's re-upload of the file silero-vad v4.0 loads; whether it equals Silero's own was not
      checked.
    The hashes are in the adapters (`ECAPA_FILES`, `SILERO_FILES`) and the guide.
  - **The yes rule with a turn in another language.** When the heard words' language is not the
    read-back's, the rails of the model's judgement (D-082: the no words and the change markers)
    read those of every language the agent speaks; the lists that place a yes stay the
    read-back's. A rail only asks again or corrects, so this never confirms what the rule
    refused before.
  - **What observers see.** `TurnRecord.language` is now the tag of the language the turn was
    sent in, and `TurnRecord.language_by` says how it was chosen (`session` under `session`, so
    a report reads as before); the turn's speech-to-text span names the language sent and, for a
    classified turn, its share. No new public event, no audio, no score of a turn not classified.
  - **What a kept arm changes (Q19).** Nothing in the library's defaults. If run H's keep rule
    holds, the arm it keeps becomes the setting Ole5's live calls run with, which the owner sets
    in their `.env` (`T2V_STT__LIVE_LANGUAGE=classified` and the classifier's keys), recorded in
    an amendment of this entry with the numbers.
  - **The measurement, run H** (plan 007's "Run H"). H1, `poe eval-languages`: every variant of
    a split through the file-fed pipeline at real-time pace, with no spend, in four passes at one
    commit (off, Silero, ECAPA, off again), each turn's classification, decision and end
    recorded; the language each call language (the ordinary call, an Arabic call, an English
    call) would send is computed from that record with the library's rule, and `--read` gives
    the time condition (4) against the two off passes. H2, `poe eval --language-from <H1 pass>`
    (with `--language-base` on dev): Whisper on each variant in the language H1's rule named for
    its first turn. Runs O and the echo timing keep refusing any value but `session`.
- **Consequences:**
  - D-066 gains a third value; its `session` stays the default and its measured `auto` stays
    refused by its rule. D-067's hold and early start never wait on the classifier.
  - D-018's answer to open question 2 (one install, no extras) is amended for this one extra,
    which the base install never needs. D-032's torch check is amended: it now walks `uv.lock`
    from every member's base dependencies, refusing any `torch*`, `nvidia-*`, `cuda-*` or
    `triton` package there, and proves torch comes only through the extra.
  - `poe check` loads no model and imports no torch, and gives the same answer with or without
    the `language-id` group. An exact `uv sync` without the group removes the extra, after which
    ECAPA's `load` refuses with its fix.
  - Costs and risks, said plainly: ECAPA shares the CPU with every call's speech detector and
    Smart Turn (bounded by one classification at a time and the thread setting; run H measures
    one call, and how many calls a CPU holds is the reliability work's count); a verdict comes
    late on turns a little over 2 s, which keep the current language; a long Arabic turn may be
    sent as English when the share passes 0.7 wrongly; text from silence may be sent as English;
    the short turns, where most yeses are, keep the current language, so a short «لا» over an
    English read-back after an English turn goes to Whisper as English (the model's word on what
    it writes decides it, under today's rails). The model's memory is recorded by H1 where the
    platform tells it.
  - Public names gained, all provisional: the port and its scores, the `classifiers` facade,
    `Providers.classifier`, `TurnRecord.language_by` and the new meaning of
    `TurnRecord.language`; the `evals` facade's `turn_languages`, `LanguageTurn`, `chosen` and
    `LanguageChoice`.
  - Debt: several calls classify one at a time (TD-145); the CPU index is checked again at the
    deployment (TD-146); Silero's file is kept by a third party (TD-147).
  - *Amended 2026-11-12, run H on dev: no arm is kept; `session` stays the default, Q19's
    setting is not written, and held-out is not run.* Both classifiers meet condition 4 (10
    paused cut-offs each, 12 allowed; the median paired turn-end difference 0.8 ms for Silero
    and 2.0 ms for ECAPA against the off passes' 1.5 ms) and condition 3. Silero fails
    condition 2: the ordinary call 5 items worse, none better, one a request. ECAPA passes
    condition 1, English in an Arabic call 10 items better and none worse (p = 0.002, the
    English items' accuracy 0.08 to 0.37, no Arabic item worse), and fails condition 2: the
    ordinary call 4 items worse, none better, each a short English turn heard as Arabic in an
    English call, one a ticket number item. ECAPA helps a call held in Arabic and harms only one
    held in English; a rule for that is a dated amendment for the owner before any further run
    (plan 007's Future improvements).
- **Evidence:** the owner's words above; run H's passes and runs (`lid1-dev-off-a`,
  `lid1-dev-silero`, `lid1-dev-ecapa`, `lid1-dev-off-b`; `lid2-dev-label`, `lid2-dev-ar`,
  `lid2-dev-en` and each classifier's three arms, in the history); the download step's smoke of 2026-11-11 (each adapter
  loaded from the folder with no request and no file written; an English, a Saudi and an MSA
  dev variant classified as their items' languages by both; on 2.0 s clips at 2 threads, the
  wall-clock median about 7 ms for Silero and about 250 ms for ECAPA, which are run H's
  expected lines before H1); `tests/t2_agentic_voice/domain/test_turn_language.py`,
  `test_language_scores.py`, `test_yes_rule_languages.py`,
  `tests/t2_agentic_voice/voice/test_stt_language.py`,
  `tests/t2_agentic_voice/voice/session/test_turn_language.py`,
  `tests/t2_agentic_voice/adapters/test_silero_language.py`, `test_ecapa_language.py`,
  `test_model_files.py`, `tests/t2_agentic_voice/testing/test_turn_languages.py`,
  `tests/harness/test_install.py`, `tests/harness/test_arch_models.py`, and Ole5's
  `tests/ole5_voice/evals/test_languages_run.py`, `test_languages_score.py` and
  `test_run_arms.py`.

## D-087 · Every clause a talker call speaks kept on disk by its exact text, behind a setting · 2026-11-11 · Accepted (the owner's rulings of 2026-11-10 and approval of 2026-11-11, plan 007's Block I; `tts.cache_clauses` on by default by the owner's ruling of 2026-11-12, over run I's keep rule)

- **Context:** each clause of a reply is one request to Orpheus, Groq's text-to-speech, which
  streams its audio back. Only the fixed phrases (greetings, notices, progress lines) were made
  once and played from disk (the phrase cache, D-033), and D-033 left caching the talker's
  clauses for later. A clause said again cost a request again: one of Groq's published 10 a
  minute a model (the design's 10.4) and about 0.25 s of waiting for its first audio (plan 003).
  The owner ruled on 2026-11-10, in the roadmap: "we should cache everything we can, because all
  of it is what the agent generated and we have full access to it and since we would an exact
  match, no user will hear the info of another"; and "make it on disk without consent, because
  this what our agent produced". Plan 007's Block I drafted the cache with five questions. Asked
  "Approve Blocks H and I with my recommendations for Q15 to Q25 and the downloads?", the owner
  answered on 2026-11-11 "Approve both", so each is its option (a): every clause a talker call
  speaks is kept, a passage it reads, an action's read-back, its sending line and its outcome
  among them, never the echo's words (Q21); one run T arm measures it (Q22); it lives under
  `storage.var_dir/<agent name>/clauses/`, at most 512 MB, the clauses played longest ago
  removed past it (Q23); the key has no "speaking rules' version", since it holds the text sent
  (Q24); and run I's keep rule, if it passes, turns the library's default on for every team
  (Q25).
- **Decision:**
  - **The settings** (`core/settings/tts.py`): `tts.cache_clauses`, False by default, and
    `tts.clause_cache_mb`, at least 1, 512 by default (a megabyte is 1,000,000 bytes). No folder
    setting: the cache is `storage.var_dir/<agent name>/clauses/`, beside `phrases/`.
  - **The cache** (`adapters/clause_cache.py`, with `clause_files.py`, its folder and its index,
    and `clause_counts.py`, its counts): `ClauseCache` is a `TextToSpeech` that wraps another and
    meets `HeldSpeech`, a protocol beside the port (`domain/ports/text_to_speech.py`) with one
    method, `held(text, *, language)`. The port is unchanged, so `GroqTTS`, a team's adapter and
    every fake stay as they are. It is built with no IO (`ClauseCache(tts, *, folder, voices,
    trim_silence, max_mb)`, or `from_settings`); `open` reads its folder; `aclose` lets its
    writer finish, at most 5 s, drops the rest, and never closes the adapter it wraps.
  - **The key** is a SHA-256 of the files' format tag, the wrapped adapter's `name`, the language
    tag, that language's model and voice, `tts.trim_silence`, and the text exactly as the provider
    is sent it, hashed from a JSON list so two inputs cannot run together, cut to 32 hex
    characters. The text sent comes after the speaking rules, the pronunciation map and
    `provider_text`, so a change to any of them that changes a clause's words changes its key
    (Q24); D-033's rule of keying on the text sent, never the text written, is the clause
    cache's too. With the adapter's name in it, a take one adapter made never plays for another.
  - **Keeping a take.** `synthesize` passes each chunk on at once, unchanged, and keeps a copy.
    Only once the stream has ended whole is the take queued: one sample rate, some audio, no
    chunk cut short, at most 4 MB. A take that raised, came back cut short, gave no audio or was
    stopped is never kept. `synthesize` never serves a held take: the bridge asks `held` first.
  - **Writing.** One writer task, its queue at most 64 takes (a full queue drops the take); each
    write in a thread, to a temporary name and then renamed (`adapters/wav_files.py`, which the
    phrase cache now uses too). Two takes of one clause at once: the first is kept, the second
    is counted as held.
  - **Reading.** At `open`, in a thread, each take file of its own naming is an entry, and each
    temporary file of its own naming is removed; nothing else in the folder is read, touched or
    removed (GP-21). The index lives in memory, so a miss is a dictionary look-up. A hit is read
    in a thread within 100 ms, else it is a miss and the clause is requested as before. A file is
    a take only when it reads as the cache writes one (a mono 16-bit WAV, its frames matching its
    header, at most 4 MB); anything else is a miss, its entry dropped and its file removed.
    `held` never raises.
  - **The bound.** Past `tts.clause_cache_mb`, the writer removes the takes played longest ago
    until under nine tenths of it; a hit moves its take last and touches its file. A file the
    system will not let go of stays for the next round, and the trim goes on down the order, so
    the bound holds, the take just written included.
  - **`clear()`** removes every take it keeps (its own files, in its own folder) and resets its
    counts. **`counts()`** and **`taken()`** (which also resets them) give a frozen
    `ClauseCounts`: hits, misses, takes kept, takes not kept by why, unreadable files, failed
    writes, takes removed, the entries and megabytes held, and each look-up's seconds, hits' and
    misses' apart; no text and no key.
  - **The bridge** (`voice/tts_bridge.py`) checks once, when it is built, whether its
    text-to-speech holds speech. If so, a clause with text and no fixed audio asks `held` first.
    A take it gets plays as a fixed phrase plays, with no `Synthesizing` and no request, once the
    bridge has checked again that no stop dropped the clause while it was read; its
    `ClauseQueued` is marked `held`. With any other text-to-speech nothing is looked up.
  - **The session's counts** (`voice/session`). A held clause is a cache hit but never a fixed
    phrase: `Clause` gains `held` beside `cached`, the reply's span counts `cached or held` as its
    `cache_hits`, and the call's usage counts the hit with no characters.
  - **A reply said again says what was sent** (not behind the setting, since it corrects what a
    caller hears). `Clause` gains `sent`, the request's text, and its own language. The repeat
    (`Speaker.repeat`, the echo's `again`) sends each clause's `sent` text in its own language,
    the call's when it has none, where it used to send the caption in the call's language. So
    a repeat says each clause as it was first said (the speaking rules applied, an English clause
    of an Arabic call in the English voice), and finds its held takes.
  - **The composition** (`api/voices.py`): it declares the phrase cache on the providers'
    text-to-speech, then, with `tts.cache_clauses` on and an agent whose calls run the talker
    (`settings.session.mode_for`), builds and opens the clause cache over it and pushes the
    cache's own close on the runtime's stack; otherwise the calls get the providers'
    text-to-speech itself. An echo agent's calls never have one: the echo says the caller's words
    back, which the owner's reason ("what our agent produced") does not cover. An `OSError`
    making or reading the folder at the start stops the runtime's start, as the phrase cache's
    does.
  - **Public:** `ClauseCache` and `ClauseCounts` in the `stores` facade beside `PhraseCache`, so
    a timing run builds the cache as the runtime does. D-032's sentence on `stores` is amended
    with it: `ClauseCache` is the second public name no public signature names
    (`ClauseCounts` is named by `counts()`).
  - **Logs:** `clause_cache_opened`, `clause_cache_closed`, `clause_cache_trimmed`,
    `clause_unreadable`, and `clause_write_failed`, `clause_lookup_failed` and
    `clause_writer_failed` with the error's type only: never a text and never a key, since a key
    is a hash of a short text that can be guessed back (GP-19).
  - **What it never does:** keep the caller's audio or the echo's words; keep a take that
    failed, was cut short, gave no audio or was stopped; play a take for any text but the one it
    was made from, in the same language, model, voice, adapter and trimming; send a request of
    its own; fail or delay a clause on a disk error (a miss, then the request); write outside
    its folder, or remove a file not of its own naming; ask consent (the owner's ruling); log a
    text or a key.
  - **Ole5's part: run T's arm only** (run I, plan 007's measurement). `poe first-audio` gains
    `--clause-cache on|off`, off by default, refused for held-out. On, the run pins
    `tts.cache_clauses` true in its recorded settings and the replay builds the cache, new, in
    the run's folder (`<out>/clauses`), over its counting voice, so the voice counts only the
    requests a miss sends. The replay opens it before its start says the progress lines, takes
    its counts once each call has ended, and drains it at its close; the run clears it once the
    smoke call has passed, so the first measured call starts cold. A recording's attempts keep
    their counts apart, and one replayed after a rate limit is left out of the shares. The
    scorecard and the history line hold the run's numbers (`ole5_voice/evals/first_audio_cache.py`):
    the hits' shares in each item's first variant and in the rest, the look-ups' times, Orpheus's
    own first audio beside them, the turns whose first clause was held, the requests per call
    minute with and without the hits, the takes, and the keep rule's first four conditions. Ole5
    sets nothing in its own settings or server until the keep rule says so.
- **"No user will hear the info of another."** The audio is a function of the key alone, and the
  key holds the whole text, so a hit says exactly the words the agent is saying to this caller
  now. A ticket number reaches speech only in an outcome line, unique to its ticket, or in the
  last four digits of the caller's own tickets (invariant 3). A read-back is heard again only by
  a caller whose read-back is the same word for word. Said plainly: a hit starts sooner than a
  request, so a caller who can make the agent say a clause exactly could tell whether it was said
  in some call since it was last removed. The agent judged it negligible and proposed nothing
  (the owner's rule of 2026-11-03, no hardening rounds). At rest, the cache keeps the agent's
  words from calls as audio, read-backs of callers' requests among them; the traces keep the
  same text already (D-079).
- **The invariants.** D-033 is amended: "Text built from heard words never reaches the phrase
  cache" stays true of the phrase cache, which holds only the declared phrases; the clause cache
  keeps every clause a talker call speaks (a read-back too), never the echo's words, and this
  closes D-033's sentence that left caching talker clauses for later. Invariant 8
  (`docs/SECURITY.md`) gains a sentence: the agent's own synthesized voice (the phrase cache and
  the clause cache) is not call audio and is kept with no consent, though the clause cache's
  takes say the agent's words of a call; SECURITY.md's trust boundaries gain a row for call
  content at rest under `storage.var_dir`. Invariant 2 holds: the guard reads each clause
  before it is asked for, and a hit plays exactly that text's audio; Block G's filter sits
  before both (D-084). Invariant 3 holds: the cache gives no tool or caller anything. Invariant
  7's lock file keeps one writer a folder. D-066 and D-067 are not touched.
- **Why off by default:** GP-18. A characterization test proves the path with the setting off
  unchanged, and the existing text-to-speech, speaker, session and run T tests pass unchanged.
  Run I (plan 007's measurement, `i1-dev-120b`) reads, on run T's dev split, the hits, the
  Orpheus requests saved, each look-up's time and the time to first audio; only if all five of
  its keep rule's conditions hold does `tts.cache_clauses` become True by default for every team
  (Q25). Otherwise the default stays off, the result is recorded, and the cache stays for a team
  to turn on. *Amended 2026-11-12, run I's result: the default stays off.* Of 266 clauses asked,
  9 were held (3.4%), all in an item's later variants and none in a first one (condition 2,
  at least 2%, fails); a miss's look-up 0.038 ms and a hit's read 10.5 ms at p90 (conditions 3
  and 4 hold); two calls failed, neither from the cache (condition 1, no call failed, fails);
  the search path's p90 4,397 ms against T0's 3,009 and the 4,000 bound, the knowledge base
  timing out in the run (condition 5 fails). The cache works and costs no time, but a clause
  seldom comes back within the agent's calls.
  *Amended again 2026-11-12, the owner's ruling: on by default.* Told run I's result, the owner
  ruled "turn on clause cache as the default of the library since it helps and never costs
  anything except space, its failed conditions do not really reflect its value": of the three
  conditions that failed, two read the network of the day (a call lost to Whisper, one request
  refused, the knowledge base's timeouts on the search path) and one the share of first-variant
  hits, while a miss costs 0.04 ms and a hit saves a request and about 0.2 s. So
  `tts.cache_clauses` is True for every team, bounded by `tts.clause_cache_mb`, and
  `T2V_TTS__CACHE_CLAUSES=false` turns it off; run T's `--clause-cache` stays off unless named,
  so its runs stay comparable with T0's. GP-18's measured move is waived here by the owner's
  word, recorded as such.
- **Consequences:** a team that turns it on keeps the agent's words of its calls as audio under
  `var_dir`, at most `tts.clause_cache_mb`, removed only past the bound or with the folder; the
  guide's data-and-privacy page says so. `ModelUsage.cache_hits` (public) now counts held
  clauses too, so a call with the cache sends fewer `requests` and `characters`; a turn's
  `tts_first_audio_ms` is the first requested clause's, so a held first clause moves it to the
  next or leaves it empty. One bad take (clipped or mispronounced, but not flagged cut short)
  plays to every caller who gets that text until it is removed, and the same if Groq changes a
  model under its name: the remedy is to delete the folder. The phrase cache's key still leaves
  out `tts.trim_silence` and the adapter (TD-061). `ClauseQueued` gains a field with a default,
  `stores` two names, and the phrase cache's reading now refuses a file whose header counts more
  frames than its data. No public event, `TurnRecord`, `CallReport` or `t2v/1` message changes.
- **Evidence:** plan 007's Block I, "Run I" in its measurement, and "The owner's decisions" (Q21
  to Q25); the tests `tests/t2_agentic_voice/adapters/test_clause_cache.py`,
  `tests/t2_agentic_voice/adapters/test_clause_cache_files.py`,
  `tests/t2_agentic_voice/voice/test_tts_bridge_held.py`,
  `tests/t2_agentic_voice/voice/session/test_held_clauses.py`,
  `tests/t2_agentic_voice/testing/test_audio_call_clauses.py`,
  `tests/t2_agentic_voice/core/test_settings_clause_cache.py`,
  `tests/t2_agentic_voice/api/test_runtime.py`, and Ole5's
  `tests/ole5_voice/evals/test_first_audio_cache.py`.

## D-088 · The gate's tests run on every core, and its slowest tests do less of what the gate already does · 2026-11-11 · Accepted (the owner's request and approval of 2026-11-11)

- **Context:** the owner asked "can you optimize the gate tests so that it doesn't take too much
  time every time we use it". `poe check` took 14 to 15 minutes, almost all of it the test step:
  7,438 tests, one after another, on one core of the laptop's eight (coverage already on
  Python 3.12's `sys.monitoring`, `core = "sysmon"`). A profile (`--durations`) found 150 tests
  at half a second or more making 62% of the time: a test that ran the gate's own commands on the
  whole repository again, the architecture and docs checkers' "repository is clean" tests (what
  the gate's `arch` and `docs` steps run), a pacer test that played a real minute of frames, run
  A's runner tests playing every dev scenario, and 48 small-project architecture tests each
  reading every installed distribution's files.
- **Decision:**
  - **Every core:** `poe test` runs `pytest -n auto` (pytest-xdist 3.8.0, with execnet 2.1.2, MIT,
    in the root's dev group; the owner answered "Yes, download them"). Each worker is a process of
    its own, so the suite's isolation (tests/conftest.py, tests/isolation.py) holds in each; the
    whole suite passed on six workers with no change to a test.
  - **Less of what the gate already does**, each test keeping what it protects: the commands
    test runs the real `python -m` checks on two small projects, one clean and one with an
    architecture and a docs violation, and asserts each exit code and last line; the checkers'
    "repository is clean" tests keep only what the gate's steps do not fail on (that the check
    reads real code and docs, never an OK on zero files); ARCH-DOC's repository test calls its
    rule alone; `tests/harness/conftest.py` reads the installed distributions once a run for the
    48 architecture tests (the environment cannot change within a run).
  - **No wall clock for a minute:** the pacer test plays its minute on a fake clock that steps as
    Windows' 15.6 ms clock does at its worst, at the original 100 ms bounds, beside one real
    second (it still catches a pacer that drifts: one sleeping a frame each time ends 33.8 s late).
  - **Smaller fixtures:** run A's runner tests play three dev and two held-out scenarios; the
    committed set is still read and checked by the real loader.
- **Consequences:** the gate takes about 3 minutes (179 s wall, its tests 158 s, while two other
  builds used the machine), from 14 to 15; on one core the trimmed suite takes 499 s, from 645 s
  on a quiet machine. Coverage holds at 99.40%. `poe test` run alone no longer fails on an
  architecture or docs violation anywhere in the repository; `poe check`, the definition of done,
  still does through its `arch` and `docs` steps. The real-time call tests (about three minutes
  of a serial run) are left as they are, since shortening each means re-timing its silences
  against the speech detector and turn timers. TD-072's pacer part is paid.
- **Evidence:** the profile and the timings above; `tests/harness/test_commands.py`,
  `tests/harness/test_check_architecture.py`, `tests/harness/test_check_docs.py`,
  `tests/harness/test_arch_doc.py`, `tests/harness/conftest.py`,
  `tests/t2_agentic_voice/voice/test_file_transport.py`, `tests/ole5_voice/evals/test_action_run.py`.

## D-089 · Four fixes from the owner's live calls: a draft's change, the model's reasoning, a negated claim, a turn split by a pause · 2026-11-12 · Accepted (the owner's approval of 2026-11-12, "Yes build them all", and their ruling on split turns)

- **Context:** after plan 007's held-out run passed, the owner made ten calls on the dev console
  (and a friend tested the English agent): "all of them went good", with one exception, call
  `_Hdmiy0vDE`, where "it asked me for a ticket number when I tried to submit one". Reading
  the ten records found four faults, each once:
  - **A draft's change taken for a note** (`_Hdmiy0vDE`, turn 4). The read-back stopped with
    «خلاص خلاص» (as the owner's stop ruling has it), the talker asked what to change, and the
    owner said «اذكر في التذكرة انه النظام معلق على جميع المستخدمين في شركتنا» ("mention in the
    ticket that the system is stuck for all users in our company"). The model took "mention in
    the ticket" for `add_ticket_note` and asked for the last four digits of a ticket never
    made. The prompt says a change calls the action again; nothing said it after a stop, and
    the note tool's description did not say it is never for a ticket only read back.
  - **The model's reasoning said aloud** (`_Hdmiy0vDE`, turn 5): «…عشان أضيف الملاحظة.User:
    "ما أعرف، سولها". Possibly they want us to ask the system for ticket status? But we can't.
    According to policies, …», played whole. gpt-oss wrote it into its answer, glued to the
    sentence before with no space. The adapter keeps only the answer's channel; nothing caught
    reasoning inside it. Because the clause splitter cut nothing inside a word, the glued
    sentences also hid a second question from the question limit (D-085). Run A's a2-dev
    stored the same kind of leak («…حالياً.We need to respond accordingly.…»), and 7 of the
    4,467 distinct clauses the runs stored hold a glued sentence.
  - **A negated claim blocked** (`_Hdmiy0vDE`, turns 8 and 9). Asked «افتحت التذكرة؟» with no
    ticket made, the reply was held back twice as `unsupported_claim` and the caller heard the
    `error` notice twice. The guard stores no blocked text; an offline check shows rule A blocks
    «ما فتحت التذكرة» ("I did not open the ticket"), which holds «فتحت التذكرة». The guide
    listed this as a known limit.
  - **A turn split by a pause** (`LTLrFU`, turns 5 and 6): "what tickets submitted with my", a
    pause past the end of turn, then "email". The second turn stopped the first's reply before
    any of it played, so the talker had both turns, but as two messages. It answered "email" as
    a question about sending email. The owner, approving the fixes: "A turn being splitted into
    two is a common thing to happen, so we need to account for it".
- **Decision:**
  - **A change after a stop calls the action again.** The library's note for a stopped
    read-back (agent/context.py's `DECLINED["stopped"]`) now ends "…and once they say it, call
    {action} again with the change". Ole5's note tool says it is "never for one only read back
    and not yet made: a change or an addition to that one, such as "mention this in the
    ticket", is a change to its draft, so call create_ticket again with it". Run A's dev
    scenario a48 gains a third turn: the change said that way, read back in a new draft, with
    no ticket number asked for.
  - **The model's reasoning is never said** (agent/leaked_reasoning.py, before the clause
    splitter, after the stray-script filter). From a sentence glued to the one before (a
    sentence's mark after a letter, a digit or a letter's mark, then no space) that begins with
    a capital Latin letter in a reply in Arabic, or with one of the reasoning's openings ("We
    need", "According to", "The user", "Possibly", …) in any language, or from any sentence that
    begins with a speaker's label ("User:"), nothing more of that request's text is said. The
    clause before it is said, the stream is closed (as `drop_rest` closes it), no tool of that
    request runs, and no request follows. `talker_reasoning_dropped` logs the count alone. The
    clause splitter cuts a word at a glued sentence's end before a letter that is no lowercase
    Latin one, so "t2.example", "3.5" and "e.g." stay whole, and a glued sentence it lets
    through is a clause of its own. A word list is the fast path: a model check of every reply
    would cost every reply its time (the owner's "lists plus a model's judgement" keeps the model
    for what the lists miss; none is added here). There is no setting; one can be added if a
    team's model needs it.
  - **A negated claim claims nothing** (domain/claims.py). A phrase right after ma or mub (waw
    or feh written onto it too) is no claim, unless the word before the negation makes it a
    conjunction (ba'd, awwal, yawm, kull, zayy, mithl, qabl, leen, tuul, daam: «بعد ما فتحت»,
    after I opened), «إلا» or «غير» (only) follows the phrase, or the clause asks a question.
    Any other phrase in the clause is read as before. The English defaults hold no negation to
    begin with.
  - **A turn split by a pause reads as one** (agent/context.py's `continued`). When the caller's
    words stop the reply to their last turn before any of that reply was heard, and they were
    said over nothing heard, they go on with that turn: the two are one user message, the
    earlier's words first. The calls, results and notes the talker kept of the earlier turn stay
    where they came, before that message, so the model sees what it found for the first part
    and decides again on the whole (a correction's second part may need another search: run
    S's s05). Past turns read the same: a `rolled_back` turn and the caller's next turn, with no
    heard reply between them and the next not a command, are one message. Nothing of the
    session changes: the report, the events and the yes rule keep each turn's own words.
- **Consequences:**
  - The caller of `_Hdmiy0vDE` would have heard the read-back again with the change, "I need the
    ticket's last four digits to add the note." and nothing after it, and "no, I did not open
    the ticket".
  - The caller of `LTLrFU` would have been answered "what tickets submitted with my email".
  - Run A's held-out split runs once, and its run passed before these fixes, so a48's new turn is
    dev's alone, and the fixes are checked on dev run A and run S (plan 007's progress log).
  - Over the 1,827 distinct replies the runs stored, the leak rule fires once, on a2-dev's
    leak.
- **Evidence:** the ten dev-console records (`var/dev-console/*.jsonl`, the owner's, read
  only); `tests/t2_agentic_voice/agent/test_talker_split_turns.py`,
  `tests/t2_agentic_voice/agent/test_leaked_reasoning.py`,
  `tests/t2_agentic_voice/domain/test_claims.py` (the negation's adversarial cases),
  `tests/t2_agentic_voice/domain/test_clauses.py`, `test_clause_stream.py`,
  `tests/t2_agentic_voice/agent/test_talker_actions.py`, `tests/ole5_voice/tickets/test_actions.py`,
  `tests/t2_agentic_voice/voice/session/test_talker_kept_steps.py`; plan 007's progress log for
  the runs.

## D-090 · Code names no plan's tracks or blocks (DOC-PLANWORDS), and a real-time test holds on a loaded machine · 2026-11-13 · Proposed (the agent's, under garbage-collection.md's step 5, in the round the owner asked for on 2026-11-13; the inventory the owner answered named the check)

- **Context:** garbage collection round 2 (plan 008) read plan-time names in the library's and
  the Ole5 app's living docstrings in six areas (its agt-4, dom-10, tst-13, ada-9, api-11, and
  the facades' "plan 007's Block H"), after round 1 had removed them once (plan 004's app22): a
  plan's tracks and blocks are its own work units, and once it is completed they tell a reader
  nothing. The round's gates then failed real-time tests under the load of several gates at
  once, in three blocks' runs and on the merged branch, each passing alone: the clause cache's
  0.1 s disk reads, a 0.1 s chat deadline that held the SDK's first request, a 50 ms and a 0.1 s
  bound in `test_stt_language.py`, and a loopback duck bounded at 0.03 s that took 0.229 s.
  Both are mistakes seen twice; garbage-collection.md's step 5 makes such a mistake a check, a
  test or a doc.
- **Decision:**
  - **DOC-PLANWORDS** (`scripts/doc_refs.py`, from `poe docs`, beside DOC-MILESTONE): no code
    file (`[docs] code_dirs`, its exempt files aside) nor a TOML file at the root names a plan's
    track or block, the word followed by a capital letter or a number. Code names the
    capability, or cites the decision or the plan. Docs are not read: a plan's own record of its
    tracks is its history. GP-14 names it.
  - **A real-time test holds on a loaded machine**, since the gate runs on every core (D-088): it
    checks the order of events or what was given, or runs on the test's clock; a limit the test
    is not about is raised in the test; a wall-clock bound the test is about leaves room for the
    load. GP-12 says it, enforced by review: no check tells a bound a test is about from one it
    is not.
- **Consequences:** the branch held 209 such names after its first four blocks, 7 after the
  last two, and none at the close. The round's real-time tests changed as the rule says: the
  clause cache's tests raise the cache's read limit (`relaxed_reads`, in the adapters' tests'
  conftest) but for the test of a slow read; the chat deadline test warms the SDK first and
  bounds 0.5 s; the language test's held request is checked by order and its blocking
  classifier at half its 2 s block; the loopback test checks the stop path's order and the
  amount of audio the client heard. Three wall-clock bounds W2 saw and never saw fail
  (`test_file_transport.py`, `test_turn_hold.py`, the calls' ticker) are left as they are.
- **Evidence:** plan 008's inventory, progress log and decision log; the rule's test,
  `tests/harness/test_doc_refs.py`'s `test_code_and_the_root_toml_never_name_a_plans_track_or_block`;
  the tests changed, `tests/t2_agentic_voice/adapters/conftest.py`,
  `tests/t2_agentic_voice/adapters/test_groq_chat_checks.py`,
  `tests/t2_agentic_voice/voice/test_stt_language.py` and
  `tests/t2_agentic_voice/test_loopback_interruptions.py`.

## D-099 · M9, the voice experience at the level of top-tier voice agents, comes now, before M6 and M7 · 2026-11-16 · Accepted (the owner's approval of plan 010 on 2026-11-16)

- **Context:** M5 closed on 2026-11-12, and that day the owner asked to skip M6 and M7: "Ok, now
  that the pure voice agent is done, I want to skip M6 and M7 for now". On 2026-11-15 testers'
  calls showed what still keeps the voice behind top-tier agents (old search results drowning new
  questions, refusals without a search, repeats, Arabic hearing, the silence timer, the first
  connect), and the owner asked to take the voice experience to that level. Voice for a team's own
  agent is built on its own branch (`plan-009-integration`), which main does not hold; the owner
  ruled on 2026-11-15: "No I want to build on todays main, while only getting voice improvements
  from plan-9, I am not interested by integrating Langchain/Langgraph agents now. I just want to
  elevate the voice experience".
- **Decision:** plan 010 is M9 and comes now, built on main; M6 and M7 come after it. It takes
  from the team's-agent branch only five voice pieces, by path, each commit naming its source.
  The plan sets no dates and orders its work by gain per hour of work, the obvious wins first.
- **Consequences:** M6's reliability work and M7's rehearsal wait. The roadmap holds no M8 on
  main, since the team's-agent branch uses that number. If that branch is ever merged after this
  plan, its pure-move splits conflict with this plan's edits in `agent/` and `voice/`: a later
  decision, only if the owner wants it.
- **Evidence:** the owner's words of 2026-11-16: "Ok, I approve the plan. Lets start implementing,
  focus on what brings the best improvements by hour of work and obvious wins first." and "Lets
  not set timelines, we will work at our pace"; plan 010.

## D-100 · Other providers measured on the owner's and testers' calls; Groq stays the default until a bake-off and the owner's ruling · 2026-11-16 · Accepted (the owner's answers to plan 010's Q16, 2026-11-16)

- **Context:** D-004 kept Groq the only provider. Plan 010 found Arabic hearing the biggest gap
  in the voice (the owner's Saudi speech heard about 7 times worse than English, WER 0.344
  against 0.048; "Ole5" heard right 0 of 9 times live), the talker weak in Arabic, and no way to
  switch language with Whisper told the call's language. Its provider study named candidates
  Groq does not host: ElevenLabs, Speechmatics, Cohere and Soniox for speech-to-text, ElevenLabs
  and Inworld for voices, OpenAI and Google for the talker. The owner answered on 2026-11-16: "I
  can provide some new models providers for you if you make a search and give the best ones to
  test" and "I can provide this today if you guide me to the best options we can have".
- **Decision:** D-004 is amended for measurement. Another provider may receive the owner's and
  testers' audio or text, in a bake-off or a tester's call, once (1) its adapter sits behind the
  library's port for that part (D-030, GP-22); (2) its key is a `SecretStr` setting with a
  `_FILE` form, never logged (GP-19); (3) it has its trust-boundary row in SECURITY.md (its
  output is data, never an instruction) and its adapter's `DataFlow`; and (4) the owner has set
  its data controls (training off) before the first request. A provider becomes a default only
  on its bake-off's registered rule (plan 010's measurement section) and the owner's ruling;
  until then Groq stays the default and the fallback.
- **Consequences:** the Groq-only setting types are loosened (`stt.provider` first), and each
  key's setting is added before the owner pastes the key into `.env`, since a `T2V_` name the
  settings do not know stops the app. Callers who are not developers still wait for M6's notice
  (D-076); testers are told whose service hears them (plan 010, Q3).
- **Evidence:** the owner's words above; plan 010's provider guide of 2026-11-16 (the
  accounts, their data settings and the names of the keys' settings).

## D-101 · The flight-booking agent is the second app and the main agent shown; Ole5 is the check that a change is general · 2026-11-16 · Accepted (the owner's request and answers to plan 010's Q23, 2026-11-16)

- **Context:** plan 010 set out to take the voice to the level of top-tier voice agents, measured
  on Ole5's calls. On 2026-11-16 the owner gave the agent a teardown of a public airline-concierge
  demo they admired and asked: "For the sake of comparison, lets make our voice agent do a similar
  use-case (flight booking), and let make the ole5 as a reference or an assurance that both benefit
  from the improvements and a prove that the improvements are general, but lets make the demo and
  testing and comparing using the flight booking agent." Then: "I want the flight agent to be our
  main agent we show and work on."
- **Decision:** a second app, `apps/flight-voice-agent/` (package `flight_voice`), built only on
  the library's public API like Ole5, with a mock airline, read-only tools and one action, the
  booking, read back in full and confirmed by a clear spoken yes (invariant 1), never by a typed
  code. Every option is spoken; the page may also show cards mirroring what was said, never
  needed (the owner's answer "Spoken + optional cards"). It has its own page on its own port, a
  male Saudi voice, and a persona and an airline named by the owner. It is the main agent shown,
  and its scripted calls (run F) are plan 010's demo and main test set; Ole5's sets rerun after
  each change to a shared part, as the check that the change is general. Its build spec is
  [flight-voice-agent.md](flight-voice-agent.md).
- **Consequences:** the library gains what a second app needs (the access-code route, the call's
  date, spoken numbers by register, card rows, the measurement's paced model), each used by Ole5
  too. The library's checks and docs count two apps. Nothing is copied from the demo's brand, text
  or prompt.
- **Evidence:** the owner's words above, and their answers to Q23 of 2026-11-16: "Spoken +
  optional cards (Recommended)", "Read-back + spoken yes (Recommended)", "A male Saudi voice, name
  later (Recommended)", "Its own page (Recommended)".

## D-102 · websockets declared by the library and owned by its adapters · 2026-11-16 · Proposed (the agent's; needed by the two streamed providers the owner asked to test on 2026-11-16, with no download)

- **Context:** the owner asked on 2026-11-16 to test HUMAIN's speech engine and Nabrah's. Both
  hear a turn only over a WebSocket: HUMAIN's through Telnyx's streaming endpoint
  (`humain/realtime`), Nabrah's on its own. websockets 17.4 was already installed, under
  Pipecat, and ARCH-DEPS refuses an import the library does not declare.
- **Decision:** the library declares `websockets>=17.4` (uv.lock gained only the declaration;
  nothing was downloaded) and harness.toml's owners give it to the adapters layer beside httpx,
  with ARCHITECTURE.md's table to match. Its connections take no proxy variable and a logger
  that logs nothing (`adapters/provider_socket.py`), since its debug log writes the handshake's
  headers and every frame, and Nabrah's key travels in a frame. Its TLS keeps Python's default
  context, which still reads `SSL_CERT_FILE` and `SSL_CERT_DIR`: TD-004 and TD-015 cover it.
- **Consequences:** a streamed provider sits behind the batch speech-to-text port, one turn a
  connection, and pays its pacing there (TD-152) until a streaming port exists (plan 010's 5.1).
- **Evidence:** both adapters' smokes on 2026-11-16 (`b02_eh` heard right: Telnyx's HUMAIN engine
  in 4.8 s, Nabrah in 1.3 s); their tests on a fake socket.

## D-103 · A call's language may move within the call: any question or request in the other language moves it · 2026-11-16 · Accepted (the owner's ruling of 2026-11-16 under plan 010's Q20; off by default until run H keeps it)

- **Context:** D-038 fixed a call's language at join, so Whisper, told the call's language,
  translates an English question in an Arabic call into fluent wrong Arabic. On 2026-11-16 the
  owner ruled: "No, any English question or request should be enough to change the language and
  vice versa. We can achieve this be trying other providers STT, maybe they have auto-detection,
  they give probabilities or we use a language classifier to lock the language between Arabic
  and English."
- **Decision:** a fourth value of `stt.live_language`, `detected`, keeps the call's current
  language, the join's at first, as `session` does; each request names it with its prompt. A
  turn with at least `stt.detect_from_s` (1.2) seconds of voiced speech, counted from where the
  speech detector heard it begin to where it last stopped, never the silence after (ECAPA's gate
  failed by counting it, D-086), also goes at the same time naming no language and with no
  prompt. When that request hears the agent's other language (the provider's name mapped
  exactly, `domain/words.py`'s `heard_code`) and the turn is a question or request (two words or
  more, and not only the short replies of either language in either script,
  `domain/language_switch.py`), the turn's heard words are that request's and the call's current
  language moves to it: later requests name it, and the reply, the voice, the fixed phrases and
  the knowledge query follow. A spoken switch request ("English please", in both scripts,
  including how Whisper writes it told the other language) moves the call too, said over a
  reply or not, and the talker's `switch_language` tool moves it for any other wording. A
  read-back waiting when the call moves is dropped unconfirmed and read again in the new
  language, a new receipt required (invariant 1). A provider that reports no language it heard
  (Speechmatics' pack, Cohere, Telnyx's HUMAIN engine, Nabrah: `HEARS_NO_LANGUAGE`) gets no second
  request; its calls move only on a switch request or the tool.
- **Consequences:** each long turn costs one more Whisper request. `session` stays the library's
  default (GP-18); the Ole5 app turns `detected` on only when run H keeps the arm, by the rule
  plan 010 registered before any run. The dev console can choose it per call (D-104). A short
  "English please" said over an Arabic reply lets that reply play to its end, and the next one
  is English; stopping the reply would change the interruption rule, a measured outcome.
- **Evidence:** the owner's words above; tests `tests/t2_agentic_voice/domain/test_language_switch.py`,
  `tests/t2_agentic_voice/voice/test_stt_detect.py`, `tests/t2_agentic_voice/voice/session/test_call_language.py`,
  `tests/t2_agentic_voice/testing/test_audio_switch.py`; run H's numbers are added when it reads.
- **Amended 2026-11-26, the owner after Agent Lab's try 5** ("Fix this", on a turn said over a
  reply being heard in the call's language alone; "I want a seamless language-switch that switch
  the voice (when there is a specific voice for a language) and the reply language"): under
  `detected` a turn begun over a reply, or within 0.3 s after one, is detected as any turn. Its
  whole-overlap request, and its own when the caller went on after that one, goes twice at once
  when its speech holds `stt.detect_from_s`; its window (the first 0.75 s, which can only stop
  the reply) still goes once. A switched whole overlap is the turn's words, the call moves, and
  the reply to it is in the new language and that language's voice (the voice of each reply
  follows its tag, so an agent with a voice for each language changes speaker). Of try 5's three
  English turns heard as Arabic words in one call, the last began over a reply. The cost: an
  overlap's verdict on a long overlap the window did not stop waits for the slower of two answers,
  as a long turn's words do (run H, p95 1.46 s against 1.10 s); a listening sound, under 1.2 s,
  never waits. `hinted` and `single` keep D-117's rule: no overlap's answer moves the call.
  Tests: `tests/t2_agentic_voice/voice/test_stt_detect_overlap.py`, and `test_call_language.py`'s
  question said over a reply. Checked live on Agent Lab (Scribe, the Helper example, Orpheus clips
  through a fake microphone): an English question said 1.5 s into the Arabic reply stopped it and
  was answered in English by Orpheus' English speaker, and an Arabic question said over that
  reply moved the call back, answered by the Saudi speaker.

## D-104 · The dev console may choose one call's speech-to-text provider, model and language mode · 2026-11-16 · Accepted (the owner's request of 2026-11-16)

- **Context:** the owner, 2026-11-16: "A teammate wants to try them so as a way of trying them
  myself and my teammate in github, give me the option to try these deferent provider/models
  through the dev console as a quick way to try/switch them."
- **Decision:** the dev console's own routes (`<prefix>/dev/stt`, under `env` dev with the dev
  page on, loopback only) list the speech-to-text providers whose key is set (Groq's always), the
  models each takes, and the language modes, never a key or its path; a choice made before a
  call's offer is held to that closed list and taken by that call alone. No join token and no
  `t2v/1` message can choose. Each turn's line in the console, and its record, name the provider
  and model that heard it, with the request's time.
- **Consequences:** a developer tries each provider on a live call with their own keys in their
  `.env`; it measures nothing and moves no default (D-100 unchanged). A call heard by another
  provider still reports its usage under `stt.model`'s name (TD-153).
- **Evidence:** `tests/t2_agentic_voice/api/test_dev_stt.py`,
  `tests/t2_agentic_voice/voice/test_calls_talker.py`, the browser tests `test_browser_stt_choice.py`.

## D-105 · ElevenLabs' Scribe v3 is the default speech-to-text; Groq's Whisper the fallback · 2026-11-16 · Accepted (the owner's ruling of 2026-11-16, over the latency condition of plan 010's registered rule)

- **Context:** plan 010's comparison of 2026-11-16 (docs/project/stt-report-2026-11-16.md) ran
  seven providers on the golden set's dev split, 292 recordings of the owner's voice. ElevenLabs'
  Scribe v3 heard 209 right in its first run and 215 in its second, against Whisper large-v3's
  129 in both of its runs: 47 and 50 items better, 7 and 5 worse, beyond the noise each time, and
  better beyond the noise in Saudi Arabic and MSA in both runs (and in English in the second).
  Product terms caught 90% and 93% against 33%, ticket numbers 90% and 95% against 57%. It was
  slower: a request's median 514 ms and 669 ms from this laptop against Whisper's 259 ms and
  348 ms, so the registered rule's condition "no slower than Whisper plus its spread" fails, and
  the rule alone keeps Whisper. Asked "Make ElevenLabs Scribe v3 the default once its second run
  confirms it?", the owner answered on 2026-11-16: "Yes make ElevenLabs Scribe v3 the defualt".
- **Decision:** `stt.provider` defaults to `elevenlabs` (Scribe v3, keyterms from the agent's
  vocabulary, the language it heard and its probability on each transcript). Groq's Whisper is
  the fallback, chosen with `stt.provider = "groq"`. With the default and no ElevenLabs key, the
  runtime refuses to start, naming `T2V_ELEVENLABS__API_KEY` and the Whisper fallback in its FIX.
- **Consequences:** a call waits about a quarter to a third of a second more per turn for its
  words, until a streaming port lets Scribe v3 Live hear the caller while they speak (plan 010's
  5.1). Every developer needs an ElevenLabs key beside the Groq key, or sets the fallback; the
  quickstart sets it, to keep its one key. The audio of every call goes to ElevenLabs (D-100's
  conditions, its trust-boundary row in SECURITY.md); callers who are not developers still wait
  for M6's notice (D-076). The team keeps provider keys in `.env` as the key strings themselves
  (the owner, 2026-11-16: "I want the variables in .env to hold the real key strings and not a
  path to it").
- **Evidence:** the runs `b0-groq`, `el-dev` and `el-dev2` and the switch's Whisper baseline
  `sw2-dev-label`, in the run history (docs/generated/eval-history.md); the owner's words above.

## D-106 · An agent's time zone is a fixed offset from UTC, and a test call's date can be pinned · 2026-11-16 · Accepted (the lead's ruling of 2026-11-16 under D-101: no tzdata download)

- **Context:** the flight-booking agent (D-101) resolves "next Thursday" and «الخميس الجاي»
  against today in Riyadh, and its scripted calls need a fixed today. Python's zone names need
  the tzdata package on Windows, which is not installed and would be a download the owner has not
  approved; Riyadh keeps UTC+3 all year.
- **Decision:** `VoiceAgent.time_zone` is a `timedelta` or a fixed `datetime.timezone`, whole
  minutes from -12:00 to +14:00, UTC by default; a zone's name or anything else is refused when
  the agent is declared, naming the field. The prompt's "Today is" and the guard's year read in
  that zone. `TextCall(today=...)` and `AudioCall(today=...)` pin a test call's date.
- **Consequences:** an agent in a zone with summer time must give the offset it runs in; the
  flight agent's mock airline gives each airport a fixed offset and keeps its booking window in
  winter. Ole5 is unchanged (UTC).
- **Evidence:** the tests of `VoiceAgent.time_zone` and the pinned date (the flight library job,
  2026-11-16).

## D-107 · Numbers, times, dates and key combinations said in the caller's register, behind settings · 2026-11-16 · Accepted (the owner's answer to plan 010's Q11, "As proposed", 2026-11-16; off by default until row 1.8's measurement, GP-18)

- **Context:** replies said "Ctrl + Shift + R" symbol by symbol and numbers in one MSA form
  (num2words), and the flight agent says times, dates and fares in every turn. Q11's spoken forms
  were answered "As proposed" on 2026-11-16.
- **Decision:** `tts.spoken_numbers = "by_register"` says a reply's numbers, times, ISO dates and
  amounts in the caller's register (Saudi, MSA, English; `domain/text/arabic_numbers.py`,
  `spoken_words.py`), and `tts.spoken_key_combinations` says key combinations as their keys and
  spells capitals («كنترول شفت آر», "Control Shift R"). Both are off by default: they change what
  callers hear, so row 1.8's measurement keeps them first. Captions keep the text the guard read.
- **Consequences:** the Saudi forms are the agent's, unchecked by a native speaker (TD-058's
  15-minute check before the first demo). `TextCall` finds a read-back said in its shaped form.
- **Evidence:** the tests of the spoken forms (every timetable time, every day of a month and
  every number up to about 250,000 said with no digit) and of `TextCall`'s read-back forms.

## D-108 · A yes over the read-back books when the summary ends, for an agent that sets it · 2026-11-17 · Accepted (the owner's ruling of 2026-11-17, "Any yes books"; a library setting, off by default, which the flight app turns on: GP-18)

- **Context:** the owner's live test of 2026-11-17 (call 7tk, turns 6 to 16). A yes said over
  the flight agent's read-back, which runs 13 to 21 s, counted for nothing (D-081), so the caller
  had to say it again after the closing question; «خلاص، أكد الحجز» (OK, confirm the booking)
  stopped it as a stop word; and a bare yes over the closing question is asked again (the
  owner's ruling of 2026-11-10, "Yes, send it"). One booking took six read-backs.
- **Decision:** the owner chose "Any yes books": a yes said over the flight agent's read-back
  books once the summary has played to its end, a bare yes word («إيه», «نعم», «إي», "yes")
  included, unless the caller says anything else before it ends; and a yes over the closing
  question, after the summary played whole, books too, a bare one included. The lead's
  recommendation, not taken, was to hold only an explicit go-ahead ("book it", a yes beside a
  send word), since a bare «إيه» is often a listening sound. Built as
  `interruptions.yes_over_read_back` (off by default): in the `interruptions` group, because the
  read-back is a reply and a yes over it is speech over a reply that the session takes under
  `two_step`; not `turns` (the speech detector and Smart Turn), nor a `VoiceAgent` flag, so the
  flight app's settings turn it on as they turn on its guard settings. Under it:
  - a turn that is an overlap of the read-back's reply, begun after the summary's first audio
    and before its last clause played, the agent's voice going on over it, is the session's
    held yes (voice/session/held_yes.py): words the yes rule's lists read as a yes (a yes or a
    send word, the action's own among them, with only fillers beside them, and no no word,
    change marker or question mark) are held; for an agent that asks
    (`ask_on_unlisted_answers`), words the lists leave unplaced play on and go to the consent
    model under D-082's rails, its `yes` or `send` held, its `no` or `change` declining the
    read-back; never the agent's own lines heard back;
  - the held yes books once the summary has played in full with no other words begun since
    (no turn open or awaiting its words, no overlap undecided, no model's word awaited): the
    receipt is built as for any answer, now with the summary's first audio
    (`ReadBackReceipt.summary_began_at`), and `yes_rule.held` issues the confirmed action from
    the held turn's own words; the closing question is cut, or never said, and the `sending`
    line answers the held yes. A second yes, a filler or a listening sound keeps it held; any
    other words drop it; a new read-back, a decline, a repeat, the client's stop and the call's
    end leave it void;
  - over the closing question a bare yes (a yes among fillers) is a yes, and the model's plain
    `yes`, but to a send word alone; «خلاص» beside a yes or a send word, with only fillers
    else, plays on over the summary or the question and is a yes; each is asked again when the
    words are the agent's own lines heard back. «خلاص» alone still stops the read-back (D-081's
    amendment of 2026-11-11 stands).
- **Consequences:** for an agent that sets it, this amends invariant 1 (docs/SECURITY.md), D-081
  (a yes over the summary counts for nothing) and the ruling of 2026-11-10 (a bare yes over the
  closing question is asked again); with it off, every behaviour is as before, held by the
  characterization tests. A bare «إيه» meant only as a listening sound books, the risk the lead
  named. A single word such as «لا» over the summary goes on as before (fewer than `min_words`)
  and only drops a held yes; the caller answers after the question. The session's safety test
  found a yes said at the very instant of the summary's first audio, in the gap before it was an
  overlap, held; a held yes now needs an overlap of the read-back's reply begun after that
  audio, in the session and in the rule. Code moved out of the near-cap modules first
  (domain/yes_kinds.py, voice/session/read_back_heard.py, audible.py; `read_again` to
  read_back_moved.py; the send step to action_job.py).
- **Evidence:** the owner's ruling of 2026-11-17 (call 7tk of the live test); the tests
  `tests/t2_agentic_voice/domain/test_yes_rule_any_yes.py` and
  `tests/t2_agentic_voice/voice/session/test_read_back_held_yes.py` (each moment with the
  setting off and on, and the adversarial cases: before the summary played whole, a yes followed
  by other words, words before the read-back began, the agent's echo, a read-back replaced).

## D-109 · The flight agent lists a day briefly · 2026-11-17 · Accepted (the owner's ruling of 2026-11-17, "Brief, voice only"; the flight app's text, no library setting)

- **Context:** the owner's live test of 2026-11-17. A day of three or four flights took about
  20 s to list: each flight by its time and fare, a fourth by its part of the day, then "one
  way, per person". The return listing said the fare basis again.
- **Decision:** the owner chose "Brief, voice only". For a day of three or four flights the
  agent says how many there are, the first and last departure times, and the cheapest by its
  time and fare. A day of one or two flights is said each by time and fare, as before. The
  other flights are said only when the caller asks; their data stays in the result, and the
  cards show every flight. The fare basis is said once a call, on the first listing; the
  return listing and the relisted days no longer say it. A full flight named is said as full,
  with no fare. The screen is still never mentioned (D-075 stands: the lead's question named
  pointing to the cards as an option, and the owner did not take it).
- **Consequences:** this amends D-101's "every option is said aloud" for the flight agent. The
  listing results gain `count`, `first_departs` and `last_departs`, computed in code, and the
  options keep their numbers and the cards' row order, so a number pick still matches the
  card. Run F's `max_options`, `said_any` for the fare basis and `repeat` are read against the
  brief listing, by rule F's amendment of 2026-11-17, registered before any result (the flight
  spec's 7.1). A voice-only caller who picks "the third one" gets the third in the list order,
  which may not be the third to leave.
- **Evidence:** the owner's ruling of 2026-11-17 (plan 010's decision log); the flight app's
  `tools/says.py` and `tools/listing.py`, and their tests under `tests/flight_voice/tools/`.

## D-110 · A card may name its slot on the page · 2026-11-17 · Accepted (the owner's ruling of 2026-11-17 on the flight page's three segments; a new optional field, which changes nothing for a page that ignores it)

- **Context:** the owner ruled on 2026-11-17 that the flight page shows three segments, the
  outbound flights (or a calendar of flights for a span of days), the return flights, and the
  review for confirmation, each filled in place. A card had no way to say which segment it
  fills, and the page could only guess from its title.
- **Decision:** `Card.slot`, an optional closed-shape name, lowercase letters and `_`, 1 to 20
  of them (`outbound`, `return`, `review`), none by default. `t2v/1`'s `card` carries it as
  `slot` (null when none), and the reference client hands it to the page, null for a session
  that sends none, and drops a card whose slot is of another shape, as it drops one whose
  source is not text. It is no text to show and carries no number, so the output guard does not
  read it. A page with segments puts the card in the one its slot names; any other page shows
  it where it shows every card.
- **Consequences:** no setting (GP-18: a new optional field that changes nothing for an app that
  ignores it). The protocol fixture (`tests/t2_agentic_voice/fixtures/t2v_protocol.json`) lists
  the field, and every card on the wire now holds `"slot": null` unless it names one. The
  flight app's tools set it, and its page fills its segments by it.
- **Evidence:** the protocol round trip, the client contract tests and the model's refusal of a
  slot of another shape (`test_protocol.py`, `test_browser_card_rows.py`,
  `test_browser_cards.py`, `tests/t2_agentic_voice/domain/test_cards.py`).

## D-111 · Plain speech: a clause that is not speech is never said, and the request is tried once more · 2026-11-17 · Accepted (the lead's ruling under GP-18; a library setting, off by default, which the flight app turns on)

- **Context:** the owner's English call of 2026-11-17 (91Sw) said nonsense twice. Turn 6 was
  markdown bold around a zero-width space, two more, an ellipsis, a dash, "The", "This" and a
  broken copy of the history's cut mark ("[cut ..."), and every filter passed it to
  text-to-speech; turn 2 joined two questions with a run of 21 dots, which the splitter did not
  cut, so the one-question limit (D-085) let both be said. gpt-oss writes such text now and
  then; the next request on the same context was clean.
- **Decision:** `guard.plain_speech` (off by default; agent/plain_speech.py), the diagnosis's
  option B: (1) a run of two or more dots or ellipses right after a sentence's mark is taken
  out, and one right after a word becomes one ellipsis, before the leak check and the splitter,
  a run at a piece's end held until the next character comes; (2) a whole clause is not speech
  when fewer than half of its characters, spaces aside, are letters, combining marks (the
  Arabic harakat among them) or digits, or when it holds "[", "{" or "<": from it on nothing
  more of that request is said and none of its tools runs, as a leak is dropped; (3) a request
  that said nothing so is sent once more, the same messages with a new first line and nothing
  of its text kept, while the turn has a request left (`llm.max_requests_per_turn`); a retry
  that is not speech too, or none left, ends the reply, and the session says the `error`
  notice when none of it was said; (4) the zero-width space, the word joiner, the byte order
  mark and the markdown marks, the asterisk and the backtick, are taken out of every clause
  before it is said.
- **Consequences:** a turn whose first request is junk costs one more request, about 2 s, and
  usage counts it as any request. A stage note glued to a real question is caught first by the
  leak check under `guard.drop_stage_notes`; alone, rule 2 drops that whole clause, the
  question with it. `agent/turn.py`'s request builder moved to `agent/turn_request.py` first, to
  stay under 300 lines.
- **Evidence:** the diagnosis of 2026-11-17. On the stored corpus (every heard text of runs
  f-dev-4, f-dev-5 and f-dev-6, and the owner's two replies: 818 replies, 3,011 clauses), the
  rules drop 13 clauses in 9 replies, all junk: f-dev-4's stage notes and its spoken tags and
  JSON dump (7 replies), f-dev-5's spoken `<action tool="book_trip"/>` (1), and the owner's
  turn 6 (4 clauses); none in f-dev-6. The dot rule changes what the question limit lets be
  said in exactly 2 replies, f-dev-5's f15 (five questions joined by dot runs) and the owner's
  turn 2. The tests in `tests/t2_agentic_voice/agent/test_plain_speech.py`.

## D-112 · OpenAI's chat models for the talker, behind `llm.provider`; the library's own checks stay on Groq · 2026-11-17 · Proposed (the owner's list of 2026-11-17, item 3: "try OpenAI's GPT models"; off by default, GP-18)

- **Context:** the talker runs on Groq's `openai/gpt-oss-120b` (D-004, D-074), which is fast but
  follows instructions loosely and wrote nonsense twice in English in the owner's live test of
  2026-11-17. The owner asked to try OpenAI's GPT models for the flight agent, and approved a
  "lean Saad" whose model picks flights, reads dates and confirms in its own words, which makes
  the model's quality matter more. OpenAI's Chat Completions take Groq's request shape, and the
  `openai` key group existed (D-100). Probed on 2026-11-17 with the owner's key: every model from
  gpt-5.4 on refuses function tools in Chat Completions with any `reasoning_effort` but `none`
  ("To use function tools, use /v1/responses or set reasoning_effort to 'none'"); gpt-6-astra
  refuses `none` outright.
- **Decision:** `llm.provider` takes `openai` beside `groq` (the default). Under it the talker's
  requests go to `OpenAIChat` (adapters/openai_chat.py: raw HTTPS through httpx, no SDK, Groq's
  wire reused for the messages, the tools and the stream; `parallel_tool_calls` on, since the
  talker runs each call at once and refuses a second action itself; usage asked for in the
  stream), inside a `ChatRoute` (api/chat_route.py) that sends each request to the provider of
  its model, so the yes rule's check (D-082) and the uncertain overlap's request (D-069) stay on
  Groq's gpt-oss-120b, the model they were measured on. `llm.model` names four OpenAI models,
  gpt-6-luna, gpt-5.6-luna, gpt-5.4-mini and gpt-6.1-terra, each served by `openai` and taking
  `reasoning_effort = "none"` alone; the settings refuse a model its provider does not serve and
  an effort its model does not take, under `T2V_LLM__MODEL` or `T2V_LLM__REASONING_EFFORT` with
  the fix. Run F's `--model` takes them, its `--effort` takes `none`.
- **Consequences:** a call under `openai` needs both keys, and the talker's requests (the system
  prompt, the heard words, the tools' results) go to OpenAI as its `DataFlow` says (SECURITY.md's
  row). Reasoning with tools on these models would need the Responses API, a second wire not
  built. Nothing changes by default.
- **Evidence:** the adapter's and the route's tests (`test_openai_chat.py`, `test_chat_route.py`).
  The trial of 2026-11-17 (the owner's key; the lead's notes folder, `gpt_trial.md`): on the flight
  agent's 28 dev first turns, a turn's first clause at p50 / p95 took 1.43 / 2.37 s on gpt-oss-120b
  (Groq, medium), 1.76 / 2.08 s on gpt-5.4-mini, 1.85 / 2.59 s on gpt-6-luna (2.40 s at p95 with the
  first line fixed, 86% of its input then cached), 1.90 / 2.62 s on gpt-5.6-luna and 3.00 / 3.86 s on
  gpt-6.1-terra; every tool call of every model was valid. Run F's dev pass (three plays each):
  gpt-oss-120b 19 of 28 (f-dev-6, 56 of 84 plays, $0.55), gpt-5.6-luna 21 (65 plays, $0.56),
  gpt-6-luna 22 (65 plays, $0.29), gpt-5.4-mini 23 (67 plays, $2.09) in the run history; every
  violation of every pass is a time with a leading zero read as an ID (f13, f18).

## D-113 · The lean flight agent beside the scripted one, its booking checked in the app's code · 2026-11-17 · Accepted (the owner's ruling of 2026-11-17, "Lean next to it"; the flight app's code and one setting, `FLIGHT_VOICE_AGENT`, scripted by default; for the mock airline alone)

- **Context:** in the owner's live calls of 2026-11-17 the flight agent felt clunky because our
  code kept overriding the model: a scripted read-back and a strict yes rule, six fixed pick
  kinds and a rule against the model resolving a pick, closed date forms and a gate that listed
  nothing before a return day, and tool results that dictate every sentence. HUMAIN Air's demo
  feels natural with a thin loop and a good prompt.
- **Decision:** a lean agent beside today's (`apps/flight-voice-agent/src/flight_voice/lean/`),
  chosen by `FLIGHT_VOICE_AGENT` (`scripted`, the default, or `lean`), compared on live calls and
  by run F's outcome mode (`poe eval-flights --agent lean`), the winner kept. The same airline,
  trip state, persona, words, page and voice layer; four tools of plain data with no scripted
  `say` (`find_flights`, `choose_flights`, `book_trip`, `traveler_profile`); short instructions
  with a calendar written in code, the model resolving dates and picks itself. What stays in
  code: facts only from tools (the output guard's rule B, plain speech) and one booking check:
  `book_trip` books the trip chosen so far only when it is complete, a reply since it was last
  completed or changed states its total, that reply played at least up to the total, and the
  caller spoke after it, read from the call's `AgentSpeechEnded` and `UserTurnEnded` events.
  The model's judgement that the caller agreed is the yes: any yes books.
- **Consequences:** this departs from the library's "only actions act" design (invariant 1, the
  read-back and its receipt) for the mock airline alone: the lean agent declares no action and
  its `book_trip` is a tool that writes to the mock store, as the scripted agent's action job
  does, for the call's verified traveler, one booking a call, a write whose end is not known
  never sent again. A bare yes the model misjudges can book, which the scripted agent's yes rule
  would not let; the check still refuses a booking whose total was never said and heard. The
  library gains one read-only accessor, `TextCall.emitted`, so a call held in text gives its
  events to an app's tools as observers get them. The calendar is written when the agent is
  declared, so a lean server holds the day it started, and its airline keeps that day as its
  today; it is restarted daily, `FLIGHT_VOICE_TODAY` pinned only to today, and a call on a
  calendar whose day is not Riyadh's today logs `lean_calendar_stale`. A spending run of the lean mode, and the live calls, decide which agent stays.
- **Evidence:** the owner's live calls of 2026-11-17 and their five diagnoses (confirmation,
  picks, cards, ranges and listing, nonsense); the tests in `tests/flight_voice/lean/`,
  `tests/flight_voice/test_server_lean.py` and `tests/flight_voice/evals/test_run_lean.py`.
- *Amended 2026-11-18, the owner's ruling:* "lets lossen it a bit, the confirmation can be done
  before the agent saying the total, I have it on screen and also it probably said it with 'and
  the cheapest is 840 riyal' or something". The booking check no longer needs a reply that states
  the trip's total and played past it: a reply of the agent's ended since the trip was last
  completed or changed, and a caller turn after it, are enough. A yes said before a change still
  never books the changed trip (the owner's call that morning: a yes to the 09:30 summary, then
  18:15 chosen and booked in the same reply, refused). The owner also ruled that saying the
  reference unasked is fine ("it is not a hard requirement"), so `book_trip` gives it again.

## D-114 · ElevenLabs v4 Turbo is the default text-to-speech, in the owner's voice; Groq's Orpheus the fallback; Telnyx beside them · 2026-11-17 · Accepted (the owner's pick by ear and their ruling of 2026-11-17, "Make elelevnlabs as the default and groq as the fallback")

- **Context:** the owner wants a better voice for the flight agent's Saad than Groq's Orpheus
  (abdullah, troy), and will pick it by ear, Saudi speech first; they named ElevenLabs ("V4,
  maybe turbo") and Telnyx's Bayan. The key reads ElevenLabs' `eleven_v4`, `eleven_v4_turbo`,
  `eleven_v3`, `eleven_v3_conversational`, `eleven_multilingual_v2` and Flash v2.5, all with
  Arabic; Bayan is Telnyx's own model of 13 Arabic dialects and English, 113 speakers, the Saudi
  men among them Fahd, Jasem and Tamer (its voices list, 2026-11-17). Both stream: ElevenLabs'
  `/stream` answers raw PCM as it is made (v4 and v4 Turbo too, probed), Telnyx's WebSocket
  base64 PCM frames; Telnyx's REST answer arrives whole.
- **Decision:** `tts.provider` takes `elevenlabs` (the default, by the owner's ruling below),
  `groq` (the fallback) or `telnyx`, each on its key group's key (a missing key refused at the
  build, naming it and the Groq fallback).
  `tts.languages` holds the chosen provider's own models and voices (core/settings/
  tts_voices.py); unset, it is that provider's default map (ElevenLabs `eleven_v4_turbo` in the
  library voice Saud for Arabic and the premade Brian for English, until the owner's pick below;
  Telnyx Bayan Fahd and Michael), so one setting switches the voice, and the settings refuse a voice of another
  provider. The caches, the usage counts and the doctor go on reading `tts.languages`, so a
  take is keyed by the voice that made it whichever provider. `ElevenLabsTTS`
  (adapters/elevenlabs_tts.py) streams one HTTPS request a clause at 24 kHz with the clause's
  `language_code`; `TelnyxTTS` (adapters/telnyx_tts.py) one WebSocket a clause at Bayan's own
  16 kHz; both read the PCM through the Groq adapter's WAV reader (adapters/pcm_takes.py), so
  the silence trim and the cut-short flag are the same. Telnyx's occasional error frame is a
  retryable server error.
- **Consequences:** every developer needs the ElevenLabs key for speech as for Scribe (D-105),
  or sets `tts.provider = "groq"`, as the quickstart does; `GroqTTS` refuses another provider's
  voices, and the Ole5 eval commands build the text-to-speech the settings name
  (`Providers.text_to_speech`). Measured from
  this laptop on 2026-11-17 (20 requests each, a clause a request): the first audio of a short
  Saudi clause at p50 0.18 s on Groq, 0.21 s on ElevenLabs v4 Turbo, 0.85 s on v4, and 1.46 s
  on Telnyx Bayan, whose new WebSocket per clause costs about 0.65 s of it: one socket kept open
  for the call, each clause flushed on it, gave 0.60 s (not built; a pool of open sockets per
  voice, closed at Telnyx's 20 s idle limit, would be). An
  ElevenLabs key may carry its own credit cap: the owner's stopped at 10,000 and, raised, at
  20,000 during the measurement, and with it every ElevenLabs request, Scribe's included.
  ElevenLabs' own streaming socket for v4 Turbo (its Text-to-Dialogue socket, the line's
  clauses sent into one turn) gave 0.17 s and kept the voice's flow across clauses; using it, or
  Telnyx's kept socket, needs a session per call in the port, a later proposal. No per-call switch on
  the dev console yet: the greeting cache and the clause cache are built for the runtime's one
  text-to-speech, so a voice is heard live by starting the server with `T2V_TTS__PROVIDER` set.
- **The owner's pick:** having heard the sheet, the owner ruled on 2026-11-17: "I Think
  Elevenlabs v4 turbo takes the cake, although i didn't like the Saud sound", naming two voices
  of their own search, `nhJWWCFdNdusuVUT3x19` first and `rpGHcNQJvO8dFNNFNj1v`, to be the final
  choice once they matched Saud's price and latency. Both were billed the same credits as Saud
  for the same read-backs and timed as Saud was (`tts_pick.md`). So ElevenLabs' default map is
  `eleven_v4_turbo` in `nhJWWCFdNdusuVUT3x19` for all three presets, one voice for Saad. Asked
  then whether the library's default should stay Groq, the owner ruled: "Make elelevnlabs as the
  default and groq as the fallback". So `tts.provider` defaults to `elevenlabs`, and
  `T2V_TTS__PROVIDER=groq` brings Orpheus back.
- **Evidence:** the listening sheet, its runs and `tts_pick.md` in the session notes of
  2026-11-17; `tests/t2_agentic_voice/adapters/test_elevenlabs_tts.py`, `test_telnyx_tts.py`,
  `tests/t2_agentic_voice/core/test_tts_providers.py`, `tests/flight_voice/test_settings.py`.
- *Amended 2026-11-18, the owner (after the demo):* "we would like to get back to our Groq voice TTS because we still have credits there": the flight app speaks in Groq's Orpheus (abdullah, troy) unless the environment names a provider (flight_voice/app_voice.py); the library's default stays ElevenLabs, and Scribe and the talker's model are unchanged.

## D-115 · One request a turn: Scribe v3's own language and probability move the call (`stt.live_language = "hinted"`) · 2026-11-17 · Accepted (the owner's request of 2026-11-17; a library setting, off by default until run H's Scribe arms are measured, GP-18)

- **Context:** under `detected` (D-103), each turn of 1.2 s of voiced speech or more goes twice at once: once naming the call's language, and once naming none so that the provider detects the language. On 2026-11-17 the owner asked: "we should utilize Elevenlabs scribe v3 language probability to switch the language seamlessly during a call instead of sending two requests", and "I thought that Elevenlabs scribe v3 give me the ability to limit the detected languages to a list, or at least gives the probability with each request, which then we can change the parameter for the language if the other has surpassed a certain threshold". ElevenLabs' API reference (speech-to-text convert, read 2026-11-17) says:
  - `language_code` is optional and "can sometimes improve transcription performance if known beforehand", which makes it a hint;
  - `secondary_language_codes` holds "additional … language codes that may be present in the audio, alongside language_code". It is taken by scribe_v3 only and sent as one repeated form field per language (the batch guide);
  - every answer carries a detected `language_code` and its `language_probability`, 0 to 1, both required;
  - no field limits detection to a list.

  The docs do not say whether an answer to a request that named a language can report another language.
- **Decision:** a fifth value of `stt.live_language`, `hinted`, keeps the call's current language as `detected` does, but each turn sends one request. That request names the current language as the hint and carries the agent's other languages beside it. They travel on the clip as `AudioClip.other_languages`, a new optional field defaulting to empty, so the port's signature and every team's adapter are unchanged; ElevenLabs' adapter sends them as `secondary_language_codes`, on scribe_v3 only. The call moves to the answer's language when all three conditions hold:
  1. the language maps exactly to another of the agent's codes;
  2. its probability is at least `stt.switch_min_probability` (0.8, a placeholder until the arms are measured);
  3. the turn is a question or request by D-103's text rule.

  That answer is then the turn's words, and later requests name the new language, as under `detected`. A spoken switch request and the talker's `switch_language` tool move the call too, and a read-back waiting when the call moves is read again (invariant 1). The rule is in `domain/language_hint.py`. On a provider that gives no language probability (every one but `elevenlabs`), `hinted` runs as `session`, and the runtime's start logs `hinted_as_session` once.
- **Consequences:**
  - A long turn costs one Scribe request instead of two, and waits for one answer instead of the slower of two.
  - Whether the hint lets Scribe report the other language is measured, not assumed. If Scribe echoes the hint, `hinted` never moves the call, and the arms' missed moves will show it.
  - `session` stays the default. The flight and Ole5 apps turn nothing on. The dev console offers `hinted` per call.
  - Run H gains four dev arms, `poe eval-languages --scribe-arm hinted|secondary|none|detected`,
    which spend:
    - (a) the hint with secondary languages;
    - (b) secondary languages alone, which the docs neither allow nor forbid;
    - (c) no hint;
    - `detected`, the reference, as a live call sends it: the request in the call's language,
      plus the one naming no language only for a variant whose first turn `detects`
      (`stt.detect_from_s`, 1.2 s of voiced speech) in an offline `--classifier detected` pass.
      `--language-from` names that pass, complete and at the same commit, split and data (the gate
      run H's Whisper detected arm uses, detect_arm.py). A variant the gate did not pass keeps its
      named answer and its own seconds, and never moves the call.

    Each arm records the right, wrong and missed moves, the false moves on short replies, the WER
    and CER of each item language, the seconds to the transcript (p50 and p95), the moves at each
    threshold from 0.5 to 0.95, and, for each turn, whether `detected`'s gate sent its second
    request.
  - The keep rule, registered by the lead before any run (plan 010's progress log, 2026-11-17),
    read against the gated `detected` reference, which is the live mode. Keep `hinted` at the
    lowest threshold of the table where:
    - its false moves on short replies are 0;
    - its wrong moves are no more than `detected`'s;
    - its right moves are at least `detected`'s minus 2;
    - its WER in each item language is no worse than `detected`'s beyond the run's noise.

    That threshold becomes the default of `stt.switch_min_probability`; otherwise `detected` stands.
    `hinted` reads every turn's answer, so it may move the call on a turn of under 1.2 s of voiced
    speech, which `detected` never does; such moves count as right or wrong by the same truth.
- **Evidence:** the owner's words above; ElevenLabs' API reference and batch-language guide (read 2026-11-17). Tests:
  - `tests/t2_agentic_voice/domain/test_language_hint.py`;
  - `tests/t2_agentic_voice/adapters/test_elevenlabs_secondary.py`;
  - `tests/t2_agentic_voice/voice/test_stt_hinted.py`;
  - `tests/t2_agentic_voice/voice/session/test_call_language.py`;
  - `tests/ole5_voice/evals/test_scribe_arms.py`;
  - `tests/ole5_voice/evals/test_scribe_arm_run.py`.

  Run H's Scribe arms' numbers are added when they are read.
- *Amended 2026-11-17, run H's Scribe arms on dev (292 variants, each read as a turn of an
  Arabic and of an English call, 584 turns, 194 due to move; passes `sa-dev-hinted`,
  `sa-dev-none`, `sa-dev-detected` and the gate `sa-dev-gate`, at 374a400):*
  - **(a) `hinted`** moved the call on 0 of 194 due turns at every threshold from 0.50 to 0.95:
    a request naming a language is answered in that language at probability 1.0, so Scribe echoes
    the hint. It fails the keep rule; `hinted` stays off and `detected` stands.
  - **(b) secondary languages without a hint** are refused by Scribe (both smoke requests failed),
    so the arm was dropped.
  - **(c) no hint** moved 179 at 0.8, with 20 wrong moves, all on short replies, and 15 missed.
    WER: English 5.0 %, MSA 7.2 %, Saudi 17.2 %, mixed 12.4 % (against (a)'s 4.0, 9.1, 20.7 and
    14.1). Seconds to the transcript p50 0.72, p95 1.10.
  - **`detected`, gated as live**, moved 174, with no wrong move, and missed 20, every one a short
    Arabic turn in an English call under the 1.2 s gate. Seconds p50 0.80, p95 1.46 (the slower of
    its two requests).
  - An exploratory reading, found after these results and so not a kept result: the no-hint
    answer alone on the gated turns (348 of 584), the named answer on the rest. It moves as
    `detected` does at 0.8 (165 right, 0 wrong, 0 on short replies), with one request a turn,
    p50 0.71 s and p95 1.14 s. A mode built on it needs its own registered run.

## D-116 · A yes over the question that ends any reply is answered once the reply ends, for an agent that sets it · 2026-11-17 · Accepted (the owner's ruling of 2026-11-17, "Any yes books"; a library setting, off by default, which the flight app turns on for its lean agent: GP-18; widened for an agent with a brain by D-155)

- **Context:** the lean flight agent (D-113) ends its summary with "Shall I book it?" /
  «أحجزها لك؟» and has no library read-back. A bare yes said over that question, or in the 0.3 s
  tail after the reply, was settled as a go-on overlap and never answered, so the call went
  quiet. A go-on overlap was answered only when the read-back's rule took it. The same holds for
  any agent's yes/no question whose yes is said over its last words.
- **Decision:** under `interruptions.answer_yes_over_question`, a go-on overlap that the
  read-back's rule does not take (it is asked first and wins) is held until its reply ends.
  - **What is held:** words that are a yes by the yes rule's lists in the language heard, the
    `words` group's additions included (`yes_kinds.question_yes`): a yes or a send word among only
    yes words, send words and fillers. Never with a question mark or a change marker, never
    fillers alone, never the agent's own lines heard back as the speech began. Its verdict must
    not be `own_words`.
  - **What drops it,** in the order said, as D-108 drops a held yes: any other words begun after
    it (over the reply, in its tail or once the agent was silent), a turn that stopped the reply or
    was answered, a command, a failed transcript.
  - **When it is answered:** as the caller's next turn, its words handed to the talker, once the
    reply has ended and its tail (0.3 s), `turns.vad_start_ms` and `LAG_S` (0.2 s) have passed,
    with no turn open, none awaiting its words and no overlap undecided. The reply must not have
    been stopped or cut, its last clause must have played and end with a question mark, no clause
    may be a read-back's, and the speech must have begun once that clause could first be heard or
    within the tail. At most one per reply, the first said; others settle as went_on.
  - `UserTurnEnded` gains the optional, read-only `reply_played`: the reply's clauses that played
    whole before the speech began (`voice/session/reply_played.py`).
  - The flight app turns the setting on for its lean agent, and adds `booking/lines.py`'s
    `SEND_WORDS` to its `words.send` («احجزها», "book it"), each unless the environment sets it.
    The lean booking check accepts a later turn heard before the summary ended whose
    `reply_played` begins the summary's text and states the total; its four refusals stand. Run F's
    lean mode says a `closing_question` turn over the reply's last clause once the clauses before it
    stated the trip's total (otherwise once the agent is silent), then waits up to `HELD_S` for it.
- **Consequences:** with the setting off nothing changes, and nothing is ever confirmed by it: it
  only hands words to the talker. A held yes's answer starts about 0.7 s after the reply ends, by
  default, which buys safety against a no begun in the tail. Log lines `question_yes_held`,
  `question_yes_answered` and `question_yes_let_go` (why: stopped, not_over, second or words).
  `interrupter.py` was split first as a pure move (`overlap_acts.py`). The scripted agent keeps it
  off: safe, but its other questions ("Which one would you like?") would change, unmeasured.
- **Evidence:** the lean review's scratch TextCalls and a checker's (a no after the yes, the
  Arabic send words, a total and question in one clause), each reproduced before its fix; the
  tests in `tests/t2_agentic_voice/voice/session/test_yes_over_question*.py` and
  `tests/flight_voice/lean/test_lean_yes_over_question.py`.

## D-117 · One request a turn, naming no language for a long turn: Scribe's answer is the turn's words and moves the call (`stt.live_language = "single"`) · 2026-11-17 · Accepted (the owner's request of 2026-11-17, "Yes please, try it"; a library setting, off by default until its run H arm is read, GP-18)

- **Context:** run H's Scribe arms on dev showed three things (D-115's amendment):
  - Scribe echoes a named language, so `hinted` moved the call on 0 of 194 due turns.
  - Told no language (arm (c)), Scribe reports the language spoken, but it moved the call wrongly on 20 short replies in 584 turns.
  - `detected`, gated as live, moved 174 with none wrong, at p50 0.80 s and p95 1.46 s, the slower of its two requests.

  The lead's exploratory reading of those passes used (c)'s answer alone on the gated turns and the named answer on the rest. At 0.8 it moved 165 right against `detected`'s 174, with 0 wrong and 0 on short replies; at 0.50 to 0.65, 174 right with none wrong; with one request a turn, p50 0.73 s and p95 1.15 s. It was found after the results, so it is not a kept result. On 2026-11-17 the owner asked: "Yes please, try it. I would like a one request language change without hurting the transcription."
- **Decision:** a sixth value of `stt.live_language`, `single`, keeps the call's current language as `detected` does, and sends one request a turn:
  1. **A long turn.** A turn's own or held request, when the turn holds `stt.detect_from_s` (1.2) seconds of voiced speech or more (`detected`'s gate), names no language. It carries the current language's prompt (Scribe's keyterms, as arm (c) sent it) and no secondary language. Its answer is the turn's words. The call moves when `hinted_switch`'s three conditions (D-115) hold on that answer:
     - the language is another of the agent's languages;
     - its probability is `stt.switch_min_probability` or more;
     - the turn is a question or request by D-103's text rule.

     The turn is then `switched` and later requests name the new language. Otherwise its words stand, in the current language.
  2. **A shorter turn** names the current language with its prompt, and never moves the call.
  3. **An overlap's parts.** Its window and overlap requests, and an overlap turn's own, name the current language, and their answers never move the call. A switch request said over a reply still does.

  Never two requests for one turn's audio. A spoken switch request and the talker's `switch_language` tool move the call too, and a read-back waiting when the call moves is read again (invariant 1). The rule is `domain/language_hint.py`'s `SingleRule`: `detected`'s `DetectRule` as its gate, `hinted`'s `HintRule` as its rule. `voice/stt_requests.py` sends it, through `detected`'s held-to-turn path. The speech-to-text port is unchanged. On a provider that gives no language probability (every one but `elevenlabs`), `single` runs as `session`, and the runtime's start logs `single_as_session` once.
- **Consequences:**
  - A long turn costs one Scribe request instead of two, and waits for one answer instead of the slower of two.
  - A long turn's `Transcribing` names the current language, the one its answer is read in, so the call report and the trace read as for a named request.
  - `session` stays the library's default, and no app turns `single` on until the keep rule holds. The dev console offers it per call (D-104).
  - Run H gains a fifth dev arm, `poe eval-languages --scribe-arm single --language-from <a --classifier detected pass>`, which spends:
    - a variant the gate passed sends arm (c)'s request (naming none, with the call language's prompt) as a turn of each call language. Its answer is the turn's words, read with `evals.hinted_switch`.
    - any other variant sends `detected`'s named request alone, which never moves the call.

    It is scored as the other arms are: right, wrong and missed moves, the false moves on short replies, WER and CER by item language, seconds p50 and p95, the moves at each threshold from 0.50 to 0.95, and each turn's record with `detects`. Under `single` a turn's words do not depend on the threshold, so its WER is read once.
  - **The keep rule, registered by the lead before any run.** Read `single` against `detected` gated as live (its own rule, `both.moves`). Both passes run at the same commit with the same gate pass, on dev. Keep `single` at the lowest threshold of 0.50 to 0.95 where all of these hold:
    - no false move on a short reply;
    - no more wrong moves than `detected`;
    - right moves at least `detected`'s minus 2;
    - the owner's condition, "without hurting the transcription", in each item language (English, Saudi, MSA, mixed):
      - the corpus WER is no worse than `detected`'s by more than 0.5 points;
      - and the item language is not worse than `detected`'s on more items than it is better, by the paired sign test by item at p < 0.05 (`evals.sign_test`). Each turn is paired by item, variant and call language. An item's net is the count of its turns with a lower WER, less those with a higher one.

    That threshold becomes the value of `stt.switch_min_probability` the flight app sets with `stt.live_language = "single"`. Otherwise `detected` stands. `session` stays the library's default.
- **Evidence:** the owner's words above; D-115's amendment. Tests:
  - `tests/t2_agentic_voice/voice/test_stt_single.py`;
  - `tests/t2_agentic_voice/domain/test_language_hint.py`;
  - `tests/t2_agentic_voice/voice/session/test_call_language.py`;
  - `tests/ole5_voice/evals/test_scribe_arm_single.py`;
  - `tests/ole5_voice/evals/test_scribe_arm_run.py`.

  The arm's numbers are added when it is read.

## D-118 · Progress lines said as a search starts, in several short wordings, with a short beat · 2026-11-18 · Accepted (the owner's "Yes, start them"; plan 010's 1.15, Q8 (a))

- **Context:** the whole-call study of 2026-11-17 (the owner's five calls, 58 turns, mean time to first audio 2.93 s; search turns 4.3 s, held back by a progress line said late and long) ranked these by time saved per hour; the owner said "Yes, start them" on 2026-11-17. Each library change is a setting, off by default, which the flight app turns on (GP-18).
- **Decision:**
  - Progress lines with several wordings (plan 010's 1.15, Q8 (a)). A language may give a progress line as one text, as before, or as a list of up to 8 different wordings: `Language.progress={"searching": ["…", "…"]}`, domain/declared_phrases.py's `ProgressLine`, stored as a tuple. Each wording is a fixed phrase synthesized at the runtime's start. Each time the line is due, the session says one of them at random, never the one the call said last for that key (voice/session/talker_play.py), so a caller who searches twice does not hear the same line twice running. An agent that gives one text sees no change. Public API: the old form is kept; a line given as wordings reads back as a tuple.
  - The beat after a progress line, counted from its speech (plan 010's 1.15). New setting `session.progress_beat_ms`, unset by default. Unset, the line's take plays as it is, then D-077's 400 ms beat, as today. Set, the take's own silence after its last sound is cut (30 ms of the fall kept within the beat) and the line is followed by that many milliseconds from the end of its speech (voice/session/echo.py's `beat_after`). Notices and cut-off lines keep BEAT_S. The flight app sets 100. GP-18: the library's default stays until a measurement keeps a shorter beat (P, or the owner's search turns: progress_ms and ttfa_ms).
  - The flight agent's search line said as the search starts (plan 010's 1.15). find_flights (lean), search_flights and the fare calendar (scripted) declare `progress_after_s=0.1` (persona.py's `PROGRESS_AT_S`), so the line plays as the tool call lands, unless a clause of the answer was already asked for. compare_cabins keeps 2.6 s. The wordings are drafts for the owner's pick, rendered in his voice. Searching: «أشوف لك.», «أدوّر لك الحين.», «خلني أشوف لك.» / "Checking now.", "Let me look.", "Let me check.", "Looking that up.". Fares: «أشوف لك الأسعار.», «أشيّك على الأسعار.» / "Checking the fares.", "Looking at fares.", "Let me check prices.". Each passes the lines' rule and holds no yes or send word.
- **Consequences:** nothing changes with the settings off. Measured live on the flight agent's next calls (the dev console's TurnMetrics: ttfa_ms, llm_first_token_ms and the new smart_turn_judged lines), before and after.

## D-119 · A shorter fallback end of a turn kept long for a read-back's answer; Smart Turn timed; the warm-up on for the flight app · 2026-11-18 · Accepted (the owner's "Yes, start them"; plan 010's 1.11 (Q9), 1.13 and the study's rank 4)

- **Context:** the whole-call study of 2026-11-17 (the owner's five calls, 58 turns, mean time to first audio 2.93 s; search turns 4.3 s, held back by a progress line said late and long) ranked these by time saved per hour; the owner said "Yes, start them" on 2026-11-17. Each library change is a setting, off by default, which the flight app turns on (GP-18).
- **Decision:**
  - A shorter fallback end of a turn, with today's 3 s kept for a read-back's answer (plan 010's 1.11, Q9 "Both, in order"). New setting `turns.read_back_silence_ms`, unset by default, so `max_silence_ms` holds for every turn. Set: while the call is confirming an action's read-back, the session says so to the Pipecat side, once at the start and once at the end, with the new `ReadBackWait` command (voice/session/read_back_wait.py). voice/turn_hold.py's HeldTurnStop then ends a pause Smart Turn judged unfinished at that silence after the detector's stop, and the controller's stop timeout waits for it. Speech that resumes drops it. Smart Turn's own `smart_turn_stop_ms` still ends the turn. It needs `complete_hold_ms` above 0. The flight app sets `max_silence_ms` 1800 and `read_back_silence_ms` 3000. The lean agent has no read-back, so all its turns, its answer to "Shall I book it?" included, take the 1.8 s fallback. Kept on rule E: poe eot E1 at 1,800 ms on the long-pause items, then the live turns that resumed after 1.8 s.
  - Smart Turn's time logged, and its model on two threads for the flight app (the study's rank 4). Each judgement the model makes is logged as `smart_turn_judged`, numbers only: the verdict, probability, model_ms (Pipecat's TurnMetricsData.e2e_processing_time_ms), wait_ms (the executor's queue), join_ms (the audio joined in the thread), back_ms (the event loop taking the verdict back), total_ms and audio_s. New setting `turns.smart_turn_threads`, 1 by default as Pipecat's own; the flight app sets 2. Offline on this laptop, idle: about 60 ms a judgement on 1 thread and 40 ms on 2, with identical verdicts. With every core busy there is no gain. Kept if the next live calls' smart_turn_judged.model_ms falls with no other turn time rising.
  - The warm-up on for the flight app (plan 010's 1.13). for_the_app turns on warmup.at_start, warmup.at_join and warmup.after_cancel unless the environment sets them (flight_voice/turned_on.py). The library's defaults stay off. It is kept or dropped on rule W: the first connect after a restart, and each first turn's stt_ms, tts_first_audio_ms and first token with the per-request warm flag.
- **Consequences:** nothing changes with the settings off. Measured live on the flight agent's next calls (the dev console's TurnMetrics: ttfa_ms, llm_first_token_ms and the new smart_turn_judged lines), before and after.

## D-120 · The held speech-to-text request sent at the detector's stop, and the early start over a reply in progress · 2026-11-18 · Accepted (the owner's "Yes, start them", row 2.2 brought forward; TD-117)

- **Context:** the whole-call study of 2026-11-17 (the owner's five calls, 58 turns, mean time to first audio 2.93 s; search turns 4.3 s, held back by a progress line said late and long) ranked these by time saved per hour; the owner said "Yes, start them" on 2026-11-17. Each library change is a setting, off by default, which the flight app turns on (GP-18).
- **Decision:**
  - The held request sent at the speech detector's stop (plan 010's 2.2). New setting `turns.early_at_stop`, off by default. Off, a talker call's held speech-to-text request goes at Smart Turn's verdict, as today. On, in a call with a talker and under the hold (Smart Turn on, complete_hold_ms above 0; voice/turns.py's `stops_early`), the turn's speech so far goes as the speech detector's stop reaches the bridge, Smart Turn's time before its verdict (live, p50 about 232 ms and p95 about 265 ms on the owner's calls of 2026-11-17). Its `Transcribing` is handed at once and counted. Its answer is kept unhanded until the verdict (voice/stt_held.py). Complete: `TurnHeld`, then the answer as the turn's `held` transcript, and no second request. Unfinished: turn_hold.py's `HeldTurnStop` signals it (`TurnUnfinishedFrame`, pushed only with this setting). The request is cancelled and its answer never handed, the language decided at the stop is undone, and the next stop sends again with all the turn's speech. *Amended 2026-12-09, plan 018's Fix 1* (the owner, told that a turn the silence then ended sent the same audio again, its words the same 0.55-0.76 s later: "Why is it throwed in first place? is it because the first one is not as accurate or because a bug in our code? if is the second fix it"; it was our code's, the case where the caller does not go on left unhandled): "is cancelled" was never so, the request was dropped unhanded and ran out, its connection kept warm (voice/stt_held.py). Now it is kept, still unhanded, and the language decided at the stop undone. When the turn then closes with no speech after that stop (its end by the silence: Smart Turn's fallback, the stop timeout or a read-back's longer wait), the turn's own transcript is that request's answer, with no second request, and the language it named is decided again (under `detected` or `hinted`, its answer's move holds as a turn's own would); the call report times its speech-to-text from the close (`Transcribed.kept`). Speech after the stop leaves it unused, and the next stop sends again with all the turn's speech, as before. A streamed call's close takes the stop's commit the same way (D-122). So an unfinished pause costs one more request only when the caller goes on. Speech resumed in the hold cancels it as today. A turn marked an overlap sends none, and one marked after its stop drops it. A turn's words are therefore answered once. That one more request, when the caller goes on, is two under `detected`. A request at the stop that failed (a timeout, a refusal) by the close is never reused (the review of 2026-12-09): the close sends the turn's own request, as before, its language decided as any close's; one still in flight at the close is taken as it comes, its failure then the turn's, as a held request's is. Under `classified` the turn's language is decided at the stop. The call report names the language of the request the turn used (turn_book.py). Turn ends are unchanged. The flight app turns it on. It is kept on plan 010's rule for 2.2: E's cut-offs unchanged (true by construction, since no turn end moves) and live first audio by kind, each n, against the 2026-11-17 chain.
  - The early start for a turn held over a reply in progress (TD-117; plan 010's 2.2). New setting `session.early_over_reply`, off by default. Off, as today: a turn held while a reply to an earlier turn is in progress starts no talker early, and `answer` stops that reply at the turn's end (D-070's note). On, such a turn's held words, when they are words, are no stop said whole, and are not the yes rule's, stop that reply first in the hold, as `answer` would. The talker then starts on the call as it stands, reading the reply as cut and its turn as rolled back, and nothing plays before the hold ends. Speech resumed in the hold drops the early work, the earlier reply staying stopped, and the turn is answered once, whole. While the call is confirming a read-back, no early start. Overlap turns are unchanged. The flight app turns it on. It pays only with `turns.early_at_stop`: without it the held transcript lands after the hold's end anyway. Kept on the same rule as 2.2: first audio of the turns answered over a reply in progress, with n.
- **Consequences:** nothing changes with the settings off. Measured live on the flight agent's next calls (the dev console's TurnMetrics: ttfa_ms, llm_first_token_ms and the new smart_turn_judged lines), before and after.

## D-121 · The talker's replies on ElevenLabs' Text-to-Dialogue socket, one a call, behind a setting · 2026-11-18 · Accepted (the owner's "Do both the streaming ones", 2026-11-17; a library setting, off by default until the lead's measurement and the owner's ear, GP-18)

- **Context:** the TTS study of 2026-11-17 timed ElevenLabs' Text-to-Dialogue socket for v4 Turbo: first audio 0.17 / 0.18 s (p50 / p95, 20 clauses, the library voice Saud) against 0.21 / 0.23 s over HTTPS, and, with a line's clauses sent into one turn and flushed once at its end, the voice's flow carried across them («للندن» said right, wrong in both HTTPS takes). The whole-call study ranked it 11th (about 40 ms off each reply's first audio, plus the flow), a port change (the design's 6.1). Today's port takes one clause a request (`synthesize`).
- **Decision:**
  - A new optional port beside `TextToSpeech`, which is unchanged (domain/ports/speech_stream.py; public through `ports`, provisional). A text-to-speech that streams meets `StreamingTextToSpeech`: `streams(language)` and `open_stream(language=...)`, which opens one call's `SpeechStream`, its socket opening in the background. `SpeechStream.say(text, language=..., new_turn=...)` speaks one clause, flushed, its audio as it comes, ending with the clause's last; `cut()` drops the clause in flight; `aclose()` at the call's end. A failure is a `ProviderError`; after one, every `say` raises it.
  - ElevenLabs' session (adapters/elevenlabs_stream.py, its messages in elevenlabs_frames.py): `wss://api.elevenlabs.io/v1/text-to-dialogue/stream-input` with the model, `pcm_24000` and the clause's language code, the key in the handshake's header; the voice registered in the first message; each clause `{"inputs": [{"text", "voice_id", "new_turn"}], "flush": true}`, read until `is_final_audio_for_turn` through the HTTP adapter's PCM reader. v4 has no multi-context socket, so a cut closes the socket (no `close_socket`, which would make the rest) and opens a new one at once in the background, which the next clause finds open; no spare is kept, so a call holds one dialogue session, two for a moment. `{"keep_alive": true}` goes after 8 s with nothing sent, never during a clause, under the server's 20 s limit. A clause in another language code opens that code's socket (the two Arabic presets share one). `ElevenLabsTTS` meets the port for its `eleven_v3*` and `eleven_v4*` models; the clause cache passes on the adapter it wraps.
  - In the call (voice/tts_stream.py's `CallStream`, in the text-to-speech bridge): new setting `tts.stream_replies`, off by default. On, with a text-to-speech that streams the call's language, the session opens as the pipeline starts and closes as it ends. A clause the talker wrote (`Speak.talker`, set by `OpenReply.add_clause` alone) goes on the socket, one at a time, a reply's first as a new turn, with the same `Synthesizing`, `ClauseQueued` and `ClausePlayed` as a request, so `tts_first_audio_ms` reads the same. Fixed phrases, an action's lines (the read-back, outcomes), the echo, a repeat and the clause cache's takes keep to one request a clause; nothing spoken on a socket is kept in the clause cache. A stop cuts the clause in flight. Captions and the output guard read the text as before. A socket's failure turns it off for the rest of the call with one `tts_stream_fell_back` line (call, provider, kind, the error's name, reply, clause, whether audio had come; no text): a clause with no audio yet is requested in its place, one with some fails as a request failing mid-take does.
- **Consequences:** nothing changes with the setting off, or with Groq's or Telnyx's text-to-speech (no socket). The flight app does not turn it on: that waits for the lead's measurement (first audio and the gaps between clauses, the session's own measure script replaying the flight agent's lines over both paths in the owner's voice) and the owner's listen, which also judges whether a flush a clause keeps the flow the study heard from one flush a line (the script renders both). A smoke on 2026-11-18 in the owner's voice (five Saudi clauses each way, one 12 s idle with a keep-alive between two replies): first audio 0.16 to 0.19 s on the socket against 0.20 to 0.23 s over HTTPS, the gaps between clauses alike (0.28 to 0.40 s, mostly the take's own trailing silence). Each open socket holds one dialogue session from ElevenLabs' own pool (14 on the free plan, 105 on Scale; past it `too_many_concurrent_requests`, which falls back). Not built: Telnyx's kept socket, a spare socket, and sending a clause before the one before it has finished.
- **Evidence:** `tests/t2_agentic_voice/adapters/test_elevenlabs_stream.py`, `tests/t2_agentic_voice/voice/test_tts_stream.py`; ElevenLabs' Text-to-Dialogue WebSocket reference, its realtime dialogue guide, its TTS-versus-TTD WebSockets guide and its models page (read 2026-11-18); `tts_pick.md` of 2026-11-17.

## D-122 · A call heard over one Scribe v3 Live stream, each turn committed where its request would go (`stt.streaming`) · 2026-11-18 · Accepted (the owner's "Do both the streaming ones", 2026-11-17, plan 010's 5.1 behind a probe; a library setting, off by default until the lead's and the owner's live check, GP-18)

- **Context:** the whole-call study of 2026-11-17 measured the held request to transcript live at p50 635 ms and p95 1,202 ms (study rank 6). The probe ran over the golden set's dev split: 292 variants at 5e973f6, a timing run under both locks, at real-time pace, one session and one manual commit per clip (probe-dev/summary.json).
  - Live commit to final transcript: p50 249.9 ms, p95 301.6 ms. Batch Scribe v3 send to answer: p50 567.5 ms, p95 812.2 ms (both on the variants with speech).
  - WER, live against batch: Arabic 9.64 % against 13.7 % (Saudi 12.04 against 15.72, MSA 5.15 against 6.19, mixed 9.71 against 18.93); English 4.81 % against 3.72 %.
  - Paired by variant: Arabic 48 better, 20 worse, 136 the same; English 4, 3 and 68.
  - One live TimeoutError in 292 (its session never opened).
  - The registered rule: p50 gain 317.6 ms; WER delta Arabic -4.06 points, English +1.09; worth_building true.
  - The committed language only echoed the named one: per records.jsonl, 203 ar=ar, 75 en=en, 14 null, none different. Realtime gives no language probability.
- **Decision:**
  - **The port.** A new optional port, `StreamingSpeechToText.open_stream(language, prompt, sample_rate)` returning a `SpeechStream` (`feed`, `commit() -> int`, `committed(n)`, `failure`, `aclose`; domain/ports/speech_stream.py, provisional, in the ports facade). The batch `SpeechToText` is unchanged, and stays each provider's fallback.
  - **The adapter.** `ElevenLabsSTT` implements it with Scribe v3 Live, in the probe's protocol (adapters/elevenlabs_live.py, elevenlabs_live_wire.py):
    - the realtime WebSocket, the key in its `xi-api-key` header, no proxy, a logger that logs nothing;
    - the query: `scribe_v3_live`, `pcm_<rate>`, manual commit, the call's language, `include_language_detection`, keyterms (50 of at most 20 characters);
    - `session_started` awaited before the stream is handed over;
    - 20 ms chunks in order; a commit is an empty chunk marked `commit: true`;
    - answers matched to commits in order; one with no commit waiting is dropped;
    - a silence keepalive after 5 s with nothing fed;
    - any error message fails every commit waiting, named by its type only.
  - **When a call streams.** Under the new setting `stt.streaming` (off by default), on a provider that streams, with no switch rule and no classifier (`live_language = "session"`, or a mode that runs as session). The bridge (voice/stt_stream.py, stt_streamed.py):
    - opens the stream at the session's `ListenIn`, and again in the language a later `ListenIn` names;
    - feeds it each turn's audio from its pre-roll, and between turns as much silence, a pre-roll late;
    - streams a turn opened once the stream has heard 2 s of the call. Its `held` and `turn` requests commit the stream where today's request would go: at the detector's stop under `turns.early_at_stop`, at the hold with the early start, at the close otherwise. Its `Transcribed` is the joined words of all the turn's commits.
  - **A pause Smart Turn calls unfinished, or speech resumed in the hold.** The commit's words are never handed alone, and the turn's next commit joins them, so each turn is answered once, whole (D-120).
  - **What still goes by request:**
    - an overlap's window, part and own request;
    - a turn opened before the stream's 2 s lead;
    - a turn past 30 s of audio since the last commit.

    The audio of such a turn is committed at its close and its words dropped. So is 20 s of silence with no commit; a turn opening within 1 s of that commit takes its words.
  - **When the stream fails.** A lost socket, a provider error, a commit unanswered within 1.5 s, or a failed open: the stream is closed and logged once (`stt_stream_lost`: at, kind, reason, commits). The turn waiting goes as a batch request after all, timed from its commit, and so does the rest of the call.
  - **Under `detected`, `classified`, `hinted` or `single`** the call is heard by request as today, and the runtime's start logs `streaming_off`.
  - **The apps.** The flight app does not turn it on until the lead's and the owner's live check.
- **Consequences:**
  - **Time.** A streamed turn's transcript should come about 300 ms sooner at p50, and its p95 tail shrink. This is the probe's estimate, not yet measured live.
  - **What goes to ElevenLabs.** The whole call's microphone audio goes there while a call streams, silence and speech over the agent included (SECURITY.md and data-and-privacy.md, ElevenLabs rows).
  - **Cost.** ElevenLabs bills every second of the stream: about 5 to 7.5 times today's Scribe seconds, still about a cent a call (the study's check). The call report's usage still counts streamed turns as requests (TD-153's area).
  - **Concurrency.** Each live call holds one realtime session (Creator plan 15, Pro 30).
  - **Unverified, for the live check:**
    - Several commits in one session. The probe made one per session, and ElevenLabs warns that "committing manually several times in a short sequence can degrade model performance". Under `early_at_stop` every pause commits, so `commit_throttled` would show as `stt_stream_lost reason=commit_throttled`.
    - Whether every commit of silence is answered. If not, the next streamed turn waits 1.5 s and the call falls back (`reason=no_final`).
    - The accuracy of a turn joined from several commits.
  - **Left for later.** Partial transcripts (5.1's overlap and end-of-turn part) and 5.3's language from the stream: they would be additions to the port.
- **Evidence:**
  - the probe: scratchpad p010/sttlive/probe-dev/summary.json and records.jsonl, its code in p010/sttlive/probe/;
  - ElevenLabs' realtime pages (read 2026-11-18);
  - tests:
    - `tests/t2_agentic_voice/adapters/test_elevenlabs_live.py`;
    - `tests/t2_agentic_voice/voice/test_stt_stream.py`;
    - `tests/t2_agentic_voice/voice/test_stt_stream_fallback.py`;
    - `tests/t2_agentic_voice/test_facades.py`.
- *Evidence, the lead's full dev probe (2026-11-18, 292 variants, at 5e973f6):* commit to final p50 250 / p95 302 ms against batch Scribe's 568 / 812 ms; WER Arabic 9.6 % against 13.7 % (Saudi 12.0 / 15.7, MSA 5.2 / 6.2, mixed 9.7 / 18.9), English 4.8 % against 3.7 %; one live timeout in 292. Off until a live check by the lead and the owner.

## D-123 · The caller read as Saudi first, and a team's own Saudi forms, behind library settings · 2026-11-18 · Accepted (the owner's 'is there a switch for Najdi call? it is only standard Arabic', 2026-11-18; library settings, off by default, GP-18; the flight app turns them on)

- **Context:** in the owner's call of 2026-11-18 (05:57) the caller greeted «السلام عليكم. كيف الحال؟» and went on «شوف يا طويل العمر، ودي أروح من الرياض إلى القاهرة», «امم، شوف لي الأسبوع الجاي», «إي نعم». None of these turns held a form of the library's dialect list (DIALECT_WORDS), so `register_of` read every one as MSA. Saad then answered in MSA throughout («إلى أين تودّ السفر؟», «هل تريد حجزها؟»). An earlier change that added words to DIALECT_WORDS was left out under GP-18, because it moved Ole5's reading without a setting.
- **Decision:** two new settings in the `words` group. `words.dialect` (default none): an app's own Saudi forms, words or phrases (a phrase's words heard in a row), each with or without wa; they count as the library's list does. `words.saudi_first` (default off): a turn with no Saudi form reads MSA only when it plainly speaks MSA, by the library's short `MSA_WORDS` (أريد، نريد، أودّ، هل، ماذا، لماذا، أين، الآن، سوف، لن، ليس، يوجد، توجد). A turn with neither is no evidence. So the call is Saudi until an MSA turn is heard, MSA from then on until a Saudi form is, and Saudi for good after one, as before. `call_register(turns, settings)` reads both; `register_of(words, dialect=, saudi_first=)` reads one turn. The flight app sets both for either agent (caller_register.py: ودي، الجاي، بكرة، نبي، تبغى، حقت، خلها، طويل العمر، شوف), each unless the environment sets it.
- **Consequences:** with both settings unset (Ole5) every reading is as before. In the flight app, every turn of the owner's call reads Saudi; run F's four MSA scenarios still read MSA at every turn; and f08, f27 and f30, Saudi scenarios whose first turn read MSA, now read Saudi from it. A Najdi caller who says «هل» or «الآن» with no Saudi form is read as MSA. That is the trade the short list makes; the owner asked not to be strict on edge cases.
- **Evidence:** tests/t2_agentic_voice/agent/test_register_saudi_first.py, tests/flight_voice/test_caller_register.py, tests/ole5_voice/test_caller_register.py; the call's events (owner_call.jsonl).
- *Amended 2026-11-18, the review:* MSA_WORDS also holds a caller's «أرغب», «نرغب», «غدًا», «غد», «القادم», «القادمة», «لدي», «لدينا», «حسنًا», «الذي», «التي»; «ولدي» (my son) is not read as wa + «لدي». Every MSA dev scenario still reads MSA, and the owner's call reads Saudi.

## D-124 · A tool that writes holds its claims to its own results; a claim held back is sent once more · 2026-11-18 · Accepted (the owner's 'it confirmed the reservation before actually reserving it', 2026-11-18; the retry behind a library setting, off by default, GP-18; the flight app turns it on)

- **Context:** in the same call, at the caller's yes, the lean agent's model called find_flights, choose_flights (picking 18:15, though its summary had said 09:30) and book_trip. book_trip answered not_confirmed (the changed trip's total had not been said). The model then said «تم حجز رحلتك … الساعة 18:15». The booking check held: the trip was booked only after the read-back on the next turn. The lean agent declares no action (D-113), so the library's claim rule (rule A) was off, and the prompt's ban alone did not hold. Had the guard blocked the claim, the caller would have heard the error notice in its place.
- **Decision:** a `Tool` may declare `claims` (a `Claims`, the phrases that say its write was done), and a `ToolResult` may be `done`. For such a tool, rule A runs as for an action. Its results that are ok and done back its own phrases and the library's default ones, as an action's record does, and a claiming clause's ID-shaped numbers must be in them. A result that is not done, that failed, or that comes from any other tool backs nothing. New setting `guard.retry_claims` (default off): the turn's first clause rule A blocks is answered with no notice and leaves no note (`ClauseBlocked.sent_again`); nothing more of its request is said and none of its tools runs. The request is sent once more with what it had said and a note that the claim was held back, one request past `llm.max_requests_per_turn`. A second blocked claim in the turn goes as `guard.on_block` says. The flight app gives book_trip the booking's `CLAIMS`, marks its booked and already_booked results done, and turns on `guard.retry_claims` for either agent.
- **Consequences:** «تم حجز رحلتك» is said only after this call's booking was made. A held-back claim costs one more model request instead of the error notice, and the model then says what book_trip's `say` asked. The booking check is unchanged. Nothing changes for an agent with no claiming tool, or with the setting off. Run F's `notice` check still fails a turn whose claim was held back, even when the retry answered well. TextCall's `call.violations` still runs rule A only for agents with actions.
- **Evidence:** tests/t2_agentic_voice/agent/test_tool_claims.py, tests/flight_voice/lean/test_lean_claims.py, tests/flight_voice/lean/test_lean_book.py; a probe of the same call: with the retry off the caller hears only «صار عندنا خلل بسيط، تكلم مرة ثانية لو سمحت.», and with the claims off the false claim.
- *Amended 2026-11-18, the review:* an agent that declares no action reads no default claim phrases (their "has been booked" sits in "nothing has been booked yet"); the flight app's book_trip declares the booking's claims plus their rewordings («حجزتها», «تم حجزها», «حجزت رحلتك», «تم تأكيد حجزك»).

## D-125 · A register held for the whole call (`words.fixed_register`), and the weekday a caller said held over its date · 2026-11-18 · Accepted (the owner: "make a switch for Nadji and Arabic, don't make them change during the call")

- **The register switch.** `words.fixed_register` (saudi, msa or unset; unset by default, GP-18)
  holds every ar-SA call in one register from its start to its end, whatever the caller says:
  `call_register` returns it, so the reply's language section and an action's wording never
  change mid-call. The flight app sets saudi (Najdi) for either agent, unless the environment
  sets it; `T2V_WORDS__FIXED_REGISTER=msa` holds its calls in MSA. In the owner's calls of
  2026-11-18 an MSA form in a greeting («هل», «أريد») turned a Najdi call to MSA for a reply.
- **The weekday held over its date.** The model counts dates less well than it copies a weekday
  it heard: «نرجع يوم الخميس» after Saturday 28 November was searched as Tuesday 1 December.
  The lean `find_flights` takes `depart_weekday` and `return_weekday`, the weekday the caller
  said, and moves each date to that weekday's nearest date (three days at most either way),
  never before today for the departure or before the departure for the return
  (flight_voice/lean/weekday.py). With none said, the date is searched as given.
- **A one-day span is that day.** A span whose first and last days are one gives that day's
  flights, with ids to choose; a span's result says how to book one of its days, and
  `choose_flights` with nothing listed says to search the day first (the owner's call of
  2026-11-18, where Saad listed a day's flights from a span and could not book any).
- **The section held too.** With the register held, an `ar-SA` reply's language section asks
  for it in every reply (`HELD_SAUDI_SECTION`, agent/prompt.py), never "unless the caller
  speaks MSA", and the flight app's Arabic instructions say to speak the register that section
  names, the same in every reply, in place of the caller's own: both invited a change mid-call.
  The Najdi lines also say «فيه», «عندنا» and «اللي» in place of «يوجد», «لدينا» and «الذي», with
  a listing written for them, and never to repeat the caller's words back (the owner's calls of
  2026-11-18: "it actually isn't Najdi and feels unnatural").

## D-126 · A card may carry links, out of the guard's spoken text · 2026-11-18 · Accepted (the owner's "Button on the card", 2026-11-18, plan 011; a new optional field, which changes nothing for a team that sets none, GP-18)

- **Context:** plan 011 gives the caller a link to book the chosen flight on the airline's site
  in place of booking it. The owner chose on 2026-11-18 how it reaches the caller: "Button on
  the card", so the agent says the link is ready and never reads it out. A card had no way to
  carry an address, and a voice agent must never say one.
- **Decision:** `CardLink(label, url)`, public at the package root: a `label` of 1 to 40
  characters with no digit (so it holds no number the guard would have to back) and an https
  `url` with a host, of printable ASCII and at most 2048 characters, of any host.
  `Card.links`, at most 2 (one a leg of a round trip), none by default. The label is one of the
  card's texts, which the output guard reads; the url never is. `t2v/1`'s `card` carries them
  as `links`, and the reference client hands the page each one it checked, dropping one that
  is not one. A page shows each as a link of its label to its url, in a new tab with no opener,
  and never builds a link from text.
- **Consequences:** no setting (GP-18: a card with no links is as it was, its texts and its
  payload but the empty `links` the same). The flight app's real network gives the trip's card
  a Google Flights link per leg (`booking_link`); the dev page and the dev console show links
  too. Only https is taken, so a `javascript:` or `data:` address never reaches a page.
- **Evidence:** tests/t2_agentic_voice/domain/test_card_links.py,
  tests/t2_agentic_voice/test_browser_card_links.py.

## D-127 · The lean agent reads flights through a port; SerpApi's Google Flights is its real source, and on real data it books nothing but gives a link · 2026-11-18 · Accepted (the owner's goal of 2026-11-18 and their answers: "lets proceed with SerpApi", "Button on the card", every route, connections and airline; plan 011)

- **Context:** the manager's goal: real flights, availability and prices of the Saudi airlines for
  an internal agent that searches and informs, with a link in place of booking. No airline has a
  public API, every GDS or NDC route needs a contract, Amadeus' self-service closed on 2026-07-17,
  and Almosafer has no public API; SerpApi's Google Flights is self-serve and, in Phase 0 on
  2026-11-18, gave Saudia, flynas, flyadeal and Riyadh Air (RX 401 Riyadh to London) with flight
  numbers and SAR prices in 1.1 to 4.1 s a search.
- **Decision:** the flight app's lean agent reads flights through `FlightData`
  (flight_voice/flight_data/port.py), with three sources behind it (`FLIGHT_VOICE_FLIGHT_DATA`):
  the mock airline (the default; the tests and run F, exact), SerpApi (`serpapi`) and a replay of
  recorded SerpApi answers (`recorded`). Each leg is a one-way search, the way out and the way
  back at once; a span is one fare-calendar search, day by day (at most 14 days) when the
  calendar has no prices; a price is the provider's for the whole party, said "as of now"; an
  offer's id is its flights and day (`SV1020-2026-11-19`); times are each airport's local time as
  given, with no time zones (no tzdata offline). The trip keeps the offers the caller heard, so a
  pick and a total never change behind the caller's back. A search may take 12 s (a cold first
  search passed 8 s); a failure is said as one, never as no flights.
- **On real data,** Saad is T2's flight assistant (the owner's "Saad, T2 flight assistant"),
  `book_trip` is not registered and no booking may be claimed; `booking_link` puts on the trip
  card a link per leg (D-126): a Google Flights search for that leg, filtered to its airline, as
  Google reads it in a browser (checked 2026-11-18: "for 2 adults" is read; a flight number, a
  cabin, two airlines in one filter and an Arabic page with the English text are not), and Saad
  says which flight to pick there.
- **Consequences:** the scripted agent stays on the mock airline. A SerpApi search is a scrape of
  Google (Google's suit against SerpApi was dismissed twice in 2026, with leave to refile); the
  port lets a contracted provider replace it. The free tier gives 250 searches a month.

## D-128 · Each call's TURN credentials minted at join, so a call works over the internet; the flight app keeps every call in a local database · 2026-11-19 · Accepted (the owner: "It must work over the internet"; "keep all the relevant data we can gather from each call ... save them to a local database")

- **TURN.** A call's audio is WebRTC, UDP between the browser and the server; a browser behind
  a strict NAT, or a network that lets only web traffic out, reaches the server only through a
  TURN relay, over TLS on 443 with a `turns:` URL where HTTPS passes. With `server.turn_secret`
  set, `/join` gives each TURN server of `server.ice_servers` the call's own credentials,
  coturn's `use-auth-secret` scheme (adapters/turn_credentials.py: the user name the expiry,
  `server.turn_ttl_s` from the join, and the call's ID; the password the base64 HMAC-SHA1 of it
  under the secret), STUN with none (api/turn_credentials.py); the server's own peer is given
  the STUN servers alone. This builds what D-029 said `/join` answers and closes TD-048. With
  no secret set, every ICE server is given as it is, as before (GP-18).
- **The call log** (flight_voice/call_log/): every call of the flight app, in a SQLite file in
  the app's storage folder (`var/flight/calls.sqlite3`): its setup (the agent and version, the
  models, the voice, the flight source, the commit), every event whole, its turns and their
  times, its tool calls, and its recording's folder; the calls' audio is recorded where the
  caller leaves the page's box ticked (on by default, a notice on the page), as
  `privacy.record_audio` and the signed consent allow (invariant 8). `FLIGHT_VOICE_CALL_LOG`
  turns it off. No feedback form: the owner asks the alpha's users themselves.
- **Hosting** (apps/flight-voice-agent/HOSTING.md): one process behind HTTPS, coturn beside it
  for the relay, and `python -m flight_voice.hosting` to hand the server's manager every
  setting this laptop gives, secrets blank.

## D-129 · The flight app's alpha line is open: no access code unless one is set; a mute button on the page · 2026-11-19 · Accepted (the owner: "Also add a mute button, and do not require "Access code" for users")

- **Open line.** The library's access-code token route takes `access_code` None for an app that
  serves it open (api/access_code.py): the body is then `{"consent": ...}` and no code is
  compared; the address's delay and `tokens_per_day` still hold, the cap on what the keys spend.
  The flight app's `FLIGHT_VOICE_ACCESS_CODE` is no longer required: unset, the page asks none
  (`/api/profile` says `"access": "open"`); set, it is asked as before. Anyone with the address
  can call, so the hosting guide sets a daily cap for the alpha.
- **Mute.** The page's mute button sends silence while held muted, with the reference client's
  own switch (push-to-talk on, released), so the call goes on and nothing reaches the server.

## D-130 · A card's row may carry its own link (`CardRow.link`), extending D-126 · 2026-11-19 · Accepted (the owner: "If showing the link is free and easy, I think we should show it for every flight on screen", 2026-11-19, plan 011's round 2; a new optional field, which changes nothing for a team that sets none, GP-18)

- **Context:** a card carried at most two links (D-126), one a leg of the trip; the owner asked
  for the link on every flight shown, which is free (built in code), so each option row needs
  its own.
- **Decision:** `CardRow.link: CardLink | None`, none by default, the same `CardLink` as a
  card's (a label of 1 to 40 characters with no digit, an https url of at most 2048). Its label
  is among the row's texts (`CardRow.texts`), which the output guard reads with the card's; its
  url never is. `t2v/1`'s `card` carries it in each row (`null` when none), and the reference
  client hands it on checked as a card's links are, `null` when it is not one, the row kept;
  the dev page and the dev console show it after the row's texts, a link of its label to its
  url in a new tab with no opener.
- **Consequences:** a row with no link is as it was, its texts the same and its payload but a
  null `link`. The flight app's real network puts each flight's Google Flights link on its row
  (a small «احجز» / "Book"), and the trip card keeps its links per leg (D-126), set as soon as a
  flight is chosen, with no tool (the `booking_link` tool went).
- **Evidence:** tests/t2_agentic_voice/domain/test_card_row_links.py,
  tests/t2_agentic_voice/test_browser_card_links.py.

## D-131 · A reasoning tell wherever a word starts after Arabic text is a leak · 2026-11-19 · Accepted (plan 011's round 2, from the owner's calls of 2026-11-19; under `guard.drop_stage_notes`, off by default, GP-18; the flight app turns it on)

- **Context:** in one of the owner's calls of 2026-11-19 the caller heard «الرحلة مع ططمطم طيران الط … (… ) We need to respond in Arabic Najdi dialect. The previous assistant output is garbled. …». The leak check (D-089) read a tell only at a sentence's start: glued to an end mark, or, under `guard.drop_stage_notes`, after a space that follows one. Here "We need" came after a parenthesis and a space, with no end mark before it, so all of it was said.
- **Decision:** under `guard.drop_stage_notes`, in a reply in Arabic script, a word that opens as the reasoning does (`TELLS`, the list D-089 keeps) after Arabic text (more Arabic letters than Latin ones before it, the reply's earlier requests included) begins a leak wherever a word starts: after a space, a parenthesis, an ellipsis, a comma, a colon or any other mark, never inside a word (after a letter, a digit or a letter's mark). As the text streams, a capital Latin letter that starts a word is held until it is a tell or cannot be one, at most the longest tell. An English reply keeps the glued rule alone, under an Arabic tag too. No rule names a particular word of a reply. Alternatives, the agent's own: a model's check of every reply (a request's time on each; round 2's trial of a stronger model is the other half of the fix), or a sentence's start kept as the only place (it missed this call).
- **Consequences:** a Latin name or word in an Arabic reply that opens no tell («على (Business)», «T2 Air», «Saudia») is said as before. A tell in an Arabic reply now ends it wherever it stands, an English sentence quoted in one too, which an Arabic reply has no need of. A bracket right before the tell is said («… ريال (»), which text-to-speech says nothing for. Off, nothing changes.
- **Evidence:** tests/t2_agentic_voice/agent/test_stage_notes.py: the owner's text, a tell after a comma, after a colon and inside a parenthesis, a name kept, a tell glued inside a word kept, and English replies kept, each streamed in pieces of 1 to 10,000 characters; the talker says only what came before the tell and runs no tool of its request.

## D-132 · A request the provider rejected is sent once more before any of it was said · 2026-11-19 · Accepted (plan 011's round 2, from the owner's calls of 2026-11-19; a library setting, `llm.retry_rejected`, off by default, GP-18; the flight app turns it on)

- **Context:** in one of the owner's calls of 2026-11-19 (a one-way trip changed to a round trip), Groq refused a request of the turn because the model had written a malformed tool call (`tool_use_failed`, `talker_model_failed kind=rejected`), and the caller heard the error notice ("Something went wrong") where a second try of the same request would most likely have answered: the model samples anew each time, and the refusal was of its own text, not of the request.
- **Decision:** a new setting `llm.retry_rejected` (default off). On, a request of a turn that the provider rejects (`ProviderError` of kind `rejected`) before any clause of it was given (said, or blocked with the notice), while neither a leak nor the question limit stopped the reply, is built again (a new first line under `llm.vary_first_line`, the same messages and tools) and sent once more, with nothing of the first kept: its text, what the leak check held of it and its tool calls, none of which ran. It is logged as `talker_request_sent_again` with the kind, and the session counts both requests. Never twice for one request: a second rejection ends the reply as before, as do a rejection after a clause and every other failure (a timeout or a server error, which the adapter's own handling covers). Each request of a turn may be sent again once, and the resend is not counted in `llm.max_requests_per_turn`. The flight app turns it on for either agent in `for_the_app`, unless the environment sets it (`T2V_LLM__RETRY_REJECTED`). Alternatives, the agent's own: a retry inside the Groq adapter (it cannot tell whether a clause was said), or a retry of every failure kind (a timeout would double the wait).
- **Consequences:** a malformed tool call costs one more request (about a request's time to the first token) instead of the error notice. A request rejected for a lasting cause (a bad key, a refused model) is sent twice before the notice, which costs one quick refusal more. Off, nothing changes.
- **Evidence:** tests/t2_agentic_voice/agent/test_rejected_request.py (a fake chat model that rejects once: off, the error after one request; on, the same request with a new first line, nothing of the first said or run, the log line; rejected twice, the error; a later request of the turn sent again too; a rejection after a clause, and a timeout, a server error and a lost connection, end the reply as before), tests/flight_voice/test_settings.py.

## D-133 · Plan 011's trial models selectable: qwen3.8-27b and minimax-m2.7 on Groq, gpt-5.5 and gpt-4.1 on OpenAI · 2026-11-19 · Accepted (the owner: "I want the agent to handle them naturally, even if it meant that we have to change the LLM model", 2026-11-19, plan 011's round 2; new values of a closed list, the default unchanged, GP-18)

- **Context:** the owner heard unnatural and misspelled Arabic from gpt-oss-120b in their calls of 2026-11-19 («وش تبي تسافر؟», «الباخة» for الباحة) and ruled out word-by-word fixes in the instructions, accepting another model. A trial over the flight agent's real network (its recorded flights) needs each candidate selectable through `llm.model`. Each was probed on 2026-11-19 with one tiny request through the library's own adapters: Groq's `qwen/qwen3.8-27b` takes `reasoning_effort` none to high (groq 1.7.0's reference) and keeps its reasoning out of the text; Groq's `minimaxai/minimax-m2.7` refuses `reasoning_effort` ("not supported with this model") and, on a request that offers no tools (a turn's last), streams its reasoning inside `<think>` tags as the reply's text, which `reasoning_format: "hidden"` stops (`parsed` and `include_reasoning: false` also did); OpenAI's `gpt-5.5` takes function tools at `none`, as D-112's models do; `gpt-4.1` takes tools and refuses `reasoning_effort` altogether. OpenAI's `gpt-6.1-sol` refuses `none` ("Supported values are: 'low', 'medium', 'high', and 'xhigh'") and refuses function tools on Chat Completions with any other ("use /v1/responses or set reasoning_effort to 'none'"), so it cannot be the talker on this wire and is not added.
- **Decision:** `llm.model` names four more models, each with its provider in `PROVIDER_OF`: `qwen/qwen3.8-27b` and `minimaxai/minimax-m2.7` (groq), `gpt-5.5` and `gpt-4.1` (openai). `EFFORTS` gives qwen3.8-27b none, low, medium and high, and gpt-5.5 none alone; minimax-m2.7 and gpt-4.1 are not reasoning models to the settings, so no effort is sent to them, as for the Llama models. A new `HIDDEN_REASONING` (core/settings/llm.py) names minimax-m2.7, and the Groq adapter sends it `reasoning_format: "hidden"` on every request, with tools or without, and nothing new to any other model. The default model stays `openai/gpt-oss-120b`; which model the flight app runs is the lead's call on the trial's report.
- **Consequences:** a team may run the talker on any of the four; under `openai`, gpt-4.1 needs no effort set (one is accepted and never sent). Nothing changes for a request to a model already listed.
- **Evidence:** tests/t2_agentic_voice/adapters/test_groq_chat.py (the effort to qwen3.8-27b and not to minimax-m2.7; `reasoning_format` hidden to minimax-m2.7 alone, with and without tools), tests/t2_agentic_voice/adapters/test_openai_chat.py (an effort to gpt-5.5, none to gpt-4.1), tests/t2_agentic_voice/api/test_chat_route.py (each new model loads with its provider; a wrong provider or effort refused with the fix).

## D-134 · A day and a month alone with a hyphen read as a date's two numbers, under `guard.day_month_apart` · 2026-11-19 · Accepted (plan 011's model trial; a library setting, off by default, GP-18; the flight app turns it on)

- **Context:** in the model trial of 2026-11-19, gpt-oss-120b wrote a day as «26‑11» (a
  non-breaking hyphen); rule B read its digits as one ID of four, with no evidence, blocked the
  clause, and the caller heard the error notice. A full date with its year was already read
  apart (D-022's forms); a day and a month alone were not.
- **Decision:** with `guard.day_month_apart`, a day and a month alone with one hyphen between
  them (the ASCII hyphen, the non-breaking one, the figure dash, the en dash or the minus), no
  digit or hyphened number on either side, are read as two numbers (domain/guard_ids.py's
  `_DAY_MONTH`), so neither needs evidence. Three or more hyphened numbers ("45-21-33") stay one
  group, and every other reading is unchanged. Off by default; the flight app turns it on
  (voice_settings.py's `GUARD_ON`).
- **Consequences:** a four-digit ID written as a valid day and month with one hyphen ("12-10")
  passes unchecked under the setting; the flight app has no such IDs (its ids are flight codes,
  read whole).

## D-135 · Instructions written for the day (`Dated`), so a long-running server's prompt follows the date · 2026-11-22 · Accepted (the owner: "the time related context to the agent seems frozen in the time it first initiated", 2026-11-22; "Make sure the fix doesn't affect latency"; a new kind of an optional field, which changes nothing for a team that gives a text, GP-18)

- **Context:** the flight app's lean agent writes a calendar into its instructions (today with
  its weekday, the next three weeks, this and next weekend, the last day sold), and
  `VoiceAgent.instructions` held only a text or a text per tag, so the calendar was written once,
  as the server started, and the airline's today was kept on that day to match. The server
  started on 2026-11-19 served the owner's calls of 2026-11-22 on 19 November's calendar
  (`lean_calendar_stale` logged on each), while the library's own "Today is" line said the 22nd.
- **Decision:** `instructions` may also be a function of the prompt's date and the reply's
  language tag (`Dated`, domain/talker_declaration.py), which `compose_prompt` calls on every
  request with the date it writes as "Today is". The flight app's lean agent gives one
  (lean/agent.py's `dated`): written for the airline's today, Riyadh's at each read, once a day
  for both languages and kept (an `lru_cache` of two days), so a request pays a dictionary
  lookup, not a build, and the prompt's text is the same all day; its airline and tools read
  Riyadh's today live (server.py), no longer the start day. `calendar_watch` still logs a call
  whose airline's day is not Riyadh's: a day pinned by `FLIGHT_VOICE_TODAY`.
- **Consequences:** no added latency: the build (two small files and the calendar, well under a
  millisecond) runs once a day, the first at the declaration, so a file fault still stops the
  start. A call that runs across midnight hears the new day's calendar from its first request
  after it, as its tools do. A text or a text per tag reads exactly as before.

## D-136 · A blocked number sent again like a claim (`guard.retry_ids`), up to `guard.retries_per_turn` a turn; the real network guards no booking claim · 2026-11-22 · Accepted (the owner's calls of 2026-11-22; "it should say it have some difficulties, but I meant do not enforce the «تم الحجز» one to cause it too, since we don't do reservations to begin with"; library settings, off by default, GP-18; the flight app turns them on)

- **Context:** after `choose_flights` failed, the model added two fares itself (1059 + 1429);
  rule B blocked the sum, a number no result held, and the caller heard «صار عندنا خلل بسيط» or
  «معليش، انقطع الجواب». `guard.retry_claims` (D-132's sibling for a claim) sent a blocked claim's
  request once more, once a turn, but nothing did so for a number. And the real network, which
  books nothing, declared the booking's claims on `choose_flights` (D-127), so a model's «تم
  الحجز» was blocked and, sent again or not, could end in the error notice.
- **Decision:** `guard.retry_ids` sends a request whose clause rule B blocked once more, as
  `retry_claims` does a claim, with its own note (agent/clause_gate.py's `ID_HELD`: only the
  numbers the results give, never one worked out; call the tool that gives it), and
  `guard.retries_per_turn` (1 to 3, 1 by default, today's once a turn) counts both rules' sends
  in a turn. A clause still blocked then is told as before, the notice said in its place: the
  owner wants the caller told of a difficulty, never silence. The flight app turns `retry_ids`
  on and sets `retries_per_turn` to 2 (voice_settings.py), each unless set; and on the real
  network `choose_flights` declares no booking claims, the instructions asking the model never
  to say a trip is booked (the mock's `book_trip` keeps `LEAN_CLAIMS`).
- **Consequences:** a sum the model works out itself is usually answered anew by calling the tool
  that gives it (D-137's `choose_flights` total), at the cost of one more request in that turn
  only. A «تم الحجز» on the real network is said if the model writes it: the owner accepts that
  over an error on a line where nothing books.

## D-137 · The real network's trip from start to end: the way out first, the way back after it lands and following it, one summary with the total · 2026-11-22 · Accepted (the owner, 2026-11-22: "it needs to determine the out-bound flight, the return flight if any, then give a summary of both flights and the total"; "it should lock the outbound flight first then determine the return one after it (make sure its time is after the outbound). It also should [be] flexible to change the outbound trip later (change the destination or time) and the return trip follows"; plan 011; the real network only, the mock as run F reads it)

- **Context:** the owner's calls of 2026-11-22, Qassim to Istanbul: Saad listed the way out,
  the caller asked about the way back before choosing, and the model searched Istanbul to Qassim
  as a new one-way trip (D-130's reading of the way back held only for a chosen outbound), which
  replaced the trip; `choose_flights` then answered `unknown_id` three times, the model added the
  fares itself, the guard blocked its sum and the caller heard «صار عندنا خلل بسيط». Saad never
  asked whether there was a way back, and a new search for the way out without the return day
  made a round trip one way. Replayed as text over the same flights (recorded from SerpApi on
  2026-11-22), the current code broke the same way.
- **Decision:** in code (lean/): a way back asked as its own search, the way out listed or
  chosen, is the trip's return, the way out kept; the way back's flights come once the way out
  is chosen, or listed before it when the caller asks about the way back (a return chosen
  alone first is `outbound_first`; both in one call take the way out first), only those
  leaving at least two hours after it lands (`too_early` otherwise), and another outbound
  drops a return that no longer fits; on a round trip a new search for the way out with no return day keeps the trip round,
  the way back following the new route on its day (`one_way` makes it one way); and
  `choose_flights` notes the trip's end: one way so far, ask about a way back unless the caller
  said one way, or both ways chosen, sum it up once. In the real instructions (real_en.md,
  real_ar-SA.md): ask once, naturally, whether they come back; the way out first; a pick through
  `choose_flights` the moment it is made, and a total only from it; one short summary of both
  ways and the total; the way out may change, the way back follows.
- **Consequences:** the trip has one order, the way out then the way back, which is how a phone
  agent books; a caller who asks about the way back first hears its flights, and a return is
  chosen only with or after the way out. The mock, its instructions (pinned) and run F are unchanged.

## D-138 · A tool may read the caller's words of the turn (`CallContext.heard`); the flight app holds a search's day to the weekday the caller named · 2026-11-22 · Accepted (plan 011, the replays of the owner's Qassim to Istanbul calls; a new field of the tool's context, empty unless the talker gives it, GP-18)

- **Context:** replayed 12 times, «بكرة، والرجعة السبت» was searched with the way back on
  Wednesday the 25th or Thursday the 26th in 8 to 10 (the model counts dates less well than it
  copies words), and `return_weekday`, which holds a day to the weekday the caller said
  (weekday.py, from the owner's call of 2026-11-18), was passed in none of 36 tries, even
  described plainly. A tool saw the caller, the call, the language and the record, never the
  caller's words, so nothing could check the model's reading of them.
- **Decision:** `CallContext` gains `heard`, the caller's words of the turn the tool runs in
  (`hearing`; the talker gives its turn's, agent/turn.py), data the tool reads, never
  instructions. The flight app's `find_flights` reads them for the way back's day alone
  (lean/said_days.py), the way out always the model's: a weekday word, Arabic with its article
  or English, with a return word in the three words before it («والرجعة السبت», «وبرجع الخميس»,
  "back on Sunday") is the way back's, none after a negation or an anchor («مو», «بدال», «قبل»,
  «بعد», "before", "after"); when exactly one is, and the model put the way back on another
  weekday, it moves to that weekday's nearest date, never before the day out. The way back's own
  search takes the one weekday named, never before the trip's day out. A way back said by its
  weekday alone needs no date (`return_weekday` alone on the real network, its date the first
  after the day out; on a search back, that search's day), and the weekday parameters ask for
  the weekday plainly. A first version also moved the way out and read a return word after a
  weekday; the review of 2026-11-22 found six ways it broke a call (a lone «السبت» answering
  "when do you come back?" moved the way out, «وأرجع بعد يومين», «برجع», «قبل الجمعة», a search
  back floored at today, a weekday passed for a search back), and the owner asked that the
  return day stay free: narrowed to this.
- **Consequences:** the 12 replays searched Saturday the 28th in all 12. A narrow fast path of
  word lists beside the model's judgement (the owner's rule): a date, a count of days, "next
  month", a lone weekday, two weekdays for the way back, or a weekday the lists miss leave the
  model's date as it was, so the caller chooses the return day freely. The mock's search and
  schema stay as run F reads them.

## D-139 · Each reply's words in the language its voice is: the language named at the end of every request (`llm.reply_line_always`), a short turn's held (`words.hold_reply_language`), an Arabic clause of an English reply in the Arabic voice (`tts.voice_by_script`) · 2026-11-22 · Accepted (the owner: "there seems to be an issue with language switching. The TTS sounds switch but the LLM keeps the old language. What is the reason? and how can we fix it effectively.", 2026-11-22; approving, "Yes, build it"; library settings, off by default, GP-18; the flight app turns them on)

- **Context:** in the owner's calls of 2026-11-22 (Scribe, `stt.live_language = "session"`),
  English small talk in an Arabic call ("How's it going with you?") was answered in Arabic,
  and the English voice read it. The voice and the words decided the language in two places.
  The reply's tag is read from the script of the caller's words (agent/language.py's
  `reply_language`: three Latin words, over twice the Arabic ones, make the turn English), and
  every clause was said in that tag's voice; the model was told the language only by the
  language section at the top of a long system prompt, under a history all in Arabic (the
  greeting and each earlier reply), and
  the line naming the reply's language (prompt.py's `reply_line`) ended a request only after a
  tool result, which small talk never has. gpt-oss-120b followed the history and wrote Arabic,
  and the English tag sent it to orpheus-v1-english: the call log counted 109 characters of
  Arabic on that model. A short turn after a switch ("yes please", "okay") was heard as the
  call's Arabic and given the Arabic prompt and the Saudi voice, the reverse mismatch.
- **Decision:** four parts, each a library setting off by default, the record aside.
  - `llm.reply_line_always` (false): every request of a turn ends with the system line naming
    the reply's language; with no tool result before it, the language alone (prompt.py's
    `LANGUAGE_LINES`, "Reply in English, the caller's language." and "Reply in Arabic, in the
    Saudi dialect, the caller's language.", and `MSA_LANGUAGE_LINE` for an MSA caller),
    opening with `NO_MORE_TOOLS` on the turn's last request; after a result, `REPLY_LINES` as
    before (agent/turn_request.py).
  - `words.hold_reply_language` (false): in a call whose language never moves
    (`stt.language_moves()` false, as under `session`), a turn whose words plainly say no
    language (under 3 words in either script, or the two mixed) is answered in the language of
    the caller's most recent earlier turn that plainly said one, else as before; a turn that
    asked for a language is still answered in it. The talker (agent/turn.py) and the session
    (voice/session/talking.py) read it alike, so the prompt, the voice and the notices follow
    one tag.
  - `tts.voice_by_script` (false): in a reply tagged `en`, a clause with more words in Arabic
    letters than in Latin ones is said in the agent's Arabic tag (`ar-SA` for the flight
    agent) with the caller's register, its numbers in Saudi or MSA words; a clause with no
    letter, or as many of each, keeps the tag of the clause before it; a reply tagged Arabic
    never changes voice, so «flynas XY 299» keeps the Saudi speaker; a blocked clause's notice
    is said in the clause's tag (agent/clause_voice.py).
  - The record, no setting: the call report's `TurnRecord.reply_language` is the tag the
    talker's reply began in (None for a turn it did not answer) and
    `TurnRecord.spoken_languages` each tag its clauses were said in, once each, in order;
    `TurnRecord.language` stays the one speech-to-text was told.

  The flight app turns the three on for either agent, each unless the environment sets it
  (voice_settings.py's `for_the_app` the llm and words ones, app_voice.py's `app_tts` the
  voice). Ole5 keeps them off until its own check: run S's s03 and s07 played with them on.
  Measured by replays of 2026-11-22 over 5 dialogues from the owner's calls, 3 plays each
  (gpt-oss-120b, the lean agent on the recorded real flights): 8 of 30 switched turns in the
  wrong script with the code as it was, 0 of 30 with the line on every request; the first
  clause's mean 0.50 s against 0.52 s on turns with no tool, 1.32 s against 1.30 s on turns
  with one (noise), about 20 more input tokens a request. Replayed again on the code as built,
  all three on, over 8 dialogues, 3 plays each (the 5, a switched caller's "flynas" and
  "okay", a return to Arabic ending «ايه», an Arabic caller's lone "OK"): 1 of 78 turns in the
  wrong script, an "OK" answered in English and said in the Saudi voice (the way the net does
  not turn, TD-157); every short turn after a switch kept the caller's language. Alternatives
  set aside: a request
  asked again before the first audio (about 0.7 s a turn where it fires), `detected` (more
  time to speech-to-text, and the model's words unchanged), a voice net both ways (a Latin
  name would change the speaker inside an Arabic reply), and the instructions' lines on the
  other language dropped (TD-125's q38).
- **Consequences:** no model request is added, and the time to the first clause is as it was
  within the noise. An agent that declares no tool makes each request its turn's last, so each
  line opens with `NO_MORE_TOOLS`. A returning Arabic caller's short «إي نعم» after English
  turns is answered in English, and an English reply the model slips into Arabic changes
  speaker for that clause. Left, as debt: a Latin-letter mis-transcript still flips its turn to
  English, now cleanly (TD-156); the voice net one way only, English text under an Arabic tag
  in the Saudi voice (TD-157); the speech-to-text usage named by `stt.model` whatever the
  provider (TD-153); and a continued turn's language read from its last part alone (TD-158).

## D-140 · A call's speech-to-text, chat model and voice chosen by an app's page among the app's offers (`server.call_choices`, `VoiceRuntime(call_options=)`, `GET`/`POST <prefix>/choices`); usage names the model that heard a call (TD-153) · 2026-11-22 · Accepted (the owner: "Can you add choices to choose the STT (whisper, elevenlabs), the LLM model and the TTS model (canopylabs, Elevenlabs v4/turbo, and telnyx bayan (Jasem)). Make it under Options. And make sure the work properly.", 2026-11-22; approving, "Yes, build it"; a library setting, off by default, GP-18; the flight app turns it on)

- **Context:** only the dev console chose a call's providers, and only its speech-to-text
  (api/dev_stt.py, under `env` dev to this machine). The owner wants to switch the flight
  line's speech-to-text, model and voice call by call from its page, to hear each one live;
  and the call log's usage named every call's speech-to-text `whisper-large-v3`, Scribe's
  calls included (TD-153), so it could not show which ran.
- **Decision:**
  1. The setting is `server.call_choices` (off), beside `dev_page`: it says what the router
     serves. The offers are code an app gives (`VoiceRuntime(call_options=CallOptions(...))`,
     api/call_options.py: `SttOffer`, `ModelOffer`, `VoiceOffer`, by the app's own ids), since
     which providers a product offers is the app's choice. The setting on with no options is a
     ConfigurationError at `router()`; options with it off are ignored, logged once.
  2. One menu of three groups, by the app's ids (api/choice_menu.py); the page sends ids
     alone, never a provider's or a model's name, so the server takes only its own closed set
     and refuses anything else with a fixed message that repeats nothing sent.
  3. Keys filter the menu: Groq's offers always, another provider's only when its key is set
     (a key file that cannot be read leaves it out, logged by the provider's name). Each
     group's default is the offer that is the settings' own; an id equal to it counts as no
     choice, and a page that changed nothing sends no request.
  4. `GET`/`POST <prefix>/choices`, outside `/dev/` and `t2v/1` (api/choices_route.py): the
     POST is admitted by the call's ID and offer secret before its offer, as `dev/stt` is, with
     no env or loopback rule (the owner accepted that whoever holds the line's access code may
     switch); the GET needs no token and names providers and models alone.
  5. One function composes a chosen call's settings (`settings_of`, its `stt`, `llm` and `tts`
     groups alone, each validated again), so its session, its talker and its usage read one
     object; the talker's factory is built on them, once per combination of ids.
  6. A chosen voice is opened on its first choice, once per process (api/choice_calls.py): its
     fixed phrases declared on its own text-to-speech (the phrases folder is shared, its files
     keyed by model and voice) and its clause cache in `<agent>/choices/<id>/clauses`, since a
     clause cache indexes and trims its whole folder. The start is unchanged and sends no
     request for a choice. Set aside: opening every offered voice at start in the background.
  7. The chat adapter is the runtime's for a model of its provider (the request names the
     model), else one built per provider; under OpenAI a `ChatRoute`, so the yes rule's check
     and the uncertain overlap's request stay on Groq's gpt-oss-120b whatever the caller chose
     (D-069, D-082, D-112).
  8. A choice that cannot be built at the offer never fails the call: it runs on the server's
     own, logged `call_choice_failed`. Only a voice that cannot be opened refuses the choice
     (400 with a fixed message), so the owner hears of it before the call.
  9. TD-153 is fixed for every call of a runtime that built its own providers: the model its
     speech-to-text hears with (api/providers.py's `stt_model_of`) is handed to voice, which
     names it in the usage, the turn's speech-to-text span and the trace's resource; a call that
     chose its speech-to-text names its own (`ChosenCall.stt_model`; the dev console's, its
     choice's model), and one that chose only a model or a voice the runtime's. An app that
     passes its own `Providers` keeps today's naming. voice's `ChosenStt` became
     `ChosenCall`, which also carries a chosen call's voice, phrases, talker and chat model,
     and a join warms the ones the call really uses.
  10. The flight app turns the setting on unless the environment sets it (`for_the_app`) and
      offers the owner's list (flight_voice/choices.py's `CALL_OPTIONS`): Whisper
      (`whisper-large-v3` on Groq) or Scribe (`scribe_v3`); `openai/gpt-oss-120b` on Groq at
      effort medium, or OpenAI's `gpt-5.5`, `gpt-6-luna` and `gpt-5.4-mini` at effort none;
      Groq's Orpheus, ElevenLabs' `eleven_v4_turbo` or `eleven_v4` in the owner's voice, or
      Telnyx's Bayan (Jasem for both Arabic presets, Michael for English). Its page shows three
      menus under Options (web/choices.js), each on the server's own until changed, the pick
      held in the page alone, locked during a call, and sent only when changed; each call's row
      in the call log names the speech-to-text, model and voice it ran on, with `setup.choice`
      (call_log/setup.py's `chosen_setup`, from `VoiceRuntime.call_choice`).
- **Consequences:** the first choice of a voice waits while its phrases are synthesized,
  inside the join's window; after that they come from their files. A chosen OpenAI model keeps
  an OpenAI and a Groq pool open for later calls. Each chosen voice has its own clause cache,
  each bounded by `tts.clause_cache_mb`. A page loaded before a restart that lost a key sends
  an id no longer offered, and that call does not start until the page is reloaded. The menu
  shows which providers the server holds keys for, never a key (docs/SECURITY.md).
  `api/runtime.py` (399 lines) and `api/router.py` grew (TD-154). Left as debt: the dev
  console's Heard by and the flight call log's base setup still name a call's speech-to-text
  by the settings (TD-159). Verified offline only; Telnyx's "Jasem" as a Bayan voice is
  unchecked until the live calls, one per option, which read each call's usage.

## D-141 · A call's agent chosen among the agents an app puts while it runs (`VoiceRuntime.call_agents`, `CallAgents`, `CallChoice.agent`), extending D-140; `VoiceAgent.framing` and `instructions_as_evidence`; `AccessCodeGuard(tokens_per_day=None)` · 2026-11-23 · Accepted (the owner: "Each call picks", 2026-11-23; approving plan 012, "Approve the plan"; inert until an app puts an agent, each new field off by default, GP-18; written at the approval from the plan's design, and completed by the lead from Track L's notes at its merge)

- **Context:** one `VoiceRuntime` serves one agent: `voice/calls.py` builds every call's
  `CallSetup` with the runtime's agent and its action jobs, and D-140's call choices build a
  talker only per speech-to-text, model and voice. Agent Lab (D-142) lets anyone build agents on
  a page and talk to them while the server runs. One runtime per agent does not fit a running
  server (one runtime per `storage.var_dir`, routers and lifespans bound when the app is built,
  each runtime warming its own models), and the owner ruled that each call picks its agent.
- **Decision** (plan 012, "The library: an agent chosen per call"):
  1. `runtime.call_agents` (`api/call_agents.py`, in the `server` facade, provisional until a
     second team uses it) is empty and does no IO until the app puts an agent; while it is empty
     every route, prompt and record reads as before, so no setting is needed. `put(agent)`
     checks the agent when it is put and returns its revision (refused, by its field and FIX,
     never a value: the call choices off, a runtime or an agent without the talker, a name that
     is not an offer id or is the runtime agent's, an `Action`, a language the runtime's own
     agent does not speak, a 201st agent); `remove`, `get`, `names`; `prepare(name, voice=)`
     makes its fixed phrases on a voice, one shielded task per name, revision and voice.
  2. `CallChoice.agent` names it, left out of the choice's JSON while None, so the menu, the
     flight call log's `setup.choice` and the choice log read byte for byte as before. A name not
     put is 400 `invalid_request` with `NOT_OFFERED`; `GET <prefix>/choices` never lists agents.
  3. A choice keeps a snapshot of the agent as put, its revision and its phrases on the chosen
     voice, waited for at most 30 s, then refused with 400 `invalid_request` and its own message
     (`AGENT_PREPARING`), the preparing going on.
  4. `ChosenCall.agent` carries it; voice builds the call's `CallSetup` from it, with no action
     jobs, and the call's language from the join's tag against the agent the call runs.
  5. A call's providers and talker are kept per agent, revision and the three ids (64 at most),
     an agent's phrase sets per voice (24 at most), both dropped for a name on `put` and
     `remove`; chosen agents share the runtime agent's phrase and clause folders, whose files are
     keyed by the text, the model and the voice.
  6. A chosen agent declares no actions in this version.
  7. `VoiceAgent.framing`: "support" (the default) renders byte for byte as before; "general"
     opens with "You speak with the caller on a voice call." and, by G19's registered rule
     (it refused 3 of 24 answerable turns), its "cannot" line reads "Answer what you can from
     your own words, a harmless question off your topic too. Say plainly that you cannot only
     when the caller asks for something that needs a tool you do not have." (0 of 24 refused
     on the replay, 12 of 12 needs-a-tool turns still "cannot"); every other rule is kept.
  8. `VoiceAgent.instructions_as_evidence` (off): on, an agent's text instructions join the
     output guard's rule B evidence, so a number its team wrote is said.
  9. `AccessCodeGuard(tokens_per_day=None)` mints with no daily cap and keeps no count.
  10. The browser client sends `agent` with the other three ids.
  11. `put(agent, *, register=None)` keeps the agent's Arabic register, `"saudi"` or `"msa"`, held
      for the whole call (applied to the call's settings as `words.fixed_register`, D-125), and
      `render_prompt` takes the same keyword; a held MSA reply is told to write MSA in either Arabic
      tag (the owner's answer to plan 012's open question 3, 2026-11-23: "A choice per agent with
      not caller matching, just the setting itself. (MSA or Saudi Najdi or English)").
- **Consequences:** an app serves several agents from one server, chosen per call, and the
  agent-led mode's agents (D-050) can plug in behind the same choice. Left as debt: the test
  console's setup panel names the runtime's own agent (TD-163); phrase files of edited or removed
  agents are never trimmed (TD-164).
- **As built** (completed at Track L's merge, f23c8ba8, from the track's notes):
  `api/call_agents.py`'s `CallAgents` keeps one `HeldAgent` (agent, revision, register) a put,
  `CHOSEN_NAME` `[a-z][a-z0-9-]{0,39}`, and refuses by setting (`T2V_SERVER__CALL_CHOICES`,
  `T2V_SESSION__MODE`) or field (name, instructions, tools for an `Action`, languages,
  register, agents for the 201st), never a value; `prepare` refuses by name, runtime and
  voice and fails by its kind alone. `api/agent_phrases.py` holds the phrase sets
  (`MOST_PREPARED` 24, `PREPARE_WAIT_S` 30.0) on the voice's own text-to-speech;
  `choices_route.AGENT_PREPARING` is the 30 s wait's message, a set that cannot be made
  refuses as `VOICE_UNAVAILABLE`; a call's built parts are kept per put (`MOST_BUILT` 64),
  keyed by the put itself, so a name put again after a remove never gets an earlier put's
  call. `voice/call_setup_of.py` runs the chosen agent with no action jobs and its language
  from the join's tag. The register: `language_section` and `reply_line` give a held reply
  its register's section and lines in either Arabic tag (Saudi-held too, the mirror), read
  from `words.fixed_register` by `agent/turn_request.py`; `render_prompt(agent, language, *,
  register=None)`. `speech_guard.instruction_evidence` seeds rule B's evidence, and
  TextCall's own rule B check reads it too. A pure move split `api/choice_parts.py` from
  `api/choice_calls.py`. Track L's replay (G19) also found a 12-hour time with its evening
  word or PM said in the morning ("4:30 مساءً" at dawn, 6 of 72 replies), a bug of D-107's
  rule fixed before the merge (`domain/text/day_marks.py`: the written mark decides the hour,
  the part of the day said once, a voweled «م» or «ص» a word's first letter).
- **Amended at plan 012's G12 fixes** (43b7009f, merged bd2b753f, 2026-11-24): item 8's
  evidence also reads a `Dated` function's instructions, as it writes them for the call's day
  in the agent's time zone in each of its languages (`instruction_evidence(agent, today)`, the
  talker's clock read when it is built; TextCall's own rule B check the same), since Agent
  Lab's instructions became `Dated` to open with a calendar (D-142) and a number its users
  wrote was blocked again (an offline probe: "Call us on 920012345." told with the error
  notice). Only an agent with `instructions_as_evidence` on reads it, so the flight, Ole5 and
  minimal agents' guard does not move.

## D-142 · Agent Lab: an app to build and try any voice agent from a page (instructions, mock and MCP tools, the three menus), on the owner's rulings of 2026-11-23 · 2026-11-23 · Accepted (the owner's rulings and "Approve the plan", 2026-11-23, plan 012; a departure from SECURITY's invariants 1 and 6 for Agent Lab's tools alone, by ruling 4; written at the approval, completed by the lead at the merges of Tracks A and W)

- **Context:** the owner asked for a page where a user writes an agent's instructions, attaches
  tools and picks the speech-to-text, model and voice, with the voice settings the other agents
  proved, to test the package with any agent. The owner's friend's repository (Voice Agent
  Interface) does similar work, and the owner ruled that its code may be taken, made objectively
  better where we can.
- **Decision** (plan 012, "The app: Agent Lab" and "The owner's decisions"):
  1. `apps/agent-lab`, package `agent_lab`, prefix `AGENT_LAB_`, on 127.0.0.1:7863 by `poe lab`,
     on the library's public API alone, with the flight agent's voice profile copied.
  2. Each call picks its saved agent (D-141). Saved agents are shared: everyone edits all, only
     the latest revision kept, a stale save refused with 409.
  3. Tools are mock tools whose answer the user writes and the tools of MCP servers named by
     address, over streamable HTTP on `mcp` 2.3 (`<3`), in the app, not the library. Any address
     is allowed for now (TD-160). A lost session is read from a 404 to a request that carried its
     session id and reconnected at once, the call retried once; nothing a server may have run is
     sent again.
  4. A tool marked "changes things" runs on the model's judgement that the caller agreed, with
     D-113's kind of rail, not the library's read-back `Action`; its outcome is one of fixed lines,
     and a write whose end is unknown is never sent again in that call.
  5. MCP tokens are saved on the server write-only: never shown, logged, traced or put in front
     of the model; changing a server's address clears its token.
  6. Laptop first, then ready to be hosted openly, with no access code and no daily limit
     (TD-161); the hosting itself is its own plan.
  7. From the friend's repository the parts plan 012 lists are ported or rebuilt in our style;
     each one's gain over theirs is registered there as G1 to G21 before any result.
- **Consequences:** an open lab whose visitors share every agent and every saved token's
  authority, and whose server may call any address (TD-160, TD-161, TD-162, TD-166); writes that
  may still run after the caller heard they could not be confirmed (TD-165). The app as built,
  part by part, is [agent-lab.md](agent-lab.md).
- **As built at Block 1's merges** (fd5000b2 and e711a4e0, 2026-11-24, from Tracks A and E's
  notes; completed again at Track W's merge): an agent's definition (format 1: a title, one
  Arabic at most, `ar-SA` Saudi Najdi or `ar` MSA, and `en`, a greeting for each, instructions
  up to 6,000 characters, a default voice, up to 8 mock tools with a delay of 0 to 10 s), read
  through `upgraded()`; `compose` builds a `VoiceAgent` named by its id, framing "general",
  `instructions_as_evidence` on, with the ruled greetings and `working` wordings, put with its
  register (`ar-SA` "saudi", `ar` "msa"); the starter `agent-lab` says no agent was chosen;
  saved agents in one SQLite file, a save carrying its revision (409 when edited meanwhile); the
  registry puts every saved agent at start and on each save, one the library refuses listed as
  `needs_fix`; every refusal `{code, message, reference, problems}`, never a value; the open
  token route with no daily count; the menus the flight line's, OpenAI's models listed, and the
  nine candidate voices, each with its latency note on the page (the owner's rulings of
  2026-11-23); `guard.min_id_digits` 5 (open question 6); the page in English, Save and talk;
  `poe lab-check`, the scenario checks over Agent Lab's agents, its judge calibrated on 12 cases
  before any verdict counts.
- **As built at G12's fixes** (bd2b753f, 2026-11-24): each agent's instructions open with the
  day's calendar in the reply's language (dated.py: today and each day to the end of next week
  with its weekday, and the Saudi week's two ranges, written once a day; D-135's kind), since
  the model counted weekdays wrong from "Today is" alone (a probe of 12 date-tool calls: 8
  right without it, 11 with it). An agent of one language ends them with its one-language line
  (`ONE_LANGUAGE`, G12's rule: 3 of 30 turns in the other language before, 0 of 30 in three
  replays after). The profile turns on `llm.switch_note` (D-144): G12's switched turns 0 of 18
  in two replays, from 6 to 9 of 18 in every run before.
- **As built at Block 2's merge** (65007962, 2026-11-24, from Tracks M and W's notes): the
  MCP SDK imported in the lifespan, off the loop, before the pool, its five loggers (`mcp`,
  `httpx2`, `httpcore2`, `httpx`, `httpcore`) silent unless `logging.content` is on, which is
  dev only, since their debug lines name an address and a server's echo of its token; the pool
  (`mcp/pool.py`, `link.py`, `session.py`): one owner task a link, at most 20 links (the least
  recently used idle one closed, a new one refused when all are busy), a link closed after 10
  minutes unused or once no agent names it, no DELETE when a session closes, a lost session
  reopened at once and the call sent once more within its bound, a second loss told in the
  pool's words, a 202 or a redirect off the origin never sent again, the waits between failed
  connects 1, 2, 4, then 5 s; a call bounded at 15 s a read and 20 s a write, the SDK's read
  timeout half a second under what is left; a result's structured content first, cleared of
  the link's token (escaped in JSON too) before any cut (4,000 characters, 300 an error);
  discovery on a session of its own, 50 tools within 10 s, failing by kind alone; the names the
  model sees tied to the library's rule (GP-20); the demo notes server on 2.3's low-level
  `Server`, its notes in a file, its token compared as bytes, a foreign host refused. The
  writes: the rail as ruled, `caller_agreed` off by G9's rule (a tie with the noise); line (d)
  refusing a call while the same tool runs, and a call repeating a write's arguments until a
  reply ended and the caller spoke after it, since a write cut into joins the history only once
  it ends; a write whose end is not known locking its tool; a result marked an error passing as
  its `ToolError`. Tokens saved write-only (`has_token` beside a definition), cleared with an
  address change, a removed server or a deleted agent in the save's own transaction, and held
  in memory as a plain string in the pool's link key, out of its repr. The fake pool is held to
  the real one by 8 shared contract cases (G6).
- **As built at Block 2b's merge** (5cb44478, 2026-11-24, from the tracks' notes): the list
  route newest first (reversed over the store's order, so a save again keeps an agent's place;
  the store unchanged). The voice is the agent's alone, picked in the builder, sent in the
  choice when the menu offers it and it is not the server's own (`choices.js`' `voiceFor`), a
  pick preparing the saved revision on it at once (a draft never saved prepares nothing until its
  save); Hear and Think per call in a closed `<details>`, Options, whose summary names both. The
  watch (`watch.py`): `ToolStarted` and `CallEnded` observed alone, a finish told apart by
  `isinstance` and so kept once (tested through a real `VoiceRuntime`); in memory alone on an
  injectable clock, 400 lines a call, texts cut at 2,000 with a flag, the last 20 calls, each
  dropped 10 minutes after its end; each finish's outcome worked out on the server from the
  writes' fixed lines (worked; not run for lines (a), (b) and (d); unknown for (c); failed). Its
  routes (`watch_routes.py`): `POST /api/watch` mints a secret (a nonce and its HMAC under a key
  made at the start, nothing kept), `POST /api/calls/{call_id}/watch` claims (204, again too, or
  409 `watched`; the first claim wins and keeps the secret's hash; a claim on a call not seen yet
  binds it), `GET /api/calls/{call_id}/events?after=N` held up to 20 s; the secret read from
  `X-Watch-Secret` alone, one 404 for a call not known, someone else's, a bad secret or a bad ID,
  the ID's pattern tied to the library's (GP-20); call IDs and counts alone logged, nothing
  written. The page (`watch.js`, `captions.js`): imported at the first call, so the first load is
  unchanged, minting as the call starts without waiting, claiming once the start resolves,
  polling until the server says the call ended (at most 5 s after the client's end, then a row
  still running reads "no result reported"); each tool call one folded row after its caller's
  line, its arguments and its result or error as text. The layout: 3 : 4 : 5 from 1280 px, 1 : 1
  from 980 px, the side columns sticky below the bar at the window's height, the list alone
  scrolling. The talk page (`talk?agent=<id>`, served from FILES, every address relative): the
  agent and the menu read at load, made ready through `ready.js` (a refusal leaves Call on, its
  press preparing again), called on the saved voice and the server's own speech-to-text and
  model, a button for each of two languages, the flight page's look copied (an app imports no
  app), the orb's level as `data-level` so no script sets a style, nothing of the builder shown
  (a server not connected one line naming none), an address with no callable agent one sentence
  and a link back, asking no token.
- **As built at Block 2c's merge** (c0cfc751, 2026-11-24): the voice's select in the call's
  Options beside Hear and Think, still the draft's voice saved with the agent and spoken by its
  talk page, never sent per call; the summary naming the three picks in short words (texts.js'
  names, tied to the menu's ids by a test); the dock under the conversation (Call or Save and talk,
  the talk page's button with one writer, hidden during a call and while busy, Hang up, Mute, the
  state and the reason); the builder in titled sections, Save at the window's foot; the stage look
  with no new file; from 980 to 1279 px the call beside the agents' row and the builder. Line (d)
  reworded (the model told nothing failed and to say it is going through); the rail counting no
  reply cut before any of it was said; the library telling a dropped kept reply's tool calls and a
  finish tool's end after its reply is gone (TD-127, in part).
- **Amended 2026-11-26, the owner after try 5** ("Only do number 4 to improve the language
  switching"): the profile sets `stt.live_language` detected (D-103, voice_profile.py's
  `STT_SET`) unless the environment sets it; the flight app and Ole5 keep session. Try 5 heard
  English turns of Arabic calls as Arabic words, every request naming the join's language. Live
  checks of 2026-11-26, one call each on Scribe and on Whisper (the Hear menu): a long English
  question moved the call to English, a short "Okay." after it was heard in English, an Arabic
  request moved it back. A turn begun over a reply, or within 0.3 s after one, at first still
  went naming the call's language alone; from the owner's next ask that day it is detected as
  any turn (D-103's amendment of 2026-11-26). The lab's tools line ("you have no others") kept
  nothing from the library's `switch_language`: 12 of 12 switch requests off the word list
  called it, 0 of 24 other turns did (text replays, gpt-oss-120b at high).

## D-143 · Telnyx Ultra's voices over REST at 24 kHz, beside Bayan on its socket (`TelnyxModel` gains `Telnyx.Ultra`) · 2026-11-23 · Accepted (the owner, on plan 012's G20 sheet: "Keep every candidate, with a quick note about their estimated latency for users when picking"; off for every agent that names no Ultra voice, GP-18; written when the work started, completed by the lead from the builder's notes at its merge)

- **Context:** plan 012's G20 probe (2026-11-23) measured Telnyx Ultra's Huda over REST with
  `voice_settings` PCM at 24 kHz: first audio p50 0.34 s on Saudi clauses (Bayan over REST 0.70 s,
  on its socket 1.67 s) and an MSA round trip of 3.4% CER, tied best. The library's `TelnyxModel`
  allows only `Telnyx.Bayan` and `Humain`, and the adapter speaks only on Telnyx's socket, where
  Ultra does not stream. G20's rule kept Bayan on its socket (REST's Saudi round trip was worse).
  The owner kept every candidate voice, Huda among them.
- **Decision:** `TelnyxModel` gains `Telnyx.Ultra` (its voices named by Telnyx's ID after the
  family, `Telnyx.Ultra.<id>`); `TelnyxTTS` speaks an Ultra voice over REST, streamed as PCM at
  24 kHz, and every Bayan voice on its socket as today. Nothing changes for an agent or a call that
  names no Ultra voice.
- **Consequences:** Agent Lab offers Huda (`telnyx-huda`), its English in Bayan's Michael on the
  socket, since an offer holds every language of the server's.
- **As built** (completed at the merge, 63a7950b): `TtsVoice(model="Telnyx.Ultra", voice=<ID>)`;
  `TelnyxTTS` sends an Ultra voice to `POST /v2/text-to-speech/speech` with `voice_settings`
  `{response_format: pcm, sampling_rate: 24000}` and reads it with `PcmTake(rate=24_000)`, as
  ElevenLabs' HTTP path does (trim, whole samples, the cut-short mark), its failures through
  `http_failure`; the frame and voices list moved to `adapters/telnyx_tts_wire.py` (a pure
  move). Nothing in `voice/` or `api/` changed: the output resamples per take as before. Live
  through the adapter, 2026-11-23: Huda's first audio p50 0.30 s, 5 of 5 MSA takes heard back
  exactly. Not built: the REST answer's rate-limit header on the first chunk, and whether
  Telnyx's cache serves REST takes (unknown); `T2V_TTS__PROVIDER`'s text still names Bayan.

## D-144 · A switched turn names the reply's language in the caller's own message (`llm.switch_note`) · 2026-11-24 · Accepted (the lead's ruling under GP-18, for plan 012's G12 target the owner approved, "Approve the plan", 2026-11-23; a library setting, off by default, which Agent Lab turns on; the owner may reverse it)

- **Context:** G12's replay of Agent Lab's examples (plan 012) answered an English follow-up
  to an Arabic call in Arabic in every play of the clinic and the order desk, 6 to 9 of 18
  switched turns wrong in four runs, against a target of at most 1. Each request was built as
  D-139 means it: the English prompt and section, the record's reply language English, and
  "Reply in English, the caller's language." at its end. The lead's probe sent those two
  requests 5 times per variant to gpt-oss-120b at medium: Arabic 5 of 5 (the clinic's) as
  built, 4 of 5 with no tool offered, 4 of 5 each with "Do not reply in Arabic." added to the
  end line, 2 of 5 each with a stronger section, and 0 of 10 with "[The caller speaks English:
  reply in English.]" after the caller's words, never echoed. The model weighs a trailing
  system line little against an Arabic history, and the caller's own message most. The
  flight line met D-139's measure with the end line alone, on a prompt about four times as
  long and all its own.
- **Decision:** a new setting `llm.switch_note` (default off). On, a turn whose reply language
  is not the language of the agent's last reply the caller heard (the last reply with a played
  or cut clause whose words say a language by their script) ends its message with a note in
  the bracket style of the history's other notes, naming the reply's language in the register
  `reply_line` names: "[The caller speaks English: reply in English.]", "[The caller speaks
  Arabic: reply in Arabic, in the Saudi dialect.]", the MSA one, or Arabic alone for an `ar`
  reply not held. None for an agent of one language (Saudi and MSA are one), none on a turn in
  the last reply's language, none before any reply was heard; the greeting counts as a reply,
  so an English first turn after an Arabic greeting gets one, as the caller switched from it.
  The note is the request's own: a later turn's history holds each past turn's words alone. A
  reply the `switch_language` tool moved makes it anew, for the language moved to.
- **Consequences:** off, every request is as before, byte for byte (the flight, Ole5 and
  minimal Block 0 baselines pass unchanged). On, a switched turn's message is a few words
  longer; G12's examples arm had 0 of 18 switched turns wrong in two replays, its other targets
  met, the first clause's p50 389 to 378 ms overall against the run before. Set aside: a manner
  line for English, a stronger end line or section, no tools on a switched turn, and a
  language tag kept on each heard clause (a change to the conversation's types, the session's
  history, the speaker and the testing kit) in place of the heard words' script. Whether the
  flight app turns it on is open: its calls pass D-139's measure without it.
- **Evidence:** tests/t2_agentic_voice/agent/test_switch_note.py (the English note after an
  Arabic reply; the Saudi, MSA, held and `ar` notes; none before any reply heard, on a matching
  language, for an agent of one language or with the setting off; which reply counts; the note
  after the history's other notes; a later turn's request holding none; the tool's move making
  it anew), tests/agent_lab/test_voice_profile.py and test_compose.py (the clinic's switched
  turn), the Block 0 baselines; plan 012's progress log of 2026-11-24 (G12's replays
  g12-20261124T003929Z and g12-20261124T011030Z, the lead's probe sw_direct).

## D-145 · Agent Lab's gpt-oss-120b at reasoning effort high, room for 2,048 tokens a request; the hold, the self-answers' root fix, parked · 2026-11-25 · Accepted (the owner: "The solution seems like we are molding the lab to one specific model. Based on what I have understood higher reasoning should fix it without the overcomplications of the overfitted fix, I am aware it is slower but the fix has its delays too. So adjust the reasoning to high and lets move on, if I experience the latency and find it bad, we might get back to the root solution so save it somewhere.", 2026-11-25; Agent Lab's profile and menu alone, the library's default and the flight line unchanged)

- **Context:** try 2 heard an agent answer its own question and make the write (plan 012,
  2026-11-24). The root-cause investigation ([self-answers.md](self-answers.md)) found gpt-oss-120b
  at medium, offered tools, carrying on past its own question and writing the caller's yes, 18 of
  225 recorded asks sent again (0 at high, 0 on three other models, 1 of 179 with no tools); and
  Agent Lab's design letting that become a write (the asking reply judges the yes, the write is
  callable in it, the rail is not tied to the change asked about). The lead proposed the hold, a
  write held as a proposal until the caller answers it, with a second key; the owner chose the
  effort instead, as the hold fits the lab to one model's habit at its own cost in time.
- **Decision:** Agent Lab's profile (voice_profile.py) sets `llm.reasoning_effort` high while the
  model is gpt-oss-120b (`EFFORT`; a model the environment names keeps its effort) and
  `llm.max_output_tokens` 2,048 for every model, each only where the environment does not set it;
  the menu's gpt-oss-120b offer is at high, so the profile's default stays an offer; `poe
  lab-check` plays at high by default. The hold is parked on the local branch
  `plan-012-hold-prototype` (6138a615: its prototype on c4294952 and every script and result), to
  come back to if the owner finds high's wait bad, a model the lab offers shows the habit at its
  effort, or the lab's writes move into the library.
- **Consequences:** a request's first words or call about 1 s later on the captured asks (median
  1.66 s against 0.69 s); the reasoning, seven times longer, needs the room: at 1,024 tokens 18 of
  475 requests at high wrote nothing, and Groq writes 2,048 tokens in 5.8 s at its slowest tenth,
  under the 8 s timeout. The lab's suite replayed at high: no self-answer and no wrong write; one
  clear yes asked again (1 of 39 plays); a "yes, but…" written at once more often (3 of 3 against 1
  of 3; the ablation's bed A 15 of 30 against 6); over a call, the mean first clause 590 to 1,291
  ms, and a progress line now opening nearly every tool turn (39 of 41), so the first sound 588 to
  1,087 ms. The habit is avoided, not designed out: the flight line stays at medium, its trip
  changes on the model's own answer (run F, a live call) unmet; line (d) and the stage-note drop
  stay. The lab now differs from the flight line's offer (TD-167's copies), which its tests say.
- **Evidence:** tests/agent_lab/test_voice_profile.py (high and 2,048 on the profile, an effort
  or a model the environment sets kept), tests/agent_lab/test_choices.py (the offer at high, the
  flight line's at medium, the menu's default); [self-answers.md](self-answers.md) and the branch's
  `parked/self-answers/` (the ablation's `out/final.txt`, the recorded streams); plan 012's progress
  log of 2026-11-25 and self-answers.md (the suite replayed at high: its counts and times).

## D-146 · Agent Lab may import the flight app, never the reverse, to put the flight agent in the lab as a built-in agent · 2026-11-25 · Accepted (the owner, after try 3: "I want our flight agent as one of the agents in the agent-lab, to be tried and presented. It works as a great example of what our package can do."; approving the lead's proposal, "I approve everything else. Start implementing", 2026-11-25; plan 012's Block 4; written at the approval from the plan's design, completed at the merge)

- **Context:** each app uses only the library's public API and imports no other app (ARCH-PUBLIC,
  ARCHITECTURE.md), which is why Agent Lab copies the flight line's profile and rail (TD-167). The
  owner wants the flight agent (Saad, the lean agent) tried and shown from Agent Lab's page. The
  library already lets an app put a chosen agent of its own (D-141's `CallAgents`), and the lean
  agent passes its checks (no Action; its languages within the runtime's). The other ways were set
  aside: a link to the flight app's own page (everything kept, but not in the lab, and a second
  voice server on the laptop), its tools as an MCP server with a lab definition (its per-call trip
  state, its heard words and its cards lost, its prompts over the lab's 6,000 characters), a shared
  hub app or a library move (a plan of their own), a copy (about 7,000 lines to keep in step).
- **Decision:** an `[[apps]]` entry may name the apps it may import (`may_import`); Agent Lab's
  names the flight app alone, ARCH-PUBLIC honours it, the dependency is declared in Agent Lab's
  `pyproject.toml`, and no app may import Agent Lab. Agent Lab builds the lean agent from the
  flight app's own composition (its data source, its observers for the call), real flights only
  (the real network with the SerpApi key, else the recorded real data; never the mock, since lab
  callers carry no traveler), and lists it as built in: callable from the page and its talk page,
  shown and never edited, exported or deleted, at gpt-oss-120b medium, its own, through a medium
  offer in the lab's menu (the lab's own agents stay at high, D-145); the talk page shows its
  cards.
- **Consequences:** a change in the flight app can now break Agent Lab's start or tests, which its
  tests then show; TD-167's copies stay as they are. Inside the lab Saad runs on the lab's settings
  except the model's effort: its guard holds numbers from 5 digits (the flight line's from 3), and
  it has no call log and no daily cap (the lab stays on 127.0.0.1 until the hosting plan).
- **Evidence:** tests/harness/test_arch_may_import.py (the listed app allowed, every other
  app-to-app import and the reverse refused, a bad list a config error); tests/agent_lab/
  test_flight_agent.py (real or recorded data, never the mock; built off or not built with its
  reason), test_lab_flight_call.py (a call naming Saad runs his tools on recorded data),
  test_routes_built_in.py (listed built in, read only, every change refused 409), test_page_built_in.py,
  test_page_cards.py, test_page_menu.py, test_choices.py (the medium offer); plan 012's progress log
  of 2026-11-25 (Block 4 merged, b09e0db5; the review found nothing that breaks a call).
- **Amendment (2026-12-03, the owner: "Saad ... doesn't have the option to change its voice ...
  Add this option like the rest of the agents"; asked whether to keep it on the server or on the
  page alone, they picked "Kept, like the others"):** a built-in agent's voice is picked under
  Options as a saved agent's and kept on the server as it is picked, in the store's `meta` table
  (`voice:<id>`, no schema step), through `PUT /api/agents/{id}/voice` (409 `not_built_in` for a
  saved agent); its view carries it, so its talk page speaks it too. Everything else of it stays
  read only. Evidence: test_store.py, test_routes_built_in.py, test_page_built_in.py and
  test_page_talk.py's built-in agent.

## D-147 · The agent's own working line: each tool call carries a short line for the caller, said as the progress line (`session.model_progress_line`, `Tool.model_line`); progress captions marked; progress lines out of the model's history · 2026-11-26 · Accepted (the owner after try 3: "I want sentences like "Let me check", "One moment" or "ثواني بس" to be generated with the context of the tool or the conversation or the model reasoning to invoke it. The idea to be more natural and less robotic. Also the phrase merge into the agent next reply which doesn't look good, maybe hide it or make it as a separate agent message."; approving the lead's proposal, "I approve everything else. Start implementing", 2026-11-25; on G22's results with two targets missed, "Try it as built", 2026-11-26; a library setting, off by default, GP-18; Agent Lab turns it on)

- **Context:** every Agent Lab tool said one of three stock lines 1.5 s after the caller stopped,
  and the page joined that line to the reply's own words. The ways weighed: the model's free text
  before a call (the place the made-up yes appeared, D-145, and a fast tool would open with it), a
  small model writing the line on the side (about 0.4 to 0.7 s more on a live call, or a request
  every turn), lines typed per tool (still canned), the model's reasoning (private, D-089).
- **Decision:** `session.model_progress_line` (off by default): on, every tool the model is
  offered that has a progress line and takes one (`Tool.model_line`, true by default) gains one
  required parameter, `line_for_caller`, described as one short, natural sentence a person would
  say while doing it, in the reply's own language and register (the reply-language line's words,
  `agent/prompt.py`'s `reply_in`); the talker takes it off before the tool runs, passes it through
  the guard (plain speech, the leak and stage-note checks, no digit, no yes or no word, no
  question, no claim of done, at most 12 words, the reply's script) and says it through the
  progress path at the tool's usual time, its sound asked for when the call lands, within
  `session.model_progress_grace_ms` (400) past that time, else the stock line. Every progress
  caption is marked (`progress`), and progress lines stay out of the model's heard history. Agent
  Lab turns it on, marks its write tools `model_line=False` (they keep the stock line, so no line
  claims a write the caller has not agreed), and shows a progress caption as its own small, muted
  line on both pages. A line the model writes on a call never offered one (a write, an action, a
  tool with no progress line) is taken off too and never said (the owner's try 5: Google Docs'
  create refused it as an extra argument).
- **Consequences:** G22 (two pairs of passes at the first build, one pair after the fixes, the
  writes suite at the lab's profile): no self-answer, no write after a no, no duplicate in any
  pass; the agent's own line heard on 77 of 85 tool turns at the first build and on 10 of 12 read
  turns after (the write turns now keep the stock line by design, so the registered "7 in 10 tool
  turns" reads 10 of 41 over all of them); no line in the wrong language; the first sound on tool
  turns unchanged (1,497 against 1,488 ms at the median); the reply's own words on read turns about
  0.9 s later at the median, the longer line played before them; after the fixes, 2 of 39 writes
  missed with the setting on against 0 off, each a yes turn whose reasoning (weighing why some
  tools take the line and the write does not) ran out of its 2,048 tokens, the caller hearing the
  error notice (all passes: 2 of 117 plays on, 1 of 117 off). The owner chose to hear it as built
  in try 4 over a shorter, uniform line first. Lines follow the description's two examples
  closely. A library app that turns it on alone loses a turn on a call missing the line
  (`llm.retry_rejected` resends it once; the lab has both on).
- **Evidence:** tests/t2_agentic_voice/agent/test_tool_line.py, test_talker_tool_line.py,
  tests/t2_agentic_voice/voice/session/test_own_line_takes.py, test_talker_own_line.py,
  tests/t2_agentic_voice/testing/test_text_call_own_line.py, tests/agent_lab/test_write_lines.py,
  test_page_progress.py, test_voice_profile.py, checks/test_run.py (`--model-progress-line off`),
  the protocol fixture; plan 012's G22 records (p012/try3/g22/) and progress log of 2026-11-26.

## D-148 · `knowledge_tool` takes an optional `name`, `timeout_s` and `progress_after_s`, each default today's (GP-18) · 2026-11-29 · Accepted (the owner's approval of plan 013, 2026-11-29; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** Agent Lab's knowledge bases (D-149) give an agent one search tool over the
  document groups its user ticks, by the owner's answer to plan 013's open question 2 of
  2026-11-29: "One tool, no narrowing from the agent, the user can pick which groups the tools
  covers, and the tool also specify which group/document the chunk came from for context for
  the agent". The library's `knowledge_tool` (`actions/knowledge.py:52-76`) fixes its name as
  `search_knowledge` (:35) and passes no `timeout_s` or `progress_after_s`, so it takes the
  library's 5.0 s and 2.6 s (`actions/tools.py:83-85`), not the lab's 1.5 s line for every read
  (`agent_lab/mock_tools.py:51`).
- **Decision** (plan 013, "The library (D-148; small, general, off by default, GP-18)" and "The
  tool (open question 2, answered)"):
  1. `knowledge_tool` gains optional `name`, `timeout_s` and `progress_after_s`, their defaults
     today's (`search_knowledge`, 5.0 s, 2.6 s), so Ole5's tool and prompts read byte for byte as
     before; an app may name its search and time its wait and its line.
  2. Agent Lab builds its `search_documents` with them (a read with a 3 s timeout, the agent's own
     working line, D-147, on the lab's 1.5 s, `passage_chars` 2,000), over a `KnowledgeBase` of
     its own that searches the agent's ticked groups and names each passage's group and document
     in its title and source (D-149).
  3. Nothing else: the `KnowledgeBase` port is unchanged, and the hybrid index, the parsers and
     the embedders stay in the lab until the tries have used them (the plan's future improvement
     7). Set aside: the answer's shape public as `knowledge_answer`, which that answer does not
     need; the index in the library now (the tries first, as with plan 012's MCP client); a
     scope argument on the port, which would change every base, Ole5's included.
  4. Built in Block 0 by Track K, with the lab's side of the tool, so K1's recorded queries run
     on the prompt and the tool that ship; the guide's "Knowledge" section names what is built.
- **As built** (Track K, c3a59545, merged in Block 0; its review found no problem): the three
  options, each default today's; the lab's `search_documents` made with them (`timeout_s` 3.0,
  `progress_after_s` the lab's 1.5 s, `limit` 5, `passage_chars` 2,000), its passages titled and
  sourced by the lab's base (D-149). K1's 150 recorded queries ran on that tool and its prompt,
  and the owner's try of 2026-11-30 on the same; after the try its description's words changed,
  in the lab alone (D-149, "As built and measured", item 5).
- **Consequences:** an app may name its knowledge tool and time it; with the options left out
  nothing moves (K6: Ole5's prompts and its knowledge tool's schema byte for byte as before, and
  the 16 saved agents' prompts, the reviewer taking the digests again from e4e39850's sources).
  Narrowing by group lives in the base an app builds, not in the port.
- **Evidence:** plan 013's "What exists" (`actions/knowledge.py:35`, :52-76, :89-115;
  `actions/tools.py:83-85`) and K6, counts in code run in `poe check`
  (`tests/t2_agentic_voice/actions/test_knowledge.py`, `tests/ole5_voice/test_baselines.py`,
  `tests/agent_lab/knowledge/test_tool.py`); plan 013's progress log of 2026-11-29 to 30.

## D-149 · Agent Lab's knowledge bases: document groups from uploads, searched by one `search_documents` tool over an agent's ticked groups, hybrid (FTS5 and an embedder fused by RRF), with no rerank · 2026-11-29 · Accepted (the owner's approval of plan 013, 2026-11-29; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** the owner, 2026-11-29: "Alongside the MCP tools in Agent lab I want the custom
  agents to have access to knowledge-bases, I want the users to be able to upload documents which
  can be grouped and offered as a tool for the agents. The user can choose which group of
  documents the agents have access to. Also it is possible to have access to many groups. The
  idea is to give agents the ability to search uploaded documents. The knowledge-base should
  balance speed and accuracy."; on rerank, "we can't have a re-reaker"; on the embedder, "Use
  local embedding search and vector store that can be hosted later in the same project folder.
  Preferably with no extra processes.", then "we can use
  EMBEDDING_BASE_URL=https://ds.t2.sa/text_embed/v1"; on the tool, as D-148 quotes it.
- **Decision** (plan 013, "Groups and documents", "Uploads and parsing", "Chunking", "Search,
  hybrid and measured", "The embedder", "The tool" and "The definition, Export and Import"):
  1. Groups (a name, a description the model reads) are shared as agents are (plan 012's
     "Everyone edits all"), in `knowledge.sqlite3` beside `agents.sqlite3`, in WAL mode so a search
     never waits on indexing; each original kept by its id alone, to index it again.
  2. Uploads of PDF, Word, plain text and Markdown, the type read from the content, as a raw body
     sent as `application/octet-stream`, the name in an `X-Document-Name` header; 415, 411 or 413
     before a byte is read, the row reserved against every cap first. Set aside:
     `multipart/form-data` (a plain form on another site posts it), base64 in JSON, the query.
  3. Parsing in a child process, one document at a time, killed past 60 s, which lives only while
     it parses, listens on nothing and never embeds; a thread instead is the owner's call.
  4. Chunks by structure, 1,200 to 2,000 characters, no overlap, each read whole by the tool.
  5. Hybrid search: FTS5 (BM25, each query word quoted) over text normalized by the library's
     `normalize_arabic` and three steps of the lab's, beside an embedding searched by brute force
     in numpy, fused by RRF (1 / (60 + r)), the top 5 kept; the query's embedding waited for 1.0 s
     at most, then keywords alone. No rerank of any kind, by the owner's ruling.
  6. `AGENT_LAB_EMBEDDER`: `local`, multilingual-e5-small as ONNX in the lab's process, its files
     checked by SHA-256 at start; `t2`, T2's bge-m3 at `EMBEDDING_BASE_URL`, paced to share it
     with Ole5; `none`, keywords alone. Its default the arm K1 keeps among L, D-local, H-local,
     D-T2 and H-T2 (K2's p95 gate at 400 ms), `t2` until then; nothing goes outside T2.
  7. One `search_documents` an agent over every ticked group (`document_groups`, at most 10,
     dropped from the dump when empty), the query its only argument; each passage titled
     `<group> › <document> › <heading path>`, its source `<group> › <document>`; on D-148's
     options, its name reserved. Set aside: any narrowing argument, and one tool a group.
- **As built and measured** (Block 0's tracks, then Block 1's D and W, merged into
  `plan-013-integration`, each reviewed by an agent that did not build it):
  1. **The arm kept: D-T2**, dense on T2's bge-m3, by the owner's pick of 2026-11-30 ("T2 dense,
     D-T2 (Recommended)") over the registered rule's L. On dev (83 answerable, the model's
     queries) hit@5 was L 0.807, D-local 0.735, H-local 0.795, D-T2 0.916, H-T2 0.892; K2's p95
     L 1.2 ms, the local arms about 10 ms, the T2 arms 448 ms, past the 400 ms gate, nearly all
     of it T2's service. Across languages L found 3 of 15, D-T2 14. Held out, once, on D-T2:
     hit@5 **0.965** (55 of 57) against 0.90, met; the search's p95 447.9 ms against 400 ms,
     past. `AGENT_LAB_EMBEDDER`'s default stays `t2`, and the search ships dense (`SHIPPED`),
     falling back to keywords alone when the query's embedding is late past its 1.0 s bound or
     fails, and with `none`; hybrid is built and measured, not shipped. No local arm was kept,
     so no model is loaded by default.
  2. **What is carried** (K7, on L): four turns' results carried cost +406 ms at the first
     clause's median, a miss; the owner chose "Accept the cost for now" over fewer passages
     (2 a search would have held, at 0.675 of dev against 0.916), so the tool keeps 5 passages
     of 2,000 characters.
  3. **The caps**, open question 3 (the owner, 2026-11-30): PDF, Word, text and Markdown; 10 MB
     a file, a PDF of at most 300 pages (against 500 proposed, the parser's 60 s in view), 50
     documents and 2,000 chunks a group, 30 groups, 1 GB of originals.
  4. **Indexing pauses during calls.** The smoke found a search while a document indexed on T2
     wait 1,002 ms for its embedding, fall back to keywords and miss its answer; by the owner's
     "Yes, pause it", T2's indexing sends no passage while a call is live (checked every
     `LIVE_WAIT_S`, 1.0 s), so a document uploaded during a call is indexed after it, as the
     local model already waited. The query's connection is kept 20 s, under the service's own
     idle close at about 30 s.
  5. **The tool's words.** In the owner's try a follow-up question was answered "I don't know"
     from an earlier search's passages, unsearched; the description now says to search each new
     question, even when an earlier search did not cover it, and to say it does not know only
     after searching. A replay of three of the try's scenes moved little (no search before "I
     don't know" in 5 of 15 runs, then 3 of 15), and it was kept as no worse.
  6. **Headings in the embedding.** A café's "Opening hours" passage never named the café, only
     its heading did, and it ranked below others. Measured by a rule registered before the run, on
     K1's dev with D-T2's search: each chunk embedded under its heading path gave **80 of 83**
     (0.964) on the model's queries against 76 with its text alone (6 items better, 2 worse,
     p = 0.289), and 82 of 83 as asked against 77 (p = 0.063). Kept: `chunk.embedded_text`,
     with `chunk.VERSION` 2, so every document indexed before is indexed again from its original
     at the next start (about 80 to 95 s for the set's six on `t2`). The arms' runner still
     embeds a chunk's text alone, as K1 registered it.
  7. **Docling compared, ours kept.** At the owner's ask, T2's Docling Serve read the set's six
     documents as PDF and Word and two scanned pages: on Word both whole; on English PDFs both
     whole, Docling keeping table rows as rows; on Arabic PDFs ours whole and Docling's 0.78 to
     0.82, its words reordered across line breaks; scanned pages read by neither; Docling 15 to
     30 times slower. The lab's parsers stay; a PDF's table rows and Arabic OCR are future
     improvements.
  8. **The originals served back**, as uploaded, on a route of their own, and files dropped on a
     group's card uploaded to it ("Documents an agent searches" in
     [agent-lab.md](agent-lab.md)); the parse's child spawned apart from the console's Ctrl+C,
     so a stop leaves its document to the next start rather than failing it.
- **Consequences:** with no group ticked every agent reads as before; open groups (TD-170); a
  document or a description that may steer the model toward a write (TD-171); documents in plain
  files (TD-172); with `t2`, the default, every document's text and each query go to T2's
  service, within T2, and add nothing measurable to the lab's memory (the smoke: 427 MB committed
  at the start, 435 MB while the 100-page PDF indexed); with `local`, about 0.97 GB committed in
  the lab's process (the probe). A search's time is T2's service's (about 0.3 s at the median,
  0.45 s at p95), so its p95 target is missed; the smoke's search turns heard first audio at 4.9
  to 7.5 s against try 1's 3.4 s target, led by the model's two requests at effort high and the
  speech-to-text, the search 0.5 to 1.0 s of it.
- **Evidence:** the probes of 2026-11-29 (`p013/dense_probe.py`, 2.1 ms at the median for 10,000
  chunks of 1,024 dimensions; `p013/t2_embed_probe.py`, 249 and 286 ms at the median and p95;
  `p013/local_embed/`, 5.7 and 6.2 ms, 11 of 12 questions at rank 1); BM25's recall@100 across
  languages 18.9 against bge-m3's 71.1 (kb/report3.md); K1 to K7, registered before any result,
  their runs in `var/runs/p013-k1-dev`, `p013-k1-held-out` and `p013-k7-carried`, checked by
  three agents (`p013/k1-recheck/`, `p013/t2-latency/`, `p013/refute/`); the smoke
  (`p013/smoke/`), the replay (`p013/replay/`), Docling's comparison (`p013/docling/`) and the
  headings' run (`p013/heads/`); plan 013's progress and decision logs; the tests under
  `tests/agent_lab/knowledge/`, `test_routes_documents.py`, `test_routes_groups.py`,
  `test_page_documents.py`, `test_page_groups.py` and `test_page_real_routes.py`.

## D-150 · A team's own agent as the call's brain: `VoiceAgent(brain=...)`, a LangGraph agent through `TeamAgent` or an async function for any other library; their words spoken as they stream, made speakable by rules only; new words while their agent works restart its run with the words joined; their answer's language, numbers and writes are the team's · 2026-12-01 · Accepted (the owner's approval of plan 014, 2026-12-01; written from the plan's design at the approval, completed by the lead at the merges; points 4 and 5 amended by D-152, points 3 and 6 by D-153)

- **Context:** the owner, 2026-11-30: "my team want to use the package to easily integrate there
  Langsmith/Langraph agents (maybe other libraries too) and use our package as a way to add the
  voice experience to theirs. The integration should be simple, easy, reliable and stable." A
  ranked study of eleven ways followed, with the owner's questions on interruptions, language and
  "hello?" during a run answered. Then, on 2026-12-01: "Lets start with W2 (restart), with W13 in
  mind if we want to improve the voice experience later. [...] Also I would like to ignore the
  priority of the yes rule, and the guard of no hallucinated number or even the language of their
  model since it's the Langchain/Langraph agent developer responsibility and we shouldn't get
  involved. Also due to time constraints, drop any time extensive evaluations with no real
  value."; approving plan 014: "I approve the plan, start implementing."
- **Decision** (plan 014, "The design"):
  1. `VoiceAgent.brain` (optional) takes the brain port (start a turn's run, cancel it, close it at
     the call's end) or an async function `(TeamTurn) -> AsyncIterator[str]`. A brain excludes
     `instructions` and `tools`; `VoiceAgent.talks` (instructions or a brain) picks the talker.
  2. `TeamAgent(graph, ...)`, an adapter exported from the package root, runs a team's
     `create_agent` agent or compiled `StateGraph` on a copy on our in-memory checkpointer, one
     thread per call, deleted at hang-up; their object, checkpointer and threads are never touched.
     A hosted agent (`RemoteGraph`) is refused at start.
  3. Their model's text is spoken as it streams, from the speaking steps of the root graph (`model`
     in `create_agent`), the text before a tool call included; never a tool call, a tool's result,
     a message a step returns, a `nostream` model or LangChain's own internal calls. Rules alone
     make it speakable (markdown, links, emoji, odd characters), and a clause with any Arabic letter
     is spoken in the call's Arabic voice, one in Latin letters only in English (D-139's one-way
     rule).
  4. New words while their agent works (the session's restart, unchanged) cancel its run. If no
     tool had finished in it, their thread goes back to the checkpoint before the run and the next
     run gets the turns' words joined; if one had, its result is kept, each open tool call is given
     a result, and only the new words are sent, so our restart never makes their agent run a tool
     twice. A fence drops every later write of a cancelled run.
  5. Their pauses (`interrupt()`): text is spoken and answered with the caller's words; any other
     pause goes through the team's `on_pause`, else a fixed line is said and the pause closed.
  6. Fixed waiting lines (2.5 s, then every 10 s, at most 3), the idle limit held while their agent
     works, the session's own replay of "say that again" said while the agent is silent, and no
     early start for a brain (plan 014's open question 3). Every change to a shared part applies
     only to an agent with a brain (GP-18).
  7. We add nothing to their text: no prompt, no yes rule, no number guard (rules A and B), no
     question limit, no translation. Their answer's language and register, its numbers, how a
     write is confirmed, and whether a tool is safe to run twice are the team's.
- **Amends:** D-050's order (this mode now, not after M7) and its write rule ("writes run only
  through a pause our yes rule releases"): for an agent with a brain, their agent confirms its own
  writes. Invariant 1 holds for the library's own talker and its `@action` writes; it does not reach
  the writes of a team's brain, which are theirs.
- **Set aside:** W13, our talker answering "hello?" and "how long?" while their run goes on (the
  later step the owner named); our talker as the middle-man; a rewriting model; hosted agents; their
  agent on its own event loop (a loop per call broke the async HTTP clients a team's model shares
  across calls in the checker's probe); a measurement suite (tests and the owner's try instead).
- **Evidence:** the ranked study and the six readers' reports of 2026-11-30 and 2026-12-01, and the
  three checkers' reports and LangGraph probes on 1.2.22 (the lead's scratch, `w2/`); plan 014.
- **Completed at plan 014's close (2026-12-03), from the owner's tries and rulings after the
  approval:** "hold on" said alone breaks the join like a stop, while their agent works and after
  it asked the caller something (that question is then closed; 2026-12-01, 2026-12-02); a listening
  sound never restarts their run; the working line is due 2.5 s after the caller's speech, never
  sooner than 1.5 s into their run, and only when their agent has given nothing; their model call's
  end says what is pending (`BrainText.ends`); `TeamTurn.language` and the run's config key
  `TeamAgent.LANGUAGE_KEY` (`t2v_language`) carry the turn's reply language, not the heard one; the
  library never adds a language line to their prompt (the owner, 2026-12-02: "I wouldn't advise
  it").

## D-151 · LangGraph is never a dependency of the library: `TeamAgent` loads the team's own LangGraph by literal names in `adapters/` and checks it is 1.2.16 or newer when it is made; our tests pin it in the root's `dev` group · 2026-12-01 · Accepted (the owner's answer to plan 014's open question 1, 2026-12-01)

- **Context:** plan 014 asked whether the library should gain an optional `langgraph` extra. The
  owner, 2026-12-01: "Dev group only, no extra (my recommendation). Teams install t2-agentic-voice
  exactly as today. TeamAgent uses whatever LangGraph the team already has. When the call starts,
  it checks that LangGraph is installed and at least 1.2.16. If not, it fails right away with one
  clear message, such as "TeamAgent needs langgraph 1.2.16 or newer; you have X". This also makes
  D-151 smaller: we no longer need to teach our dependency check about extras."
- **Decision:** the library's `[project]` dependencies and extras do not change, so D-018's
  answer 2 (one install) stands. `adapters/` alone loads LangGraph and langchain-core, inside its
  functions and by `importlib.import_module` with literal names, as D-086's ECAPA adapter loads
  torch; an `[[owners]]` row in `harness.toml` holds them there. `TeamAgent(...)` checks the
  installed version first and raises `ConfigurationError` with one clear line when LangGraph is
  missing or older than 1.2.16, at the app's start, before any call. The root's `dev` group pins
  the versions in the uv cache (langgraph 1.2.22, langchain-core 1.6.12, langchain 1.4.6) for the
  tests; the example team agent declares its own. ARCH-DEPS is unchanged.
- **Consequences:** a team's own LangGraph version is used, untested above what our tests pin; the
  version check names the floor, and the guide names the versions tested.

## D-152 · Writes after a restart: a cut resumed pause is closed, never answered again; a tool finished at any depth, or a write the team names (`TeamAgent(writes=...)`), keeps the thread; a team's own value for a pause a stop closes (`PauseVoice.after_stop`); the fallback line in the reply's language · 2026-12-03 · Accepted (the owner's approval of plan 015, 2026-12-03; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** a study of three team agents and 15 public agents (2026-12-02) found that our
  restart notices a finished tool only as a tool message at the root of their graph. A write run by
  a sub-agent, by node code, or after a resumed pause could run twice. A probe on LangGraph 1.2.22
  cut a run after a write inside a sub-agent: the pause was answered twice (`heard == ["yes", "yes
  and the report"]`) and the write ran twice. The owner's page "Voice for team agents: staying
  general" (2026-12-02) gave ten recommendations, the first on these writes. The owner, 2026-12-03,
  on drafting a plan from them: "Yes, draft it"; approving plan 015: "I Approve, lets start
  implementing, and I want to try and test every milestone or major thing to ensure the quality
  and that we are on the same track." On "hold on" said alone after their agent's question, the
  owner had chosen "Close it like a stop" (2026-12-02, plan 014).
- **Decision** (plan 015, "The design", gap 1 and gap 6):
  1. A resumed pause is never answered twice. When new words, a stop, a failure or the watchdog
     cut a run that had resumed a pause, the thread is kept and the pause closed: each open tool
     call gets plan 014's "Stopped" result. Then the new words go alone when a tool finished in
     the run or the ledger saw a write; otherwise the turns' words go joined (alone after a stop
     said alone). A graph with no `messages` gets `inputs` of the joined words. Their agent asks
     again if it still needs to.
  2. The ledger (`RunLedger`, `adapters/langgraph_ledger.py`) reads the run's stream at every
     depth: a tool message in any step's update, and a step or tool the team names in `writes`
     begun, called or finished. A cut or failed run that resumed no pause keeps the thread when a
     tool finished, the ledger saw a write, or a named write is still due at the root; the closing
     results then go with the new words alone. Otherwise W2's rollback with the words joined
     stands. `tasks` is streamed only when a team names `writes` or gives `on_progress`.
  3. `TeamAgent(writes=[...])` names the team's steps or tools that change the world, at any
     depth. A plain string, or an empty or non-string item, is a `ConfigurationError`.
  4. `PauseVoice.after_stop(words)`, optional. When a stop said alone, or the client's Stop, comes
     between their question and the caller's next words, the pause is resumed once with the
     team's value, built from those words on a worker thread. Without it, or when it raises, the
     pause is closed as today. The value is all their agent gets (open question 6, asked before
     Track A).
  5. The fixed line for a pause that cannot be said is in the reply's language (English, Saudi
     Arabic, MSA; the wordings for the owner to confirm, open question 10), and a team may give
     its own. It pays TD-175.
  6. The only text of ours that reaches their thread stays plan 014's "Stopped" tool result. It
     is now sent in more cases: every cut resumed approval and every named write.
- **Amends:** D-150 point 4: plan 014's fork-back of a cut resumed pause (its Block 3, 2026-12-01)
  is replaced, and "a tool had finished" now counts at any depth, with the writes the team names.
  D-150 point 5: a team's own value for a pause a stop closes, as an option (the 2026-12-02 ruling
  stays the default), and the fixed line per language.
- **Set aside:** a cut run left to finish muted when unsure, which conflicts with W2's cancel and
  cannot tell "unsure" (carried to W13's plan as an option); a scan of the checkpoints by our run's
  tag, which sees only what was saved before the fence closed, never that a step began.
- **Evidence:** the study (the lead's notes, `generalize-2026-12-02/`) and the probes on 1.2.22
  named in plan 015's design; Track A's tests (F1 to F9, R5, the nested pauses). TD-176 keeps the
  write that begins at the very moment of the cut.
- **As built** (plan 015's track A, merged 2026-12-03; open questions 5 and 6 answered as
  recommended):
  - The repair is `Repair` in `adapters/langgraph_repair.py`, out of `langgraph_call.py`.
  - The ledger skips an `updates` part LangGraph marks `__metadata__: {"cached": True}`: a resumed
    run replays that way a step that finished beside the pause in the run before, which would
    otherwise keep a cut resumed run as if its own tool had finished.
  - A step named in `writes` still due at the root (`Closing.due`) keeps the thread only when the
    thread moved past the cut run's start; a run cut before LangGraph saved anything rolls back
    and joins its words.
  - The team's `on_pause` is asked first about every pause, a text question included (the zoo's
    deepagents sub-agents); a text pause it gives no voice for is said as it is.
  - A stop is kept with the paused run until a new run begins, so words that cut the turn while
    `after_stop` or the stop's close works still come after the stop: they go through
    `after_stop`, or close the pause, never through the pause's `answer`.
  - A tool called in node code puts no message in the stream; `writes` names it by its node.
  - A write in node code, or in a sub-agent a node invokes on its own fresh messages (R2's
    analyst, R3's operator), leaves no record in the root thread, so no "Stopped" result reaches
    it and a live model may ask again (the review's note). A sub-agent run as a step that shares
    the thread (the zoo's swarm) is carried since the inner-writes fix, below.
- **As built, the inner-writes fix** (merged 2026-12-03, after the zoo's after picture for tracks
  A and B found a write that finished inside an inner agent lost from the kept thread):
  - The ledger records what a run finished below the root: `inner`, each tool result and each AI
    message that calls a tool, with its namespace; and `calls`, the tool calls each step was
    started for (from `tasks` parts).
  - `adapters/langgraph_inner.py` reads that record for `closing`. `STOPPED` lives there now, its
    text unchanged; `langgraph_threads` re-exports it.
  - Case A: a pending root step that shares their thread (langgraph-swarm). Its own AI calls and
    their results are carried into the kept thread with their ids, the deepest step first. An
    open call among them is closed with `STOPPED`. A text reply is never carried, since the
    caller never heard it.
  - A step shares the thread when its state holds any message id of the thread above it. Its
    messages come from its saved state; the ledger's record is the fallback only for a step whose
    node is a graph itself.
  - Case B: an open root call whose tool ran an agent (deepagents' `task`, R7). Its result is
    `STOPPED`, then a line `Finished inside it: <tool> returned "<text>"`. When the result cannot
    be placed on one call and several are open, the line begins "Finished inside one of the calls
    still open:".
  - Placement by call needs `tasks` parts, so only a team that gives `writes` or `on_progress`
    gets it. The lead keeps it so: `tasks` is not streamed for every team.
  - The result list: every result of a tool named in `writes` keeps its text, past the cap too;
    the newest other results fill the rest, up to 5 with their text in all, each cut to 300
    characters; every other finished tool is named without its text, once, with a count
    (`; also finished: read_file (2), ls`). A sub-agent that writes and then makes more calls
    (deepagents' `write_todos`, `read_file`) still has its write named in the line.
  - `closing` always reads the state with `subgraphs=True`. If that read fails, it logs
    `team_agent_inner_state_unread` with the error type and reads the root alone.
  - A run that resumes a pause starts its ledger with the paused run's record, so a write
    finished before the pause is still carried.
  - W2's rollback with the words joined holds after a carry: the calls a run's input carried
    from the run before are not counted as that run's own.
  - Evidence: the zoo (D-157). Live on gpt-oss-120b, the swarm and deepagents booked again 3 times
    of 3 on the thread as the library built it, and 0 of 3 with the inner booking carried. The
    tests are `test_langgraph_inner_writes.py`, `test_langgraph_inner_shapes.py` and
    `test_langgraph_facts_depth.py`.
- **As built, a graph whose input has no `messages`** (merged 2026-12-04, 99a63af4, after the
  zoo's after picture for all four tracks found the closing results lost on agents-from-scratch's
  email assistant and data-enrichment, both `StateGraph(State, input_schema=Input)`):
  - LangGraph's start writes only the input's keys and drops the rest with no error, so the
    closing results put in the input never reached their thread: a cut tool call stayed open,
    and the email assistant offered again the email it had sent.
  - `TeamAgent` reads the input schema once from the graph's builder (`closing_step`,
    `adapters/langgraph_threads.py`). When it lacks `messages`, the closing results, on every path
    of the repair (thread kept, a cut resumed pause, a closed pause, the rollback, the inner
    carry), are written into the thread before the run (`carry`, `aupdate_state`), once the
    team's `inputs` made the input, which then holds theirs alone. Every other graph keeps the
    input path as it was.
  - The step they are written as runs the least of their code: the first root step with no branch
    and no edge but to the end (the email assistant's router, which ends by `Command`); else the
    first with no branch (data-enrichment's `tools`), the steps its edges make due being
    discarded by the run's new input; else the first step. Never LangGraph's own pick, which can
    be its start (the same drop) or refuse after two steps ran together.
  - A roll back sends the turns' words alone, since the checkpoint before the run already holds
    the written results. A write that fails fails the run before it begins, logged by its type
    (`team_agent_closing_unwritten`), and the caller hears the error notice.
  - Left (the review's nits): when every root step branches, a route that reads the last
    message's `tool_calls` can raise on the written result, and each later turn repeats it; a
    join's mark and a deferred step's trigger outlive the new input. Neither zoo graph has these
    shapes. A graph whose input lacks `messages`, given without `inputs`, was not refused yet
    (plan 015's Block 6, below).
  - Evidence: `test_langgraph_input_schema.py` (13 tests on R9, `narrow_graph`; 12 failed on the
    base); the zoo's probes through `TeamAgent` on both graphs (the response model saw the
    caller's feedback; data-enrichment made 17 live research calls after a cut, none sent with a
    call left open); the zoo's after-fixes runs (`AFTER.md`, zoo 7d96d49).
  - Refused since plan 015's Block 6 (2026-12-06): `TeamAgent(...)` refuses, in one line, a graph
    whose state has `messages` and whose input schema positively lacks them (`closing_step`
    names a step) when the team gives no `inputs`: 'a graph whose input has no "messages" needs
    TeamAgent(..., inputs=...) to shape its input'. Our default input `{"messages": [...]}` would
    be dropped whole by LangGraph's start, so the caller's words never reached their agent. A
    schema that cannot be read is taken as before. `test_team_agent_narrow_input.py` (its refusal
    failed first on 42448374); no other test or the example built such a graph without `inputs`.

## D-153 · What is said, and long runs: three speak modes (`stream`, `steps`, `final`) with a default by the graph's shape; `final` says every reply; the `answer` hook; a model output that is wholly JSON is never said; any step's end keeps a run alive; still lines back off with no cap; `on_progress` puts the team's own words in our waiting slots · 2026-12-03 · Accepted (the owner's approval of plan 015, 2026-12-03; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** the study of 2026-12-02 found that a hand-built graph's internal JSON was said, its
  real replies lost, and long runs went silent after about 32 s and timed out at 90 s. The owner's
  page recommended a `steps` mode, `final` saying every reply of the run, `steps` by default for a
  graph with no `model` step and `stream` kept for `create_agent` (decision 2). The owner,
  2026-12-03: "Yes, draft it"; approving plan 015: "I Approve, lets start implementing [...]".
- **Decision** (plan 015, "The design", gaps 2 and 3):
  1. `TeamAgent(speak=None | "stream" | "steps" | "final")`. `stream` is plan 014's. `steps` says
     each reply a root step adds to `messages`, whole and in order: an AI message, an assistant
     dict or an ("ai", text) pair, with text, no tool call, not whole JSON, and an id new to the
     run. `final` says every new reply of the run at its end, oldest first. Each reply ends its
     clause.
  2. The default, decided once when `TeamAgent` is made: `answer` given, `final`; `speak_nodes`
     given, `stream`; a `model` node (`create_agent`), `stream` as today; a `messages` channel,
     `steps`; otherwise `stream`. A wrong combination is a `ConfigurationError`.
  3. `answer(values) -> str | None` is called once at the run's end, on a worker thread, and its
     text is said before a pause's question. It means `final`, and works on a graph with no
     `messages`.
  4. A model output that is wholly JSON (one code fence stripped, a dict or a list by
     `json.loads`) is never said, in any mode. In `stream`, a model call whose first character is
     "{", "[" or "`" is held to its end, then dropped if whole JSON, else said whole. The `answer`
     hook's text is not checked.
  5. A keep-alive (`BrainProgress`) comes from every `updates` part at any depth, every custom part
     that is not a say line, and each root step's start when `on_progress` is given. It restarts
     the silence timer and says nothing. `timeout_s` (90 s by default, unchanged) becomes the
     longest time with no event at all.
  6. Still lines back off: 10, 20, 40 s, then every 60 s while the run lives, with no cap.
     Anything of theirs said resets the gap to 10 s. The working line at 2.5 s is unchanged.
  7. `on_progress(event, turn) -> str | None`, with `TeamProgress(kind, name, data)`, runs on the
     call's loop as a quick lookup. Its words wait for our next waiting slot (the working line's
     or a still line's), the newest only, and are never said when they come.
- **Amends:** D-150 point 3: a graph with no `model` node says its replies by `steps`, not every
  root step's streamed text. D-150 point 6: the still lines every 10 s, at most 3, become the
  back-off with no cap, and any event of their run holds the idle limit, not only something said.
- **Set aside:** LangGraph's prebuilt `create_react_agent` shape defaulting to `stream` (open
  question 9, recommended no); a `{"answer": piece}` stream part and a `{"say": ..., "status":
  True}` form (`on_progress` covers status lines); keeping the thread up to a heard `steps` reply
  (open question 7; TD-179). Open questions 7 to 10 are asked before Track B.
- **Evidence:** the study's gaps 2 and 3; Track B's tests on the replicas R1 to R3, R10 and R11;
  the zoo's pictures (D-157).
- **As built** (plan 015's track B, merged 2026-12-03; open questions 7 to 10 answered as
  recommended, so `create_react_agent`'s shape, which has no `model` step, speaks `steps`):
  - The reply rule, `whole_json` and `replies()` are in `adapters/langgraph_replies.py`. A reply a
    step sums from its model's streamed pieces (an `AIMessageChunk`) and a mapping typed "ai" or
    "assistant" count as replies.
  - `answer` is read at every run's end, a pause's included. A team that keeps its answer in its
    state clears it in `inputs` (R1: `{"task": turn.words, "answer": None}`), so an earlier
    turn's answer is never said before a new question; the library never filters their answer
    (the lead's ruling at the merge, after the review found the repeat). Anything but text fails
    the run (`team_agent_answer_not_text`).
  - A status line from `on_progress` goes through a second `TeamSpeech` per reply, so it passes
    the speech rules and never cuts a clause of theirs still pending. It is said as an ordinary
    clause: a repeat request replays it, and the turn's first audio is timed from it (accepted at
    the merge; the guide says so). Kind "custom" covers custom parts at any depth, kind "step"
    root steps only.
  - The fixed line for a pause that cannot be said is `CANNOT_SAY_LINES` in
    `domain/brain_lines.py`, or the team's own `Language.progress["cannot_say"]` (D-152 point 5).
  - In the session (`voice/session/talker_play.py`), for an agent with a brain only: a clean reply
    that said nothing is silent (the owner's "Nothing", 2026-12-03), and a failure is always the
    `error` notice, after their first words too, never D-077's `cut_off`.
  - `agent/team_waits.py` (the waits and our slots) and `agent/function_brain.py` were split out of
    `agent/team_talker.py`.
  - Whole JSON held or dropped is never their first words, so the working line still comes (the
    before picture's Gemini quickstart heard none).
  - The functional API (R10, pinned): a model called in an `@task` is said once across a resume;
    one in the `@entrypoint`'s body runs again on the resume and is said again. The guide tells
    teams to call their models in tasks.
  - The `nostream` tag silences a model in `stream` only, as LangGraph's `messages` stream skips
    it. `steps` and `final` say every reply a step adds to `messages`, whatever its model's tag,
    so the guide tells teams to keep a router's or a grader's words out of `messages` (Block 6's
    review).

## D-154 · Per-call hooks: `on_start` seeds the call's thread and bounds every rollback, `on_end` runs once at hang-up, `inputs(turn, values)` and `on_pause(value, context)` read the thread; the hooks run on a worker thread; a fixed runtime `context` · 2026-12-03 · Accepted (the owner's approval of plan 015, 2026-12-03; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** the study of 2026-12-02 found no per-call setup or clean-up. Ole5's own app seeds
  each thread with the caller's identity and a greeting, Web_Agent keeps a context by thread id,
  and LangChain's ReAct template reads a runtime `context` that `TeamAgent` never passed. The
  owner's page recommended building `on_start` and `on_end`, since Ole5 needs a seed too
  (decision 3). The owner, 2026-12-03: "Yes, draft it"; approving plan 015 with its open question
  3 as recommended (`TeamAgent(context=...)` in Block 0): "I Approve, lets start implementing
  [...]".
- **Decision** (plan 015, "The design", gap 4; keyword arguments of `TeamAgent`, the session
  unchanged):
  1. `on_start(call, thread_id)` starts at `for_call` on a daemon worker thread, while our greeting
     plays; the first run awaits it. It returns None, a mapping of state values, or LangGraph's
     `StateUpdate(values, as_node)`, read by its shape (no import, D-151). Its write is the
     thread's first checkpoint, and every rollback goes back to it, never to an empty thread. If
     it raises, every run of the call raises it, so the caller hears the error notice; it is
     logged once by its type.
  2. `on_end(call, thread_id)` runs at hang-up, after our run is fenced and the thread deleted, on
     a worker thread, once per call, even when `on_start` failed.
  3. `inputs(turn, values)` gets a read-only copy of the thread's values after the repair. Every
     `inputs` runs on a worker thread, and an awaitable result is awaited. After a clean run the
     input is `turn.text`.
  4. `on_pause(value, context)` gets `PauseContext(language, caller, call_id, values)`.
  5. A hook of one parameter keeps working: `takes_two` reads its signature once, when
     `TeamAgent` is made.
  6. `TeamAgent(context=...)`: one fixed runtime context for every run, passed to `astream`.
- **Amends:** nothing ruled. D-150 point 2 stands (one thread a call, ours, deleted at hang-up);
  a team may now seed it. `inputs` moves off the event loop.
- **Set aside:** a per-turn `config(turn)` and a per-turn runtime `context`, until a team asks.
- **Evidence:** the study's gap 4; Track C's tests on the replicas R1, R3 and R12. TD-177 keeps
  `on_end` skipped when a call's setup fails after its talker was built.
- **As built** (plan 015's track C, merged 2026-12-03; all in `adapters/langgraph_hooks.py`):
  - `on_start` runs on its own daemon thread, `t2v-team-start`, with the context variables
    copied. It begins at `for_call`, so it runs while our greeting plays.
  - Its seed is written once, by a shielded task on the call's loop: a cancel of the waiting run
    leaves the write to finish. A mapping is written as LangGraph picks the step (`__start__` on
    an empty thread), so it runs their START branches; a graph whose START routes must give
    `StateUpdate(values, as_node=...)` (R3, Ole5's replica, gives `as_node="finalize"`). A value
    of another shape is a `TypeError`.
  - The awaitable an async `on_start` or `on_end` gives is awaited on the call's loop. When the
    brain is made on the call's loop, as the server makes it, the seeding task starts at once, so
    an async `on_start` also runs while the greeting plays (the review's should).
  - `on_end` waits for `on_start` to end, so the team's teardown never runs before its setup is
    done. A seed not written by the call's end never is; a seed write still in flight then has
    its thread deleted again.
  - Failures are logged by type only: `team_agent_on_start_failed` and `team_agent_on_end_failed`
    carry `error_type`. A failed seed of a call that never ran nor ended is marked seen, so
    asyncio never logs the team's error text (GP-19).
  - Every `inputs` runs on a worker thread. `values` is a fresh read of the thread taken after the
    repair, given as a read-only copy.
  - `takes_two` counts a defaulted second parameter as two (`def inputs(turn, values=None)` gets
    the values; Block 0's review), and the guide says so.
  - `context` reaches every run as `astream(context=...)` (Block 0). The zoo's react-agent, which
    reads `runtime.context.model`, failed every turn without it and runs with it (D-157).
  - A mapping seed is the graph's input: written as `__start__`, it keeps only the keys of the
    input schema and drops any other with no error; `StateUpdate(values, as_node=...)` keeps
    every key (Block 6's review, on langgraph 1.2.22). The guide says so.
  - `on_pause` is called as a plain function, on a worker thread: the coroutine an async one
    gives is never awaited, so it gives no voice, and `TeamAgent` does not refuse it. The guide
    says it must be plain (Block 6's review).

## D-155 · A brain's question answered by one word said over its end: under `two_step`, any go-on verdict of the caller's own words over the question is held and answered as the next turn, with no yes list and no setting; «استنى», «شوي» and «ثواني» are wait words of a call with a brain · 2026-12-03 · Accepted (the owner's approval of plan 015, 2026-12-03; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** the study of 2026-12-02 found that a one-word answer said over the end of their
  agent's question was dropped: «تمام», «طيب» and «اوكي» count as listening sounds, «ايه» as too
  short, «لا» as too few words, and D-116 is off by default and keeps yes words only. The owner's
  page recommended that one-word answers said over the end of their agent's question be kept and
  answered as the next turn, with no yes list, for team agents only, and that «استنى», «شوي» and
  «ثواني» join the wait words (decision 4). The owner had ruled the yes rule the team's
  (2026-12-01, D-150). The owner, 2026-12-03: "Yes, draft it"; approving plan 015: "I Approve,
  lets start implementing [...]".
- **Decision** (plan 015, "The design", gap 8):
  1. For an agent with a brain, under `two_step`, any go-on verdict of the caller's own words over
     their question is held: the reasons listening, short_output, too_few_words and model. Never
     our own echo, no words, or a failed transcript. No yes list and no word count.
  2. The rest of D-116 stands: the word is held until the reply ends and answered once the call is
     quiet, only when their last clause ends with "?" or "؟" (a text question or their
     `on_pause` line), the first word only, once a reply. It is answered as a normal turn: a user
     message after a text question, through their `answer` after a pause.
  3. No new setting (open question 14). The setting's description says that a brain's question
     keeps any words.
  4. A stop or wait word is never held. Said alone after their question it closes it, as the
     owner's "Close it like a stop" (2026-12-02), unless the team gives `PauseVoice.after_stop`
     (D-152).
  5. «استنى» (in the list's rule form «استني»), «شوي» and «ثواني» go in `BRAIN_WAIT`
     (`domain/words.py`), which `call_words` adds for a call with a brain only. Each stops their
     reply wherever it is said over it, and the caller's whole words still reach their agent.
     The presets' lists, and so our own agents, do not change. «استنى» enters the evaluation's
     allow list with the owner's dated words (open question 12).
  6. Agents without a brain keep D-116 exactly.
- **Amends:** D-116, widened for an agent with a brain: any words, not only yes words, with no
  setting. D-150 point 6 holds: the change reaches only a call with a brain. Open questions 11 to
  14 are asked before Track D; if the owner picks the library's list in open question 11, this
  entry also amends D-150 point 6 and rewords two Saudi fixed lines under plan 006's rule.
- **Set aside:** our yes lists for a brain's question (the yes rule is the team's, D-150).
- **Evidence:** the study's gap 8; Track D's tests (`test_brain_answer_over_question.py`, the
  replica R3; `test_brain_wait_words.py`).
- **As built** (plan 015's track D, merged 2026-12-03; open questions 11 to 14 answered as
  recommended):
  - Point 2's "the first word only", as built: in a brain's call, a later held word that is no
    listening sound takes back an earlier held word, and the one answered is that later word.
    «ايه» then «لا» answers «لا». A listening sound after a word keeps it: «ايه» then «تمام»
    answers «ايه». The review found the first-word rule handed their agent a yes the caller had
    taken back. Agents without a brain keep D-116 exactly.
  - `BRAIN_WAIT` also holds Whisper's spelling «استنا».
  - «استنى» is in the evaluation's allow list, dated 2026-12-03, on the owner's "Accept all four".
  - Left (the review's): an English question that ends in a quoted Arabic run is two clauses
    (D-156), so a word begun over its English part is not held as over the question (TD-180).

## D-156 · Speech rules for a team's text: in a brain's call a run of 5 or more digits is an ID only when cued, joined to letters or hyphens, or led by 0; bidi marks removed; a bare URL said as its site; a quoted Arabic run in an English clause said in the Arabic voice · 2026-12-03 · Accepted (the owner's approval of plan 015, 2026-12-03; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** the study of 2026-12-02 found team text that reads badly: every run of 5 or more
  digits read as an ID ("12000 units" said digit by digit), bidi marks in Arabic numbers, bare URLs
  dropped, and a quoted Arabic name inside an English sentence read by the English voice. The
  owner's page recommended that numbers of 5 or more digits be read as IDs only when cued or
  joined to letters or hyphens (decision 6). The owner, 2026-12-03: "Yes, draft it"; approving
  plan 015: "I Approve, lets start implementing [...]".
- **Decision** (plan 015, "The design", gap 9):
  1. `speak_digits` and `speak_text` gain `long_ids=True`, and `open_reply.speech_of` passes
     `long_ids=False` for an agent with a brain. A run of 5 or more digits is then an ID only when
     today's cues hold, a name cue comes first ("number", "no.", "#", "id", or «رقم» with its
     usual prefixes and suffixes, at most one word and a colon between), a Latin letter or a
     hyphen is joined to it, or it starts with 0. Otherwise it is a number. Our own talkers stay
     byte for byte.
  2. Bidi marks (U+200E, U+200F, U+061C, U+202A to U+202E, U+2066 to U+2069) are removed before
     every other rule.
  3. A bare URL is said as its host: lowercased, without the scheme, "www.", user, port, path and
     query.
  4. In an English clause, a quoted run with Arabic letters and no Latin becomes its own clause, in
     the Arabic voice, without its quote marks. A Latin name inside an Arabic sentence stays one
     Arabic clause (D-139's one way).
  5. These rules live in `markdown_speech.py` and `team_speech.py`, which serve only `TeamTalker`.
- **Amends:** D-150 point 3's rules for speakable text gain these, still rules alone. D-150 point
  7's "no number guard" stands: this is how digits are read, not a check of the number. The
  guide's "Your agent's numbers are said as written" is corrected in plan 015's Block 6.
- **Set aside:** a model that rewrites their text.
- **Evidence:** the study's gap 9; Track D's tests (`test_speaking_cued_ids.py`,
  `test_brain_numbers.py`, `test_team_speech.py`). TD-178 keeps a glued range read as two IDs and a
  bare, uncued long ID said as a number.
- **As built** (plan 015's track D, merged 2026-12-03):
  - The name cues: "number", "no." (with its full stop), "id" or «رقم» with its usual prefixes
    and suffixes, then at most one word, then an optional "is", "was", «هو» or «هي», then an
    optional colon: «رقم الطلب هو 20261202» is an ID. "#" may touch the run.
  - "ticket" directly before the run, with only a colon between, is a cue too: Ole5's "Ticket N
    was created." is read digit by digit, while "ticket price 12000" stays a price. «تذكرة» is
    not a cue, since a price often follows it.
  - A URL's host keeps only letters, digits, dots and hyphens, so an IPv6 literal or a URL with
    no host is dropped, as before. Its trailing marks are kept.
  - A quoted run is read between «» or double quotes only, since an apostrophe looks like a
    single quote. The English parts of a clause cut at a quoted Arabic run stay in the English
    voice, digits alone too ("Is it «إرسال», 5?").
- **As built, `<br>`** (merged 2026-12-04, 4f4f4300, after the zoo heard gpt-oss-120b's table
  cells said with their "<br>": the swarm's flight and hotel, ag-ui-subgraphs' lists):
  - "<br>", "<br/>" and "<br />", in any case, are a line break in a brain's text
    (`markdown_speech.py`), so each part of a cell is its own clause, and a list number after one
    is a list's marker. Any other "<", or tag, stays text ("a < b", "<b>").
  - As it streams, a "<" that may open one is held until the next piece tells it. Streamed and
    whole give the same clauses (the review's fuzz over the zoo's 73 recorded replies).
  - Left (the review's nits): a list number that begins a table's cell is still said ("Top
    Activities, 1."); "</br>" stays text; a `<br>` inside a link's brackets breaks the link.

## D-157 · The agent zoo: real public LangGraph agents run through `TeamAgent` in a uv project of its own outside our repository and lock, on demand and at fixed points of plan 015, never in `poe check` · 2026-12-03 · Accepted (the owner's word on downloads and installs and the approval of plan 015, 2026-12-03; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** the study of 2026-12-02 planned replicas of public designs, with no downloads (the
  owner's page, decision 9). The owner, 2026-12-03: "I can approve downloading public agents to
  save time and make sure it really works as intended instead of building them from scratch."
  and "I approve the package installs too, go ahead."; approving plan 015 with its open question
  2 as recommended (the zoo outside our repository, with its own git): "I Approve, lets start
  implementing [...]".
- **Decision** (plan 015, "The agent zoo"):
  1. A separate uv project in `team-agents/zoo/`, beside the repository, with its own git. It is
     never a member of our workspace or in our `uv.lock`, and `poe check` never runs it. It
     installs the approved packages and our library editable from a worktree, on its own
     LangGraph (1.2.25 when drafted); our pins (1.2.22, D-151) stay.
  2. The public clones are shallow and read only in `team-agents/public/` (MIT and Apache-2.0).
     Their code is imported by path, never installed into or changed.
  3. The zoo uses only the library's public API, as a team would.
  4. Offline runs use a fake model and stubs, with no network. Live runs swap their models for
     Groq's `openai/gpt-oss-120b`; the stubs stay, so no real search, mail or Google call is made.
     The Groq key comes through the library's own settings loader, from the main checkout's `.env`
     passed by its path; the zoo never opens or prints it.
  5. It writes only under its own `runs/`: never under `var/`, into a clone or into a team's copy.
  6. It runs on demand: the before picture (Block 1), each track's merge (the agents that show
     that track's gaps), and a live pass before the Ole5 try. One pass a picture, not a
     measurement; offline passes take the test lock, live ones the run lock.
  7. Its gap marks are checked in code from the call's record and their thread, with no judge
     model.
- **Amends:** WORKING-RULES.md's rule that nothing in a downloaded repository is run, for the zoo
  alone, on the owner's word: the clones' agent code runs, in the zoo's venv only, with no real
  key but Groq's and its write tools stubbed. Their agent-directed files, hooks, scripts and build
  files are still read as text only, and none of their code is copied into our repository.
- **Set aside:** the replicas R4, R6, R8, R9 and the baseline (real agents instead); the clones or
  their packages in our repository or lock; Web_Agent's own venv (open question 4, asked after the
  Ole5 try); inventory live (its team's demo sheet first).
- **Evidence:** plan 015's "The agent zoo"; its pictures, kept in plan 015's progress log.
- **As built** (plan 015's Block 1 and the merges, 2026-12-03 and 2026-12-04; the zoo's own git,
  0343e74 to 7d96d49):
  - It lives in `team-agents/zoo/`, beside the repository: `pyproject.toml` and `uv.lock` on
    langgraph 1.2.25, langchain 1.5.2, langchain-core 1.8.5, deepagents 0.7.44 and
    langgraph-swarm 0.1.0, Python 3.12, and the library installed editable from this plan's
    worktree. Its package `zoo/` holds the runner (`run.py`), the scripted fake model
    (`fakes.py`), the write and search stubs (`stubs.py`), the swap points (`swap.py`), the gap
    marks (`marks.py`) and one adapter per agent in `zoo/agents/`. Each agent runs in its own
    process with `python -B`.
  - It ran 13 agents: react-agent, agents-from-scratch, data-enrichment, langgraph-swarm, the
    Gemini quickstart, deepagents, five ag-ui agents, Ole5's main and inventory; offline on the
    fake model, stubs and the virtual clock, and live on gpt-oss-120b (reasoning effort low)
    where allowed. Not live: the Gemini quickstart (no Gemini key), inventory (never live);
    Web_Agent not at all (decision 3). Each agent's `before` variant is plan 014's
    `TeamAgent(...)`; its `after` variant adds the switch a team needs (react-agent `context=`;
    data-enrichment, ag-ui shared-state and tool UI `answer=`; Ole5 `on_start` and `inputs`;
    agents-from-scratch `after_stop`).
  - The pictures, each a page of what a caller hears and the gaps marked: `BEFORE.md` (Block 1,
    at plan 014's code; an independent re-run gave the same results, nothing written into a clone
    or a team's copy, no key), `AFTER-AB.md` (tracks A and B, at f5527e76), and `AFTER.md` (all
    four tracks at 4b648b31, then after the two fixes at 4f4f4300). The runs' records stay in
    `runs/<when>-<label>/`, outside the zoo's git.
  - What it found that the tests had not: the cases now in plan 015's criteria (a clean run told
    as a failure, a text pause that skipped `on_pause`, a tool's own model text said, JSON
    counted as first words, a failure after first words given the cut-off notice), the writes
    lost inside an inner agent (D-152's inner-writes fix), a graph whose input has no `messages`
    and a spoken `<br>` (D-152, D-156).
  - The serve mode, for the owner's calls: `uv run python -B -m zoo.serve <agent>` serves one
    agent with the dev page on 127.0.0.1:7866, live, on gpt-oss-120b. `--model` and `--effort`
    (2dd513d) pick another Groq model and its reasoning effort: data-enrichment's forced tool
    call fails on gpt-oss-120b at every effort, and ran on qwen/qwen3.8-27b at effort low 2 times
    of 2, so the owner's try serves it there. Their model is theirs (D-150).

## D-158 · While a team's agent works, our own talker answers the caller: `VoiceAgent(while_waiting="talker")`; their run is held by the call's talker, not by the reply; two tools, cancel and add; their answer said after our reply and never lost; the default stays W2's lines · 2026-12-08 · Accepted (the owner's approval of plan 016, 2026-12-08; written from the plan's design at the approval, completed by the lead at the merges)

- **Context:** under W2 (D-150), anything the caller says while a team's agent works cancels its
  run, and the run starts again with the words joined, so "hello?" during a 40-second browse
  costs that browse. D-150 set W13 aside as the later step; the owner, 2026-12-08: "We are done
  with W2, It is time to implement W13 (restart)"; approving plan 016: "Approve".
- **Decision** (plan 016, "The design"):
  1. One setting, `VoiceAgent.while_waiting`: `"lines"` (the default, W2 as it is) or `"talker"`.
     `"talker"` needs a brain and a chat model, else a `ConfigurationError` that names the field.
  2. In `"talker"` mode their run is a task the call's `TeamTalker` holds, outside the reply's
     cancel scope, as `action_job.py` holds a write. It is cancelled only by the cancel tool, the
     add tool (then restarted), a stop said alone or the client's Stop (open question 1), their
     silence past `timeout_s`, and the call's end.
  3. While a run is pending, each new turn goes to our waiting talker, a `ChatTalker` on the
     call's chat model with a short prompt of ours and two tools that take no arguments:
     `cancel_request` and `add_to_request` (W2's restart, the turn's own words joined). Their
     agent never sees the turns it answers. A note at the end of the turn's message says what is
     pending, for how long, and the team's last status line, never a step's name; "pending means
     I don't know yet".
  4. After our talker's words, the same reply reads their run: still lines, then their answer.
     Words of theirs that a reply did not play to their end, because the caller's speech kept or
     stopped them, are handed back by the session and said by the next reply, the cut clause
     again whole; once their run has ended and part of its answer was heard, the rest is dropped,
     as in W2.
  5. Nothing is lost to a cut of our talker's reply (plan 016's review): an addition once their
     run has ended starts the new run as the tool begins, the ended run's answer said and handed
     back before it; a turn our talker did not judge, its reply stopped before a tool began or
     its model failed, joins the next run as a cancelled run's turn does, so a correction said
     in two parts reaches their agent whole, until our talker answers a later turn with no tool.
- **Consequences:** a team's call keeps their run through "hello?" and "how long?"; our model
  speaks in their call, which W2 never did, bounded by its prompt, its two tools and X5's keep
  rule (0 invented facts, at most 1 wrong tool in 30 turns). TD-176's main case (a restart on any
  words) is gone in `"talker"` mode; a cancel or a correction still cuts a run with W2's fence
  (open question 3).
- **Set aside:** a reader opened on its own at a turn boundary (the answer follows our reply
  instead); the background-tools board for the library's own tools; a fixed list for "hello?"
  before the model; our talker answering from the call's history; LangGraph's step names on the
  board; the muted run, unless open question 3 says otherwise.
- **Evidence:** plan 016; the study of 2026-11-30 ("W13"); plan 014's and plan 015's W13 notes.

## D-159 · A second look at a pause Smart Turn called unfinished, by its words: the lists, then the call's chat model within 1 s, at 1.2 s of silence (`turns.second_look`, off by default) · 2026-12-09 · Accepted (the owner's "Yes at 1.2 s", 2026-12-09, approving plan 018's Fix 2; a library setting, off by default until the plan's keep rule, GP-18)

- **Context:** Smart Turn judges each pause once, from the sound alone. When it calls a pause
  unfinished, the turn ends only at the silence limit, 2.2 to 3.2 s after the caller stopped
  against about 0.95 s for other turns. The study of 2026-12-09 (630 live turns of every app
  from 2026-11-18 to 2026-12-09) found 52 (8.3%) ended so, mostly short set phrases (yes or no
  30%, thanks 25%, greetings 18%), and in all 52 the caller said nothing more. Lowering the
  threshold or the limit was turned down ("fix the issue instead of lowering the hard limit",
  2026-12-09): those verdicts are mostly confident (median p 0.13), and a lower limit cuts real
  mid-sentence pauses. Plan 018's Fix 1 (D-120's amendment) keeps the request sent at the
  detector's stop, so the pause's words are in hand.
- **Decision** (plan 018's Fix 2):
  - Two settings, `turns.second_look` (false) and `turns.second_look_ms` (1200, above 0). On,
    it needs `turns.early_at_stop`, whose request's words it reads: a load refuses it otherwise
    (one `ConfigurationError` naming `T2V_TURNS__SECOND_LOOK`). Like the early start, it acts
    only in a call with a talker, Smart Turn and a hold.
  - The look's time: 1.2 s after the speech detector's stop, the owner's choice, past every
    mid-sentence pause of the golden set (all resumed within 0.82 s). Its words are the kept
    request's answer, waited for when it is late (voice/stt_look.py, handed as the new
    `PauseWords` event, never as a `Transcribed`). Speech that starts again drops the look, and
    so do the turn's close and the call's end.
  - The verdict (voice/session/pause_ask.py): words that are text from silence (D-063's
    `from_silence`, with the call's filter settings; words with no letter always) end the turn,
    heard as nothing; then domain/pause_words.py's lists, English and Arabic, Saudi forms among
    them: complete (a question mark after a word that is no number, or a greeting, thanks, a
    yes or no or a goodbye said whole, hesitations, "please", "oh" and "well" allowed among
    them) ends the turn; open (trailing off, a comma, a hyphen, a hesitation, "and", "well",
    "oh", a preposition, an article, digits being read, a question mark after them or not, or a
    request to wait) keeps waiting. The lists are the fast path only (D-069, D-082: lists plus
    a model's judgement): what they leave goes to the call's chat model on the overlap's path
    (domain/pause_check.py: gpt-oss-120b at low effort, the end of the agent's last line and
    the caller's words as data, within 1 s on the call's clock), and only its `complete` ends
    the turn. Its `open`, a failure, a timeout, a failed request, no chat model: the silence
    limit stays the last resort, as before.
  - Never while a read-back awaits its answer (D-119's longer wait is the rule then), never for
    an overlap, never for a turn dropped or closed. The session asks with the new `EndPause`
    command, naming the pause by its stop's time; the Pipecat side ends the turn at once only
    while it is still at that pause with no speech since (`TurnSTTBridge.paused`, then
    turn_hold.py's `PauseEnd`, which ends it as the longer wait does), so new speech always
    wins. The turn's own transcript is then the kept request's, as after any silence close
    (Fix 1).
  - Each look is logged once (`second_look`: its way, `list`, `model`, `empty`, `kept` or
    `failed`, whether it asked to end the turn (`end_asked`), `look_ms`, `words_late_ms`,
    `model_ms`), the Pipecat side's answer as `second_look_end`, the words only at DEBUG under
    `logging.content` (dev only; docs/SECURITY.md, invariant 8), and a line in the recording
    when it is kept. An end asked for has its outcome in the recording too, once known
    (`second_look_end`, `ended`: the turn then closed at that pause, or not, the caller having
    gone on), so a refused end never reads as a close in the keep rule's count (the review of
    2026-12-09). The look at a request that failed is the `failed` way, never words: it keeps
    the wait, and the close then sends the turn's own request (D-120's amendment).
- **Consequences:** nothing changes with the setting off. On, a finished turn Smart Turn called
  unfinished ends at 1.2 s of silence instead of the limit (about 1.8 s sooner under the 3 s
  default when the lists decide), at the cost of a model request for words the lists leave. A
  mid-sentence pause longer than 1.2 s whose words read complete is cut: the plan's keep rule
  (at most 1 cut in about 20 second-look closes on the owner's recorded tries) decides before
  it is proposed for flight, Agent Lab or Web_Agent. Not built: Smart Turn judging the pause
  again from the sound alone (the study's third fix).
- **Evidence:** plan 018 (the study of late turn ends, its measurement registered before any
  result); the owner's words of 2026-12-09 quoted above and in the plan; the tests
  `tests/t2_agentic_voice/domain/test_pause_words.py`, `test_pause_check.py`,
  `tests/t2_agentic_voice/voice/session/test_pause_ask.py`, `tests/t2_agentic_voice/voice/
  test_stt_look.py`, `test_turn_hold_look.py`, `test_pipeline_look.py` and
  `tests/t2_agentic_voice/core/test_settings_second_look.py`.

## D-160 · Nearfield, a small near-voice model, as a noise switch on the speech detector's audio alone: the library's `nearfield` extra (v2.3.1 from its git tag), owned by `voice`, off by default; the level gate hears the audio before it · 2026-12-10 · Accepted (the owner's "Build the switch", 2026-12-10, on the agent's proposal); amended by D-161 (the whole call hears Nearfield's output, 2026-12-13)

- **Context:** in the owner's tries of 2026-12-10, a colleague 1 to 2 m away reached the
  microphone as loud as the owner, so the level gate let every phrase of theirs through.
  Replayed offline over those calls, Nearfield v2.3.1 (Ground State Foundry, Apache-2.0), a
  small recurrent network that keeps the voice nearest the microphone, took the colleague's
  phrases that reached the detector from 11 to 6 and kept all 23 of the owner's (plan 017's
  progress log). The owner: "Lets try the Nearfield first and if you can test it on our already
  recorded calls"; on the agent's proposal of a switch to try live: "Build the switch".
- **Decision:**
  1. `NoiseSettings.nearfield`, off by default, set for one call from the dev console's Noise
     panel or for every call of a server by `T2V_NOISE__NEARFIELD`. Under it,
     `voice/noise_near.py` runs Nearfield's `fast` model, with none of its own post-processing,
     on the speech detector's audio alone: the detector and its volume floor hear it filtered,
     48 ms late; speech-to-text, Smart Turn and the call's recording hear the audio as it came.
  2. The level gate hears each frame as it was before Nearfield, delayed alike: on the filtered
     audio it lost two of the caller's phrases in the replay.
  3. Nearfield comes only with the library's `nearfield` extra, pinned to v2.3.1's tag (commit
     `6cf7da4`; not on PyPI, so a team that adds the extra adds the same source line). `voice`
     owns it (`harness.toml`) and only `voice/noise_near.py` loads it, by its literal name. The
     workspace's `dev` group installs the extra, so the tests and the dev console have it. At a
     rate other than 16 kHz, or on a server without the extra, a call logs
     `noise_nearfield_skipped` and runs without it; its `noise_summary` says whether it ran.
  4. `poe noise-replay` gains the arms `nearfield` and `gate+nearfield`.
- **Consequences:** a call with the switch on spends about a fifth of a core more, makes the
  model at its first audio (about 50 ms, on the detector's own thread), and hears speech start
  and stop 48 ms later. The extra adds one package of about 5 MB and no other dependency.
  Nearfield keeps the nearest voice, so a device handed to someone farther from the microphone
  may be turned down: the owner's tries judge it (their ruling on a handed-over device, plan
  017's owner's decisions). With the gate on too, the gate's caller part refused one quiet
  phrase of the caller's in the replay that Nearfield alone kept, and took no more of the
  colleague's: Nearfield is tried with the gate off first.
- **Set aside:** Nearfield's `best` model (80 ms; one more of the colleague's phrases got
  through in the replay); its own post-processing (its levelling raised what was left of the
  colleague's voice); Nearfield on what speech-to-text hears; a copy of its runtime in the
  library.
- **Evidence:** plan 017's progress log (2026-12-10).

## D-161 · Under the Nearfield switch, the whole call hears Nearfield's output: one Nearfield a call, in a step after the caller's tap, for the speech detector, speech-to-text and Smart Turn; the detector's volume floor and the gate hear the audio as it came; the gate does not decide while Nearfield runs; nothing holds a turn on the audio as it came · 2026-12-13 · Accepted (the owner's "Yes, build it", 2026-12-13, on the agent's proposal; their "Filtered only seems better" settled the mix)

- **Context:** in the owner's live Nearfield call and four tries replayed (plan 017's progress
  log, 2026-12-13), Nearfield on the detector's audio alone kept every phrase of the owner's and
  started no turn on the colleague's alone, but the colleague's words in the background of the
  owner's own turns still reached the agent through speech-to-text, which heard the audio as it
  came, and it answered them («عدم فتح التطبيق» → «ما أقدر أساعدك بفتح التطبيق»). The owner:
  "why not send the filtered sound to the STT model and not the raw one?". Two fixes had been
  tried as scratch patches: Pipecat's volume floor read before the filter (a start about 0.14 s
  sooner) and a second Silero on the audio as it came holding an open turn. The owner on the
  hold: "it risk turns never ending in noisy environments"; replayed, it held a turn 1 s or more
  on other talk under the owner in 9 of 23 clips (2 without it), and the owner's ear showed the
  turn endings it won back were the colleague's voice. Nearfield's output alone and with the
  audio as it came mixed back at -20 dB were played to the owner with their transcripts:
  "Filtered only seems better after my inspection."
- **Decision:**
  1. `voice/noise_near.py`'s `NearTap` is the call's one Nearfield. `voice/noise.py`'s
     `NearfieldStep`, after the caller's tap (and after the cleaner's step under `cleaner =
     "all"`), feeds it each mono 16 kHz piece on a thread of its own and puts its output in the
     piece's place, 48 ms late: the speech detector, speech-to-text and Smart Turn all hear it.
     The call's recording keeps the audio as it came (the tap is before).
  2. The detector (`RoomDetector`) takes the audio as it came, as late, from the tap: Pipecat's
     volume floor and the gate hear it, since the filter lowers the caller's own level too.
  3. While Nearfield runs the gate does not decide (over the tries it refused quiet phrases of
     the owner's that Nearfield kept, and took none of the colleague's that Nearfield let by); it
     still hears every frame for the call's `noise_summary`.
  4. Nothing holds a turn open on the audio as it came, and nothing of it is mixed back into
     what the call hears.
  5. `poe noise-replay` feeds each Nearfield arm's pieces through a fresh tap first, as a call
     does; over the four tries its stretches equal the scratch replay's to the millisecond.
- **Consequences:** a call under the switch still runs one model (a fifth to half of a core on
  the owner's laptop, as busy as it is); speech-to-text and Smart Turn now hear 48 ms later too, as the detector does. Words of the
  caller's that the filter turns into others go to the model as heard (in the tries, about as
  many of the owner's phrases came out better as worse; the owner judged by ear). A quieter
  voice at the device is turned down for speech-to-text as well as the detector (the owner's
  ruling on a handed-over device stands to be judged in their tries).
- **Set aside:** the hold on the audio as it came, bounded or not, and hysteresis on Nearfield's
  confidence (neither won back a turn ending that was the owner's); the audio as it came mixed
  back at -20 dB (the owner preferred the output alone) or -12 dB (it let the colleague back);
  Nearfield's `best` model again (no ending won back, one more colleague phrase through); a
  second model for speech-to-text.
- **Evidence:** plan 017's progress log (2026-12-13); the session's notes
  (`stt-and-turn-ends-2026-12-13.md`).
- **Amended (2026-12-13, after the owner's final calls):** in every call of the owner's under the
  switch the replies came later and later ("a huge delay ... unbearable"): heard 3 s after the
  owner stopped at the first turn, 20 s by the fifth, and their audio reached the detector 1.7 s
  late, then 17.5 s. The step waited on its thread for every 20 ms piece, and on the call's busy
  loop each such round trip took longer than 20 ms, so the audio queued before it and the wait
  only grew; the replay feeds the model directly and never showed it. Now the step hands each
  piece to its thread without waiting and lets the frames go in their order from one sender;
  the pieces that come while the model is being made go on as they came; a piece that waits on
  Nearfield more than 0.3 s (`NEARFIELD_LATE_S`) stops it for the rest of the call
  (`noise_nearfield_stopped`, and the public event `NearfieldStopped`, which the test console
  flags in red, as the owner asked: "make a visible flag on the console when
  noise_nearfield_stopped so I can tell during the call"), the call going on as it would
  without; and the step logs, at the call's end, the longest any piece waited
  (`noise_nearfield_waited`). The tap keeps, for each
  piece let go, filtered or not, the audio the detector pairs with it. The owner's call replayed
  through the server so: the longest wait 141 ms, the detector 0.2 to 0.35 s behind the audio as
  without Nearfield, the replies heard 1.5 to 2.8 s after the speech ended.
- **Amended (2026-12-14, Nearfield catches up):** in the owner's next calls Nearfield worked well
  while it ran but stopped "more often than we desire" (two of five calls, waits of 302 and
  303 ms, 3.5 s and 47 s in; the other calls' longest 10, 20 and 237 ms), and the owner asked
  for a fix that holds on servers whose specs no one knows. The stops were single pauses, not
  a model too slow: idle, the replayed call's longest wait was 16 ms; with six of the laptop's
  eight threads busy, 170 ms; with all eight, the waits grew to 5 s (a server that cannot keep
  up); and a gen-2 garbage collection under load paused the whole process for 258 ms. Making
  the model cheaper could not remove a pause (the Python around its run is 6% of its cost; more
  of its own threads cost more CPU). So the one-way stop became a catch-up: a piece that has
  waited for Nearfield's thread more than 0.2 s when its turn comes (`NEARFIELD_BEHIND_S`)
  passes as it came, as late as the model's output, and so does every piece after it until one
  has waited less than 0.1 s (`NEARFIELD_ON_TIME_S`), where the model starts again afresh, the
  48 ms of audio as it came bridging its delay, so the stream has no gap and no repeat
  (`noise_nearfield_caught_up`). The wait is measured on the thread, so a pause of the call's
  loop alone (not Nearfield's doing) does not count against it, and each number is in seconds
  of the caller's audio, so the rule holds on a faster or slower server. `noise_nearfield_waited`
  gives both waits (`longest_ms` to be let go, `queued_ms` for the thread), the catch-ups and
  the audio they passed, and the pauses below.
- **Amended (2026-12-14, Nearfield pauses and comes back):** the first version stopped Nearfield
  for the rest of the call at its third catch-up within a minute, and on Agent Lab it stopped
  in every one of the owner's calls ("it failed every time in a short time too. I think because
  the machine is busy"): another session's full test run with coverage on all cores was running,
  Smart Turn took 469 ms where it takes 50 to 150, and three catch-ups came within half a
  second, 1 to 22 s in. Replayed through Agent Lab under that kind of load: idle, the longest
  wait 23 ms; under the test suite on five workers, 31 ms; with coverage on every core and six
  spinners on top, Nearfield fell behind again and again in the call's first seconds (its
  greeting, its connections), then kept up. Raising the priority of Nearfield's thread, or of
  the whole server, only delayed the stop (15 s, 32 s): it helps against other programs, not a
  server busy with its own calls, so it was left out. Now Nearfield never stops for falling
  behind: when more than 2 s of the last 10 s of the caller's audio had to pass unfiltered
  (`NEARFIELD_GIVE_UP_S`, `NEARFIELD_GIVE_UP_WINDOW_S`), it pauses, the audio passing as it came
  (as late, the model not run, which frees the server), and tries again afresh after 10 s of the
  caller's audio (`NEARFIELD_PAUSE_S`), each later pause in the call twice as long as the one
  before, at most 160 s (`NEARFIELD_PAUSE_MAX_S`). The pause is the event `NearfieldStopped`
  with `back_in_s`, logged as `noise_nearfield_stopped`; its end is the new event
  `NearfieldResumed` (`paused_ms`), logged as `noise_nearfield_resumed`. The test console and
  Agent Lab show the pause in red, with when it tries again, and in amber once Nearfield is back.
  Only a model that cannot be made stops it for the call (`back_in_s` none).
- **Amended (2026-12-14, Nearfield on by default, on a measurement):** the owner asked for the
  best settings as every page's default, found by the agent's own measurement, not taken from
  their tries ("Do not assume the best settings, find them yourself"). The measurement: 48 of the
  golden set's takes with known words (24 on the laptop's microphone, 12 wired, 12 bluetooth;
  Saudi, MSA, English, mixed), each mid-call (another take of the caller first, then 3 s of the
  interference alone, then the take, then 2 s alone) under five conditions: a quiet room; a far
  voice (the agent's recorded clauses, another voice, given a room's echo, more echo than direct
  sound as at about 2 m) 6 dB below the caller and as loud as the caller; a babble of four far
  voices 5 dB below; steady pink noise 5 dB below. Each server setting replayed offline: the
  speech detector through the library's noise replay, and the words through Scribe v3 (the
  pages' default) on what each setting gives speech-to-text, the raw sent twice for Scribe's
  own variation. Word error rate, raw / Nearfield / the cleaner on all audio / both: quiet 7.5 /
  9.0 / 7.8 / 8.1 (Nearfield worse on 8 takes, better on 3, p = 0.23; its character error rate
  4.6 against 4.5; the raw sent again 7.8); far voice 6 dB below 58.7 / 26.0 / 72.8 / 30.6; as
  loud 127.5 / 39.6 / 149.4 / 46.5 (better on 39 takes, worse on 3); babble 61.6 / 46.5 / 71.7 /
  54.0; steady noise 42.2 / 44.5 / 49.7 / 61.3. The detector: with no filter, the far voice
  started 55 to 64 false turns over the 48 takes and opened the caller's turn before they spoke
  in 27 to 38 of them, the babble held turns open a median 8.3 s; the gate, the cleaner and the
  strict detector left that about as it was; with Nearfield, none, every take's own start found,
  40 to 60 ms later than in the quiet room (median), and the gate, the cleaner or the strict
  detector on top gave nothing more (the strict detector 60 ms later still). So the default is
  Nearfield on, every other switch off (`NoiseSettings.nearfield` defaults to true; the test
  console's panel starts with it on, its stored choice's key renewed so a choice stored before
  starts from the new defaults). Two limits: Nearfield lets a far voice through before the
  caller has spoken at all (at a call's start, the only voice is the nearest; mid-call it removed
  the far voice alone from 66 dB to silence), and a busy server's catch-ups cost words: replayed
  with a catch-up of 120 ms each second (as in the owner's Agent Lab calls on the busy laptop,
  105 to 123 of them a call), the quiet room's word error rate rose from 7.5 to 17.3 (worse on
  18 takes, p = 0.001), the owner's "the STT is a bit worse". The browser's own processing was
  not measured (it needs a real microphone; the takes were recorded with it on, the pages'
  default), so it stays as it was. The tests' shared settings turn Nearfield off, since their
  caller is a synthetic tone, which Nearfield removes.
- **Amended (2026-12-15, what starved Nearfield):** the owner's call on an idle laptop still paused
  Nearfield twice (10.7 s in, as their first turn ended; 42.2 s in, after a flight search). The
  load of other programs, blamed until now, was not the cause. Python runs one thread's code at a
  time, and Nearfield's thread asks for its turn again many times for every 20 ms of audio,
  waiting each time up to Python's switch interval (5 ms; Windows rounds it up to its clock's
  tick, about 15 ms): beside a single thread busy with Python, on an idle laptop, it took 373% of
  real time, against 22% alone. So any busy moment of the server itself starved it; a laptop on
  battery, or otherwise slowed (2.5 to 3 times slower in Windows' efficiency mode), reached that
  sooner: the owner's two calls of 2026-12-14 with 105 and 123 catch-ups ran on battery. Two
  changes. The runtime sets Python's switch interval to 0.5 ms while it runs
  (`SWITCH_INTERVAL_S`, api/runtime_start.py; put back at its close, a shorter one kept), which
  brings the 373% to 24% (1 ms is no better than 5 on Windows). And the audio waiting for Nearfield is
  filtered in one run of the model, about five times as fast as it is spoken, its output the same
  to the sample as piece by piece, in place of passing unfiltered with the model started afresh;
  only audio that waited more than 0.5 s (`NEARFIELD_BEHIND_S`, 0.2 before) still passes so.
  Measured in turns of 12 s, two rounds, a thread busy 2 s of every 4: batching alone came up to
  2.4 s late (58% of the audio over 0.5 s); Nearfield in a process of its own, up to 0.6 s; both
  changes, up to 0.47 s, and 0.25 s on the slowed laptop, none over 0.5 s, for 0.37 of a core
  against 0.32 when nothing is busy. In real 60 s calls on Agent Lab, a thread busy 2 s of every 8:
  24 catch-ups and 6.7 s unfiltered before, none after (longest wait 42 ms); on the laptop slowed
  as well, none after (longest 495 ms, so close to the limit). A process of its own was left out: no better, and more to
  run. The cost: two threads busy with Python at once slow each other down (to about a quarter
  between them on Windows).

## D-163 · An app's worker told to the talker by a note: `VoiceAgent(board=...)`, a function read afresh for every turn, at the end of the turn's message, within 0.3 s; its numbers may be said, but it backs no claim that an action was done; an agent with a board also has a stop said in silence, and a short answer said over its question, answered · 2026-12-16 · Accepted (the owner's "Yes, start it", 2026-12-16, on the proposal of plan 020; written from what was built, at the merge)

- **Context:** T2's Web Agent browses for minutes while its voice is mostly silent, and the owner
  asked for its voice and chat to be redone "using our package from scratch". A talker that learns
  of the job by a tool, or from its own earlier words, speaks of it as it was. The study read and
  ran today's code against such a call: the most urgent word in it, "stop" said while no one
  speaks, reached no one; a price told from anything but a tool's result was blocked; and one word
  said over the end of the talker's question was taken for a listening sound.
- **Decision** (domain/board.py, agent/board_reader.py):
  1. `VoiceAgent.board` is a function, plain or async, from a `BoardContext` (the caller, the call,
     the turn's language, its words, whether the app started it) to the note's text, or None. It
     needs `instructions`, and is refused with `brain=`, whose agent knows its own work.
  2. It is read once for each turn, before the first model request, with 0.3 s on the call's clock.
     Late, failing or not text, the turn goes on without it, logged by its kind alone.
  3. The note has no square bracket or control character left in it, and at most 2,000 characters.
     It ends the turn's own message, so it is never in the history, and the prompt of an agent with
     a board, alone, gets three rules on reading one (`BOARD_RULES`).
  4. Its numbers are evidence for the output guard's rule B, from that turn on. Rule A is as it was:
     a claim that an action was done still needs the call's record (docs/SECURITY.md, invariant 2).
  5. Under `two_step`, for an agent with a board: a stop or wait request said alone while no reply
     plays is the talker's, as any turn; D-155's rule on a short answer over a question holds; and
     the idle limit starts again when a reply that sounded ends.
- **Consequences:** the talker speaks of the job as it stands now, with no tool call. An agent with
  no board is sent, and emits, what it did before, byte for byte
  (`tests/t2_agentic_voice/test_no_board_baseline.py`). A result worded as the agent's own doing ("I
  have booked your table") after a button's approval is held back by rule A, and said in other words
  only under `guard.retry_claims`; the guide says how to word the note and the prompt.
- **Set aside:** the note as evidence of a claim: it is the app's word, but a note that a job is
  under way would then let the model say it is done, and the guard could not tell the two apart. To
  be looked at again if the owner's tries lose replies to it. A status tool in the note's place (one
  more model request a turn); the note kept in the history (the model reads old states as news).
- **Evidence:** plan 020 and its two critiques; `tests/worker_desk_example/test_whole_call.py`, the
  example over the real session, talker, tools and guard. No live call yet.
- **Amended at plan 020's review** (2026-12-16): the notes the model reads of a claim held back say,
  for an agent with a board, that the note's result is true and how to word it ("the table is
  booked", «الطاولة محجوزة»), where they said "nothing is done until a result says so": that was
  untrue here, and the passive («تم حجز الطاولة») is how a result is usually written. Rule A itself
  is as it was. And `whole_command` joins the `languages` facade: a stop said over a reply is still
  the voice's alone, so an app whose worker should pause too reads it as the session does.
- **Amended after the first live call** (2026-12-16; point 5's short answers): "Would you like the
  weather now, or after? The booking still waits for your yes.", then "After it." 0.2 s past the end,
  reached no one: D-155's rule takes words over the question that ends a reply, and this talker says
  the job's news after its question. For an agent with a board, a short answer begun once any
  question of the reply could be heard is answered, and so is any word begun once the voice was done
  (its 0.3 s tail), but a listening sound: there is no voice to go on. An agent with a brain keeps
  D-155 as it is. A model also recites what a note holds: the guide says to keep progress behind a
  tool, and the note for what is open and what is news.

## D-164 · Turns an app starts: `VoiceRuntime.live_call(call_id)` gives a `LiveCall` that has the talker speak up at a free moment (`speak_up`), answers words typed on the page (`typed`), and puts away a read-back that a button settled (`withdraw`); each says how its turn ended · 2026-12-16 · Accepted (the owner's "Yes, start it", 2026-12-16, on the proposal of plan 020; written from what was built, at the merge)

- **Context:** until now only the caller began a turn. A worker that needs an answer, or is done,
  has to be able to make the talker speak; a person at a page types a link or an email in the middle
  of a call; and a step approved by a button left the voice waiting for a spoken yes. A reply that
  belongs to no turn was tried against the session: it spoke over the caller and stood beside the
  reply to them. D-158 set aside "a reader opened on its own at a turn boundary"; this is that
  boundary, for an app that asks for it.
- **Decision** (voice/session/app_turns.py):
  1. Every such turn takes its number from the speech-to-text bridge, as the caller's do, at the
     moment it begins, and is refused while a turn of theirs is open. From then on it is a turn as
     any other: its stops, its kept replies, its history, its report.
  2. `speak_up()` carries no text: the talker reads the board as it begins. It waits until every
     word of the caller's was heard and answered, no reply is in progress, no read-back waits, and,
     unless `urgent`, 5 s have passed since a reply of ours that ended in a question. Asked again
     while one waits, it joins that one. A caller who speaks before its first sound drops it.
  3. On such a turn no one asked for anything, so the talker is offered the agent's actions, which
     ask the caller, and only the tools that say they change nothing (`Tool.read_only`, new, False
     unless said; any other is refused unrun). With nothing to tell it is silent, never an error.
  4. It is answered in the language the call is held in now; in a call whose language never moves,
     in the caller's last plain one.
  5. `typed(text)` is the caller's turn in writing: captioned, answered aloud, and it stops a reply
     as new words do. It never confirms an action: while a read-back waits, it withdraws it as a
     correction before the yes rule could see it (docs/SECURITY.md, invariant 1).
  6. `withdraw()` ends the wait for a yes with nothing said and nothing recorded as a decline.
  7. The first two return an `AppTurnEnd`: `said`, `silent`, `cut`, `dropped` or `failed`, with the
     share of the reply the caller heard. An app counts its news as told by that, never by a reply
     having been written. A call that has ended answers `dropped`, or False.
  8. The public event `AppTurnBegan` names the turn's source, and its record in the report carries
     it (`TurnRecord.source`); events and reports with no such turn keep their old JSON.
- **Consequences:** an app's news is told once, by itself, and told again when it was not heard.
  Nothing here is particular to a web agent. `TextCall` has the same three, and `call.live`, which
  the app's own code is given in a `LiveCall`'s place.
- **Set aside:** text given with `speak_up` (it would be old by the time it is said); typed words
  as a yes (a page has its button); the same talker in writing with no call open.
- **Evidence:** plan 020; `tests/t2_agentic_voice/voice/session/test_app_turns.py`,
  `test_app_turns_end.py`, `test_typed_turns.py` and `test_withdraw.py`;
  `tests/worker_desk_example/test_whole_call.py`. No live call yet; the 5 s are the agent's value,
  for the owner's ear.
- **Amended at plan 020's review** (2026-12-16): `failed` does not mean untold: the news may have been
  heard before the model dropped or a later sentence was held back, so an app goes by `played`,
  which now counts a sentence the guard held back as not heard. And typed words no longer stop a
  confirmed action's outcome that has not sounded yet (point 5): it is said, then they are
  answered, as after spoken words.

## D-166 · A tool may end the reply with its own words: `ToolResult.say`, spoken through the output guard, with no second model request · 2026-12-16 · Proposed (built in plan 020; the owner rules at its try)

- **Context:** a tool that passes an order on has nothing to find out, yet the reply took two model
  requests: one for the call, one for "Sure, only Lenovo then". With a real model the second one cost
  about 0.6 s of silence and was where it went wrong: it asked a question of its own after the
  order, or repeated the one the worker was about to ask.
- **Decision** (actions/tools.py, agent/turn.py, agent/tool_calls.py's `ending`):
  1. `ToolResult.say` holds words that end the reply, often an argument the model wrote in the call.
  2. When every call of a request succeeded and each result has some, they are spoken, the same line
     once, clause by clause through the gate the model's own words pass (both rules of the output
     guard, the question limit, plain speech), and no request follows.
  3. Words the request itself said stand alone: nothing is said twice. With a failed result, or one
     with no words, the model is asked as before, but the library's `switch_language` beside such a
     tool needs none. Words held back by the guard are asked for again with no tool offered, since
     the tool's work is done.
- **Consequences:** a tool that does not set it changes nothing. The words are spoken when the call is
  whole, not as they stream, so it suits a line or two.
- **Set aside:** forcing a tool call in the request (`tool_choice`): not needed, the prompt and the
  note suffice, and a forced call leaves a model no way to speak after a result.
- **Evidence:** plan 020's log: the same 85 lines, the first words at 0.9 to 1.0 s (median) where it
  was 1.5 to 1.6 s, and 82 right where it was 77; `tests/t2_agentic_voice/agent/test_tool_ends_reply.py`.
