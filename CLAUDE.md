# T2 Agentic Voice — agent map

T2 Agentic Voice is a Python library that T2's teams install for speech-first voice agents
(turn-taking, interruptions, answers, actions only on a clear yes, in Saudi Arabic, MSA and
English). Three apps are built here on its public API (D-013): the **Ole5 Voice Agent**; the
**flight-booking agent**, the main one shown, Ole5 the check that a change is general (D-101); and
**Agent Lab** (D-142). The owner's description is in [DESCRIPTION.md](docs/project/DESCRIPTION.md).
Stack: Python 3.12 · a uv workspace · pydantic; the product libraries (Pipecat, FastAPI, Groq,
Phoenix) are in [decisions.md](docs/design/decisions.md) (D-002); Groq is the default (D-100).

This file is a **map, not a manual**. Open the linked doc when your task touches that area.

## How we work

- **Humans steer, agents execute.** The owner sets goals and acceptance criteria; the agent
  writes all code, tests, docs, and tooling. See [PRINCIPLES](docs/harness/PRINCIPLES.md).
- **Propose before design changes.** On a design or architecture question, answer with a
  proposal and edit nothing until the owner approves. See [WORKING-RULES](WORKING-RULES.md).
- **The repository is the system of record.** A decision or lesson that matters goes into the
  repo (doc, test, or check), not only into chat.
- **Depth-first.** Non-trivial work runs from an execution plan and lands as small, verified
  blocks. See [plans](docs/plans/README.md).
- **When you struggle, fix the environment.** Ask "what capability is missing?" and add a test,
  check, tool, or doc, instead of adding more prose here.

## Commands

Run everything as `uv run poe <task>` (`uv run poe` lists tasks). Every task that makes a run
refuses the main checkout: `eval`, `eot`, `overlap`, `eval-timing`, `eval-languages`, `eval-flights`, `smoke-flights`, `lab-check`, `lab-knowledge`, runs K0, K, S, A, U, T.

| Task | Purpose |
| --- | --- |
| `check` | Full gate: lint, types, arch, docs, test. **Must pass before a task is done.** |
| `fmt` · `lint` · `types` · `arch` · `docs` · `test` | Auto-format and apply safe lint fixes (run it first when `lint` fails) · the individual gates (`arch` and `docs` print a FIX line for every violation). |
| `gc` · `quality` | Say whether a garbage-collection round is due, then list its candidates · grade each layer, each app and `scripts/` after `check`; neither is a gate. |
| `golden` · `record` | Validate the golden set and freeze its expected answers · record and review its takes (a page on 127.0.0.1). |
| `eval` · `eval-compare` · `eval-history` | Run an answerer over the golden set · compare two runs (sign test by item) · render the run history. |
| `eot` · `overlap` · `eval-timing` · `eval-languages` · `noise-replay` | Where the turns end on the golden set, offline (`--second-look`, plan 018's second look on the dev set and recorded calls, spends) · its overlap clips replayed over a reply (`pipeline` spends) · the time of each step of an echo call (spends) · each turn's language from a classifier, run H's H1, offline, or from a speech-to-text provider's own language, which spends (`--read` gives condition 4; `--scribe-arm` runs Scribe's language arms, D-115) · a recorded call's caller track (its folder, or a 16 kHz mono WAV) through the speech detector under each server-side noise arm, each arm's speech starts and seconds (`--noise-until S` those before S, `--segments` each stretch; plan 017), offline, writing nothing. |
| `knowledge-depth` · `eval-talker` · `eval-talker-compare` · `eval-talker-keep` · `judge-check` · `eval-scenarios` · `eval-actions` · `uncertain` · `first-audio` · `first-audio-listen` · `eval-flights` · `smoke-flights` · `flight` · `lab` · `lab-mcp` · `lab-check` · `lab-knowledge` · `team-agent` · `worker-desk` | Run K0, the passages' depth: each answerable dev variant searched once, the k kept (no chat model) · run K, one arm over one split of the knowledge set (spends) · compare two dev runs (sign test by item, the noise) · its keep rule · the owner's check of the judge · run S's scripted calls (spends) · run A's scripted ticket calls over one split, against the mock ticket system (spends; held-out only when named, and once) · run U, a model's verdict on a stored overlap run's uncertain overlaps · run T, the time to first audio of the agent's replies to the recorded requests (each spends) · ten of T1's replies and a sheet for the owner's listen, or the sheet read back · run F, the flight agent's scripted calls over one split, each three times, on the mock airline, checked in code (spends; `--out` an absolute folder under the main checkout's `var/runs`) · the opt-in live smoke run of the flight agent's SerpApi source, one day and a span of three, counts and wall times only (spends; needs `FLIGHT_VOICE_SERPAPI_KEY`) · serve the flight assistant as the alpha runs, Saad on real flights with the call log ([HOSTING.md](apps/flight-voice-agent/HOSTING.md)) · serve Agent Lab, a page to build and try any voice agent, on 127.0.0.1:7863 · serve its demo MCP server, notes tools with a token and a write, on 127.0.0.1:7864 · play a suite of Agent Lab's scenario checks, each scenario three times, checked in code and by a calibrated judge, or calibrate the judge (`--judge-check`), or the write replay on the demo MCP server in process (`--suite writes --demo-mcp`, `--caller-agreed` its switch; spends) · run the documents' search's arms over the knowledge set's dev questions, keywords and dense and hybrid on the local model and on T2's service, their retrieval by arm and the keep rule, with K2's timings and K3's rates (`--only PART`; `--help` gives each part's time and lock), or the model's queries recorded once (`--record`, spends), or the kept arm once on held-out (`--held-out --arm NAME`, aggregates only; `--models` the local model's folder, `--queries` the model's recorded ones) · serve the team-agent example, a help desk built with LangChain's `create_agent` given a voice by `TeamAgent` (D-150), with the dev page, on 127.0.0.1:7865 ([team-agents.md](docs/guide/team-agents.md)) · serve the worker-desk example, our talker in front of a pretend web agent, by voice and typing in one page, on 127.0.0.1:7874 (spends; `--words` how the words are carried; [talker-and-worker.md](docs/guide/talker-and-worker.md)). |
| `settings-ref` | Write `docs/generated/settings.md` and `.env.example` from the library's settings model. |

Add a row for every task the project adds. Add dependencies with `uv add <pkg>` (`--dev` for
tooling), in the member that needs them (`uv add --package t2-agentic-voice <pkg>`); never use pip
or edit `uv.lock`. The library's settings are one `VoiceSettings`, built in code or loaded by
`VoiceSettings.from_env()` from `T2V_*` variables (and a `.env` only when it is passed one);
[.env.example](.env.example) lists them all. The harness's rules (layers, the public API, the apps,
owned libraries, required docs, size caps, the coverage floor) live in [harness.toml](harness.toml).

## Where things are

| You need | Read |
| --- | --- |
| What we are building | [docs/project/DESCRIPTION.md](docs/project/DESCRIPTION.md) |
| The owner's documents (meeting notes, reports, snapshots) and how to write them | [docs/project/README.md](docs/project/README.md) |
| Layers, dependency rules, the library and its apps, the main flow | [ARCHITECTURE.md](ARCHITECTURE.md) |
| What the library provides, what an app provides, its public API | [docs/design/package-design.md](docs/design/package-design.md) |
| How teammates use the library (the guide) | [docs/guide/README.md](docs/guide/README.md) |
| How the agent works with the owner and other sessions; where new feedback goes | [WORKING-RULES.md](WORKING-RULES.md) |
| Security invariants and threat model | [docs/SECURITY.md](docs/SECURITY.md) |
| How a measured quality is measured, and a change judged | [docs/design/evaluation.md](docs/design/evaluation.md) |
| Why things are the way they are | [docs/design/decisions.md](docs/design/decisions.md) |
| Milestones and open questions | [docs/plans/roadmap.md](docs/plans/roadmap.md) |
| How plans work, and the template | [docs/plans/README.md](docs/plans/README.md) |
| Work in progress | [docs/plans/active/](docs/plans/active/) |
| Known debt | [docs/plans/tech-debt.md](docs/plans/tech-debt.md) |
| Golden principles and which check enforces each | [docs/harness/golden-principles.md](docs/harness/golden-principles.md) |
| Garbage collection: when and how to run a cleanup round | [docs/harness/garbage-collection.md](docs/harness/garbage-collection.md) |
| Quality grades per layer and app, and each one's gaps | [docs/harness/quality.md](docs/harness/quality.md) |
| Generated docs (never edited by hand) | [docs/generated/README.md](docs/generated/README.md) |

## Code map

```
packages/t2-agentic-voice/src/t2_agentic_voice/   the library; public API: __init__.py and
  its facades: ports groq identity server stores events languages evals tracing classifiers
  core/       settings, logging, errors (T2VoiceError), tracing, the shared types (identity, events)
  domain/     the call's rules, no IO: the ports, the declaration (VoiceAgent), normalization,
              the speaking rules, the interruption rule and the presets' words (D-061, D-062),
              the filter for text from silence, the scorers' pure parts (D-022), the yes rule
  adapters/   behind the ports: Groq, join tokens, the used-token stores, TURN credentials
  actions/    the backend, the only part that acts: tools, the action record, outcomes
  agent/      the talker: prompts, tool definitions, one turn, the output guard
  voice/      one call's real-time pipeline: WebRTC, end of turn, interruptions, cancel scopes
  testing/    what a team tests and measures with: wer, cer, timings, AudioCall, TextCall, fakes
  api/        HTTP and the composition root: call set-up, health, the client and the dev page
apps/ole5-voice-agent/   the Ole5 app, src/ole5_voice/ and its widget in web/: the public API alone
  evals/      the golden set's commands (data in apps/ole5-voice-agent/evals/, no audio)
apps/flight-voice-agent/   the flight agent (D-101): src/flight_voice/ (its mock airline in
  airline/, its server on 7862, its scripted calls' model and runner in evals/), web/, evals/calls/
apps/agent-lab/   Agent Lab (D-142), to build and try any agent: src/agent_lab/ (on 7863), web/
examples/   minimal/: the quickstart; team-agent/: a team's agent given a voice (D-150); worker-desk/ (D-163)
scripts/      the harness: the checks of arch, docs, gc and quality, reading harness.toml
tests/        one folder per package (t2_agentic_voice/, ole5_voice/, flight_voice/, ...);
              harness/ tests the checks themselves; leaks.py (what an error, a log line or an
              output may show, GP-19) and isolation.py are shared by every package's tests
docs/generated/  produced by commands, never edited by hand (a test fails when stale)
```

## Non-negotiables

1. **Respect layer boundaries and the public API.** `uv run poe arch` explains each violation
   and its fix. An app uses only the library's public modules (`[package] public`): the package
   root and its facades. ARCH-BAN keeps Pipecat and aiortc out of the apps, and Pipecat's
   provider services out of the library. A rule changes in `harness.toml` and ARCHITECTURE.md
   together (ARCH-DOC checks the layer table), with the reason in a decision (review).
2. **Parse at the boundaries.** Input from outside (requests, env, files, model output, database
   rows) becomes typed pydantic models. Never build on guessed shapes.
3. **Structured logs only**, via `core.logging.get_logger`. No `print`, and never log secrets.
4. **Never read or print `.env`**, and tests never touch the developer's `.env`, shell
   settings, or `var/`. Nothing modifies or wipes data the owner put there (GP-21).
5. **Tests with every behavior change.** Security changes also need adversarial tests.

## Definition of done

- `uv run poe check` passes.
- Docs affected by the change are updated. The docs check catches broken links and orphans,
  not stale content, so keeping content current is on you.
- The active plan's progress and decision logs are updated, and finished plans move to
  `docs/plans/completed/`.
- A mistake that could recur is encoded as a test, check, or doc, and noted in the plan.
