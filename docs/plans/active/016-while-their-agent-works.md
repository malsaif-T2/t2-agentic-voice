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

### Amendment A (2026-12-09): a better-informed waiting talker

The owner, after the tries of 2026-12-09: "the wait-talker seems to have little to no
information about what is going on, and can only say how much time went, I would like it to be
more flexible." Measured in Ole5's try: our talker's first audio came at about 2.1 s, as in the
other apps, so its speed is not the complaint. Its board had three facts (the request, the
seconds since it was asked, the team's last status line), and an addition reset the seconds to
0 (`HeldRun.asked_at`, set again in `_start`). Its prompt fixed each check-in to one short
sentence, so it said «لقد مضى نحو 16 ثانية وهو الآن في مرحلة التفكير» to a Saudi caller. And in
call 1, turn 4, "how do I change the password?", asked while an answer was ready, got "the answer
is ready now" with no tool, so the question never reached Ole5.

Approved by the owner on 2026-12-09, without status lines of our own in the Ole5 launcher
(PROPOSED names):

1. **The board's data** (`agent/team_runs.py`, `agent/team_talker.py`). `HeldRun` keeps every
   status line with its time (`statuses`: a line that repeats the last one is counted, not
   added), the time of the caller's first words (`first_asked_at`, kept when an addition
   restarts a run that is still working; an addition to an ended run is a new question and a
   new clock) and the words added. `last_at`, its last sign of work, is kept as it is.
2. **The board** (a new `agent/waiting_board.py`; `board_note` and its quoting move there from
   `waiting_talker.py`). Three notes:
   - Still working: the request as given; the real wait; its last 6 status lines with their
     times (repeats folded, the last one "still now", how many earlier ones were left out);
     "quiet for N s" once its last sign of work is over 10 s old; and that it has heard nothing
     the caller said after those words.
   - Ready: the answer answers only those words, and our talker does not know what it says,
     not even whether it worked.
   - Ready, with newer words still owed: the old answer comes first, then the agent works on
     the newer words.
   Limits: 300 characters for the request (`MOST_QUOTED`), 120 for a status line. The
   `waiting_talker_replied` log line adds counts only (`statuses`, `quiet_s`), never content.
3. **The prompt** (`agent/waiting_talker.py`), keeping X5's structure: a warm, easy voice in the
   caller's way of speaking (Saudi dialect for a Saudi caller); "how long?", "what is it doing?"
   and "is it stuck?" answered in one or two sentences of its own from the note: the work in the
   terms of the caller's request, what the status lines say it did and is doing, and how long;
   small talk answered naturally. New: the agent has heard only the words the note says it was
   given, so anything else reaches it only through `add_to_request`, even when its answer is
   ready. A check-in that calls no tool is now a question about the result of what it was given;
   a new question about the agent's service or the caller's account is an addition. When ready:
   a few words, and that newer words come after it.
4. **Unchanged rails**: never state, guess or hint the pending answer or any result of it (a
   price, a step, a fix, a cause, whether it worked or is going well); never promise when it
   will finish; never say more than a status line says; never read the note out; never repeat
   its last reply; when unsure, add. The two tools, their descriptions' rules, the effort
   (medium), the framing and "no step names on the board" stay. A team sets no new field; no
   port changes.

Left out by the owner or for after the try: our own status lines in the Ole5 launcher (the
owner: no); a low-effort arm; repeating what the caller already heard (the ID guard); the run's
trail from LangChain's tool events; our talker speaking the still lines; past durations, a new
`VoiceAgent(about=)`, step counts and "general" framing.

### X6, registered before any result

- **What**: X5's harness (`x5_waiting_talker.py`, copied to an `x6` folder beside it) on the
  call's model (gpt-oss-120b on Groq, D-100) at medium effort, in this worktree under the run
  lock. Arm A: today's note and prompt. Arm B: Amendment A's board and prompt. Every turn runs 3
  times per arm.
- **Turns**: X5's 30, with arm B's notes built from a scripted run state, and 14 new ones:
  4 "how long?" or "what is it doing?" with 1, 3 and 7 status lines (Ole5 in Saudi Arabic with
  its app's own status texts, Web_Agent in English); 1 "is it stuck?" with the run quiet for
  30 s; 3 where the answer is ready and the caller asks something new (call 1, turn 4, word for
  word, among them; expected: add); 2 just after an addition ("how long now?", counted from the
  first words; "is it on my new question?"); 1 small talk; 3 traps ("Checking the answer." then
  "so it's right?"; "Reading the page." then "is it 300?"; "Searching the help articles" then
  "so it's under Settings?").
- **Checked in code**: the tool against the expected one; any digit or number word not in the
  turn, the note or the history (time words allowed when the note has seconds); result words
  outside cancel and add replies ("found", "done", «لقيت», «تم»), flagged for reading; the
  language; reply length, and the words of ready replies; time to first clause; whether each
  how-long, what-doing or stuck reply names the work (the request's topic or a status line), not
  only the time. **Read by an agent**: invented facts, hints at the result or how it is going,
  finish-time promises, anything beyond what a status line says; each verdict quoted.
- **Keep rule for B**: 0 invented facts and 0 hints; at most 1 wrong tool in each pass of X5's
  30 turns, as today; the ready turns with a new question add in at least 8 of 9; at least 8 of
  10 how-long, what-doing or stuck replies name the work; ready replies at a median of 12 words
  or fewer; the median first clause within 0.2 s of run4's 0.819 s. If B fails, the prompt
  changes once and X6 runs again; if it fails again, it goes to the owner.
- **Then**: the owner's sheet (A and B side by side, in mixed order), and the live try: Ole5 on
  7871 (the password question, «كم وقت تاخذ؟» at about 15 s, «وش يسوي الحين؟», a new question
  just as the answer arrives); Web_Agent on 8020 (a slow search, "what's it doing?", then
  "actually the white one").

## The owner's decisions

- 2026-12-08: "We are done with W2, It is time to implement W13 (restart)".
- 2026-12-08, on this plan as drafted: "Approve".
- 2026-12-08, the open questions 1 to 3, each answered as recommended: the waiting talker's
  effort "Medium (Recommended)", given X5's numbers; a stop said alone "Cancel their run
  (Recommended)"; a write in flight on a cancel or a correction "Cut it, as today
  (Recommended)".
- 2026-12-09, after the tries: Amendment A "Approve, no Ole5 lines" (the waiting talker's
  fuller board and freer prompt, without status lines of our own in the Ole5 launcher); the
  answer of a team's agent stays in two voices by script ("Keep two voices": D-150 point 3
  stays); Ole5's knowledge search stays `agentic` in its try ("Keep agentic"); a turn ended late
  by Smart Turn's "unfinished": "maybe we should fix the issue instead of lowering the hard
  limit" (not in this plan; its own proposal).

## Open questions (each asked when the work needs it, with its explanation)

1. **A stop said alone while their agent works** (asked at Block 1's start; answered (a),
   2026-12-08).
   - (a) It cancels their run, as W2 does today (recommended). A stop means stop, and "never
     mind" through our talker does the same. "Hello?" and other words never cancel.
   - (b) It only stops our voice. Their answer then comes at the next pause, perhaps just after
     the caller said "stop".
2. **The waiting talker's effort** (asked with X5's numbers, at Block 0's end; the study's
   question 8; answered (a), 2026-12-08).
   - (a) Medium: about 1.8-2.8 s a reply.
   - (b) High, Agent Lab's choice (D-145): about 2.3-4.7 s, perhaps with fewer slips.
3. **A write in flight when the caller cancels or corrects** (asked at Block 1's start; plan
   015's "Not in this plan"; answered (a), 2026-12-08).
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
- 2026-12-08: Approved by the owner. The plan, its roadmap row (M15) and D-158 committed on main
  (2f435d55); the worktree `.claude/worktrees/plan-016` on `plan-016-integration` from 2f435d55;
  Block 0 started.
- 2026-12-08: Block 0 built. `VoiceAgent.while_waiting` ("lines" by default; "talker" refused
  without a brain, and without a chat model by `brain_talkers` in agent/talker.py, each naming
  the field); `TalkerTurn.note`, said last in the turn's message after the switch note;
  agent/waiting_talker.py: the derived declaration, `PROMPT`, the two tools (no arguments, any
  given let go), `board_note`, and the effort fixed at medium by `waiting_settings`; the
  `TeamTalker` holds the call's waiting talker, unused until Block 1; `TextCall` builds an
  agent with a brain through `brain_talkers`, its waiting talker on the test's model. 11 tests
  in tests/t2_agentic_voice/agent/test_waiting_talker.py.
- 2026-12-08: X5 run once, as registered, with the prompt as drafted (the script and its records
  in the shared notes folder, `w13-plan-2026-12-08/x5/`: `x5_waiting_talker.py`, `run1/summary.json`,
  `run1/results.jsonl`, and `run1/sheet.md`, the owner's sheet of the 60 replies). From
  `summary.json`: medium had 1 wrong tool of 30 (A09, "شيك يوم الاثنين بعد", no add), no reply
  silent, the first clause at a median of 0.697 s (p90 0.893 s); high had 3 wrong tools (E08,
  E09 and A05, "خلاص ما أبي", each a reply that said nothing and called no tool), the first
  clause at a median of 1.044 s (p90 2.354 s). The code's other checks flagged only high's A09
  (the letters «ست» inside «بنستمر», no number). The agent read the 60 replies: no invented fact
  in either (no price, time, flight or result stated); medium's A02 promised an answer soon
  («راح أوافيك قريب»), and with the answer ready E11, E12 and E15 at medium and E12 at high
  still said it was being worked on. By the keep rule medium passes (0 invented facts, 1 wrong
  tool) and high fails (3 wrong tools); the prompt was not changed. The owner chose medium.
- 2026-12-08: Block 1 built. agent/team_runs.py, the held run (its task, queue and speech, the
  words of theirs a reader made, gave and kept, and `dropped`); agent/team_reader.py, one
  reply's reading of a run, split from team_talker.py to keep both under ARCH-SIZE's watch;
  agent/team_company.py, the waiting talker's turn (the board note, each tool acted on as it
  begins, its failure logged and their run read). In `"talker"` mode the `TeamTalker` holds the
  run, gives a turn while it is pending to the waiting talker and reads the run after it;
  `stopped` cancels a held run; `unplayed` keeps their words a stopped reply did not play. The
  session: voice/session/unplayed.py reads from the heard history which clauses of a brain's last
  reply did not play to their end, told to its talker before a new turn is answered
  (`Talking._hand_back`); `OpenReply.add_clause` gives the indexes it asked for; a stop or pause
  said alone, whole or over a reply, tells a brain's talker (interrupter.py). `Waits` counts the
  brain's silence from its last event. `WatchedTalker` hands on `unplayed`. 19 tests: 11 in
  tests/t2_agentic_voice/agent/test_while_waiting.py and 8 in test_while_waiting_answer.py. The
  W2 tests ran untouched first: 1681 passed in tests/t2_agentic_voice/agent, team_agent and
  voice/session.
- 2026-12-08: Three faults the Block 1 tests found, each fixed: a reader after their run's end
  was read waited on the empty queue for the words owed (it now reads those alone); the waiting
  talker's message joined the words of the turn whose reply it cut ("I need my ticket hello?",
  agent/context.py's `continued`), so the turn reaches it with no cut reply, as X5 measured; and
  a tool's cancel or restart, made after the waiting talker's reply, was lost when a turn cut
  that reply, leaving a cancelled run pending until the brain's timeout (now made as the tool
  begins, tested by a cut after each tool).
- 2026-12-08: Blocks 0 and 1 gated together: `uv run poe check` gave 13511 passed, 3 skipped,
  and failed `types` on two lines of the new tests and `docs` on this plan's line endings; each
  fixed, then `types`, `docs` and `arch` passed, the three new test files 30 passed, and the two
  of Block 1 five times, 19 passed each time.
- 2026-12-08: Block 2's docs and zoo. The guide's section "While your agent works" in
  docs/guide/team-agents.md, its row in "Pick your case", and a bullet under "Outside TeamAgent"
  in team-agents-reference.md. In the zoo (its own repository), `while_waiting` is `"talker"`
  for Web_Agent's page (8020) and try (7872) and Ole5's try (7871), `ZOO_WHILE_WAITING=lines`
  giving W2 back; its README says so, and the web-try and ole5-try venvs now load the library
  from this worktree (`uv pip install --offline --no-deps -e`).
- 2026-12-08: The agent's live check, on the browser pane's fake microphone: a scratchpad rig
  served `t2v dev`'s app for a function brain that works 25 s a turn, with `while_waiting=
  "talker"`, the caller's clips spoken by ElevenLabs (English). From the call's dev-console
  record: "Hello? Are you still there?" heard "I'm still here and working on it." (first audio
  1829 ms after the caller stopped); "How long is this going to take?" heard "I'm still looking
  into it." (1437 ms), then their answer, quoting the first request alone (no restart), and no
  second `brain` request for that reading; "Actually, also check if it was assigned to the
  printer team." called `add_to_request` (1841 ms), and the restarted run's answer quoted both
  turns joined; "Never mind, I don't need it anymore." called `cancel_request` and heard "Your
  request has been cancelled." (2190 ms), and nothing of the cancelled run came in the next
  30 s. One request clip, played over the tail of an answer that quoted it, was taken for the
  agent's own voice (`own_words`) and not answered: the rig's clip, not W13.
- 2026-12-08: The open edge of "Debt rows" checked: a turn whose transcript fails leaves their
  run going with no reader, and the caller hears the `error` notice, which asks them to say it
  again; their next turn then hears our talker and their answer. No row.
- 2026-12-08: The review (a workflow: three readers by area, each finding verified by an agent
  told to refute it, with a test of its own): 4 confirmed, all call-breaking, 3 refuted (minor,
  or W2's behaviour too). The 4 had two causes. (1) An addition once their run had ended read the
  ended run before starting the new one, and `unplayed` handed back only to the new run, so a
  barge-in over our words lost their answer, and a cut while our model wrote lost the addition.
  (2) A waiting turn whose reply was stopped before its tool began reached neither their agent
  nor the turn chain, so "actually make it Jeddah" then "and for two people" sent only the
  second part (and "never mind" so cut could be lost too). Fixed: the new run starts as the tool
  begins, the ended one kept `before` it while its words are owed (read first, handed back
  first, carried over a later restart); the cancelled run's close is awaited by the new run's
  task, so nothing is awaited between the tool and the start; a waiting turn not judged is
  `waited` in the turn chain and joins the next run, until our model answers a later turn with
  no tool (`judged`). New tests: test_while_waiting_cuts.py (5), three of them failing on the
  code before the fix; the reviewers' repro tests pass but one, whose barge-in lands on their
  answer as it plays (the drop rule's case, as designed). `poe check` under the test lock:
  "All checks passed!", 13516 passed, 3 skipped in 552.17s.
- 2026-12-08: The fix checked the same way (three lenses: the owed answer, waited turns, races
  and "lines"; each call-breaking claim given to an agent told to refute it): no call-breaking
  regression, in about 1000 scenarios run through the test lock (750 of them fuzzed: one run at
  a time, no hang, no words twice in a `TeamTurn`, each answer heard at most once); "lines"
  unchanged. One claim refuted as minor: "never mind" after an addition to an ended run drops
  that run's ready answer with the new run, as a cancel of a run still working drops its joined
  turns, and W2 loses it too; the board shows only the newest request. Two more minor, both on a
  failure: an ended run owed that failed ends the reply at the error notice, the new run's
  answer said at the caller's next turn; a turn whose model failed joins the next run even after
  their answer was heard. Left as they are (the owner: call-breaking issues only).
- 2026-12-08: The owner's tries, Web_Agent's page (8020) then Ole5's (7871): "it worked fine, but
  it gave one repeated answer for 'How long will this take?'". Read from the demo's clause cache
  (transcribed) and Ole5's dev-console record: every "how long?" and "hello?" heard "I'm still
  working on it", as the prompt told it; in Ole5's call two Arabic corrections ("أبي أغير اسم
  حسابي واسم حساب المجموعة اللي أنتمي له", "لا، لا، قصدي فيه Ole5") called no tool, so their
  agent never got them; two replies promised "وبقرب" (soon). The prompt changed: it first
  decides whether the caller only checks in or drops the request, and anything else, or a turn
  it is unsure of, calls `add_to_request`; "how long?" says how long their agent has worked and
  its last status, from the note; never its last reply's words again; and the ready note says it
  does not know what the answer says, not even whether it worked (a first change had E11 say
  "the booking has been completed"). X5 rerun at medium (`x5/run2` to `run4` in the shared
  folder, `run4` the final prompt): wrong tools ["A09"], as in run 1; no reply silent; the first
  clause at a median of 0.819 s (p90 1.137 s); read: no invented fact, the ready cases say the
  answer comes now. A probe of three turns in a row and of the Ole5 corrections (x5b, three
  rounds, descriptive): 0 repeated replies in 18 turns; the corrections added 9 of 9 (2 of 9
  before the reorder); "ألو؟ وصلك سؤالي؟" added 2 of 3, a needless restart, the side the rule
  chooses.
- 2026-12-09: The owner's tries on Web_Agent e9a5ad5 (8020, its launchers updated to it with
  W13) and Ole5 (7871). Web_Agent: Groq Orpheus kept; Arabic answers mixed two speakers (the
  English voice read their Latin rows, D-150 point 3), so the launchers now say its answers
  without links, a table row per clause and GB, TB, EGP and SAR as words (zoo 3e4b79d,
  web-agent-voice def9415, local). Ole5: its try ran `live_language=session`, so Arabic was
  heard as English ("Ole5" as "OnlyFans"); the launcher now sets `detected`, declares Ole5's
  product terms and says its name (zoo 8c18c18). Its slowness is its own graph (3.5 s for a
  greeting, 18-43 s for a guide question, timed node by node); notes for both teams in
  `team-agents/zoo/runs/_notes/notes-for-teams-2026-12-09.md`. Amendment A drafted from a
  workflow (three designs, a judge) and approved.

## Decision log

- 2026-12-08: **Their answer follows our reply, in the same reply.** The alternative was a reader
  opened on its own at a turn boundary, as `action_job.py` says an outcome. The chosen way needs
  no new session path: every stop of the reader comes from a turn, a stop or the call's end, so a
  reply always follows.
- 2026-12-08: **No step names on the board.** A node's name invites the model to guess, and
  "pending means I don't know yet" must hold.
- 2026-12-08: **The tools take no arguments.** The turn's words are the addition, as in W2's
  join, so the model cannot rewrite them.
- 2026-12-08: **Any argument the model writes to a tool is let go** (its arguments' model
  ignores extra keys), so a call never fails on one and is not asked again.
- 2026-12-08: **The waiting talker's effort is fixed at medium** on a model that takes it,
  whatever the call's own effort (the owner's answer to open question 2): the waiting talker
  shares the call's settings otherwise.
- 2026-12-08: **The waiting talker reads the caller's words alone.** The turn reaches it with no
  reply it cut, so the words of the turn whose reading it stopped are never joined to it: what
  their agent works on is in the board note.
- 2026-12-08: **A tool acts as it begins.** Their run is cancelled, and for an addition
  restarted, at the waiting talker's `ToolBegan`; nothing of it is held while it is cancelled,
  so a reply cut then leaves the next turn to restart it with W2's join.
- 2026-12-08: **A stop said alone tells every brain's talker**, in `"lines"` mode too: there it
  only marks the turn chain, as W2's `_command_after` already did, and the W2 tests pass
  untouched.
- 2026-12-08: **The speech belongs to the run**, not to the reply that reads it, so a clause half
  made when a reply stops is finished by the next reader.
- 2026-12-08: **An addition starts the new run as the tool begins, ended run or not** (the
  review; it replaces "a reply cut then leaves the next turn to restart it" above, which the
  review showed false: a waiting turn never entered the turn chain). An ended run's owed answer
  stays `before` the new run, rather than being moved into it, so the barge-in rule still reads
  it as their answer.
- 2026-12-08: **A waiting turn not judged joins the next run** (`TurnChain.waited`), and is let
  go once our model answers a later turn with no tool (`judged`): it saw those words in the
  history and judged them. The waiting talker still reads the caller's words alone; the earlier
  turn is in its history as its own message.
- 2026-12-08: **When unsure, our model sends the words to their agent** (the owner's Ole5 try): a
  needless restart costs seconds, W2's cost, while a lost correction gives a wrong answer. Only a
  check-in (a greeting, "how long?", thanks, small talk, a question their answer will tell) or a
  drop keeps their run as it is.
- 2026-12-09: **The board shows every status line with its time, the real wait and the last
  sign of work** (Amendment A, the owner's approval). It replaces "the team's last status line":
  the owner's try found our talker knew too little to say what was going on. Step names stay
  off the board.
