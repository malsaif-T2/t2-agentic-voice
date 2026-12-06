# 015 · Voice for any team's agent: general across their designs

Status: completed · Milestone: M14 · Started: 2026-12-03 · Completed: 2026-12-06

*Approved by the owner on 2026-12-03 ("The owner's decisions"). The study of 2026-12-02 behind it
(three team agents, read-only copies in `team-agents/`, and 15 public agents) lives in the lead's
notes (`generalize-2026-12-02/proposal.md`, `inputs.json`) and on the owner's page "Voice for team
agents: staying general" (https://claude.ai/artifact/8KbCY9HMkbevfG9vXrw1kF).*

*Paths are under `packages/t2-agentic-voice/src/t2_agentic_voice/` unless they start with
`docs/`, `tests/`, `examples/` or `team-agents/`. Line numbers are those of plan-014-integration
at 5db80858, whose library code main holds unchanged at plan 014's close (0f524e45). "Gap N" is
the study's numbering; "decision N" is the owner's page's. Every name in "The design" is
PROPOSED, and every number is the agent's proposal unless it cites a decision, a measurement or
the code (GP-16).*

## Goal

[Plan 014](../completed/014-voice-for-a-teams-agent.md) gave a team's own LangGraph agent our
voice, and proved it on our own `create_agent` help desk. This plan makes it hold for the designs
teams really build: hand-built graphs, sub-agents, long jobs, approvals and answers kept in state.
When it is done:
- our restart never makes their agent run a real write twice;
- the caller hears their agent's replies, and never its internal JSON;
- long runs stay alive, with waiting lines that back off and can carry the team's own words;
- a team can seed each call and clean up at its end;
- a one-word answer to their agent's question is never lost;
- their text is spoken as a person would read it.

Real public agents, downloaded on the owner's word, run through our library in an "agent zoo"
outside our test suite. They show each gap before its fix and its absence after. Their agent
still owns its words, language, numbers and yes rule. We put no prompt into it; the only text of
ours in their thread stays plan 014's "Stopped" tool result ("What stays as ruled").

## Acceptance criteria

Each one is proved by a test on fake models, named in "Tests instead of measurement runs". The
zoo's pictures and the owner's try come on top.

- [x] **A write runs once.** When new words, a stop, a failure or the watchdog cut their run, our
  restart never runs again a write it began. That holds for a tool at any depth, and for a step
  or tool the team names in `writes`. A pause their agent had resumed is closed, never answered
  a second time.
- [x] **What is said fits the graph.** `create_agent` streams as today. A hand-built graph with
  `messages` says each reply its steps add, whole and in order (`steps`, its new default).
  `final` says every reply of the run, each ended. `answer` says an answer kept in their state.
  A model output that is wholly JSON is never said, in any mode, and never counts as their first
  words. A run that ends cleanly having given nothing to say is silent, never the error notice
  (the owner, 2026-12-03); a run that fails after its first words says the error notice.
- [x] **Long runs stay alive and are never silent.** The end of any step, at any depth, keeps the
  run alive. Still lines back off (10, 20, 40 s, then every 60 s) with no cap. A team's
  `on_progress` puts their own words in our waiting slots, the newest only.
- [x] **Per-call hooks.** `on_start` seeds the call's thread, and a rollback never goes before the
  seed. `on_end` runs once at hang-up. `inputs` can read the thread's values. `on_pause` can read
  the values, the turn's language and the caller. `on_start`, `on_end`, `inputs` and `on_pause`
  run on a worker thread. Hooks of one parameter keep working.
- [x] **Their question is answered.** For an agent with a brain, a one-word answer begun over
  their question's last clause, or in its 0.3 s tail, becomes the next turn. No yes list of ours
  is used. «استنى», «شوي» and «ثواني» join the wait words of a call with a brain (open question
  11). Like every wait word, each stops their reply wherever it is said over it, and said alone
  after their question it closes that question, «شوي» ("a bit") too. "Hold on" still closes
  their question, unless the team gives `PauseVoice.after_stop`.
- [x] **Their pauses.** The fallback line is said in the reply's language, and a team may give
  its own. A pause raised inside a sub-agent is said and resumed once. When a team gives
  `on_pause`, it decides every pause, a text question included.
- [x] **Their text is speakable.** In a brain's call, a number of 5 digits or more is an ID only
  when cued, joined to letters or hyphens, or led by 0. Bidi marks are removed. A bare
  URL is said as its site. A quoted Arabic name in an English sentence is said in the Arabic
  voice.
- [x] **The zoo.** Every listed public agent, and each team agent it can run, goes through
  `VoiceAgent(brain=TeamAgent(...))` in a `TextCall`: offline, and live for a few turns where
  allowed (never inventory). An agent that cannot run says why in the log. The before picture is
  in the progress log before the tracks start. At each track's merge, the agents that showed that
  track's gaps run again. The after picture shows each gap gone, or the log says why not.
  *Met: the before picture and the after pictures for tracks A and B and for all four
  (`team-agents/zoo/AFTER-AB.md`, `AFTER.md`), in the progress log.*
- [x] **The rest of the library does not move.** Agents without a brain speak and take turns as
  before, and their tests pass unchanged (D-150 point 6). This holds if open question 11 keeps the
  new wait words to calls with a brain, as recommended. If the owner picks the library's list
  instead, our own agents stop on them too, and the lines and tests that question names change.
  *Met: the new wait words stayed with calls with a brain, and at the close the gate's 13,481
  tests pass, those of agents without a brain unchanged.*
- [x] **The owner's try.** Ole5's main, with mock tickets and its own venv, answers through
  `TeamAgent`. The owner judges it in a short call. No measurement suite is run.
  *Met on 2026-12-06, in the owner's combined try: Ole5 answered on its real knowledge base;
  its missing ticket was the try's stale mock sheet (Ole5's own duplicate check), fixed in the
  zoo; of two reruns on new sheets, one opened a ticket, the other stopped at Ole5's own guard
  (its model's order of steps).*
- [x] Always: `uv run poe check` passes. The guide's page for teams covers every new switch. The
  decisions, SECURITY.md's brain row, the roadmap and the debt rows are current.

## Plan

### In short

- **What broke in the study.** Plan 014 works for `create_agent`. The three team agents showed
  six general gaps:
  - real writes can run twice after a restart;
  - a hand-built graph's internal JSON is said, and its real replies are lost;
  - long runs go silent after about 32 s and time out at 90 s;
  - there is no per-call setup or clean-up;
  - a one-word answer over their question is dropped;
  - numbers, URLs, bidi marks and quoted names read badly.
- **The fixes are ours and general.** Each reads only the team's own words, state and stream. None
  puts a prompt into their agent. Plan 014's "Stopped" tool result is now sent in more cases
  ("What stays as ruled").
- **The shape.** A base block lays down every shared signature. Beside it, the zoo takes its
  before picture. Then four tracks build at once, one per group of gaps. A guide block and a live
  try of Ole5 close the plan.
- **Size.** About 1,000 lines of library source and 1,800 of tests, plus about 800 lines of zoo
  outside the repo (the agent's estimate).

### Words used here

- **An agent with a brain**: a team's own agent plugged in through `VoiceAgent(brain=...)`, the
  owner's page's "team agent". Agents without one (flight, the Ole5 app, Agent Lab) use our
  talker.
- **Run, thread, checkpoint, restart (W2), roll back, the fence**: as in plan 014. A run is one
  pass of their graph over one turn. A roll back returns their thread to the checkpoint before
  the run. W2 restarts their run on the caller's new words. The fence keeps a cancelled run's
  later writes out of their thread (`adapters/langgraph_fence.py`).
- **two_step**: the default way speech over a reply is taken: the reply's voice is lowered, then
  the words are judged (go on, stop, or new words).
- **A write**: a step or tool of theirs that changes the world: it sends, books, saves or clicks.
- **The ledger**: our record of what one run did, read from its stream at every depth.
- **A pause**: LangGraph's `interrupt()`. **Resumed**: given the caller's answer. **Closed**:
  dropped. Each open tool call then gets a "Stopped" result, and the caller's words go as a new
  turn.
- **Speak modes**: `stream` says a model's text as it is written. `steps` says each reply a step
  adds, whole. `final` says the run's replies at its end.
- **Keep-alive**: a sign that their run still works, with nothing to say.
- **A status line**: the team's own words for our next waiting slot.
- **The seed**: the values `on_start` writes as the call's first checkpoint.
- **A design replica**: a small graph in our tests that copies an agent's design, not its code,
  on fake models.
- **The agent zoo**: a separate project that runs real agents through our library.
- **A picture**: what a caller would hear from each zoo agent, and which gaps it shows.
- **W13**: later; our talker answers "hello?" while their run goes on.

### What already exists

On main since plan 014's close (0f524e45; its library code is that of 5db80858):
- **The repair at the next run's start.** `TeamCall._input` (`adapters/langgraph_call.py:176-198`)
  keeps the thread when a tool finished, and otherwise forks back and joins the words. A graph
  with no `messages` always rolls back (:192).
- **What counts as finished.** `closing()` reads only the root thread's tool messages
  (`adapters/langgraph_threads.py:116-140`). It misses a tool run by a sub-agent inside a node,
  a tool called in node code, and a write done by node code.
- **A cut resumed pause** forks back to the paused checkpoint and is answered again
  (`adapters/langgraph_call.py:209-224`, `Asked.anew` at `adapters/langgraph_pause.py:67-69`).
- **What is read.** The drive streams `messages`, `custom` and `updates` with `subgraphs=True`
  (`adapters/langgraph_drive.py:33`, :48-50). The reader drops every inner part but `custom`
  (`adapters/langgraph_stream.py:59-63`). `final` says only the run's last AI message (:106-117).
- **The speak default.** `speak` is "stream" or "final" (`adapters/team_agent.py:107`). Without a
  `model` node, every root step speaks (:120), internal JSON included. A graph with no `messages`
  cannot use `final` (:114).
- **Waiting.** A working line at 2.5 s, still lines every 10 s, at most 3, and a 90 s timeout
  (`agent/team_talker.py:94-102`). Only something said resets the timer (:270-271). The fallback
  line is English in every call (:89, said at :356-357; TD-175, from plan 014's final review).
- **Hooks.** `for_call` opens a private, empty thread and ignores the call
  (`adapters/team_agent.py:134-143`). `inputs(turn)` runs on the event loop
  (`adapters/langgraph_call.py:255`). `on_pause(value)` gets the value alone
  (`adapters/langgraph_pause.py:79-90`). A cut first turn deletes the thread
  (`adapters/langgraph_threads.py:89-92`).
- **A yes over a question** (D-116) is off by default and keeps yes words only
  (`voice/session/yes_over_question.py:116`, :138).
- **Speech rules.** A run of 5 or more digits is always an ID (`domain/text/speaking.py:105`,
  :153-155). A bare URL is dropped (`agent/markdown_speech.py:69`, :149-155).
- **Our test pins.** langgraph 1.2.22, langchain 1.4.6 and langchain-core 1.6.12, in the root's
  `dev` group (D-151).
- **The public clones** (shallow, read only) in `team-agents/public/`: react-agent,
  agents-from-scratch, data-enrichment, langgraph-swarm-py, deepagents (MIT);
  gemini-fullstack-langgraph-quickstart (Apache-2.0); ag-ui (MIT, sparse).
- **The zoo's project** in `team-agents/zoo/`: its `pyproject.toml`, `uv.lock` and `.venv` existed
  when this plan was drafted (2026-12-03), with no runner then. It resolves langgraph 1.2.25, langchain 1.5.2 and
  langchain-core 1.8.5. Its other packages: langchain-groq 1.2.1, langchain-openai 1.8.5,
  langchain-anthropic 1.7.13, langchain-tavily 0.2.18, langchain-fireworks 1.8.0,
  langchain-google-genai 4.5.4, google-genai 3.7.0, langgraph-swarm 0.1.0, deepagents 0.7.44, and
  groq 1.7.0 (our override). It installs the library editable from plan 014's worktree.

### The design

**What stays as ruled.** Their agent owns its words, language, numbers and yes rule. We never put
a prompt or text into their agent (the owner rejected even the example's per-turn language line,
2026-12-02). W2 restarts on new words, and W13 comes later. The early start stays off. A cut
answer stays whole. "Hold on" said alone is like a stop, while their agent works (2026-12-01) and
after their agent's question (2026-12-02). Word lists are a fast path only.

The only fixed text of ours that reaches their thread is plan 014's tool result for a call left
open by a cut: "Stopped: the caller spoke before this returned. It may have run; check before
running it again." (`adapters/langgraph_threads.py:34-37`, sent at :133-137). Their model's
provider refuses a thread with an unanswered tool call, so it stays. This plan sends it in more
cases: for every cut resumed approval and every named write, even an approval whose tool never
ran. Its words still hold: their model is told to check. The owner saw this at approval.

#### Gap 1: writes after a restart, and the cheap part of gap 6

**A. A resumed pause is never answered twice.** The owner's decision 1. It replaces plan 014's
ruled fork-back.
- Today, a cut run that had resumed a pause, with no tool finished, forks back and answers the
  pause again (`adapters/langgraph_call.py:218-223`). A probe on 1.2.22 cut such a run after a
  write inside a sub-agent. The pause was answered twice (`heard == ["yes", "yes and the
  report"]`) and the write ran twice.
- New: `_after_resume` never forks back and never resumes again. After new words, a stop, a
  failure or the watchdog, it keeps the thread and closes the pause:
  - `closed = await closing(graph, thread, before=last.before)`;
  - a tool finished in the run (`closed.answered - last.answered`), or the ledger (B) saw a write
    at any depth (`last.ledger.keeps`): the closing results, then the new words alone, since the
    caller's answer was used;
  - otherwise: the closing results, then the turns' words joined, since the caller's answer never
    reached their thread as text; after a stop said alone, the words alone;
  - a graph with no `messages`: `inputs` of the joined words, with no closing results.
- The new input drops the pending pause and any due steps (probed on 1.2.22). Their agent asks
  again if it still needs to.
- Removed: `Asked.anew`, `QueuedRun.beside` and `ThreadNow.pending`. Only the old branch read
  them.
- Unchanged: `_answer` (:200-207) still resumes a pause read to its end exactly once. A cancel
  while the team's `answer` works still answers with the joined words.

**B. A finished tool counts at any depth, and a team can name its writes.**
- **The ledger.** `RunLedger(writes)` in `adapters/langgraph_ledger.py`, about 70 lines, with no
  LangGraph import. The drive hands it every part, at any namespace, before the reader. It notes:
  - in an `updates` part: a step named in `writes`; a tool message in the step's `messages` (one
    message or a list, in a mapping or a list of mappings; `__interrupt__` and None skipped),
    which is also a write when its `name` is named; an AI message calling a named tool;
  - in a `tasks` start part (`"input" in data`): a step whose `name` is named.
  - `keeps` is true when a tool finished, or a named write began, was called or finished.
- **`Closing.due`**: the names of the saved thread's open steps (`state.tasks[*].name`), read in
  the same `aget_state` call. `closing()` now works for any graph. With no `messages`,
  `finished` is False and `messages` is ().
- **The repair of a cut or failed run that had not resumed a pause, for any graph.** Keep the
  thread when `closed.finished`, `last.ledger.keeps`, or a named write is still due at the root.
  Then send the closing results and the new words alone. Otherwise roll back and join the words,
  as W2 does today. A graph with no `messages` now rolls back only when nothing counted.
- **`TeamAgent(writes=[...])`** names the team's steps or tools that change the world, at any
  depth: a node of their graph or of a graph it runs, or a tool's name. A tool called directly in
  node code is named by its node. A plain string, or an empty or non-string item, is a
  ConfigurationError: 'TeamAgent's writes names steps or tools, such as writes=["send_email"]'.
  Inner names cannot be checked at start.
- With no `writes`, the only change from today: a tool finished inside a sub-agent keeps the
  thread.
- **Why the stream, not the checkpoints.** A scan of the checkpoints by our run's tag works (a
  probe on 1.2.22), but shows only what was saved before the fence closed. It cannot show that a
  step began. The stream is the run's own record at every depth. The root's `due` covers a
  named root step whose start part never reached us.
- **The stream's modes.** `tasks` is added to today's three only when the team named `writes` or
  gave `on_progress` (`stream_modes()`, Block 0). It costs two parts per step at every depth.
- **Not built: a muted run.** The proposal's "let a cut run finish muted when unsure" conflicts
  with W2's cancel. "Unsure" cannot be detected: every Ole5 node is sync. It is W13's "the run
  goes on" (decision 8), and is carried there as an option ("Not in this plan").
- **Logs**: `team_agent_thread_kept` and `team_agent_rolled_back`, each with `run_id` only.

**C. The cheap part of gap 6.**
- **(a) The fallback line per language.** It pays TD-175 (plan 014's final review found the line
  English only); the row goes at Track B's merge. `CANNOT_SAY_LINES` in `domain/brain_lines.py`,
  written in `\u` escapes with comments, per the module's rule:
  - en: "I can't finish that on this call." (unchanged);
  - ar-SA: «ما أقدر أكمّل هذا الطلب في المكالمة.»;
  - ar: «لا أستطيع إكمال هذا الطلب في هذه المكالمة.»
  - The owner confirms the wordings (open question 10).
  - `with_waiting_lines` fills `progress["cannot_say"]` when the team gave none, so a team can
    give its own. It is not a phrase-cache key: it is said as a clause.
  - `_pause_line` says the pause's line, else the line of the reply's tag, else the English one.
    The Arabic voice then never reads the English line.
- **(b) A team value for a pause a stop closes.** The owner's decision 5. The 2026-12-02 ruling
  stays the default; this is an option.
  - `PauseVoice(line, answer, after_stop: Callable[[str], object] | None = None)`.
  - It applies when a stop said alone, or the client's Stop, comes between their question and the
    caller's next words. The pause is then resumed once with `after_stop(words)`, where `words`
    are the caller's next words, on a thread, as `answer` runs.
  - The value is all their agent gets: the words reach it only if the value carries them
    (open question 6). Web_Agent's would return `{"text": words}`; an approval's decline would
    carry them too, for example `{"approved": False, "text": words}`. The guide says so.
  - Without it, or when it raises, the pause is closed as today, and the words go as a new turn
    (`adapters/langgraph_call.py:236-242`).
  - It is never used for a cut resumed run, a text pause, or an `answer` that raised.
- **(c) Tests of a pause inside a sub-agent**: R2's, said through `on_pause`, resumed once, and its
  cut resumed run closed. Track A's tests list them.

#### Gaps 2 and 3: which text is said, and long runs

**Speak modes.** `TeamAgent(speak=None | "stream" | "steps" | "final")`.
- **stream**: as today, plus the whole-JSON rule below.
- **steps** (new): reads root `updates` parts only.
  - A **reply** is an AI message, a dict with role "assistant" or "ai", or an ("ai", text) pair.
    It has text, no tool calls, is not whole JSON, and its id is new to the run and not yet said.
  - Keys that start with "__" are skipped. LangGraph's `Overwrite` is unwrapped (`.value`).
  - Each reply is `BrainText(text, ends=True)`, in the order the updates come. A parallel branch
    is said when it finishes.
  - Tokens are never said, and inner namespaces never speak. A sub-agent's new messages arrive in
    its parent node's update, where old ones are skipped by id.
- **final**: at the run's end, says every new reply, oldest first, by the same rule, each ended.
  `replies(values, before)` replaces `final_answer`, which keeps only the last
  (`adapters/langgraph_stream.py:106-117`). A preamble with a tool call is no longer said.
- **Each reply ends.** `ends=True` closes the clause between replies. So "…ten minutes." and "Is
  there…" are two clauses, not "minutes.Is" (`agent/team_speech.py:81-92`,
  `domain/text/clauses.py:62-64`).
- `{"say"}` lines and pauses are said in every mode, as today.

**The `answer` hook.** `answer(values) -> str | None`.
- It is called once at the run's end, on a worker thread, after `aget_state`. Its text is said as
  `BrainText(ends=True)`, before a pause's question.
- None or "" says nothing. Any other type fails the run (`team_agent_answer_not_text`), and the
  caller hears the error notice.
- It means `final`: with `stream` or `steps` it is a ConfigurationError. It works on a graph with
  no `messages` (Web_Agent's `state["answer"]`). A coroutine function is a ConfigurationError.
- The JSON rule does not check it, since the team's code chose it.

**The whole-JSON rule**, in every mode.
- `whole_json(text)`: strip the text and one code fence around it. True only when the rest starts
  with "{" or "[" and `json.loads` gives a dict or a list. "[1] see the guide" fails and is said.
- **In stream mode**, a model call whose first non-blank character is "{", "[" or "`" is held.
  Its end is its last piece, its whole message, its first tool-call piece, its step's update, or
  the stream's end (a new `reader.end()`). Then it is dropped if whole JSON, else said whole.
- Any other model call streams as today, with no delay. A whole message with `ls_model_type` is
  checked at once.

**The default**, decided once when `TeamAgent` is made (`speak_mode()`):
- `answer` given: final;
- `speak_nodes` given: stream;
- a `model` node (`create_agent`): stream with ("model",), as today;
- a `messages` channel: steps;
- otherwise (no `messages`, so `inputs` is required): stream, as today.

This is the plan's reading of decision 2 ("steps by default for a graph with no model node"):
steps reads replies from `messages`, so a graph with no `messages` channel (Web_Agent's shape)
keeps stream, or uses final with `answer`.

These are ConfigurationErrors: an unknown `speak`; `speak_nodes` with steps or final; steps on a
graph with no `messages`; final on a graph with no `messages` and no `answer`.

**Gap 3, long runs.**
- **Keep-alive.** A new port event, `BrainProgress(line: str | None = None)`. When a part says
  nothing else, the reader gives one for:
  - every `updates` part, at any depth (a step of theirs, a sub-agent's or a subgraph's ended);
  - every custom part that is not a say line;
  - each root step's start, when `on_progress` is given.
- The talker restarts its silence timer and says nothing. It is not their first words: the working
  line is still due. `timeout_s` (90 by default, unchanged) becomes the longest time with no
  event at all.
- One single call longer than `timeout_s` still times out. The guide says to set `timeout_s` above
  the longest step (Ole5's search may take 260 s).
- **Still lines back off.** `MAX_STILL` (`agent/team_talker.py:100`) goes. The first still line
  comes 10 s after the last thing said. Each next one waits twice the gap before: 10, 20, 40 s,
  then every 60 s while the run lives. Anything of theirs said resets the gap to 10 s. A 200 s
  run whose steps keep it alive, with nothing said, hears the working line at 2.5 s, then still
  lines at 12.5, 32.5, 72.5, 132.5 and 192.5 s.
- **`on_progress(event, turn) -> str | None`**, with `TeamProgress(kind, name, data)`:
  - kind "step": a root step starts (LangGraph's `tasks` mode). Inner ones, names that start with
    "__", and result parts are skipped. `data` is the step's input, to be read only.
  - kind "custom": a custom part that is not a `{"say": str}` line. `data` is what their code
    wrote (inventory's plain Arabic strings, for example).
  - It runs on the call's loop as each part comes, so it must be a quick lookup with no I/O. A
    coroutine function is a ConfigurationError. A raise is logged by its type
    (`team_agent_progress_failed`) and counts as None.
  - Its words come as `BrainProgress(line=words)`. The words and their language are theirs.
- **Status lines: their words, our timing.**
  - A status line is never said when it comes. The newest pending one replaces the older one. The
    same text as the last one said is ignored. Their text, a say line or a pause drops it.
  - When the working line falls due (rule unchanged), a pending status is said in its place.
  - When a still line falls due, a pending status is said in its place, and the gap goes back to
    10 s. Without one, our still line is said and the gap doubles.
  - It is said as a line, with no `ModelReplied`.
- `{"say"}` lines are unchanged: said at once, in a queue.
- **The restart's join rule** (`agent/team_turns.py`) is unchanged. A status line takes the
  working line's slot, so the two-step rule still begins at 2.5 s.

**Sizes.** `agent/team_talker.py` is 386 lines, past the 300-line watch and near the 400 cap
(`harness.toml:436`, :507). Track B first moves `_Waits`, the timing constants and the status
holder to `agent/team_waits.py`, and `_FunctionCall`, `_FunctionBrain` and `function_brain` to
`agent/function_brain.py`. `team_talker.py` then ends near 290 lines and
`adapters/langgraph_stream.py` near 260. If `adapters/langgraph_call.py` (268) passes 300, its
repair (`_Input`, `_rejoined`, the repair methods) moves to `adapters/langgraph_repair.py`
(Track A's). If `voice/session/yes_over_question.py` (268) passes 300, its brain branch moves to
`voice/session/brain_answer.py` (Track D's). `voice/session/interrupter.py` (325) gets no line.
`voice/session/overlap.py` (348 before this plan) gets only the two lines of `call_words`.

#### Gap 4: per-call hooks

All are keyword arguments of `TeamAgent`. Only the adapters change; the session does not.
- **`on_start(call, thread_id)`.**
  - It starts at `for_call` on a daemon worker thread (`t2v-team-start`, context variables
    copied), so it runs while our greeting plays. The first run awaits it before it reads the
    thread.
  - It returns None, a mapping of state values, or LangGraph's `StateUpdate(values, as_node)`,
    read by its shape (no import, D-151).
  - A mapping is written with `aupdate_state`, as LangGraph picks the step: `__start__` on an
    empty thread, which runs their START branches. A `StateUpdate` is written with its `as_node`.
    Ole5 would pass "finalize", as its own app does
    (`team-agents/Ole5-chatbot-main/src/ole5_chat/agent/session.py:55-67`).
  - The write is the thread's first checkpoint. Every rollback goes back to the seed, never to an
    empty thread.
  - A cancel while it is awaited still writes it, once.
  - If it raises, every run of the call raises it, so the caller hears the error notice. It is
    logged once by its type (`team_agent_on_start_failed`) and never retried.
- **`on_end(call, thread_id)`.** At hang-up, after our run is fenced and the thread deleted, on a
  worker thread, once per call, even when `on_start` failed. A failure is logged by its type.
  `Talking.end` still waits at most 1 s (`voice/session/talking.py:108`), then lets it finish.
- **`inputs(turn, values)`.** A hook of two parameters gets a read-only copy of the thread's values
  after the repair (a `MappingProxyType` of a fresh read). Every `inputs` now runs on a worker
  thread, and an awaitable result is awaited. After a clean run the input is `turn.text`, not
  `turn.words`. The two differ only when a start was cut while `inputs` worked.
- **`on_pause(value, context)`.** `PauseContext(language, caller, call_id, values)`, frozen, the
  values read only. The drive builds it at the run's end.
- **One or two parameters.** `takes_two(hook)` decides once, when `TeamAgent` is made, by
  `inspect.signature`: two or more positional parameters, or `*args`, means two. Hooks of one
  parameter keep working. A hook that is not callable is a ConfigurationError.
- **Not in this plan**: a per-turn `config(turn)`, and a per-turn runtime `context`. A fixed
  `context`, one value for every run, comes in Block 0 (open question 3, answered at approval).

#### Gap 8: one-word answers over their question, and the wait words

- **Today.** A one-word answer said over their question's last clause, or its 0.3 s tail
  (`voice/session/playback.py:43`), goes on unheard. «تمام», «طيب» and «اوكي» count as listening
  sounds (`domain/interruptions.py:154-155`), «ايه» as too short (:159-160), «لا» as too few words
  (:162-165).
- **New, for agents with a brain, under two_step.** `voice/session/yes_over_question.py` keeps
  any go-on verdict of the caller's own words: reasons listening, short_output, too_few_words and
  model. Never our own echo, no words, or a failed transcript. No yes list and no word count.
- **The rest of D-116 is unchanged.** The word is held until the reply ends and answered once the
  call is quiet. That happens only when `over_question` holds: their last clause ends with "?" or
  "؟", whether a text question or their `on_pause` line. Only the first word held is answered,
  once per reply.
- The held word is answered as a normal turn. After a text question, their agent gets it as a
  user message. After a pause, it resumes through their `answer`.
- **No new setting** (open question 14). The setting's description says that a brain's question
  keeps any words; `poe settings-ref` regenerates `docs/generated/settings.md` and
  `.env.example`.
- **"Hold on" stays as ruled.** A stop or wait word never goes on (`domain/interruptions.py:145`),
  so it is never held. Said alone after their question, it closes the question.
- **The wait words, for a call with a brain** (decision 4, D-150 point 6; open question 11).
  «استنى» (written «استني», the list's rule form), «شوي» and «ثواني» go in a new `BRAIN_WAIT` in
  `domain/words.py`, escaped and commented. `call_words` (`voice/session/overlap.py:77-89`) adds
  them as one more source when the agent has a brain, two lines. The presets' lists, and so our
  own agents, do not change. Lists stay a fast path only.
- **What they do.** A listed wait word stops their reply wherever it falls in what the caller
  says over it (`domain/interruptions.py:141-146`); the caller's whole words then still reach
  their agent (`voice/session/interrupter.py:27-33`). Said alone, it is a command answered by
  nothing. So «شوي» ("a bit") said alone after their question closes it, like "hold on", and
  over the question's end it is never held as an answer.
- **«استنى» is an evaluation item's whole text** (held-out `m07_istanna`, and `n29_hold_saudi`).
  The test that no item is pasted into the product
  (`tests/ole5_voice/evals/test_no_item_in_source.py:136-141`) fails on it until the allow list
  (`apps/ole5-voice-agent/evals/allowed_in_source.toml`) gets an entry with the owner's words
  and date (open question 12), and the allow-list test (:150-181) accepts that dated ruling.
  «شوي» and «ثواني» are no item's whole text.
- The brain's working line «ثواني بس.» (`domain/brain_lines.py:41`) then holds a brain wait word,
  as «لحظة من فضلك.» already holds one (open question 13).
- Agents without a brain keep D-116 exactly.

#### Gap 9: speech rules for a team's text

- **Numbers, in a brain's call only.** `speak_digits` and `speak_text` gain `long_ids=True`.
  `open_reply.speech_of` passes `long_ids=setup.agent.brain is None`. With `long_ids=False`, a run
  of 5 or more digits is an ID only when:
  - today's cues hold ("ending in", «آخرها», «ينتهي ب»);
  - a name cue comes first: "number", "no.", "#" or "id", or «رقم» with its usual prefixes and
    suffixes, with at most one word and a colon between ("order number: 20261202",
    «رقم الطلب 20261202»);
  - a Latin letter or a hyphen is joined to it ("T-MOCK-20261202-0001", "INV20261202");
  - or it starts with 0.

  Otherwise it is a number: "12000 units" is said "twelve thousand units". Our own talkers stay
  byte for byte. The guide's "said as written" (`docs/guide/team-agents.md:181`) is corrected.
- **Bidi marks.** `_PLAIN` (`agent/markdown_speech.py:41-51`) removes U+200E, U+200F, U+061C,
  U+202A to U+202E and U+2066 to U+2069, before every other rule.
- **URLs.** `_said_part` (:149-155) says a bare URL as its host: lowercased, without the scheme,
  "www.", user, port, path and query. Its trailing marks stay. "More at
  https://help.example.com." becomes "More at help.example.com.". Lowercase keeps the clause
  splitter from cutting inside it.
- **Quoted Arabic in English.** In `TeamSpeech._said`, an English clause is split at its quotes.
  Each quoted run with Arabic letters and no Latin becomes its own clause, in the Arabic voice,
  without its quote marks. A part with no letter or digit joins the part before it, so a last "?"
  still ends the last clause. A Latin name inside an Arabic sentence stays one Arabic
  clause (D-139's one way).
- `markdown_speech.py` and `team_speech.py` serve only `TeamTalker`, so these rules reach only
  team agents.

#### The agent zoo (outside the library)

- **What it is.** A separate uv project in `team-agents/zoo/`, Python 3.12, `package = false`. It
  is not a member of our workspace, never in our `uv.lock`, and `uv run poe check` never runs it.
- **What it installs.** The approved packages, deepagents and langgraph-swarm among them, and our
  library editable from plan 014's worktree, then from this plan's once it exists (only that path
  changes). The clones' code is imported from `team-agents/public/` by path, never installed into
  and never changed.
- **deepagents fits now.** It needs langgraph 1.2.24 or newer (the zoo resolves 1.2.25),
  langchain 1.5.2 and langchain-core 1.8.5. `TeamAgent`'s floor (1.2.16, `check_langgraph` in
  `adapters/team_agent.py`) allows them. Our suite stays on its 1.2.22 pins. So the zoo also shows
  any LangGraph change before our pins move.
- **How it uses the library.** Only the public API, as a team would: `VoiceAgent`, `Language`,
  `TeamAgent`, `PauseVoice` and `TeamTurn` from `t2_agentic_voice`, and `TextCall` from
  `t2_agentic_voice.evals`, with its `user`, `user(during="agent_speaking")`, `advance` and
  `stop` (`testing/text_call.py:24-31`).
- **How it times its turns.** Offline runs keep the virtual clock. The zoo's fakes and write stubs
  hold gates: a write finishes, the next step waits on its gate, the clock moves on to the working
  line (2.5 s), the caller speaks over it with `during="agent_speaking"` (a restart) or `stop()`,
  or the runner calls `advance(s)` for a long run, and then the gate opens. Live runs use
  `clock="system"`. Words said before the working line, and the clock inside a fake, stay with
  our own tests, which reach private hooks.
- **Its parts**, about 800 lines (the agent's estimate), in a package folder
  `team-agents/zoo/zoo/`:
  - `zoo/agents/<name>.py`, one adapter per agent: their graph built with its model swapped and
    its key-needing tools stubbed, its scripted turns, and two sets of `TeamAgent(...)` arguments:
    "before" (plan 014's arguments only, so it runs on the base) and "after" (the new switches a
    team would write). Each picture names the set it ran with;
  - `zoo/fakes.py`: a scripted fake chat model that streams and calls tools, with gates, written
    for the zoo from the idea of our tests' fake agent;
  - `zoo/stubs.py`: Tavily, Google search and genai, and Gmail, with canned results; each write
    stub counts its calls and has a gate;
  - `zoo/run.py`: the runner; `zoo/marks.py`: the gap marks. Outputs go to
    `team-agents/zoo/runs/<date>-<label>/`.
- **Two modes.**
  - Offline: the fake model, the stubs and no network.
  - Live: their LangChain models swapped for `ChatGroq` on "openai/gpt-oss-120b" (langchain-groq).
    The stubs stay, so no real search, mail or Google call is made. The Groq key comes through
    the library's own settings loader, from the main checkout's `.env` passed by its path. The
    zoo never opens or prints it, and never uses `uv --env-file`.
- **The swap points**, patched before any clone's module is imported:
  - their model factory (`init_chat_model`, `load_chat_model`, `ChatOpenAI`,
    `ChatGoogleGenerativeAI`, `google.genai.Client`) or a `model=` argument;
  - `dotenv.load_dotenv` replaced by a function that does nothing, so no clone picks up a `.env`;
  - dummy values for keys checked at import (the Gemini quickstart raises without
    `GEMINI_API_KEY`, `backend/src/agent/graph.py:33-36`);
  - every path a clone writes to points under `runs/`: inventory's `DEMO_DB` as an absolute path
    (`src/service/db.py:17`), Ole5's `ATTACHMENTS_DIR`, and each agent's working directory.
- **Scripted turns**, three to five per agent: a question; new words while it works (a restart);
  a stop said alone, then words; where it pauses, an answer and a "hold on"; a long run.
- **What it writes per agent.**
  - What the caller would hear: each clause, its voice tag and its time; the notices.
  - The gap marks, checked in code from the call's record and their thread, with no judge model:
    a write stub called twice; whole JSON said; a reply in their thread never said; more than 30 s
    with nothing said; a timeout or the error notice; the English fallback line in an Arabic call;
    a URL dropped. Numbers are not marked: a turn's captions are its text before the number rules
    (`voice/session/open_reply.py:97-111`), so Track D's tests prove gap 9's numbers.
- **When it runs.** On demand, from `team-agents/zoo/`:
  `uv run python -B -m zoo.run --mode offline --agents ...`. The runner starts each agent in its
  own process, with `-B` and `PYTHONDONTWRITEBYTECODE=1`: the Gemini quickstart and the swarm
  example both name their package `agent`, and no `__pycache__` may land in `team-agents/public/`.
  Then at fixed points:
  - Block 1: the before picture, offline for every agent, live for a few turns each where allowed;
  - each track's merge: offline, the agents that show that track's gaps, before and after;
  - before Block 7: live, every agent once where allowed.
- **Not a measurement.** One pass per picture, no repeats, no statistics. Offline passes take the
  test lock, live ones the run lock. Agents run one at a time.
- **Safety.** Third-party code runs only in the zoo's venv. It gets no real key but Groq's, and its
  write tools are stubs. With the swap points above, it writes only under `runs/`, never under
  `var/` and never into `team-agents/public/` or a team's copy. Running the clones' agent code
  departs, for the zoo alone and on the owner's word, from WORKING-RULES.md's "nothing in it is
  run" for a downloaded repository (D-157); their agent-directed files, hooks, scripts and build
  files are still read as text only.

| Agent | Entry | Its design | Gaps it should show today |
| --- | --- | --- | --- |
| react-agent | `src/react_agent/graph.py:graph` | the ReAct template as a `StateGraph` (`call_model`, `tools`), Tavily search | 2, 1; it reads `runtime.context.model` (graph.py:37), open question 3 |
| agents-from-scratch | `src/email_assistant/email_assistant_hitl.py` | triage, then a ReAct loop; Agent Inbox pauses `interrupt([request])[0]` (:132, :248); forced tool calls; models made at import (:22, :26) | 6, 2, 1 |
| data-enrichment | `src/enrichment_agent/graph.py:graph` | the answer kept in a state key; Tavily and scraping | 2, 3 |
| langgraph-swarm-py | `examples/customer_support/src/agent/customer_support.py` | handoffs by `Command.PARENT`; the active agent across turns | 1, 2 |
| Gemini quickstart | `backend/src/agent/graph.py` | a `google.genai` client made at import (:40) and called in a node (:115); `Send` fan-out (:90, :209); a JSON reflection | 2, 3 |
| deepagents | `libs/deepagents` (`create_deep_agent`) | sub-agents through its task tool; a write stub inside a sub-agent | 1, 3 |
| ag-ui `human_in_the_loop` | `integrations/langgraph/python/examples/agents/human_in_the_loop/agent.py` | `interrupt({"steps": ...})` (:197); a model made in a node (:85) | 6 |
| ag-ui `subgraphs`, `deepagents_subagents` | same folder | pauses inside subgraphs (:23, :109, :143) and inside a deepagents sub-agent (:45) | 6, 1 |
| ag-ui `shared_state`, `tool_based_generative_ui` | same folder | the answer in state, or in a tool's arguments | 2 |
| Ole5's main (team) | `team-agents/Ole5-chatbot-main` | R3's design | 1, 2, 3, 4, 8, 9 |
| inventory (team) | `team-agents/inventory-forecast-agent` | R2's design | 1, 2, 3, 6, 9 |

- **The team agents.** Ole5 runs in the zoo if its modules import there, with the stub KB and mock
  tickets. Otherwise the runner uses Ole5's own venv (Block 7). inventory runs offline only, if
  its modules import without Google credentials; never live. Web_Agent does not run
  through `TeamAgent` (decision 3); R1 copies its design.
- The Gemini quickstart's langgraph floor is 0.2.6. Whether it runs on 1.x is unknown; the before
  picture says.

#### The guide

One owner, in Block 6, after the tracks merge, so no two tracks edit `docs/guide/team-agents.md`.
New or changed parts:
- "Per-call setup": `on_start` and `on_end`, the seed and `StateUpdate(as_node=...)`, the rollback
  boundary, failures, and writing your own greeting into memory (it replaces "No second
  greeting").
- "What your hooks see": `inputs(turn, values)` and `on_pause(value, context)`, on a thread.
- "Writes": name them in `writes`; a write inside a step our cancel cuts still happens, so key it
  outside the thread. The Restart bullet (:106-116) and "Tools safe to run twice" (:185) say what
  now holds: we never answer a pause twice, and never roll back after a seen or named write.
- "What is said": the three modes, `answer`, the JSON rule, drafts kept out of `messages`, and
  `speak="stream", speak_nodes=[...]` for teams that want streaming back.
- "Long runs": `on_progress`, the back-off, and `timeout_s` above the longest step.
- "Your agent's own question": a one-word answer over it goes to your agent; "hold on" and the new
  wait words still close it; `PauseVoice.after_stop`, whose value must carry the caller's words
  if your agent should hear them.
- The plain-speech rules and "Numbers and facts".
- "A screen-first agent" (the study's gap 10): cards, buttons, previews and sources are never
  heard; approval lines belong in `on_pause`; spoken identifiers, such as email addresses, can be
  normalised in `inputs`; a turn may hold several replies.
- "A job-style agent as a brain": a small custom `CallBrain` (decision 3, docs only).
- "Language": we never put a language instruction into your agent, as a rule.
- "Before you plug in": langgraph 1.2.16 or newer, Python 3.12, the groq override (TD-174).

#### Where plan 015 is built

- **Plan 014 closed first** (open question 1, as recommended): on 2026-12-03 the owner's word on
  its try closed it, and main moved to its close, 0f524e45, as a fast-forward. Its "for the lead"
  items became TD-173 (the chat warm request sent for a brain's call) and its Future improvements
  (anyio's import on the event loop, the client's `data-speaker`).
- **This plan is built on plan-015-integration** (worktree `.claude/worktrees/plan-015`), cut from
  main at 0f524e45.
- **Block 1 starts at approval.** The zoo is outside the repo, and its before picture runs on
  plan 014's closed code (the worktree `.claude/worktrees/plan-014`, at 0f524e45), which this
  plan's branch starts from.
- **The approval commit** (this file, the M14 row, D-152 to D-157 and TD-176 to TD-179) lands on
  plan-015-integration after plan 014's close claimed its own numbers (TD-173 to TD-175). The
  draft's proposed debt rows, "TD-173 onward", became TD-176 onward.

### The owner's tries

The owner tries each milestone before the next one starts (2026-12-03):
1. **Plan 014's close.** A call to the example help desk on plan-014-integration; the owner's word
   closes plan 014 and lets it merge to main. Done on 2026-12-03: "you can merge and move on to
   the next" ([plan 014](../completed/014-voice-for-a-teams-agent.md), "The owner's decisions").
2. **The before picture (Block 1).** A page of what a caller hears from each zoo agent today, and
   the zoo's serve mode: the owner calls any zoo agent through the dev page (127.0.0.1:7866).
   Done on 2026-12-03 as a page only (https://claude.ai/artifact/6kZsj5KdMowqFbWqCku7Ge): the
   owner skipped the calls, "I won't try them if they are broken now, it seems like a waste of
   time, tell me to try on the next milestone".
3. **Tracks A and B merged** (writes, what is said, long runs). The owner calls the agents those
   gaps hit (the swarm, deepagents, data-enrichment, react-agent) through the zoo's serve mode.
4. **Tracks C and D merged** (hooks, their question, speech rules). The owner calls the agents
   those gaps hit, an approval and a text question included.
5. **The Ole5 try (Block 7)**, as planned.

Tries 3 and 4 are one combined try, after all four tracks and the inner-writes fix merged, on
the owner's word ("One combined try", 2026-12-03): the owner calls the agents the four tracks'
gaps hit, an approval and a text question included. The Ole5 try joins the same sitting
(2026-12-06): it was ready before the owner's combined try, so the owner calls it with the
others, and its box on the try page replaces the zoo's stand-in Ole5 (stub KB, the zoo's model).

### Blocks, in order

| Block | Builders | What it does | It ends with |
| --- | --- | --- | --- |
| 0 · The base | 1 | every shared signature and call site, inert; R1 to R3; the shared test helpers; baselines | the gate; current tests unchanged but the few edits listed below |
| 1 · The zoo and the before picture | 1, from approval | the zoo's runner, adapters, fakes and stubs; one offline and one live pass; a serve mode for the owner's calls | the before table in the progress log; the owner's try 2 |
| 2 to 5 · Tracks A to D | 4 at once | A: gaps 1 and 6 (b, c); B: gaps 2, 3 and 6 (a); C: gap 4; D: gaps 8 and 9 | each: the gate, a light review, the merge, the zoo's after picture |
| 6 · The guide and the decisions | 1 | the guide's page, the decision entries completed, SECURITY.md's row, the roadmap | the gate |
| 7 · The Ole5 try | the lead, then the owner | Ole5's main through `TeamAgent`, its own venv, mock tickets | the owner's word |

- **Block 0, the base (one builder).** One change in behaviour only: after a clean run the input
  is `turn.text`, not `turn.words`, so the words of a start cut before its run began are no longer
  lost. It lands:
  - `TeamAgent`'s whole new signature (`adapters/team_agent.py`), with every check:
    `TeamAgent(graph, *, speak=None, speak_nodes=None, answer=None, inputs=None, on_pause=None,
    on_progress=None, on_start=None, on_end=None, writes=(), config=None, context=None,
    timeout_s=90.0)`; `context` is one fixed value for every run (open question 3).
    `speak=None` resolves through `speak_mode()`.
    `takes_two` decides each hook's shape.
  - The port (`domain/ports/brain.py`): `PauseVoice.after_stop`, `PauseContext`, `BrainProgress`
    in `BrainEvent`, and `TeamProgress`. Exports through `ports.py` and the package root, and
    `tests/t2_agentic_voice/test_facades.py`.
  - `agent/team_talker.py`: a `BrainProgress` branch in `_said` that says nothing, and `_theirs`
    false for it (:339-357), so mypy passes and a keep-alive never counts as their words.
  - `GraphPlan`'s new fields (`speak`, `answer`, `on_progress`, `on_start`, `on_end`, `writes`,
    and `context`, passed to `astream` as `context=`).
    `TeamCall(..., call, hooks)`. The call sites: the first `_start` awaits `hooks.seeded()`;
    `_given` is async and gets the input from `hooks.given(turn)`; the clean branch sends
    `turn.text`; `aclose` awaits `hooks.ended()` after the thread is deleted.
  - `adapters/langgraph_hooks.py`: `takes_two` and `CallHooks(graph, thread_id, call, plan)`, made
    in `for_call`. Its constructor is where Track C starts `on_start`'s thread. `given` calls
    `inputs` on the loop as today. `seeded`, `ended` and `values` do nothing without a hook, and
    raise `NotImplementedError` with one.
  - `adapters/langgraph_ledger.py`: `RunLedger(writes)`, inert: `read` notes nothing and `keeps` is
    False. `QueuedRun(..., ledger)`, with an inert default. The drive calls
    `run.ledger.read(part)` on every part.
  - `stream_modes(writes, on_progress)` and `drive(..., turn, answer)`. The drive builds
    `PauseContext` and passes it to `asked_of(interrupts, on_pause, context)`, which hands it to a
    two-parameter `on_pause`. `Asked.after_stop` is stored, unused.
  - `StreamReader(*, speak, speak_nodes, before, progress)` in place of `stream: bool`, with
    today's reading; "steps" raises `NotImplementedError`. `speak_mode()` lives in
    `adapters/langgraph_stream.py` (Track B's), with today's rule, and `TeamAgent` calls it.
  - `tests/t2_agentic_voice/team_agent/replicas.py`: the graph builders of R1, R2 and R3, with
    knobs for each track.
  - The shared test helpers the tracks need: a JSON-mode fake chat model, a gate for a sync step
    or tool, and a fake brain that sends `BrainProgress`, in `team_agent/langgraph_support.py`,
    `team_agent/fake_agent.py` and `agent/brain_support.py`. These three are then frozen like
    `replicas.py`; a later helper goes in a track's own support module (for example
    `team_agent/write_support.py`).
  - `tests/t2_agentic_voice/team_agent/test_team_agent.py`: every new check. The edits that the
    new signatures force: `test_langgraph_stream.py` (:46, :76, :105-106) builds `StreamReader`
    with `speak=`.
  - Baselines, kept beside the branch: the model inputs of the two pause-restart tests that flip;
    the closing results' "Stopped" text, byte for byte; `TeamAgent`'s refusal messages.
- **Block 1, the zoo (one builder, from approval).** Outside our repo. It writes the parts listed
  in "The agent zoo", with the library source at plan 014's worktree. Then it takes the before
  picture with each adapter's "before" arguments. The progress log gets one row per agent: what
  the caller hears, and the gaps marked. Once this plan's worktree exists, the zoo's library
  source points at it.
- **Tracks A to D (four builders at once)**, after Block 0 merges and the before picture exists.
  The lead merges them in the order A, B, C, D, the owner's order of gaps. After each merge: the
  gate, and the zoo's offline pass on the agents that show that track's gaps.
- **Block 6, the guide and the decisions (one builder).** The guide's parts above, the decision
  entries completed from what was built, SECURITY.md's brain row (the hooks and their worker
  threads), and the roadmap.
- **Block 7, the Ole5 try.**
  - Where it runs: a copy of the export at `OTRS-voice-agent/ole5-try/`, outside `team-agents/`
    and outside our repo, since Ole5 reads `ROOT/.env` and writes `uploads/` and logs under its
    root (`src/ole5_chat/config.py:10-14`, :63; `main.py:31`). `team-agents/Ole5-chatbot-main` is
    never changed.
  - Its own new venv at `ole5-try/.venv`: its requirements, `langchain`, and our library from this
    plan's branch, installed with uv and the groq override (langchain-groq declares groq below
    1.0; our library needs 1.7.0 or newer). `ragent2` is private and in no requirements file: it
    comes from the team's wheel (README step 4), if the owner places it (open question 15).
  - Its keys: the owner places Ole5's key file in `ole5-try/` themselves. We never read or print
    it. Its settings forbid extra keys, so our main `.env` cannot serve.
  - Mock tickets, made sure: the launcher sets `TICKET_API_URL` to empty, and `KB_BACKEND` as open
    question 15 decides, in the process environment, which pydantic-settings ranks above the
    dotenv file. Before serving, it checks that `ticket_client()` is the mock
    (`src/ole5_chat/tickets/client.py:60`) and stops otherwise. It prints no setting.
  - Its `TeamAgent` arguments are those a team would write: `on_start` with the identity and its
    greeting, `writes=["submit_ticket"]`, `on_progress` from its node labels, and
    `timeout_s=300`.
  - First the zoo's live turns for Ole5, then a small server script in the zoo that serves it with
    the dev page on 127.0.0.1:7868, as `poe team-agent` serves the example. The owner calls it.

Each block ends with `uv run poe check`, one light review of call-breaking or track-blocking issues
only, and its commit on plan-015-integration. At most 4 builders run at once, test workers at most
5, under the test lock and the run lock. The whole plan gets one more review at the end.

### Tests instead of measurement runs

The owner asked for tests, not long evaluations. All the tests below run offline on `FakeAgent`,
`fake_chat_model` and the helpers of `langgraph_support.py`. Each fails first on today's code,
unless it says it pins today's behaviour.

**The design replicas.** Real public agents replace the replicas the study planned for R4, R6, R8
and R9 (the owner's word on downloads). Replicas stay for the three team agents, whose code must
not run in our suite, and for designs no public repo covers.

| Replica | The design it copies | Where it lives | Built in | Gaps |
| --- | --- | --- | --- | --- |
| R1 | Web_Agent: no `messages`; sync nodes; a code approval `{kind, message, action}`; a context registry by thread id; a plain-object model | tests, `replicas.py` | Block 0 | 1, 2, 3, 4, 6 |
| R2 | inventory: sub-agents in nodes; a pause in a sub-agent's tool and in a tool called in a node; a JSON resolver; two replies; string progress; bidi numbers; a fixed Arabic proposal | tests, `replicas.py` | Block 0 | 1, 2, 3, 4, 6, 9 |
| R3 | Ole5: a JSON router; a nested `create_agent` with `submit_ticket` run by `.invoke` in a sync node; validate; finalize with one reply; a START branch; identity and greeting; a text-question approval; T-MOCK ids | tests, `replicas.py` | Block 0 | 1, 2, 3, 4, 8, 9 |
| R4 | Agent Inbox pauses (a list payload, a `{type, args}` answer, forced tool calls) | the zoo: agents-from-scratch | Block 1 | 2, 6 |
| R5 | The approval middleware, one pause per call with a `response_schema` (LangChain docs) | tests, `write_replicas.py` | Track A | 6 |
| R6 | Handoffs (`Command.PARENT`, the active agent) | the zoo: langgraph-swarm-py | Block 1 | 1, 2 |
| R7 | A supervisor with sub-agents as tools, a write inside one (LangChain docs) | tests, `write_replicas.py`; the real deepagents in the zoo | Track A; Block 1 | 1, 6 |
| R8 | An answer not in AI text (a state key, a tool's arguments) | the zoo: data-enrichment, ag-ui `shared_state` and `tool_based_generative_ui` | Block 1 | 2 |
| R9 | Another model client in a node, `Send` fan-out, a JSON reflection | the zoo: the Gemini quickstart | Block 1 | 2, 3 |
| R10 | The functional API (`@entrypoint`, `@task`) (LangGraph docs) | tests, `test_replica_speech.py` | Track B | 2 |
| R11 | A question asked by ending the run (open_deep_research's design; that repo is archived) | tests, `test_replica_speech.py` | Track B | 2 |
| R12 | A step state machine: tools return `Command(update=...)`, `current_step` across turns (LangChain docs) | tests, `test_langgraph_hooks_inputs.py` | Track C | 4 |
| Baseline | The ReAct template | the zoo: react-agent | Block 1 | 1, 2 |

**Track A** (`test_langgraph_writes.py`, `test_langgraph_pause_nested.py`, and changes to
existing files):
- F1, R3: cut after the nested submit, then "thanks". Today a rollback, "yes thanks" joined, 2
  submits. After: 1 submit, the thread kept, the model's input ends with "thanks".
- F2, `create_agent` with `writes=["create_ticket"]`: an async write cut while it runs. Today it
  starts twice. After: once, with "Stopped" for its call and the words alone.
- F3, R1 with `writes=["execute"]`: cut during execute. Today "sent" twice; after, once.
- F4, R3 with `writes=["submit_ticket"]`: submit blocked, cut, then released. Today 2; after 1.
- F5, R7: cut after the inner `book` finished. Today 2 books; after 1.
- F6, R2: a resumed pause in a sub-agent's tool, cut after "applied", then new words. Today
  `heard == ["yes", "yes and the report"]` and "applied" twice. After: `["yes"]`, once, and the
  model's input ends with the new words alone.
- F7, R2: a tool called in a node, resumed, cut after "email sent". Today 2; after 1, and the
  model's input ends with the new words alone.
- F8, R1: an approval resumed, cut during execute. Today 2 sends; after 1.
- F9: "hold on" between the question and the next words, with `after_stop`. Today the pause is
  closed. After: resumed once with the team's value, which `after_stop` built from the caller's
  next words; no new turn follows; a cut of that run is closed.
- R5: one pause per call, said through `on_pause` and answered once.
- Pins that pass today and stay: with nothing written or named, both kinds of graph roll back with
  the words joined; a sync tool that ends after the cut stays fenced; without `after_stop`, "hold
  on" closes the pause; R2's nested pause is said and resumed once.
- Flips in `test_langgraph_pause_restart.py`:
  `test_new_words_before_the_write_finished_answer_the_pause_again_from_a_fork[new words]` expects
  `heard == ["yes"]`, one "started", and inputs ending "Stopped", then "yes yes go", renamed to
  say the pause is closed. `test_a_text_pause_restarted_before_its_tool_finished_gets_the_words_joined`
  expects "asked Riyadh" once.
- `test_langgraph_call.py`: "always rolls back" is renamed "rolls back when nothing wrote",
  unchanged in behaviour.
- Facts on 1.2.22 (`test_langgraph_facts.py`): a sub-agent invoked in a sync node with no config
  streams `updates` and `tasks` parts under `("<node>:<task id>",)`, with a named tool message; a
  `tasks` start part has `input`, a result part `result`; new input on a cut resumed thread drops
  the pause and the due steps.

**Track B** (`test_langgraph_stream.py`, `test_langgraph_steps.py`, `test_team_agent_speak.py`,
`test_replica_speech.py`, `test_brain_calls.py`, `tests/t2_agentic_voice/agent/test_team_talker_waits.py`,
`test_team_talker_progress.py`, `tests/t2_agentic_voice/domain/test_brain_lines.py`):
- The reader: steps replies, and what is skipped (tool calls, tool messages, inner parts, old
  ids, JSON, `__interrupt__`); a keep-alive for every part that says nothing; JSON held and
  dropped in stream mode; "[1] See the guide." held, then said; `on_progress` parts; `replies()`.
- The defaults and the checks of `speak`, `speak_nodes` and `answer`.
- Final says "It takes ten minutes." and "Is there anything else?" as two ended texts. Today
  only the second is said.
- The `answer` hook on a graph with no `messages`; None says nothing; a raise; said before a
  pause's question.
- A hand-built router that streams JSON, then an answer node: no JSON is said. Today it is.
- The talker: a brain alive for 200 s with a keep-alive every 30 s does not time out; 91 s with
  nothing still does; the back-off's times; status lines in the working and still slots.
- The fallback line: an Arabic call says the Arabic line (today the English one); a team's own
  wording is said.
- Replicas: R1 (its answer said; 150 s of sync steps; `on_progress` from each step's `why`); R2
  (both replies said, in order, no JSON; string progress through `on_progress`); R3 (only
  finalize's text; inner steps keep a 120 s run alive; `timeout_s=300`; «أبحث…» at 2.5 s); R10 (a
  model in an `@task` said once across a resume; one in the entrypoint's body said again, pinned);
  R11 (a clarifying message, then the end, is said).
- Changes: `test_speak_final_says_the_last_answer_whole` now says the draft and the checked answer,
  with a new variant that replaces the draft by id; the slow tool test of `test_brain_calls.py`
  (:169-183) becomes the preamble, a still line, then the answer; "at most three" becomes the
  back-off. The example's tests (`tests/team_agent_example/`) stay green.

**Track C** (`test_langgraph_hooks.py`, `test_langgraph_hooks_inputs.py`):
- R3: `on_start`'s identity and greeting are the first checkpoint, and the first model call sees
  the greeting, then the caller's words.
- R3: a seed written with `as_node="finalize"` never runs the START branch, which raises on it.
- R3: a cut first turn rolls back to the seed. Today the thread is emptied.
- `on_start` runs once, on a worker thread, started at `for_call`. A cancel while it is awaited
  still writes it once. A failing one fails every turn, logged once by its type (`tests/leaks.py`).
- R1: `on_start` registers a context under the thread id, and R1's first node reads it. Today a
  KeyError. `on_end` gets the same id after the thread is deleted, even when `on_start` failed.
- `inputs(turn, values)` gets a read-only copy after the repair: R12 reads `current_step` across
  turns, and R1 resets its task keys. `inputs` runs on a thread. A start cut while it works sends
  both turns' words.
- `on_pause(value, context)`: R2's fixed Arabic proposal is said in English for an English turn.
  Hooks of one parameter stay green in the pause and call tests.

**Track D** (`tests/t2_agentic_voice/voice/session/test_brain_answer_over_question.py`,
`test_brain_numbers.py`, `tests/t2_agentic_voice/domain/test_speaking_cued_ids.py`, and changes):
- «ايه», «لا», «تمام», «اوكي» and "okay", begun over «أرفع الطلب؟» or "Shall I submit it?" or in
  its 0.3 s tail, are answered as the next turn.
- Not over an earlier clause, nor over a reply with no question; never our own echo; of two held
  words, only the first.
- R3: «ايه» over its text-question approval «أرفع الطلب؟» is answered as the next turn, and its
  T-MOCK id is read digit by digit.
- In a call with a brain: «استنى», «شوي» and «ثواني» over the question each stop it, never held;
  each said alone after it is a command that closes it; «حجمه كبير شوي» said over their reply
  stops it and reaches their agent whole; said while the agent is silent, it is answered.
- An agent without a brain: «لا» over its question is not answered, with the setting on or off;
  «استنى» said alone is answered as words, as today.
- `test_no_item_in_source.py`: the allow-list test accepts the new dated ruling for «استنى».
- Numbers with `long_ids=False`: "12000 units" and «12000 وحدة» are numbers; "order number:
  20261202", «رقم الطلب 20261202», «برقم 20261202», "#20261202", "ID 20261202", "T-MOCK-20261202-0001",
  "INV20261202", "AB-12345" and "042" are IDs. The default leaves `test_speaking.py:84-98` as is.
- A brain's clause "Stock is 12000 units, ticket T-MOCK-20261202-0001." is sent with "twelve
  thousand" and the ticket digit by digit. A library talker's still says "one two zero zero zero".
- `test_team_speech.py`: bidi marks gone (R2); "Click Send on https://www.amazon.sa/dp/B0X?ref=1."
  becomes "Click Send on amazon.sa."; 'Press «إرسال» to send.' becomes three clauses, en, ar-SA,
  en; 'Do you want «إرسال»?' still ends its last clause with "?".

**Repeated 5 times at their merge** (real time and threads): `test_langgraph_writes.py`,
`test_langgraph_pause_nested.py`, `test_langgraph_pause_restart.py`, `test_langgraph_facts.py`,
`test_langgraph_hooks.py`, `test_langgraph_hooks_inputs.py`, `test_replica_speech.py`,
`test_brain_calls.py` and `test_brain_answer_over_question.py`. Every other file runs once, in the
gate.

Then the zoo's pictures, and the owner's try of Ole5.

## Tracks

After Block 0 merges and the before picture exists, four builders work at once. Each builds
against Block 0's interfaces and the replicas, never against another track's unfinished code.
Library paths are under `packages/t2-agentic-voice/src/t2_agentic_voice/`; test paths under
`tests/t2_agentic_voice/`.

| Track | Gaps | Owns (one owner per file) | Its tests |
| --- | --- | --- | --- |
| A · Writes and pauses | 1; 6 (b, c) | `adapters/langgraph_call.py`, `adapters/langgraph_repair.py` (if split), `adapters/langgraph_threads.py`, `adapters/langgraph_pause.py`, `adapters/agent_run.py`, `adapters/langgraph_ledger.py` | `team_agent/write_replicas.py`, `team_agent/write_support.py`, `test_langgraph_writes.py`, `test_langgraph_pause_nested.py`, `test_langgraph_pause_restart.py`, `test_langgraph_restart.py`, `test_langgraph_facts.py`, `test_langgraph_call.py` |
| B · What is said, and long runs | 2; 3; 6 (a) | `adapters/langgraph_stream.py`, `adapters/langgraph_drive.py`, `agent/team_talker.py`, `agent/team_waits.py`, `agent/function_brain.py`, `domain/brain_lines.py` | `team_agent/test_langgraph_stream.py`, `test_langgraph_steps.py`, `test_team_agent_speak.py`, `test_replica_speech.py`, `test_brain_calls.py`, `test_brain_wait_lines.py`; `agent/test_team_talker_waits.py`, `agent/test_team_talker_working.py`, `agent/test_team_talker_progress.py`; `domain/test_brain_lines.py` |
| C · Per-call hooks | 4 | `adapters/langgraph_hooks.py` | `team_agent/test_langgraph_hooks.py`, `test_langgraph_hooks_inputs.py` |
| D · The caller's words and the speech rules | 8; 9 | `voice/session/yes_over_question.py`, `voice/session/brain_answer.py` (if split), `voice/session/overlap.py` (`call_words` only), `core/settings/interruptions.py`, `domain/words.py`, `domain/text/speaking.py`, `domain/text/spoken_text.py`, `voice/session/open_reply.py`, `agent/markdown_speech.py`, `agent/team_speech.py`, `docs/generated/settings.md`, `.env.example`, `apps/ole5-voice-agent/evals/allowed_in_source.toml` | `voice/session/test_brain_answer_over_question.py`, `voice/session/test_brain_numbers.py`, `domain/test_speaking_cued_ids.py`, `agent/test_team_speech.py`, `tests/ole5_voice/evals/test_no_item_in_source.py` |

- **Block 0 owns, and no track edits afterwards:** `adapters/team_agent.py`,
  `domain/ports/brain.py`, `ports.py`, `__init__.py`, `test_facades.py`,
  `team_agent/test_team_agent.py`, `team_agent/replicas.py`, and the shared test helpers
  `team_agent/langgraph_support.py`, `team_agent/fake_agent.py` and `agent/brain_support.py`. A
  track that needs a change there asks the lead, who makes it at a merge.
- **If open question 11 picks the library's list**, Track D also owns `domain/presets.py`,
  `apps/flight-voice-agent/src/flight_voice/persona.py`, `apps/agent-lab/src/agent_lab/compose.py`,
  `docs/guide/quickstart.md`, `docs/guide/writing-for-voice.md`, and the tests
  `domain/test_whole_commands.py`, `domain/test_interruptions.py`,
  `domain/test_fixed_lines_words.py`, `domain/test_words.py` and `domain/test_declaration.py`.
- **Every track may read** the whole library, the replicas and the zoo's pictures.
- **The lead owns** `docs/design/decisions.md`, the plan's file and the merges. Block 6 owns
  `docs/guide/team-agents.md`, `docs/SECURITY.md` and the roadmap.
- **Reviewers**, one light review a track, for call-breaking or track-blocking issues only: does
  the code do what the design and the baselines say, and does it keep the rulings above.

## The owner's decisions

- 2026-12-02: the owner's page "Voice for team agents: staying general" summed up the study in 10
  decisions, each a recommendation.
- 2026-12-03, on drafting plan 015 from the page's recommendations: "Yes, draft it". The draft
  adopts:
  - **1. Writes after a restart.** Close a resumed approval cut by new words instead of
    answering it again; count tool steps at any depth; let teams name their write steps.
    **This changes an earlier ruling:** plan 014's fork-back (Block 3, 2026-12-01), and D-150
    point 4.
  - **2. Speak modes.** A `steps` mode; `final` says every reply of the run; `steps` by default for
    a graph with no `model` step; `stream` stays the default for `create_agent`.
  - **3. Web_Agent.** Its working voice call on our talker stays as it is; its design becomes R1;
    `on_start` and `on_end` are built, since Ole5 needs a seed too.
  - **4. One-word answers** said over the end of their agent's question are kept and answered as
    the next turn, with no yes list, for team agents only; «استنى», «شوي» and «ثواني» join the wait
    words. The draft keeps them to calls with a brain, as D-150 point 6 rules (open question 11).
  - **5. A pause we close on "hold on".** A team may give its own value, as an option.
    **This changes an earlier ruling as an option only:** the 2026-12-02 "Close it like a stop"
    stays the default.
  - **6. Numbers of 5 or more digits** are read as IDs only when cued or joined to letters or
    hyphens.
  - **10. Live tries.** Ole5 first, on its main, with mock tickets and its own venv. Web_Agent only
    after the owner approves its install; inventory once its team shares a demo sheet.
  - It records **7** (sync agents on one thread per call: later, opt-in, when a team asks, measured
    first) and **8** (W13, planned right after this plan) as not in this plan.
  - **9** (no downloads; replicas R4 to R12) was replaced by the owner's next word.
- 2026-12-03: "I can approve downloading public agents to save time and make sure it really works
  as intended instead of building them from scratch."
- 2026-12-03: "I approve the package installs too, go ahead."
- 2026-12-03, on the approval page "Plan 015: voice for any team's agent"
  (https://claude.ai/artifact/TAHTLgmvAqGMM6otQtWp7f), with its four decisions at approval as
  recommended (plan 014 closed first and 015 built from main, the zoo outside our repo with its
  own git, `TeamAgent(context=...)` in Block 0, Web_Agent's own environment asked after the Ole5
  try): "I Approve, lets start implementing, and I want to try and test every milestone or major
  thing to ensure the quality and that we are on the same track." So each milestone below ends
  with the owner's own try ("The owner's tries").
- 2026-12-03, on what a caller hears when their run ends cleanly but gave nothing to say (a write
  done, its last step a tool call): chose "Nothing" over a short "Done.": no line of ours, and
  never the error notice, which had invited the caller to ask again (the before picture).
- 2026-12-03, on try 2: "I won't try them if they are broken now, it seems like a waste of time,
  tell me to try on the next milestone". Tries come only when fixes have landed.
- 2026-12-03, before the tracks: open questions 5 and 6 (track A), 7 to 10 (track B) and 11 to 14
  (track D) all answered as recommended ("Accept both", "Accept all four", "Accept all four").
- 2026-12-03, on the tries of tracks A and B and of tracks C and D: chose "One combined try",
  once all four tracks have merged, instead of tries 3 and 4 ("The owner's tries").

## Open questions (each asked when the work needs it, with its explanation)

**At approval** (all four answered on 2026-12-03 as recommended, by the owner's approval: "The
owner's decisions").
1. **Where plan 015 is built.** Plan 014 was not merged when this plan was drafted.
   - Close plan 014 first: its review, its ticked criteria, the owner's word on its try, and a
     fast-forward merge to main. Then build this plan from main. Each plan's history and review
     stay its own. This plan rewrites part of plan 014, so 014 should land as built first.
   - Or build on plan-014-integration now, and merge both together. It starts a little sooner,
     but the two plans' reviews and logs mix.
   - **Recommended:** close plan 014 first, on the owner's word, then build from main. Block 1
     (the zoo and its before picture) starts at approval either way.
   - **Answered:** plan 014 closed first, at 0f524e45, and this plan is built from main
     ("Where plan 015 is built").
2. **The zoo's home.** Outside our repo in `team-agents/zoo/`, with its own local git; or in our
   repo, left out of the workspace. **Recommended:** outside. Our checks, lock and suite then never
   see third-party code. The progress log keeps every picture. **Answered:** outside our repo, with
   its own git.
3. **A fixed runtime `context`.** react-agent, LangChain's own template, reads
   `runtime.context.model` (`team-agents/public/react-agent/src/react_agent/graph.py:37`).
   LangGraph gives None when no context is passed (`_coerce_context`,
   `langgraph/pregel/main.py`), so by reading the code every turn through `TeamAgent` would fail.
   `astream` takes `context` on 1.2.22. **Recommended:** add `TeamAgent(context=...)`, one fixed
   value for every run, in Block 0; a per-turn one waits for a team. The before picture confirms.
   **Answered:** `TeamAgent(context=...)` in Block 0.
4. **Web_Agent's own venv.** Does "I approve the package installs too" cover Web_Agent's own venv
   (its requirements and Playwright on the installed Edge)? A live try of it through `TeamAgent`
   browses real websites and can click and type for real. **Recommended:** read the approval as
   the zoo's packages; ask about Web_Agent's venv after the Ole5 try, in decision 10's order.
   **Answered:** the approval covers the zoo's packages; Web_Agent's own environment is asked
   after the Ole5 try. **Asked and answered** (2026-12-06, after the Ole5 try, for the owner's
   demo of this feature on Web_Agent the same day): "Approve (Recommended)", its own venv and
   live browsing; the demo is "Today", so the fastest working setup first, checked live, its
   tests and review after the demo.

**Before track A** (5 and 6 answered on 2026-12-03 as recommended: "Accept both").
5. **A cut resumed text pause** is closed too, so their agent may ask the same question again.
   **Recommended:** one rule for every pause, since a text pause can guard a write
   (`city = interrupt(...); book(city)`).
6. **The caller's words after "hold on", with `after_stop`.** Their pause is resumed with the
   team's value, built from the caller's next words. If that value is a decline that drops the
   words, their agent never hears them. Either the value is all their agent gets, and the guide
   says to carry the words in it; or, after that resumed run ends, the words also go as a new turn
   (a second run that no caller turn started). **Recommended:** the first. It is simple, and the
   team's code decides.

**Before track B** (7 to 10 answered on 2026-12-03 as recommended: "Accept all four"; the
wordings in 10 confirmed).
7. **A steps reply heard, then a cut with no write.** W2 rolls the thread back, so their agent may
   say the reply again. Or keep the thread up to the step that said it. **Recommended:** keep W2
   now; it does not hit Ole5 or `create_agent`. Revisit after the Ole5 try.
8. **Still lines.** The back-off of 10, 20, 40 s, then every 60 s, and the default `timeout_s` of
   90 s staying? **Recommended:** yes and yes. Optional: two more still wordings per language,
   said in turn, in the owner's words.
9. **LangGraph's prebuilt `create_react_agent` shape** (nodes "agent" and "tools"): default to
   stream too? **Recommended:** no. Keep the owner's rule (a `model` step only); the guide shows
   the switch.
10. **The fallback line's wordings**: ar-SA «ما أقدر أكمّل هذا الطلب في المكالمة.», ar «لا أستطيع
    إكمال هذا الطلب في هذه المكالمة.»; English unchanged. For the owner to confirm.

**Before track D** (11 to 14 answered on 2026-12-03 as recommended: "Accept all four"; in 11,
the wait words for calls with a brain only, with «استنا»; in 12, «استنى» allowed as a command
word on this dated word).
11. **The wait words' reach.** «استنى», «شوي» and «ثواني» are wait words for calls with a brain
    only, as D-150 point 6 rules (every change to a shared part applies only to an agent with a
    brain, GP-18), and as decision 4's "for team agents only" reads. Or the library's list: then
    our own agents (flight, the Ole5 app, Agent Lab) stop on them too, a third ruling change, with
    no measurement. Two preset lines would hold one and need new words (the Saudi busy notice
    «… بعد شوي.», `domain/presets.py:31-35`; the `sending` line «ثواني، …», :101-105), and two app
    lines would hold «ثواني» with no test reading them (the flight agent's
    `persona.py:80` «… ثواني بس.»; Agent Lab's `compose.py:89` «ثواني بس.»): an echo of «ثواني»
    heard alone would stop them. Either way, a wait word stops their reply wherever it is said over
    it, and «شوي» ("a bit") said alone after their question closes it, like "hold on". Whisper's
    spelling «استنا» may be added beside «استنى». **Recommended:** brain calls only; all three
    words, «شوي» kept knowing what it does; «استنا» added.
12. **«استنى» in the library's source.** Our evaluation rule says no evaluation item's text may
    appear in the product's code (`docs/design/evaluation.md`, "No item in the product"), so a
    score never measures memory. «استنى» is the whole text of two recorded items, one of them
    held out (`m07_istanna`). Its test fails until the allow list holds the word with the owner's
    words, as it holds the presets' words (2026-11-03) and the yes words (2026-11-10). **Recommended:**
    allow it: it is a command word the rule must list, not a pasted answer.
13. **The brain's working line «ثواني بس.»** (the owner's wording) then holds a wait word, as
    «لحظة من فضلك.» already does; an echo heard as «ثواني» alone may stop it. **Recommended:** keep
    it.
14. **Gap 8 for brains with no setting** (GP-18). **Recommended:** no setting. No measurement covers
    the brain path, and decision 4 ruled it.

**Before Block 7.**
15. **Ole5's try: its venv and knowledge base.** A new venv in a copy of the export (Block 7).
    The real knowledge base needs the private `ragent2` package, which no requirements file lists;
    it comes from the team's wheel. The older checkout's venv has it, but would change if our
    library went into it. Does the install approval cover this venv, and `ragent2` from the
    wheel? **Recommended:** yes; the real KB if the owner places the wheel and its login works,
    else the stub KB with its four questions. Mock tickets either way.
    **Answered** (2026-12-06): "Real KB (Recommended)". No wheel was on the laptop, so `ragent2`
    0.2.0 was copied from the older checkout's venv, which stays unchanged.

## Not in this plan

- **Gap 5, sync agents on one thread per call**, with a cancel flag and our own pool (decision 7:
  later, opt-in, when a team asks; measure the shared pool first).
- **Gap 7, W13** (decision 8: planned right after this plan). Its plan asks whether a run with a
  named write in flight may finish muted, so their state records the write (Ole5's `submitted`);
  that conflicts with W2's cancel, so not here.
- **The public clones in our repo.** They stay read only in `team-agents/public/`, and their
  packages stay out of our lock. They run only in the zoo.
- **Web_Agent's own path.** Its voice call on our talker stays as it is (decision 3). The live try of
  Web_Agent through `TeamAgent` came after the owner's approval of its own venv (open question 4,
  2026-12-06): the launcher is the zoo's, not ours, and Web_Agent's repo is unchanged.
- **inventory live.** It waits for its team's demo sheet and token (decision 10).
- **A per-turn `config(turn)` and a per-turn runtime `context`** (the study's gap 4c).
- **A `{"answer": piece}` stream part** for a raw-SDK node (the study's gap 2d), and the status
  form `{"say": ..., "status": True}` (gap 3d): `on_progress` covers status lines.
- **What stays with the teams**: their versions, text written for a screen, screen-only steps,
  resume shapes, and writes safe to repeat.

## Debt rows this plan adds (written with the plan's commit)

Written in [tech-debt.md](../tech-debt.md) with the approval commit, as TD-176 to TD-179 (plan
014's close took TD-173 to TD-175 first).
- **TD-176 · A write at the very moment of the cut.** A step that begins as the cut lands can be
  missed by the ledger, and the run rolls back. A write inside a cut step is not recorded in their
  state, since the fence drops that step's update (Ole5's `submitted` gate). Fix: W13's muted run,
  or the team keys its writes outside the thread.
- **TD-177 · `on_end` skipped on a failed setup.** A call that fails after its talker was built but
  before `aclose` never runs `on_end`, so the team's resources leak. Fix: close the brain on the
  setup's failure path.
- **TD-178 · Digits in a team's text.** A glued range ("12000-15000") is read as two IDs by the
  hyphen rule. A bare, uncued long ID (a 10-digit ticket number) is said as a number, as decision 6
  rules. Reopen it if a team's text shows one.
- **TD-179 · A steps reply said twice.** If open question 7 keeps W2, a reply the caller heard can
  be rolled back and said again after a cut with no write.

Added at the merge of the inner-writes fix and tracks C and D (2026-12-03):
- **TD-180 · An English question ending in quoted Arabic.** "Do you want «مطعم»?" is two clauses,
  so a one-word answer begun over the English part is not held as over the question. Fix:
  playback knowing which clauses share a sentence.
- **TD-181 · A sibling's pending AI reply dropped.** A finished sibling root step's text reply,
  still a pending write, is said in steps mode, but the new input after a cut drops it from the
  thread. Fix: re-send a pending AI reply the caller heard.

## The roadmap row

The approval commit adds an M14 row: "Voice for any team's agent: general across their designs",
in progress, linking `active/015-voice-for-any-team-agent.md`. Its section says that on
2026-12-02 a study of three team agents and 15 public agents found where plan 014's voice breaks.
On 2026-12-03 the owner said "Yes, draft it", and approved the downloads and installs. *Library:*
writes kept once after a restart, three speak modes and the `answer` hook, long runs kept alive,
per-call hooks, one-word answers over their question, speech rules for a team's text. *Outside the
repo:* the agent zoo. *Done when* plan 015's acceptance criteria hold and the owner's try of Ole5
passes. M13's row already says done, from plan 014's close.

## Progress log

- 2026-12-03: drafted for the owner's approval, from the owner's page (10 decisions, "Yes, draft
  it"), the owner's later word on downloads and installs, and three designs grounded in
  plan-014-integration at 5db80858. Not committed. The zoo's project already holds its lock and
  venv; no runner and no picture yet.
- 2026-12-03: three reviews (owner, code, tests) checked against the code at 5db80858; every
  confirmed "must" and "should" folded in. Still a draft.
- 2026-12-03: approved by the owner ("I Approve, lets start implementing, and I want to try and
  test every milestone or major thing to ensure the quality and that we are on the same track."),
  with open questions 1 to 4 answered as recommended. Plan 014 had closed first (0f524e45, main
  moved to it as a fast-forward). The approval commit, on plan-015-integration (worktree
  `.claude/worktrees/plan-015`, cut from main at 0f524e45), holds this file, the roadmap's M14 row
  and section, D-152 to D-157 (written from "The design" and this log, completed by the lead at
  the merges) and TD-176 to TD-179. The draft's debt rows "TD-173 onward" became TD-176 onward,
  since plan 014's close took TD-173 to TD-175; gap 6 (a) pays TD-175. Block 0 and Block 1 start.
- 2026-12-03: Block 0 built on plan-015-block-0 (worktree `.claude/worktrees/plan-015-block-0`,
  from edc2792f). It lands the shared signatures, inert, and one change: after a clean run the
  input is `TeamTurn.text`, so a start cut before its run began keeps its words. Its test failed
  first on `turn.words`.
  - `TeamAgent`'s whole signature and every check, each refusal in one line. `speak=None`
    resolves through `speak_mode()`: "final" when `answer` is given, else "stream", as before.
    `context` reaches every run as `astream(context=...)`.
  - The port: `PauseVoice.after_stop`, `PauseContext`, `TeamProgress`, and `BrainProgress` in
    `BrainEvent`. The package root exports `PauseContext` and `TeamProgress`; the `ports` facade
    exports `BrainProgress`. The talker says nothing for a keep-alive and never counts it as
    their words.
  - New modules: `adapters/langgraph_hooks.py` (`takes_two`, `with_context`, `CallHooks`) and
    `adapters/langgraph_ledger.py` (`RunLedger`, inert). The drive gives every part to the run's
    ledger, and builds `PauseContext` for a two-parameter `on_pause`. `stream_modes` adds `tasks`
    only for `writes` or `on_progress`. Until their tracks build them, `speak="steps"`, `answer`,
    `on_start`, `on_end` and a two-parameter `inputs` raise NotImplementedError.
  - Tests: the replicas in `team_agent/replicas.py` (R3 in `team_agent/ticket_replica.py`),
    pinned in `test_replicas.py`; the checks in `test_team_agent.py`; the defaults, the hook
    shapes, the pause's context and the fixed context in `test_team_agent_defaults.py`; a
    keep-alive in `agent/test_team_talker.py`. Helpers: `json_chat_model` and `json_reply`,
    `Gate` and `Gates`, `kept_alive`; `collect` and `cut` leave out keep-alives unless
    `keep_alive=True`.
  - Existing tests changed: `test_langgraph_stream.py` builds `StreamReader` with `speak=`;
    `test_facades.py` and `facade_names.py` list the new names. No other.
  - Baselines beside the branch, in `.claude/worktrees/plan-015-baselines/`: the model inputs of
    the two pause-restart tests that flip, `STOPPED` byte for byte, and the refusal messages
    before and after.
  - The gate passed: "13226 passed, 3 skipped" (`poe check`). The four files of Block 0's tests
    that run threads or real time passed 5 runs in a row ("50 passed" each, `pytest`).
  - For Track A: `adapters/langgraph_call.py` is now 322 lines, past the 300-line watch, so its
    repair moves to `adapters/langgraph_repair.py` as planned.
- 2026-12-03: Block 1 done, outside the repo (the zoo's own git, 0343e74;
  `team-agents/zoo/BEFORE.md`). 13 agents ran offline and, where allowed, live on Groq, with the
  `TeamAgent(...)` a team writes today; an independent check re-ran them offline with the same
  results, found nothing written into the clones or team folders, and no key. Every gap the plan
  names showed somewhere: 1 (deepagents', the swarm's and a resumed pause's writes ran twice), 2
  (the swarm, ag-ui subgraphs and tool UI said only our error notice; Ole5, Gemini and inventory
  read JSON aloud; data-enrichment and shared_state never said their answer in state), 3 (still
  lines to 32.5 s, then silence, the error at 90 s), 4 (react-agent's runtime context), 6 (the
  English fallback twice in an Arabic call), 8 ("Yes." or "Two." over their question dropped),
  9 (links dropped). The check found that `speak="final"` alone already makes the swarm, react
  (wrapped), ag-ui subgraphs, Ole5's greeting and Gemini sound right. New cases, now in the
  criteria: a clean run that wrote nothing we say was told as a failure (Track B: silent, the
  owner's answer); a pause with a text question skipped the team's `on_pause` (Track A: the hook
  always decides); a tool's own model text was spoken (Track B: steps says only the replies a
  step adds); JSON counted as first words, so no working line (Track B); a failure after first
  words got the cut-off notice (Track B: the error notice). Their model's own failures on
  gpt-oss-120b (agents-from-scratch's router, data-enrichment's forced tool) are theirs. The owner
  skipped try 2's calls.
- 2026-12-03: Block 0 merged into plan-015-integration (10cf6fd4), with main's settings-test fix
  (c95f2aa5). The review found two nits: `takes_two` counts a defaulted second parameter (the
  guide, Block 6, says so), and two bidi isolates written as literal characters in frozen test
  files, now escaped at the merge.
- 2026-12-03: Track A built on plan-015-track-a (from 1117b831; 451da3e8, review fixes 4d4998ee):
  writes and pauses (gap 1, gap 6 b and c).
  - The ledger reads every `updates` and `tasks` part at any depth: a tool's message, or a step or
    tool named in `writes` that began, was called or finished, keeps the run. A part LangGraph
    marks `cached` is skipped (a resumed run replays a step that finished beside the pause).
  - The repair moved to `adapters/langgraph_repair.py` (`langgraph_call.py` 322 to 203 lines). A
    cut run that resumed a pause closes it and keeps the thread, never forking back. Any other cut
    run is kept when a tool finished, the ledger keeps it, or a named write is still due at the
    root past the run's start; otherwise it rolls back as before. `Asked.anew`,
    `QueuedRun.beside` and `ThreadNow.pending` are gone. Logs: `team_agent_thread_kept`,
    `team_agent_rolled_back`.
  - Pauses: the team's `on_pause` is asked first about every pause, a text one included; after a
    stop said alone, `PauseVoice.after_stop` resumes the pause once. The review found a race: words
    cut while `after_stop` (or the stop's close) worked went to the pause's `answer`. Fixed: the
    stop is kept with the paused run until a new run begins.
  - Tests: `test_langgraph_writes.py` (F1 to F5), `test_langgraph_pause_nested.py` (F6 to F9, R5,
    R7), replicas R5 and R7 in `write_replicas.py`, `Minded` in `write_support.py`, three facts on
    1.2.22, the two planned flips. 25 tests failed first. The gate passed ("13257 passed, 3
    skipped"); the real-time files passed 5 runs in a row.
  - Left: a tool approved per call and cut while it runs (R5) goes with the words joined, though it
    runs once (added to TD-176).
- 2026-12-03: Track B built on plan-015-track-b (from 1117b831; dfb12c98, review fixes f34f9f48):
  what is said and long runs (gaps 2 and 3, gap 6 a).
  - `speak_mode()` gives "steps" to a graph with `messages` and no `model` step,
    `create_react_agent`'s shape included; "stream" with `speak_nodes`, a `model` step or no
    `messages`; "final" with `answer`. The reply rule and `whole_json` are in
    `adapters/langgraph_replies.py`. Whole JSON is never said; in stream mode a call that opens
    with "{", "[" or "`" is held to its end.
  - Keep-alives from every step's end at any depth; still lines back off at 10, 20, 40 s, then
    every 60 s with no cap; `on_progress` status lines in our slots, newest first.
    `agent/team_waits.py` and `agent/function_brain.py` were split out (`team_talker.py` 298
    lines).
  - A brain's clean run that said nothing is silent; a brain's failure is always the error notice
    (`voice/session/talker_play.py`, two lines scoped to a brain). The fallback line per language
    (`CANNOT_SAY_LINES`) pays TD-175; its row is marked paid and goes at the close, since this plan
    still cites it.
  - The review's must: a reply a step sums from its model's pieces (`AIMessageChunk`) was not said
    in steps mode. Fixed, with a typed mapping too.
  - Tests: `test_langgraph_steps.py`, `test_team_agent_speak.py`, `test_replica_speech.py` (R1,
    R2, R3, R10 pinned, R11), `agent/test_team_talker_progress.py`; the changed ones as the plan
    says. The gate passed ("13264 passed, 3 skipped"); the real-time files passed 5 runs in a row.
- 2026-12-03: Tracks A and B merged into plan-015-integration (6178ee32, de5c0c75), no conflict.
  The two tracks' folders together passed at once (`team_agent`, `agent`, `domain`,
  `voice/session`, the example: "4175 passed"). At the merge, the lead:
  - updated `TeamAgent`'s docstring (frozen) for the speak defaults and `on_pause`;
  - ruled on the review's should (an `answer` kept from an earlier turn said again before a new
    job's approval): the team clears it in `inputs`, as R1's `job_inputs` now does, and the guide
    says so; a two-turn R1 test failed first on the old inputs;
  - accepted the review's nit (a team's status line is an ordinary clause, so a repeat replays it
    and first audio is timed from it), written in D-153;
  - completed D-152 and D-153 ("As built") and added the R5 case to TD-176.
  - For Block 6, the guide must cover: the three modes and their defaults; `answer` read at every
    run's end (clear it in `inputs`); `Language.progress["cannot_say"]`; status lines pass the
    speech rules and are ordinary clauses; the back-off; `timeout_s` above the longest single
    step; a clean run with nothing to say is silent; R10's pin (a model in an `@entrypoint`'s body
    is said again after a resume, an `@task`'s is not); the restart's new rules (a resumed pause
    closed, never answered twice; a tool at any depth or a named write keeps the thread; a tool
    called in node code is named by its node); `on_pause` asked first for every pause;
    `after_stop` carries the caller's words in its value; a write in node code leaves no record
    in the root thread.
- 2026-12-03: the zoo's after picture for tracks A and B (`team-agents/zoo/AFTER-AB.md`, the
  zoo's git 6acab7e6), offline and live, on plan-015-integration at f5527e76. New `after`
  variants give the switch a team needs: react-agent `context=`, data-enrichment and two ag-ui
  agents `answer=`.
  - What changed: no write ran twice (the swarm's book_flight and deepagents' book_table once
    each). Replies inside a subgraph are said whole; no JSON is said anywhere; Ole5's rejected
    drafts and a tool's own model text are gone; `answer=` says the answer kept in state. A clean
    run with nothing to say is silent, and a failure is always the error notice. Working lines
    come where JSON came first; still lines back off (the longest silence 40 s, was 57.5 s). A
    text pause goes to the team's `on_pause` first, and the fallback line is in the call's
    language.
  - Two library problems confirmed, both track A's and call-breaking: a write that finished
    inside an inner agent was lost from the kept thread. The swarm's booking stayed inside its
    unfinished step, and deepagents' `task` call was closed with "Stopped" alone. Live on
    gpt-oss-120b, each booked again 3 times of 3, and 0 of 3 with the inner booking carried. The
    inner-writes fix, below, mends both.
  - The picture corrects the zoo's marks that read wrong: "after: gaps 2" for data-enrichment and
    shared-state (both answers were said); Ole5's "reply never said" (its seeded greeting, track
    C); the 30 s "silent" mark under the 40 s back-off step; and the gap 1 check, which counts
    only extra runs (the swarm's book_hotel ran 0 times of 1).
  - Still there, for tracks C and D: Ole5's own greeting, the swarm's one `user_id`, one-word
    answers over their question (gap 8), Gemini's dropped URLs (gap 9).
- 2026-12-03: the inner-writes fix on plan-015-inner-writes (from f5527e76; d7ff1e62, review
  fixes 411ce3a7): a write that finished inside an inner agent is carried into the thread the
  repair keeps (D-152, "As built, the inner-writes fix").
  - The ledger records what finished below the root (`inner`) and the calls each step was
    started for (`calls`). `adapters/langgraph_inner.py` reads it for `closing`; `STOPPED` moved
    there, its text unchanged.
  - A step that shares their thread (the swarm) gives its own AI calls and results, with their
    ids, deepest first; an open call is closed with `STOPPED`; a text reply is never carried. An
    open root call whose tool ran an agent (deepagents' `task`) gets `STOPPED` plus `Finished
    inside it: <tool> returned "<text>"`.
  - Two reviews. Fixed, each with a test: three musts (a shared agent one graph deeper; a shared
    step's write before a pause, its resumed run then cut; a sub-agent's write before a pause,
    the same) and one should (a shared step beside a step that ended). Also fixed: W2's rollback
    after a carry (the second review's should), and tests for each mechanism the first review
    found untested (13 mutants of the new code, all killed).
  - Tests: `test_langgraph_inner_writes.py`, `test_langgraph_inner_shapes.py`,
    `test_langgraph_facts_depth.py` (two facts on 1.2.22), R8 `shared_graph`; f5 and f9 now see
    the inner result named. Every scene booked twice on the base. The gate passed ("13321
    passed, 3 skipped"); the real-time files passed 5 runs in a row.
- 2026-12-03: Track C built on plan-015-track-c (from 1117b831; dc6efe79, review fixes
  3d81aef5): gap 4's per-call hooks, in `adapters/langgraph_hooks.py` alone (D-154, "As built").
  - `on_start` begins at `for_call` on its own daemon thread (`t2v-team-start`), while our
    greeting plays. The first run waits for it, then a shielded task writes its seed once: a
    mapping as LangGraph picks the step (their START branches run), a `StateUpdate` as its
    `as_node`. The seed is the thread's first checkpoint, so a cut first turn rolls back to it.
    A failure fails every run and is logged once by its type.
  - `on_end` runs once at the call's end, after the thread is deleted and after `on_start`
    ended, on a worker thread. Every `inputs` runs on a worker thread; `inputs(turn, values)`
    gets a read-only copy of a fresh read taken after the repair.
  - The review's should: an async `on_start` began only at the first turn. Fixed: the seeding
    task starts when the brain is made on the call's loop, as the server makes it (the probe:
    0.61 s to 0.02 s after `for_call`). A failed seed of a call never run nor ended is marked
    seen (GP-19), and the call's end deletes the thread again only when a seed write had begun.
  - Tests: `test_langgraph_hooks.py` and `test_langgraph_hooks_inputs.py` (R12 built there; R1,
    R3; R2's Arabic proposal said in English through `on_pause`). 14 failed first on the base.
    The fix's gate: "13242 passed, 3 skipped" and one flake of Ole5's first-audio cache replay
    under load (5 of 5 alone); the hooks tests passed 5 runs in a row.
- 2026-12-03: Track D built on plan-015-track-d (from 1117b831; 9f5ac4cd, review fixes 8ee084b2):
  gaps 8 and 9 (D-155 and D-156, "As built").
  - Gap 8: in a call with a brain, `YesOverQuestion` holds any go-on verdict of the caller's own
    words over their question or its 0.3 s tail, never our echo. `BRAIN_WAIT` («استني», Whisper's
    «استنا», «شوي», «ثواني») joins a brain's call words only. Agents without a brain keep D-116.
  - Gap 9: with `long_ids=False` for a brain, a run of 5 or more digits is an ID only when cued,
    named, joined to a Latin letter or a hyphen, or led by 0 ("12000 units" says "twelve
    thousand units"). Bidi marks go first; a bare URL is said as its host; a quoted Arabic run in
    an English clause is its own clause in the Arabic voice.
  - The review's must: «ايه» then «لا» over their question handed their agent «ايه». Fixed: a
    later held word that is no listening sound takes an earlier one back, so «لا» is answered.
    Its should and nits: «رقم الطلب هو N» and "Ticket N was created." are now IDs, and English
    parts beside a quoted Arabic run stay in the English voice. Left: an English question ending
    in a quoted Arabic run (TD-180).
  - Tests: `test_brain_answer_over_question.py`, `test_brain_wait_words.py`,
    `test_brain_numbers.py`, `domain/test_speaking_cued_ids.py`, changes to
    `agent/test_team_speech.py` and the allow-list test. The fix's gate: "13309 passed, 3
    skipped" and one failure, track B's test whose reply that says nothing was a bare URL, which
    track B had rewritten; the real-time file passed 5 runs in a row.
- 2026-12-03: the inner-writes fix (c528c6fe), track C (1f2276aa) and track D (8b9dc872) merged
  into plan-015-integration, no conflict. Track B's rewrite of the test that failed track D's
  gate (`test_a_reply_that_said_nothing_is_silent`, a reply of whitespace only) clears it. The
  merged tracks' folders passed at once ("4302 passed"). The owner chose one combined try after
  all four tracks ("The owner's tries").
  - For Block 6, the guide must also cover: `on_start`'s thread `t2v-team-start` runs while the
    greeting plays; a mapping seed runs their START branches, so a graph whose START routes gives
    `StateUpdate(values, as_node=...)` (Ole5: `as_node="finalize"`), or every turn fails;
    `on_end` runs after `on_start` ends; every `inputs` runs on a worker thread; `values` is a
    fresh read after the repair, a read-only copy. From track D: a bare URL is said as its site
    (the page's line on URLs); D-156's rule for numbers, in place of "said as written"; bidi
    marks and quoted Arabic; and under "Your agent's own question", any one-word answer, the
    wait words «استنى», «شوي», «ثواني» (and «استنا»), «شوي» alone closing the question, and a
    later word taking an earlier one back. The restart's carry (D-152) is already on the page.
  - SECURITY.md's brain row: the team's `on_start` runs on its own daemon thread; `inputs` and
    `on_end` run on the loop's default executor.
- 2026-12-03: the inner results' line fix merged (4b648b31, from plan-015-cap 7e4e5b6b): the
  result list keeps every named write's text past the cap (the decision log). Live on
  gpt-oss-120b, the zoo's swarm and deepagents booked again 0 times of 3, from 3 of 3. The gate
  passed at 4b648b31.
- 2026-12-03: the zoo's after picture for all four tracks (`team-agents/zoo/AFTER.md`, zoo
  2368bdc). Two library problems, each breaking those agents' calls:
  - a graph whose input schema has no `messages` (agents-from-scratch, data-enrichment) never got
    the closing results, since LangGraph's start drops every key its input lacks;
  - gpt-oss-120b writes "<br>" in a table's cells, and it was said (langgraph-swarm,
    ag-ui-subgraphs).
  - Theirs, not ours: data-enrichment's forced tool call fails on gpt-oss-120b ("Tool choice is
    required"); agents-from-scratch's router calls a tool "Router" it was not offered; the
    swarm's model books on some runs without asking.
- 2026-12-04: the two fixes, each failing first on the base (12 of its 13 tests; 29 of 66), each
  reviewed ("ready to merge", nits only), merged into plan-015-integration (99a63af4, 4f4f4300;
  D-152 and D-156, "As built"). The gate: "13476 passed, 3 skipped", coverage 98.63%; the
  restart files and the talker's waits passed 5 runs in a row. The zoo after the fixes
  (`AFTER.md`, zoo 7d96d49): the email assistant no longer offers the sent email again, no
  "<br>" is said, and every other agent says what it said before. The merged branches and their
  worktrees are removed.
  - For Block 6: refuse at `TeamAgent(...)` a graph whose input lacks `messages` given without
    `inputs` (the caller's words would be dropped); the guide's "a bare URL is dropped", stale
    since D-156; a `<br>` is a line break (on the page since 4f4f4300).
- 2026-12-04: the zoo serves an agent on another Groq model (`zoo.serve --model --effort`, zoo
  2dd513d). data-enrichment's forced tool call fails on gpt-oss-120b at every effort; llama-3.3
  and minimax refuse it, kimi-k2-0905 and qwen3-32b are gone; qwen/qwen3.8-27b at effort low ran
  it 2 times of 2, so the owner's try serves it there. Their model is theirs (D-150).
- 2026-12-06: Block 6 built on plan-015-block-6 (worktree `.claude/worktrees/plan-015-block-6`,
  from 42448374; 4365f23a): the guide, the decisions, SECURITY.md's row and the roadmap.
  - The one code change, the lead's to make in the frozen `adapters/team_agent.py`: `TeamAgent`
    refuses, in one line, a graph whose state has `messages` but whose input schema positively
    lacks them (`closing_step` names a step), given no `inputs`: 'a graph whose input has no
    "messages" needs TeamAgent(..., inputs=...) to shape its input'. A schema that cannot be read
    is taken as before. `test_team_agent_narrow_input.py`, 4 tests: the refusal failed first on
    42448374, and the other three (taken with `inputs` and heard, an input that takes
    `messages`, a schema that cannot be read) pin today's behaviour. No test, replica or the
    example built such a graph without `inputs`, so none changed.
  - The guide: `docs/guide/team-agents.md` (300 lines) rewritten for what now holds, and a second
    page, `docs/guide/team-agents-reference.md` (340 lines), listed in the guide's README, with
    every switch of `TeamAgent` and what is refused, what is said, per-call setup, what the hooks
    see and where each runs, writes, long runs, a screen-first agent and a job-style brain. They
    cover the three "For Block 6" lists; "a bare URL is dropped" and "said as written" are gone,
    and `<br>` is said once.
  - SECURITY.md's brain row: the hooks are trusted code; `on_start` runs on its own daemon
    thread; `inputs`, `on_pause`, `answer`, a `PauseVoice`'s `answer` and `after_stop`, and
    `on_end` on the loop's default executor; `on_progress` on the call's loop.
  - The roadmap's M14 section: what was built, and what is left (the owner's combined try, Block
    7's Ole5 try, the close). Its row stays in progress.
  - The decisions: D-152 (the refusal), D-153 (whole JSON never first words; R10's pin), D-154
    (`takes_two`'s defaulted parameter; `context` in the zoo), D-155 (TD-180 left) and D-157's
    "As built" (the zoo, its pictures, its serve mode with `--model` and `--effort`). D-156
    needed nothing.
  - Checks: `poe fmt`, `lint`, `types` ("no issues found in 1627 source files"), `arch` and
    `docs` passed; `tests/t2_agentic_voice/team_agent` once, "256 passed" (`-n 5`, the test
    lock), and with the over-question tests and the example's, "311 passed". The full gate runs
    at the merge.
  - The criterion "Always: ..." is ticked: the guide covers every new switch, and the decisions,
    SECURITY.md's row, the roadmap and the debt rows are current; `poe check` runs at the merge.
  - The review's must and three shoulds, each checked on the code and fixed in the guide's pages,
    in the commit after this entry's: an async `on_pause` is never awaited, so the pages say it
    must be plain and name the hooks that may be async; `nostream` silences a model in `stream`
    only; a one-word answer is held only when the reply's last sentence, text or `on_pause` line,
    ends with "?" or "؟"; a mapping seed keeps only the input schema's keys. D-153 and D-154's
    "As built" say so. No code changed.
- 2026-12-06: Block 6 merged into plan-015-integration (7869c953). The gate: "13480 passed, 3
  skipped", coverage 98.63%; the narrow-input tests passed 5 runs in a row ("17 passed" each).
  The merged worktrees and branches of Block 0, tracks A to D and Block 6 are removed. The zoo
  after Block 6 (`AFTER.md`, zoo 877cb4f): no zoo variant is refused, since every graph whose
  input drops `messages` (agents-from-scratch, data-enrichment) already gives `inputs`; built
  without them, both are refused with the one line; 24 variants of 13 agents say what they said
  before.
- 2026-12-06: Block 7, the Ole5 try (zoo 556d964, `zoo/ole5_try.py`).
  - Open question 15: the owner chose the real knowledge base. The copy is at
    `OTRS-voice-agent/ole5-try/`, outside `team-agents/` and our repo. Its own venv: its
    requirements, `ragent2`'s (torch 2.15.0, sentence-transformers 6.3.0), langchain and our
    library editable from this plan's worktree, with the groq override; `ragent2` 0.2.0 copied
    from the older checkout's venv.
  - Its key file: the owner asked the lead to copy it ("copy it yourself"), so `Ole5-chatbot/.env`
    was copied, never opened. It holds five keys of Ole5's older voice prototype, which this
    export's settings refuse (`extra="forbid"`); an edit of the copy was refused by the
    permission check, so the launcher reads Ole5's settings through a subclass that ignores
    unknown keys. Its values are its own; no setting is printed (a settings error by its fields
    and kinds only).
  - Its `TeamAgent` arguments are a team's: `on_start` (its first state as `finalize`, its
    greeting in the call's language), `inputs` (each turn as its app sends it),
    `writes=["submit_ticket"]`, `on_progress` from its own node labels, `timeout_s=300`; the
    caller hears its product's introduction as our greeting. The caller is its OLE5 customer, the
    product its knowledge base searches. Mock tickets are set and checked before anything runs.
  - Live, through `TextCall`: the knowledge base ready in 104 s. Its answers come from the real
    knowledge base, in English and in Arabic in the Arabic voice, with its labels as waiting
    lines, 15 to 60 s a turn. Its own checker rejected its drafts once and said its own fallback
    line ("Sorry, something went wrong on my side ..."), not ours. Asked for a ticket and
    answered as a caller would, it submitted one to the mock in 3 turns, once (0 tickets, then
    1). Its summary is screen-first (its prompt says it is shown), so the fields are not said:
    theirs.
  - Served on 127.0.0.1:7871 (7868 serves data-enrichment) for the combined try; the zoo's
    stand-in Ole5 on 7870 is stopped.
- 2026-12-06: the Web_Agent try (zoo 148a942, `zoo/web_try.py`), for the owner's demo the same
  day (open question 4).
  - Its copy is at `OTRS-voice-agent/web-try/`, without its git; its own venv: its requirements
    (212 packages, 11 of them downloaded, on the owner's word) and our library editable from this
    plan's worktree. Its browser is the installed Edge. Its key is the library's Groq key, put in
    its environment in the launcher's process only. Its tracing, desktop apps, shared Edge window
    and accounts are off; each process has its own SQLite file (two processes starting on one
    file hit its lock: a check's first run failed with `OperationalError`).
  - **Its browser on one thread.** Web_Agent drives Edge with Playwright's sync API, whose objects
    work only on the thread that started them, and LangGraph runs a sync step on any worker
    thread. The launcher starts each call's browser on a thread of its own, and the `Ctx` holds a
    wrapper that runs every use of it there (its helper agents' child browsers too). No library
    change: a team with a thread-bound client writes the same wrapper. A guide note may follow.
  - Its `TeamAgent` arguments are a team's: `on_start` opens the call's browser and registers its
    `Ctx` under the thread id, `on_end` closes it; `inputs(turn, values)` makes each turn a new
    task on the call's thread as its runner makes one per request (its per-task keys fresh, its
    earlier finished tasks as its `history`); `speak="final"` with `answer` (its answer, without
    the notes it adds for its screen); `on_pause` with its question as asked, its approval read
    back from its own action text, approved only by its own yes rule, never for money, a sign-in
    skipped; `on_progress` from its own step data; `writes=["execute"]`; `timeout_s=420`.
  - Live, through `TextCall`: on real sites, "Hello" (its whole graph, 15 s), the capital of
    Australia from Wikipedia, a follow-up that used the earlier answer (Canberra's population),
    and an Arabic question answered in Arabic in the Arabic voice. On its team's own local test
    site (`tests/fixtures/lab`): a booking asked by voice, its question for a name answered, its
    approval read back ("Click button Book table ... Shall I go ahead?") and approved by voice,
    the table booked once; a spoken address ("localhost port 7874, the booking page") works.
  - The zoo's scene player moves on after a second of quiet, so a long browsing run would be cut
    by the next line: the try's checks wait for the real reply instead.
  - Served on 127.0.0.1:7872 with a visible Edge window, its test site on 7873; its box added to
    the try page.
- 2026-12-06: Web_Agent's own app with `TeamAgent` as its call's brain (zoo 55044f0,
  `zoo/web_app.py`, on 127.0.0.1:8020), for the owner's demo in its own page.
  - Its page, API, database and call routes as they are; only `voice_call.make_agent` is replaced
    before its app is imported (its runtime is built at import). Each caller turn is one of its
    tasks, so its page shows it as any task: bubble, plan, steps, live picture, approval card,
    answer. Its page's narration of a voice task and its fillers are answered quietly while a call
    is on, so one voice speaks; a click on its card is used when it comes before the spoken answer.
  - Live in its page through the browser pane's fake microphone: the capital of Australia from
    Wikipedia; the lab booking with its approval card, then "Yes, go ahead." said, booked once;
    an Arabic question answered in Arabic from Wikipedia, its step lines said in Arabic.
  - **A sentence cut into turns.** Smart Turn called a pause after "port 7873," finished (0.97),
    so the line became three turns; the thread was kept (a tool had run), the library sent the
    new words alone, and Web_Agent's input replaces its `task`, so the last task lost the address.
    The team's `inputs` now puts the cut run's request first (`web_try.request_of`, when the kept
    state is still running); checked live, the last task carried the whole line.
  - **Idle.** The call ended for idleness 50 s after a 75 s task's answer: `limits.idle_s` counts
    from the caller's last words and holds off only while an answer is under way at its deadline.
    The app sets 600 s for now; the library's rule (the clock again from a brain's answer's end)
    is a follow-up with its tests, after the demo.
  - **Its page's language button** hangs up the new call too (the old call's `ended` arrives up
    to 3 s after its hang-up, and its page stops whatever call is on): its page's, not ours. The
    language is saved, so Voice again calls in it.
- 2026-12-06: the owner's combined try, the try page's seven boxes (the Web_Agent try on 7872
  skipped). The swarm, deepagents, react-agent and Web_Agent in its own page: "Good". Two
  problems and a request, each traced in the calls' event logs:
  - **data-enrichment said the same answer to every line.** Its design, not the library's: it is
    a one-shot research agent that fills one form (year, size, CEO) a run, so every sentence,
    "Thanks, that is all" too, was a new topic to research, and the zoo's search stub always
    returns Acme's page. The owner spoke each line over the last answer, so every answer was cut
    and the next began with its waiting line. The try page says so now.
  - **Ole5 opened no ticket.** Its ticket flow checks the caller's tickets first, and the try's
    mock sheet still held Block 7's ticket for the same problem, so it said "already logged
    under ticket T-MOCK-...", Ole5's own duplicate check. Fixed in the try: each command's run
    starts from new sheets (`SHEETS_DIR`, `runs/_ole5_try/sheets-<command>/`, its customers and
    values copied). The ticket scene, run twice on new sheets: the first opened none (Ole5's
    operator model called `submit_ticket` before its `show_summary` step, its own guard refused
    it, "no displayed summary is awaiting confirmation", and later turns found no draft: its
    model's choice, the words reaching it as its app sends them); the second opened
    T-MOCK-20261206120407-0001 in three turns (the request, "Yes, please open the ticket.", "Yes,
    submit it."). With Block 7's run, two of three opened a ticket.
  - **Web_Agent kept the call's language** (the owner: "for the web-agent I think the language
    mode is session. Make it detected to have language-switching."). Under the library's default
    `stt.live_language = session`, Arabic said in an English call reached it translated into
    English, and was answered in English. Both Web_Agent launchers now set `detected` (D-103, as
    Agent Lab does). Checked live in its page: an English question answered (Tokyo), then an
    Arabic question in the same call moved it to `ar-SA` (`language_by: detected`) and was
    answered in Arabic (Canberra).
  - **The call's length.** `limits.max_call_s` (600 s) would end a demo of several browsing runs;
    both Web_Agent launchers set 1800 s.
- 2026-12-06: the idle rule, the library's follow-up from the demo. For an agent with a brain,
  the time with nothing heard now starts again when its answer ends (`CallLimits.answered`,
  called from the session's `_reply_ended` for a brain's `answer` reply), never earlier than it
  would have, so a long run's answer leaves the caller the whole `idle_s`. Agents without a brain
  do not move. Test: `test_the_idle_limit_starts_again_when_the_brains_answer_ends` (it fails
  without the change); the idle setting's description and the settings reference say so. The
  session, agent and example tests pass (1450).
- 2026-12-06: the review of today's code (two reviewers, each finding put to a skeptic; call-
  breaking issues only). Confirmed and fixed: the try's `request_of` joined a task the caller
  had stopped with "stop" alone to the next request, so Web_Agent ran the stopped task again; it
  now joins nothing after a stop, as the library joins nothing then, and the stopped request goes
  into the next task's history instead (`stopped_turns`); and a test docstring line past the
  lint's 100 columns. Refuted: a cut sync step's helpers reading the next task's cancel flag
  (TD-176's known case, no call breaks).
- 2026-12-06: the guide's pages for teams rewritten (the owner: "Make sure the docs and guide are
  simple to use, informative and obvious"). Three readers (a newcomer, accuracy against the code,
  gaps from today's tries), a writer, two reviewers and a fixer, each claim checked in the code.
  - `team-agents.md` opens with a five-step quick start (the library, the keys, the one line, the
    command, the call), then the words a team meets, a "Pick your case" table from the agent's
    shape to the switch it needs, the server's settings with what each does (the call's language
    and long runs included), a checklist, what happens on a call and when the caller speaks over
    it, pauses with a whole `on_pause`, troubleshooting (what you see, why, the fix), and the
    decisions and history last.
  - `team-agents-reference.md`: a table of every switch, the refusals with their exact messages
    and fixes, the three speak modes, "A sentence cut in two" with a tested `inputs(turn, values)`
    recipe (nothing joined after a stop), and how a team's text is said.
  - Twelve review findings fixed, among them: listing both languages for `detected`; the cut
    recipe's stop and failure cases; a graph left uncompiled; what restarts a run.
- 2026-12-06: Web_Agent's own app (8020) hears and speaks with ElevenLabs, as the other tries (the
  owner: "Make the web-agent use the elevenlabs voice"; zoo c357be0). Its app reads its speech key
  from the process's variables alone and fell back to Groq; the launcher puts the library's
  ElevenLabs key there, in-process. Its health reads `elevenlabs:scribe_v3` and
  `elevenlabs:eleven_v4_turbo`.
- 2026-12-06: Closed (M14 done), after the owner's combined try and "If everything is done lets
  try to finish everything". The gate passes on plan-015-integration (13,481 tests, coverage
  98.63%). TD-175's row, paid by gap 6 (a), leaves the debt table; TD-176 to TD-181 stay open.
  Main moves to this branch as a fast-forward, not pushed. Left outside the plan: Web_Agent's
  page's language button, which hangs up the new call too (its page's race, not ours), and the
  zoo's older lint findings (the zoo has no gate).

## Decision log

- 2026-12-03 (draft): the ledger reads the run's stream at every depth, not the checkpoints. A
  scan of the checkpoints shows only what was saved before the fence closed, never that a step
  began.
- 2026-12-03 (draft): `tasks` is streamed only when a team names `writes` or gives `on_progress`.
  It adds two parts per step at every depth, which no other team needs.
- 2026-12-03 (draft): R4, R6, R8, R9 and the baseline run as the real public agents in the zoo,
  not as replicas, on the owner's word. R1 to R3 stay replicas, since team code must not run in
  our suite. R5, R7, R10, R11 and R12 stay replicas, since no public repo has those designs.
- 2026-12-03 (draft): the zoo is its own uv project outside our workspace and lock, on a newer
  LangGraph (1.2.25) than our pins (1.2.22). deepagents needs 1.2.24 or newer, and our lock stays
  as it is.
- 2026-12-03 (draft): Block 0 owns every file that two tracks need: `team_agent.py`, the port, and
  the call sites in `langgraph_call.py`, `langgraph_drive.py`, `langgraph_stream.py` and
  `langgraph_pause.py`. Calling `inputs` moves into `CallHooks.given`, so track C owns its
  behaviour without editing track A's file.
- 2026-12-03 (draft): the fallback line per language goes to track B, which owns `team_talker.py`
  and `brain_lines.py`, not to track A as first designed.
- 2026-12-03 (draft): the design's `RunSteps` in `langgraph_steps.py` is renamed `RunLedger` in
  `langgraph_ledger.py`, so it is not confused with the `steps` speak mode.
- 2026-12-03 (draft, after three reviews): the new wait words are kept to calls with a brain
  (D-150 point 6), so our own agents do not move; the zoo keeps to the public API with gates and
  the virtual clock offline; the Ole5 try runs in a copy of the export with its mock tickets
  checked before serving.
- 2026-12-03 (approval): the decision entries below are written in decisions.md in the approval
  commit, from this design, and completed by the lead at the merges, as D-150 and D-151 were. Their
  numbers were claimed after plan 014's close ("Where plan 015 is built"): at 0f524e45 the last ones
  on main were D-151 and TD-175, and no other branch claimed more.
  - **D-152 · Writes after a restart.** A resumed pause is closed, never answered again; a tool at
    any depth or a named write keeps the thread (`TeamAgent(writes=...)`); a graph with no
    `messages` may keep it. Plan 014's "Stopped" result now also closes a cut resumed approval
    and a named write. It replaces plan 014's ruled fork-back and amends D-150 point 4. The
    team's value for a pause a stop closes (`PauseVoice.after_stop`) and the fallback line per
    language amend D-150 point 5.
  - **D-153 · What is said, and long runs.** The `steps` mode and its default; `final` says every
    reply; the `answer` hook; whole JSON never said; every step's end keeps a run alive; still
    lines back off with no cap; `on_progress`. It amends D-150 points 3 and 6.
  - **D-154 · Per-call hooks.** `on_start` seeds the thread and bounds the rollback; `on_end` at
    hang-up; `inputs(turn, values)` and `on_pause(value, context)`; the hooks on a worker thread.
  - **D-155 · A brain's question answered by one word said over its end.** It widens D-116 for
    agents with a brain, with no setting. The Saudi wait words join the lists of a call with a
    brain, as D-150 point 6 rules; «استنى» enters the allow list on the owner's word. (If the owner
    picks the library's list in open question 11, it amends D-150 point 6 and rewords two Saudi
    fixed lines under plan 006's rule.)
  - **D-156 · Speech rules for a team's text.** Cued IDs in a brain's call, bidi marks removed, a
    URL said as its site, quoted Arabic in its own voice. The guide's "said as written" is
    corrected.
  - **D-157 · The agent zoo.** Real public agents run through `TeamAgent` outside our lock, on
    demand and at each merge, and never in `poe check`. It supersedes the study's "no downloads".
    For the zoo alone, on the owner's word, the clones' agent code runs, where WORKING-RULES.md
    says nothing in a downloaded repository is run; their agent-directed files, hooks, scripts
    and build files stay text only (added at the approval commit).
- 2026-12-03 (Block 0): `collect` and `cut` leave out keep-alives, so the tests written before
  them still compare what a run says once the reader gives them. `on_pause` is made a hook of
  two parameters when `TeamAgent` is made (`with_context`); `inputs` keeps a flag instead
  (`inputs_two`), since only a two-parameter `inputs` needs a read of the thread. `seeded()` is
  awaited before every run, not only the first, so a failed `on_start` fails each run. R3 lives in
  `ticket_replica.py`, exported by `replicas.py`, so both stay under the 400-line cap.
- 2026-12-03 (tracks A and B's merge): an `answer` kept in a team's state is read at every run's
  end, pauses included, and the team clears it in `inputs`. The library does not skip an answer
  equal to the last one said, since that would drop a true repeated answer and filter their words.
- 2026-12-03 (tracks A and B's merge): a team's status line stays an ordinary clause. Marking it a
  progress clause needs a flag from the talker through the session's play and history code, for a
  small gain (a repeat request and the first-audio time).
- 2026-12-03 (tracks A and B's merge): TD-175's row is marked paid, not removed, until the plan's
  close: this plan cites it, and DOC-REF fails on a citation of a removed row in a living doc.
- 2026-12-03 (the owner, "One combined try"): tries 3 and 4 become one try once all four tracks
  have merged, so the owner calls each agent once, with every track's fixes in.
- 2026-12-03 (the inner-writes fix): `tasks` parts stay opt-in. Placing what finished inside a
  call on that call needs them, so only a team that gives `writes` or `on_progress` gets it;
  without them the line goes on every open call, saying "one of the calls still open" when there
  are several. Streaming `tasks` for every team would add two parts per step at every depth for
  that one case.
- 2026-12-03 (the inner-writes fix): the result list in a `STOPPED` line keeps the text of every
  result of a tool named in `writes`, past the cap too, fills the rest with the newest results,
  up to 5 with their text in all, and names every other finished tool without its text, with a
  count (`also finished: read_file (2), ls`; plan-015-cap, 7e4e5b6b). A newest-5 cut alone could drop a write behind later
  calls (deepagents' `write_todos`, `read_file`), and `STOPPED` alone made gpt-oss-120b book
  again 3 times of 3 in the zoo.
- 2026-12-04 (the narrow input fix): the closing results go into the thread by an update only
  for a graph whose input lacks `messages`; every other graph keeps the input path. We pick the
  update's step, by the least of their code it runs: LangGraph's own pick can be its start, which
  drops them the same way.
- 2026-12-04 (the `<br>` fix): a `<br>` is a line break in any text of a brain, not in a table's
  cell alone, since a model writes it in lists too; no other HTML is read, so "a < b" and other
  tags stay as written.
- 2026-12-06 (Block 7, the owner: "Real KB (Recommended)", then "copy it yourself"): the Ole5 try
  uses the real knowledge base with `ragent2` copied from the older venv, and Ole5's own key file
  copied unopened by the lead. Its old keys are ignored by the try's launcher rather than removed
  from the file, so the file stays as Ole5's checkout has it.
- 2026-12-06 (Block 7): the Ole5 try joins the combined try's sitting, on 7871, in place of the
  zoo's stand-in, so the owner calls Ole5 once, as its team would run it.
- 2026-12-06, the owner: "Ok, is the plan done? If so I have a demo of this feature on the
  web-agent. I have to show it is working properly on it." Answered that the plan is built but
  not closed (the combined try waits) and that Web_Agent was outside it; the owner then chose
  "Approve (Recommended)" for its venv and live browsing and "Today" for the demo. So the
  Web_Agent try was built at once, checked live, and joins the combined try on 7872; its tests
  and review come after the demo.
- 2026-12-06, the owner: "Make it detected to have language-switching" (Web_Agent). Its two
  launchers set `stt.live_language = detected`; the library's default stays `session` (a
  registered value, GP-18), and the guide tells a team to pick `detected` when its callers may
  switch language in a call, `session` when each call keeps one.
- 2026-12-06 (the idle rule): the clock starts again at the end of a brain's answer only, not of
  every reply: the hold-off it extends is already a brain's alone (D-150), and agents without a
  brain keep their timing (the acceptance criterion "the rest of the library does not move").
- 2026-12-06, the owner: "Make the web-agent use the elevenlabs voice". Its app's launcher gives
  it the library's ElevenLabs key in-process; its app's own rule (Groq without that key) is
  left as its team wrote it.
