# 020 · A talker in front of a worker

Status: active · Milestone: M17 · Started: 2026-12-16

## Goal

An app can put our talker in front of a slow worker (a browsing agent, a long job) and the call
feels like one assistant: the talker always knows what the worker is doing, speaks up by itself
when the worker needs something or is done, takes typed words into the same conversation, and
steers the work in the middle. The first app is T2's Web Agent, whose voice and chat the owner
wants redone "using our package from scratch"; everything built here is general.

## Acceptance criteria

- [ ] `VoiceAgent(board=...)`: the app's note is read afresh for every talker turn, ends the turn's
      message, and its figures count as evidence for the output guard. A slow or failing note never
      holds or breaks a reply.
- [ ] `VoiceRuntime.live_call(call_id)` gives a handle with `speak_up()` and `typed(text)`. Each says
      how its turn ended: said (and how much was heard), silent, cut, dropped or failed.
- [ ] The talker never speaks up over the caller, over its own reply, or in the seconds after its own
      question. If the caller speaks first, the app's turn is dropped.
- [ ] Typed words never confirm an action; typed while a read-back waits, they withdraw it and are
      answered. An app can withdraw a waiting read-back (the step was approved by a button).
- [ ] For an agent with a board: "stop" or "wait" said alone while the agent is silent reaches the
      talker; a short answer said over the end of the talker's question is answered; a quiet caller is
      not hung up while the agent speaks up.
- [ ] Nothing changes for an agent without a board: its requests and events stay byte for byte.
- [ ] An example, a talker in front of a pretend job, runs with one command, with voice and typing in
      one page.
- [ ] The owner's tries pass, and the wording comparison below is read and ruled.
- [ ] `uv run poe check` passes, and the docs this plan touched are updated.

## The owner's decisions

- 2026-12-16: "Yes, start it", on the proposal: one talker for all words in and out, a note of the
  job's true state before each reply, speaking first, buttons straight to the job.
- 2026-12-16, on sending the caller's exact words to the worker: "Maybe this not a better approach,
  because STT is not perfectly reliable, so the talker can word things better. Lets try both."
  So the example carries the words in three ways behind one switch, and they are compared.

Used until the owner says otherwise: "stop" alone pauses the job and the talker asks whether to
cancel or carry on; a different job beside a running one is asked about once; a typed message in a
call is answered aloud.

## Plan

The branch holds plan 018 (and plan 016, which it is built on), merged in, since both change the
same session files: the owner's try of this plan is also theirs. Nothing here lands on `main`
before the owner's word on all three.

- **Block 0, the interfaces** (one agent): `domain/board.py` (`Board`, `BoardContext`), the
  declaration's field, `TalkerTurn.app`, `core/app_turns.py` (`AppTurnEnd`), the runtime's handle,
  the session's events, with stubs.
- **Track A, the talker:** the board read and bounded, its place in the message, its evidence; a turn
  the app started (no caller's words), what it may offer and how silence is taken.
- **Track B, the call:** the app's turn from the runtime to the session and back; the free moment;
  typed words; a read-back withdrawn; the lone stop; the answer over a question; the idle limit.
- **Track C, the example:** `examples/worker-desk/`: a pretend browsing job played by a chat model,
  the desk between it and the talker, the tools, the page.
- **Block 2, the comparison** registered below, then the owner's live try.

### The app's turn

The speech-to-text bridge numbers every turn. An app's turn is numbered by it too, at the moment it
begins, so stops, kept replies, history, reports and the idle clock treat it as any other turn. Its
record says it came from the app, and never reads as the caller's speech. It begins at a free moment:
no reply in progress, every turn of the caller's closed and transcribed, no read-back waiting, and,
after a reply of the talker's that asked something, not before a few seconds of quiet. The note is
read then, so the words are never older than the moment they are said.

On an app's turn the talker is offered the actions (which ask the caller and wait for their spoken
yes) and the tools that only read, never a tool that writes: nobody asked for anything.

### The three ways of carrying the words

- `caller`: the words as heard. The tool takes no text.
- `talker`: the talker's own wording, written into the tool.
- `both`: the words as heard, then the talker's reading, labelled.

## The measurement, registered before any result

- **Question:** which of the three gives the worker the caller's meaning most often, and which lets
  something through that the caller never said?
- **Data:** 60 requests to a web agent written for this (20 English, 25 Saudi, 15 mixed), each with
  its job, the lines before it and what it must mean: 20 new jobs, 20 changes, 20 answers to an open
  question (names, emails, phones, dates, places, choices); and 15 lines that must send nothing
  ("what did it ask?", a hesitation, words for someone else). Spoken by text-to-speech, half of them
  under noise, and heard through the pages' default speech-to-text, so its mistakes are real ones.
- **Arms:** the three above, the talker's model and settings as the example runs them; each request
  three times.
- **Judged:** exact values in code (an email, a phone, a number, a date); the rest by a model given
  the true words, the job and what the worker received, blind to the arm: same meaning, something
  lost, or something added. Every "added" is read by the agent.
- **Keep rule:** the arm with the most "same meaning", if it adds nothing the caller did not say more
  than once in the set. A difference under 5 requests of 60 is a tie, and then `both` is kept, since
  it loses nothing. The owner's ear decides over the numbers.
- **Also counted** in 30 turns during a running job ("how long?", "found anything?"): facts the
  talker states that the note does not hold. Expected 0; more than 1 sends the note back to work.
- **Limits:** synthetic voices, and a pretend worker. **Cost:** a few dollars.

## Tracks

| Track | Owns |
| --- | --- |
| A | `agent/`, `domain/board.py`'s rules, `tests/.../agent/` |
| B | `voice/`, `api/`, `core/app_turns.py`, their tests |
| C | `examples/worker-desk/`, its tests and task |

## Progress log

- 2026-12-16: the plan written and the worktree made from `main` at 6a76ee39 with plan 018 merged
  (conflicts in three documents only). The study, two designs and two critiques behind it are in the
  session's notes (`web-agent-talker-2026-12-16`).

## Decision log

- 2026-12-16: milestone M17, and decision numbers from one past the next free one (the 163rd on):
  another active branch holds the ones between.
