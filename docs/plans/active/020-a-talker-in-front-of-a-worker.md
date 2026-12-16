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

Block 0 laid down every interface below; a track fills in its own side and edits only its own files.
A track that needs a change in another's file asks the lead for it. Paths are inside the library's
package or its tests (`tests/t2_agentic_voice/`) unless they begin elsewhere.

| Track | Owns |
| --- | --- |
| A, the talker | `agent/`; `domain/board.py`; `core/conversation.py`; `actions/` (the marker of a tool that writes). Tests: `agent/`, `actions/`, `domain/test_board.py`, `core/test_conversation.py`, `test_no_action_baseline.py` and `fixtures/`. Guide: `tools-and-actions.md`, `writing-for-voice.md` |
| B, the call | `voice/`; `api/`; `testing/`; `core/app_turns.py`, `core/call_report.py`, `core/events.py`, `core/tracing.py`, `core/tracing_tts.py`; the rest of `domain/`, if a rule of the call must move. Tests: `voice/`, `api/`, `testing/`, the same `core/` modules' tests, `app_turn_fakes.py`, `fakes.py`, `fake_session.py`, `session_fakes.py` and their tests, the loopback and browser tests. Guide: `concepts.md`, `browser-client.md`, `testing.md` |
| C, the example | `examples/worker-desk/`; `tests/worker_desk_example/`; its `worker-desk` task in `pyproject.toml` (a task must name a module that exists) and that task's row in `CLAUDE.md`; a guide page, `docs/guide/talker-and-worker.md`, and its row in the guide's index |
| The lead | this plan, `harness.toml`, `uv.lock`, the library's `__init__.py` and `events.py` facade with their name tests, `docs/design/`, `docs/SECURITY.md`, the roadmap |

The seams, each with the side that fills it:

- **The note.** `VoiceAgent.board` is declared and checked. A reads it as the turn's request is built
  (a `BoardContext`), cleans and caps it, and puts it in `TalkerTurn.note`. The session never reads it.
- **The app's turn, to the talker.** B hands A a `TalkerTurn(app=True, words="")`. A answers with
  clauses, a read-back, or no clause at all: `ReplyDone` with nothing said is silence, which B plays
  as silence on an app's turn (today `voice/session/talker_play.py` says the error notice). In the
  heard history such a turn is a `PastTurn` with words "", which already reaches no message.
- **The request, from the app.** `LiveCall` (done) calls `Calls.app_turn` and `Calls.withdraw`
  (`VoiceCalls` hands both to `voice/app_turns.py`, whose two functions B fills in). They hand the
  session `AppTurnAsked` or `WithdrawAsked` and wait for its answer or the call's end. Calls that join
  a waiting `speak_up`, and the free moment, are the session's.
- **The turn's number.** The session gives `OpenAppTurn(source)`; the speech-to-text bridge answers
  with one `AppTurnOpened(turn_id)`, None while a caller's turn is open. `SessionCommands` takes it as
  `open_turn`; B wires that to the bridge in `voice/pipeline.py`, and into `testing/text_side.py`.
- **The records.** B emits `AppTurnBegan(source)` before the turn's other events, and sets
  `TurnRecord.source`; both leave a call with no such turn's events and report as they were.
- **In tests.** `TextCall.speak_up(urgent=False)` returns the `AppTurnEnd` (a stub that B fills in). Until
  then A tests through `ChatTalker.reply` and C against its own fake of `LiveCall`.

## Progress log

- 2026-12-16: the plan written and the worktree made from `main` at 6a76ee39 with plan 018 merged
  (conflicts in three documents only). The study, two designs and two critiques behind it are in the
  session's notes (`web-agent-talker-2026-12-16`).
- 2026-12-16: Block 0, the interfaces: `domain/board.py` and `VoiceAgent.board` with its checks,
  `TalkerTurn.app`, `core/app_turns.py`, `LiveCall` with `VoiceRuntime.live_call`, the entry point's
  `app_turn` and `withdraw`, three session events and one command, `AppTurnBegan` and
  `TurnRecord.source`, and the empty member `examples/worker-desk`. What is still a stub raises
  NotImplementedError: `voice/app_turns.py` for a live call, and `TextCall.speak_up`.
- 2026-12-16: Tracks A, B and C merged, in that order. One conflict, in the text call's evidence:
  both tracks had given it the board's notes. Kept: the talker's own list, so the call's check takes
  a note as the model was given it, cleaned and cut. Joined at the merge: a speak-up names the
  language the call is held in now (the session left it out, so after a switch by a tool the news
  would have come in the old one); `call.live` in a text call, for the app's own code; and the
  example's prompt, which asked for the news before the answer where the library's rules ask for the
  answer first.
- 2026-12-16: the whole path in text, fourteen scenes on the example
  (`tests/worker_desk_example/test_whole_call.py`): the real session, talker, tools, guard, desk and
  worker on one clock, only the model and the job's moves scripted. News told by itself and once; a
  short line on a long job; a change in the middle; a question asked, answered, and answered over
  its own end; an answer begun before its question refused; a step approved by one spoken yes, in
  both languages, and by the button; "no, three people" taken as a change; "stop" in silence; typed
  words over a reply; a cut result told again. D-163 and D-164 written.
- 2026-12-16: one call on the example's page in the browser pane, spending nothing: the real
  runtime, WebRTC, desk and page, with the library's fake speech-to-text and text-to-speech, a
  scripted model and job, and a silent microphone. A request typed and answered aloud; the question
  asked by itself, its answer typed; the step read back by itself and approved with the button
  (`read_back_withdrawn`); the result told by itself within the same second. Each of the five turns
  ended `said`. No real model or voice has played a part yet.
- 2026-12-16: the review's nine findings, each real, each with a failing test first. In the library:
  typed words keep a confirmed action's outcome that has not sounded yet; a sentence the guard held
  back counts as not heard in `AppTurnEnd.played`; the note on a claim held back no longer tells an
  agent with a board that nothing was done. In the example: news counts as told by the share heard,
  however the reply ended; an order is told from a repeat by its turn and reading, so "two" answers
  two questions and two jobs in one breath both run; a request said in two pieces goes whole, in
  `caller` and `both` (this had to be before the comparison); "stop" over a reply pauses the job and
  the talker asks; a new job the person let go stays gone; and the job that waits can be dropped by
  voice and on the page. The desk's bookkeeping went to `turns.py` and `jobs.py`. The gate: 14136
  passed, 3 skipped. Scripted models only: whether a real one rewords a held claim, or picks the
  right job to cancel, is for the owner's tries.
- 2026-12-16: the first real model on it, gpt-oss-120b, 85 lines as they were written (the
  comparison's 75, and ten where a different job is asked for while one runs, added at the owner's
  question), each scored in code by what reached the job. As merged: at high effort 6 of 8 replies
  ran out of room while the model thought; at medium 18 of 25 right, the rest mostly "I'm on it"
  with no tool called. Four changes, each from what was seen: effort medium; the note ends by asking
  for the tool before the words; a tool's answer no longer calls the job "waiting for the person";
  the steps and "no result yet" went behind `task_status`, since nearly every reply recited them.
  After: 46 of 48 on the hardest kinds, all 20 changes passed on, the first clause at 1.5 s (median).
  Low effort was quicker (0.8 s) but made up a match time and a gym. Also tried on 25 lines:
  qwen3.8-27b 13 right, minimax-m2.7 21 with a made-up weather report. OpenAI's models could not be
  tried: every request was refused as limited, as when the account had no credit.
- 2026-12-16: **the comparison, as registered.** Same meaning, by two blind judges who agreed on all
  241 texts: `caller` 121 of 180 plays, `talker` 119, `both` 117; by request (two plays of three) 41,
  41 and 39 of 60. Under 5 apart, so a tie, and by the keep rule **`both` is kept**. On clear sound
  79, 75 and 76 of 90. The talker's wording almost never mended a mishearing (Amman, Jazan, a family
  name and two emails stayed wrong), and in `talker` and `both` it dropped the first half of one
  email. Added by the talker, beyond what speech-to-text made up: 0, 4 and 5 plays, in `both` beside
  the true words. So neither of those two met the rule's "no more than once in the set" on its own;
  `both` is kept by the tie, and the owner may choose otherwise. `caller` ended 8 plays in the
  error line, the others none. The 45 lines that must send nothing sent nothing in each.
- 2026-12-16: **whole conversations with both real models** showed what single lines did not: "after
  it" was promised and never queued, "stop" alone cancelled the job, the same question was heard
  twice, and beside a running job the talker made up the weather, the price of gold and phone news.
  Prompt wording did not cure it; four changes of structure did. The line to say goes in the order
  itself and ends the reply (`ToolResult.say`, D-166); every answer is a tool, `just_talk` among them,
  which names why; a question not asked yet is off the note of the person's own turn; and code
  refuses to cancel on "stop" alone. Before, beside a running job: 10 of 26 requests called no tool,
  three of them answered with a made-up fact. After, 94 requests with and without a job: 93 right,
  none made up. The 85 lines: 82 right, the first words at 0.9 s (median, p90 1.7 s, speech-to-text
  not counted).
- 2026-12-16: **the registered 30 questions about progress**, every answer read, three runs of the
  last versions: 0 invented facts in two, one guess ("a little left") in the third, within the rule.
  3 of the first 30 ended in the error line, the model calling tools until its requests ran out; the
  tools' results now say to speak, and 1 of 48 of the hardest such questions still does.
- 2026-12-16: **live calls on the page**, English and Saudi, with clips played in place of a
  microphone: the talker begins 1.9 to 4.0 s after the clip ends (2.3 in the middle), "stop" pauses, "carry on"
  resumes, no question is heard twice, a typed answer joins the call, a spoken yes approves. Found and
  fixed: "After it." was read as no answer to the job's question, so the choice about a new job is a
  tool of its own (`choose_job`, 53 of 54 short choices and other words right; 12 of 24 before);
  an Arabic caller's spoken email moved the whole call to English, in any app of the library's
  (`short_reply`, domain/language_switch.py, now leaves addresses and words with digits out); the
  pretend agent's approvals read out every field for 20 s, and it asked for the same one twice.
- 2026-12-16: **one independent review** of those changes, each finding tried by a second reader:
  nine held, all mended with a test. In the library: a tool's last words held back by the guard are
  asked for again with no tool offered (the order could go twice); a language switch beside a tool
  keeps the tool's words (a caller asking for English heard the error line); one word beside a number
  («أبغى 16GB») moves the call again, which the mending of the email had stopped. In the example: news
  counted as told by a reply that never said it, a step or a result then told by no one; the open
  question is asked again after "carry on" and after a choice; the new job is kept in the talker's
  wording too, and through "sorry, what?"; a question cut three times is back on the note. One more,
  a spelled-out address with more parts, was taken along. Measured after: facts and wishes 46 of 47
  (the miss asked the right question in words), the choice 36 of 36, three whole conversations with
  no doubled question and no made-up fact; one wish ("Only Lenovo") was first only acknowledged, and
  passed on with the next answer.

## Decision log

- 2026-12-16: milestone M17, and decision numbers from one past the next free one (the 163rd on):
  another active branch holds the ones between.
- 2026-12-16 (Block 0): the app's turn opens by one event of its own (`AppTurnOpened`), not by the
  caller's `TurnOpened` to `Transcribed` replayed, as a text call's typed turn does: those would write
  speech times into the recording and count a speech-to-text request that never went.
- 2026-12-16 (Block 0): a new event says a turn was the app's, rather than a field on the old ones,
  whose JSON stays as it was. The report's `TurnRecord.source` is left out of its JSON for speech.
- 2026-12-16 (Block 0): a mistake of the app's code raises InvalidRequestError (`speak_up` with no
  board, typed text that is empty or over 4,000 characters); a call that has ended never does.
- 2026-12-16 (the merge): the board's note stays out of the output guard's rule A, as the design
  said (D-163, "Set aside"). The cost is seen in one scene: after a button's approval, "I have booked
  your table" is held back and said again in other words, one model request later. The example's
  prompt and the guide say how to avoid it. For the owner's tries: if replies are lost to it, rule A
  needs an answer of its own for an app's word.
- 2026-12-16 (the review): "stop" said over a reply pauses the job too, as "stop" in silence does by
  the rule above; the page's button that stops the voice does not. The other reading, that over a
  reply it only means "be quiet", is the owner's to choose in the tries: it is one method of the
  desk (`_hold`). A stop over a step's read-back stays the talker's (the owner's stop ruling).
- 2026-12-16 (the review): in `caller`, two jobs in one breath are one job: the words as heard hold
  both, and the tool takes no text to tell them apart.
- 2026-12-16 (the review): after "instead of it, or after it?", the new job's words go before the
  person's next turn only. If that turn is neither (a hesitation), they are let go, and in `caller`
  the job has to be asked for again.
