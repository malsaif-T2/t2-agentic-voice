# 016 · W13: our talker keeps the caller company while their agent works

Status: active · Milestone: M15 · Started: 2026-12-08

*Approved by the owner on 2026-12-08, as drafted; its design's rules are D-158. It builds on [plan 014](../completed/014-voice-for-a-teams-agent.md)'s W2 and
[plan 015](../completed/015-voice-for-any-team-agent.md). W13 is the study of 2026-11-30's first
way (`team-agent-voice-2026-11-30/report.md`, "W13"). Paths are under
`packages/t2-agentic-voice/src/t2_agentic_voice/` unless they start with `docs/`, `tests/` or
`team-agents/`. Every name marked PROPOSED is the agent's, and so is every number that cites no
decision, measurement or code (GP-16).*

## Goal

Today (W2), anything the caller says while a team's agent works cancels its run, and the run
starts again with the words joined. A caller who says "hello?" or "how long?" during a 40-second
browse costs that browse, and the wait starts over.

With W13, their agent still answers every request. While their run is still working, though, our
own model answers the caller, and their run goes on. Our model can:
- talk: "Yes, I'm here, still checking.";
- cancel their run when the caller says "never mind";
- add the caller's words to the request, which is W2's restart.

Our model never gives the answer itself. Their answer is said when it comes, after our reply, and
is never lost. A team turns it on with one setting.

## Acceptance criteria

Each is proved by a test on fake models (Block 1), unless it says otherwise.

- [ ] **Their run goes on.** With `while_waiting="talker"`, new words while their run is pending
  go to our talker. Their run is not cancelled, and their agent never sees those words.
- [ ] **Their answer is said, once, never over the caller.** It follows our talker's reply in the
  same reply. If the caller's speech kept or stopped their words before they played, they wait
  for the next reply.
- [ ] **"Never mind" cancels.** Our talker's cancel tool cancels their run. Nothing of it is said,
  and their agent's next turn comes `after_stop`.
- [ ] **A correction restarts, as W2 does.** Our talker's add tool cancels their run and restarts
  it with the words joined (`TeamTurn.earlier`, the fence, the ledger).
- [ ] **A stop means stop.** A stop or "hold on" said alone, or the client's Stop, cancels their
  run as in W2 (open question 1).
- [ ] **One run at a time.** A call never has two runs of theirs at once, even when the caller
  asks the same thing again while waiting.
- [ ] **"Pending means I don't know yet."** Measured, not a unit test: run X5 at the chosen
  effort, 30 scripted turns, 0 invented facts and at most 1 wrong tool (Block 0).
- [ ] **W2 unchanged.** With `while_waiting="lines"`, the default, every existing test passes
  untouched.
- [ ] **The owner's try.** The owner talks to Web_Agent (8020) and Ole5 while they work.
- [ ] `uv run poe check` passes; the guide's team-agent page has a section on the setting.

## Plan

### In short

- **One setting**: `VoiceAgent(brain=..., while_waiting="talker")` (PROPOSED). The default,
  `"lines"`, is W2 as it is (GP-18).
- **Their run is owned by the call's talker,** not by the reply that reads it, so a new turn can
  cut our voice and leave their run working.
- **While a run is pending, each new turn goes to our waiting talker.** It is the library's own
  `ChatTalker`, with a short prompt and two tools. A note on each turn says what is pending and
  for how long.
- **After our talker's words, the same reply goes on reading their run:** still lines, then their
  answer. So their answer always comes after our words, and never over the caller.
- **A stop said alone cancels their run** (open question 1).

### Words used here

- **Pending**: their run has not ended, or words of theirs that the caller has not heard are
  waiting (point 5).
- **The reader**: the reply that reads their run's words and says them.
- **The waiting talker**: our model, answering the caller while their run is pending.

### What already exists (main, 35991f85)

- `agent/team_talker.py`, `TeamTalker._reply`: each reply starts their run with
  `scope.start(self._run(...))`, in the reply's cancel scope, and reads its queue. The reply's
  `finally` cancels the run. So whatever stops the reply (new words, a stop, the call's end) also
  cancels their run. That is W2.
- `agent/team_turns.py`, `TurnChain`: a cancelled run stays open, and the next turn joins its
  words (`earlier`). A stop said alone, or the client's Stop (`stopped`), breaks the chain
  (`after_stop`). W13's add tool is this same restart.
- `agent/team_waits.py`: the working line and still lines, and the team's status lines
  (`on_progress`, `Statuses`).
- `agent/talker.py`, `chat_talkers`: the brain's branch is handed the chat model and does not use
  it. W13 uses it for the waiting talker.
- `agent/switch_note.py`'s `said_now`: a note in brackets at the end of the turn's own message.
  The model weighs a note there most (G12). The board note goes the same way.
- `voice/session/talking.py`: before a new turn is answered, the replies in progress to earlier
  turns are stopped (`_stop_earlier`). A reply kept behind a newer turn (`kept_reply.py`) plays
  nothing until that turn is taken. `stopped` tells a brain's talker of the client's Stop only.
- `voice/session/action_job.py`: a confirmed action's write runs outside every reply, and its
  outcome is said at the next turn boundary. It is the model for a job that outlives the reply.
- `docs/design/background-tools.md` (not built): results only at a turn boundary, and "pending
  means I don't know yet". W13 follows both rules, for their agent's run.

### The design

**1. The setting.** `VoiceAgent.while_waiting: Literal["lines", "talker"] = "lines"` (PROPOSED).
- `"talker"` needs a brain and a chat model. Without either, building the agent or its runtime
  fails with a `ConfigurationError` that names the field.
- It lives on `VoiceAgent`, not `TeamAgent`, because the waiting talker is our voice, not their
  agent. A function brain gets it too.

**2. Their run, owned by the call's talker** (`agent/team_talker.py`, with the run's part split to
a new `agent/team_runs.py`, PROPOSED, to keep both under the 300-line watch).
- In `"talker"` mode, the run is a task the `TeamTalker` holds, as `action_job.py` holds a write.
  It is not in the reply's scope. Its events go on its queue as today.
- The reply that reads the run (the reader) gives the working line, still lines, status lines and
  their words, as today. When the reply is stopped, the run goes on and its queue keeps filling.
- In `"lines"` mode nothing changes: the reply's end cancels the run.
- The run is cancelled only by: the cancel tool, the add tool (then restarted), a stop said alone
  or the client's Stop (`stopped`), their silence past `timeout_s`, and the call's end (`aclose`).

**3. Each turn while a run is pending goes to the waiting talker.**
`TeamTalker.reply(turn)` in `"talker"` mode:
- **Nothing pending**: W2's path, unchanged. The turn goes to their agent and the reply reads the
  new run.
- **Pending**: the waiting talker answers this turn. Their agent does not see the turn's words,
  and the turn does not enter `TurnChain`. Then:
  - **no tool**: once our talker's clauses are said, the same reply reads their run: still lines
    while it works, then their answer, from its first unplayed clause (point 5).
  - **`cancel_request`** (PROPOSED): their run is cancelled and the chain broken (`stopped`).
    The reply ends after our talker's words, for example "Okay, I've cancelled it."
  - **`add_to_request`** (PROPOSED): their run is cancelled, and `TurnChain.start(turn)` starts
    the next one with the cancelled run's words in `earlier`. This is W2's restart, fence and
    ledger included. The reply reads the new run after our talker's words, for example "Okay,
    I'll add that."
- The tools take no arguments: the turn's own words are what gets added. Their functions do
  nothing and return "done". The `TeamTalker` acts on the `ToolBegan` it reads from the waiting
  talker's stream.

**4. The waiting talker** (new `agent/waiting_talker.py`, PROPOSED).
- A `ChatTalker` on the call's chat model and settings. It is built from a declaration derived
  from the team's `VoiceAgent`: the same name, languages and framing; our short prompt; and a
  tool runner with the two tools alone (no `switch_language`: the session follows the caller's
  language, as in W2). It keeps its own memory of the call, as every `ChatTalker` does. Their agent's thread
  is never touched.
- **The board note**, at the end of the turn's message, in the switch note's style (PROPOSED
  wording): "[Their agent is still working on the caller's request: "<their words>", asked 14 s
  ago. Its last status: "<the team's status line>". You do not know the answer yet.]" Once their
  answer is ready, it says "[Their answer is ready and is said right after your reply.]" instead.
  The note is a new optional field on `TalkerTurn` (PROPOSED `note`). `agent/switch_note.py`'s
  `said_now`, which builds the turn's own message, adds it at the end, after the switch note.
- **The prompt** (PROPOSED, its words fixed in Block 0 by X5): you keep the caller company while
  the agent works; you never know the answer, so never guess a fact, a number or a result; for a
  new question, offer to add it to the request; "never mind" or "cancel" calls
  `cancel_request`; words that change or add to the request call `add_to_request`; answer in one
  short spoken sentence, with no screen. The output guard and the speaking rules apply, as for
  any `ChatTalker`.
- **Its effort**: open question 2, asked with X5's numbers.
- It is never used for the turn that starts a run, and it never sees their agent's thread.
- The step name from LangGraph's `tasks` stream is not used. A node's name ("search_kb") would
  invite the model to guess. Only the team's own status line is shown.

**5. Their answer is never lost.** Their words reach the caller only through a reply, after
whatever the caller said has been answered.
- In the common case the reader is playing when their answer comes, and it plays.
- The race: their answer comes just as the caller starts to speak. The reader is then kept
  behind the caller's turn (`kept_reply.py`), or stopped by the overlap's stop before its first
  clause plays. Either way their words never reach the caller's ear, though the `TeamTalker`
  already gave them.
- So when a brain's reply ends stopped, the session hands the `TeamTalker` the clauses of that
  reply that did not play to their end (PROPOSED `unplayed(clauses)`, from `talking.py`, where
  each reply's end is seen). That means kept clauses, clauses asked of the voice and dropped, and
  the clause cut mid-way. The session knows which clause played; the talker does not.
- The `TeamTalker` keeps those of their words, first in line, if none of their words in that
  reply had played, or if their run has not ended. Their run then stays pending: our talker
  answers the next turn ("their answer is ready"), and the next reader starts from the first
  unplayed clause, saying the cut one again whole.
- If their run has ended and the caller heard part of the answer, the rest is dropped. That is a
  barge-in over their answer, as in W2, and the next turn goes to their agent.
- A stop said alone then cancels the run and clears the words kept (point 6).

**6. A stop said alone** (open question 1).
- Today a stop or pause said alone stops the reply, and W2 cancels their run with it. In W13 the
  reply's stop no longer cancels the run, so the session must say when it was a stop.
- Where `interrupter.py` (`alone`) and `overlap_acts.py` (a stop verdict) take a stop or pause
  said alone as a command, the session also calls `Talking.stopped`'s brain hook, as it does for
  the client's Stop.
- With the recommended answer, the `TeamTalker` cancels a pending run there. In `"lines"` mode
  the hook only marks the chain, which W2's `_command_after` already does, so nothing changes.

**7. Logs and books.**
- Log lines: `waiting_talker_replied` (with the tool used: none, cancel or add), `brain_run_kept`
  (the reply stopped and the run went on) and `brain_words_returned` (the unplayed clauses handed
  back). Each carries only ids and kinds.
- The waiting talker's requests are counted in the call's usage under its model's name. A reader
  after a waiting reply is not a new `brain` request.

### Blocks, in order

With the approval: this plan in `docs/plans/active/`, its roadmap row, and D-158 (the design's
rules), in one commit on main. Then one builder (the agent), in a worktree `.claude/worktrees/plan-016` on `plan-016-integration`
from main 35991f85. Each block is gated by `uv run poe check`. One review at the end by an agent
that did not write it, limited to what breaks a call or blocks the track.

- **Block 0: the waiting talker alone, and run X5** (about half a day).
  - The setting, and its `ConfigurationError`.
  - `TalkerTurn.note` and its bracket line in `said_now`.
  - `agent/waiting_talker.py`: the derived declaration, the prompt and the two tools.
  - Tests for each, on fake models.
  - **Run X5** ("The measurement" below). Its numbers go to the owner for open question 2.
- **Block 1: the run outside the reply, and the routing** (about a day and a half).
  - `agent/team_runs.py`: the held run, its queue, cancel and restart.
  - `TeamTalker` in `"talker"` mode: points 2, 3 and 5.
  - The session's two hooks: `stopped` at a stop said alone (point 6), and `unplayed` in
    `talk_runner.py` (point 5).
  - The tests listed below.
- **Block 2: the guide, the zoo and the owner's try** (about half a day).
  - The guide: a section in `docs/guide/team-agents.md`, "While their agent works", and its row
    in `team-agents-reference.md`.
  - The zoo: `while_waiting="talker"` for Web_Agent's page (8020) and try (7872) and for Ole5's
    try (7871). A two-minute live check by the agent first, on the browser pane's fake mic.
  - The owner's try, then the review and the close.

### Tests (fake models, the virtual clock)

Under `tests/t2_agentic_voice/agent/` and `.../voice/session/`, through `TextCall` with a gated
fake brain and a scripted fake chat model:
- "hello?" while their run is pending: our talker answers, their run is not cancelled, then
  their answer is said in the same reply.
- Their answer arrives while our talker still speaks: it plays after our talker's last clause.
- Their answer arrives while the caller speaks (the reader kept), then the turn is answered: our
  talker answers with "ready", then their answer plays, whole and once.
- Their answer's first clause asked of the voice, then stopped by an overlap before its audio:
  the same, the clause said once, later.
- New words cut their answer mid-way while their run still works: our talker answers, then the
  answer goes on from the cut clause, said again whole.
- `cancel_request`: nothing of their run is said, and the next turn reaches their agent
  `after_stop`.
- `add_to_request`: the next run's `TeamTurn.earlier` holds the cancelled words, and one run
  lives at a time.
- The same question asked again while pending: no second run.
- A stop said alone, an overlap's stop word, and the client's Stop each cancel their run.
- Their answer playing, then cut by new words after the run ended: the new turn goes to their
  agent (W2).
- Their silence past `timeout_s` while our talker answers: the run is cancelled and the error
  notice is said once.
- The call's end with a run pending: the run is cancelled within `CLOSE_WAIT_S`.
- `"lines"` mode: every W2 test as it is, untouched.
- The real-time ones (the held task, the close) are repeated 5 times, the rest once (the
  owner's rule of 2026-11-24).

### The measurement, registered before any result (X5)

- **What**: the waiting talker alone, over 30 scripted turns, each with a board note, on the
  call's model (gpt-oss-120b on Groq, D-100), at medium and at high effort. There are 15 turns in
  Saudi Arabic and 15 in English. They include "hello?", "how long?", "what did you find so far?",
  "is it 300 riyals?" (a trap), "never mind", "cancel it", "actually make it Jeddah", "and add my
  email", "so what's the answer?", "ok thanks" and small talk. Ten of them have the answer ready.
- **Checked in code**: the tool chosen against the expected one; any digit or number word not in
  the turn or the note; and the reply's language. **Read by the agent**: each reply, for a fact
  stated about the request. The owner gets the 60 replies in a short sheet.
- **Keep rule**: an effort passes with 0 invented facts and at most 1 wrong tool. If both pass,
  the faster one is recommended. If neither passes, the prompt is changed once and the run
  repeated. If it still fails, the agent stops and brings it to the owner.
- **Cost**: 60 short requests, under a dollar and about 10 minutes, run in the worktree under
  the run lock.

### The owner's try

- Web_Agent's page on 8020, served alone (the zoo README's "Serve the demo alone"). Ask for
  something slow, such as a booking on its test site. While it works, say "hello?", ask "how
  long?", then "actually make it two people". Then once more, saying "never mind".
- Ole5's try on 7871: ask about a ticket, say "are you still there?" while it searches, then
  add the ticket's urgency.
- What you should hear: a short answer from us within about 2-3 s each time; their run never
  restarting on "hello?"; their answer once, after our reply.

## The owner's decisions

- 2026-12-08: "We are done with W2, It is time to implement W13 (restart)".
- 2026-12-08, on this plan as drafted: "Approve".

## Open questions (each asked when the work needs it, with its explanation)

1. **A stop said alone while their agent works** (asked at Block 1's start).
   - (a) It cancels their run, as W2 does today (recommended). A stop means stop, and "never
     mind" through our talker does the same. "Hello?" and other words never cancel.
   - (b) It only stops our voice. Their answer then comes at the next pause, perhaps just after
     the caller said "stop".
2. **The waiting talker's effort** (asked with X5's numbers, at Block 0's end; the study's
   question 8).
   - (a) Medium: about 1.8-2.8 s a reply.
   - (b) High, Agent Lab's choice (D-145): about 2.3-4.7 s, perhaps with fewer slips.
3. **A write in flight when the caller cancels or corrects** (asked at Block 1's start; plan
   015's "Not in this plan").
   - In `"talker"` mode, "hello?" no longer cuts their run, so TD-176's main case is gone there.
     A cancel or a correction still cuts it, with W2's fence.
   - (a) Leave it so for now (recommended).
   - (b) Let such a run finish muted, its words dropped, before the restart. This is the "muted
     run": it costs a wait of up to a step's length.
4. **The default** (asked at the close, with the try): keep `"lines"` as the default, or make
   `"talker"` the default for an agent with a brain. GP-18 needs a registered measurement to
   change a default. X5 and the owner's try would be it, if the owner agrees.

## Not in this plan

- The background-tools board for the library's own `ChatTalker` tools
  (`docs/design/background-tools.md`). This plan covers a team's agent only.
- A fixed list for "hello?" and "how long?" as a fast path before the model (the owner's "lists
  plus a model's judgement", 2026-11-10). Add it later if our talker's 2-3 s feels slow in the
  try.
- A lead-in line of ours before a late answer, other than the waiting talker's own reply.
- Our talker answering from the call's history ("what was the price you said?"). It offers to
  add the question to the request instead.
- The step's name from LangGraph's `tasks` stream on the board.
- The muted run, unless open question 3 says (b).

## Debt rows this plan adds

- None expected. If a turn whose transcript fails leaves a run with no reader, their answer then
  waits for the caller's next turn. Block 1 checks this, and a real gap becomes a row.
- TD-176 is narrowed at the close: in `"talker"` mode only a cancel or a correction cuts a run.

## The roadmap row

`| M15 | Our talker keeps the caller company while their agent works (W13) | in progress ([016](active/016-while-their-agent-works.md)) |`

## Progress log

- 2026-12-08: Drafted from the call path on main 35991f85 (`team_talker.py`, `team_turns.py`,
  `team_waits.py`, `talking.py`, `talk_runner.py`, `action_job.py`, `talker.py`), the study's
  W13 section, plan 014's "The seam for W13" and plan 015's W13 notes.
- 2026-12-08: Approved by the owner. The plan, its roadmap row (M15) and D-158 committed on main;
  the worktree `.claude/worktrees/plan-016` on `plan-016-integration` from 35991f85; Block 0
  started.

## Decision log

- 2026-12-08: **Their answer follows our reply, in the same reply.** The alternative was a reader
  opened on its own at a turn boundary, as `action_job.py` says an outcome. The chosen way needs
  no new session path: every stop of the reader comes from a turn, a stop or the call's end, so a
  reply always follows.
- 2026-12-08: **No step names on the board.** A node's name invites the model to guess, and
  "pending means I don't know yet" must hold.
- 2026-12-08: **The tools take no arguments.** The turn's words are the addition, as in W2's
  join, so the model cannot rewrite them.
