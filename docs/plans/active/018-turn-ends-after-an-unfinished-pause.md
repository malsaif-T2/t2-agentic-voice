# 018 · Turn ends after a pause Smart Turn called unfinished

Status: active · Milestone: M9 · Started: 2026-12-09

*Approved by the owner on 2026-12-09, after the study of late turn ends (a workflow over every
live call log on the laptop, its judge's proposal). It is built on plan 016's branch, so the
owner's zoo tries have W13 too, and merges after plan 016 closes. Paths are under
`packages/t2-agentic-voice/src/t2_agentic_voice/` unless they start with `docs/`, `tests/` or
`team-agents/`. Every name and number marked PROPOSED is the agent's, not a measurement's
(GP-16).*

## Goal

Smart Turn judges each pause once, from the sound alone. When it calls a pause "unfinished",
nothing looks again: the turn ends only after `turns.smart_turn_stop_ms` of silence (3000 by
default, 2000 in the zoo), so the caller's words show and the reply starts 2.2-3.2 s after they
stop, against about 0.95 s for other turns. Measured over 630 live turns of every app from
2026-11-18 to 2026-12-09: 52 (8.3%) ended so, mostly short set phrases (yes/no 30%, thanks 25%,
greetings 18%, turns of 1-2 words 18% against 7% for longer ones). In all 52 the caller said
nothing after the pause. On those turns the library also drops the speech-to-text request it
sent at the pause and sends the same audio again at the close, about 0.6 s more. Lowering the
threshold or the silence limit is not the fix (the owner: "fix the issue instead of lowering the
hard limit"): these verdicts are mostly confident (median p 0.13), and a lower limit cuts real
mid-sentence pauses. This plan keeps the pause's request (Fix 1) and adds a second look at the
pause that reads its words (Fix 2).

## Acceptance criteria

- [x] **Fix 1.** With `turns.early_at_stop` on, a pause called unfinished keeps its request; a
  turn the silence then closes with no new speech takes that request's words, with no second
  request, and the language that request decided. Speech resumed drops it, as today. Tests on
  fake providers prove one request and the right language.
- [x] **Fix 2.** With the PROPOSED `turns.second_look` on (off by default, GP-18), a pause called
  unfinished is looked at again after `turns.second_look_ms` of silence (PROPOSED 1200, the
  owner's choice) after the detector's stop: empty words or words the filter for text from
  silence drops (D-063) end the turn as heard nothing; the word lists end it when its words are
  plainly complete and keep waiting when plainly open; the call's own chat model judges the
  rest within a 1 s timeout; a failure or timeout keeps today's wait. Never during a read-back
  awaiting its answer (D-119's longer wait), never for an overlap. Tests on fake models and the
  virtual clock.
- [ ] **The zoo launcher** turns both on, and records the owner's own tries
  (`privacy.record_audio`), with each second look logged (by list, model or empty; its words in
  dev only).
- [x] **Measured before the owner's try** (the registered measurement below).
- [ ] **The owner's try** on the zoo, judged by the keep rule below.
- [ ] D-120 amended, a decision for the second look, the guide's turn-taking page and
  `docs/generated/settings.md` updated; `uv run poe check` passes.

## Plan

### Fix 1: keep the pause's request (amends D-120)

Why it was dropped: D-120 (plan 010's 2.2) chose, when Smart Turn calls a pause unfinished, to
drop the request sent at the detector's stop and undo the language it decided, since the caller
was expected to go on; the next stop sends again with all the turn's speech. The case where the
caller does not go on, and the silence closes the turn, was not handled: the close sends the same
audio again (plus about 0.3 s of silence), so its words are the same, 0.55-0.76 s later. It is
not an accuracy matter. (D-120's text says the dropped request "is cancelled"; the code never
cancels it, it runs out unhanded, `voice/stt_held.py`.)

- `voice/stt_held.py`: on unfinished, keep the request (`turn.ahead`) unhanded instead of dropping
  it; new speech after the stop drops it, as today. At the silence's close with no speech after
  the stop (`turn.ahead_starts == turn.starts`), the turn's own request reuses it, as the hold
  already does for a complete verdict. The language that request decided is set again.
- The streaming path (D-122) gets the same rule where it applies.
- The call report's speech-to-text time for such a turn is counted from the close.

### Fix 2: a second look at the pause (PROPOSED names)

- New `domain/pause_words.py`: per language, the word lists. Complete: the words end in "?" or
  "؟", or the whole text is a greeting, thanks, yes/no or a goodbye. Open: the words end in a
  filler, "and", a preposition, an article, a comma, a hyphen or digits mid-read, or they are
  "wait" or "give me a second" (and their Arabic forms). Lists are the fast path only (the
  owner's "lists plus a model's judgement", D-069, D-082).
- A pause judge beside `voice/session/yes_ask.py`, on the call's chat model at low effort (the
  path the overlap judge uses): the agent's last line and the caller's words, answered
  complete or not, within a 1 s timeout.
- `voice/turn_hold.py`: after an unfinished verdict, at `second_look_ms` of silence after the
  detector's stop, the look runs on the kept request's words (Fix 1; it waits for them up to the
  silence limit). Complete or empty: the turn ends then; otherwise the silence limit stays the
  last resort. New speech cancels the look.
- Settings, off by default: `turns.second_look: bool = False`, `turns.second_look_ms: int =
  1200`. Needs `early_at_stop` on.
- A log line for each look: its way (list, model, empty, kept waiting, failed) and times; its
  words only in dev.

### The zoo launcher

`team-agents/zoo/zoo/serve.py`'s `TURNED_ON`: `turns.second_look` on and
`privacy.record_audio` on, for the owner's own tries.

### Blocks, in order

1. Fix 1, its tests, D-120's amendment. Gate.
2. Fix 2: the lists, the judge, the hold's look, the settings, its tests, the decision, the
   guide. Gate.
3. A review by agents that did not write it (correctness of the turn's end and its words, a
   turn never lost or doubled); fixes; gate.
4. The offline measurement; the zoo launcher; then the owner's try.

## The measurement, registered before any result

- **Offline (before the owner's try)**: a new `poe eot` arm (PROPOSED) transcribes each stop (a
  small speech-to-text spend) and runs the second look on the golden dev set and on the
  recorded live calls (the main checkout's `var/recordings`, `var/flight/recordings`, read
  only). Counted: finished pauses it ends early (and how much sooner), mid-sentence pauses it
  cuts, and the lists' and the model's share. The golden set's mid-sentence pauses all resumed
  within 0.82 s, so at 1.2 s a cut there would show a flaw in the look, not a real pause.
- **Live (the owner's zoo tries, recorded)**: a cut is the caller speaking again within about
  2 s of a second-look close, as a continuation. **Keep rule**: at most 1 cut in about 20
  second-look closes, and those turns' words shown at about 1.4 s after the caller stops. Only
  then is it proposed for flight, Agent Lab and Web_Agent.
- **Fix 1** changes no turn's end: on silence-closed turns, the words arrive at the close (its
  speech-to-text time minus the silence wait about 0, against 0.55-0.76 s today), with the same
  words.

## The owner's decisions

- 2026-12-09, on lowering the zoo's silence limit to 1.2 s: "Why this only happens here, I have
  never noticed this before, maybe we should fix the issue instead of lowering the hard limit."
- 2026-12-09, on Fix 1: "Why is it throwed in first place? is it because the first one is not as
  accurate or because a bug in our code? if is the second fix it" (it is our code's: Fix 1
  above).
- 2026-12-09, on Fix 2: "Yes at 1.2 s".
- 2026-12-09, on recording: "Yes, my tries only (Recommended)".

## Not in this plan

- Smart Turn's own second look at the same time, from the sound alone (the study's third fix):
  built only if Fix 2's try leaves a clear share it would have saved.
- Turning the second look on in flight, Agent Lab or Web_Agent: after the keep rule.
- Any change to `smart_turn_threshold` or `smart_turn_stop_ms`.

## Progress log

- 2026-12-09: Drafted from the study's measurements (scratch `turnend/`) and its judge's
  proposal, approved by the owner as above.
- 2026-12-09: **Block 1 (Fix 1) built.** `voice/stt_held.py`: an unfinished pause keeps
  `turn.ahead` unhanded and undoes the stop's language (`TurnLanguages.unfinished`, which keeps
  the decision); at the close, when no hold took a request and no speech followed the stop
  (`HeldTurn.kept`), the turn's own `Transcribed` reuses it, marked `kept`, with no request, and
  `TurnLanguages.kept` makes the stop's decision again; under `detected`, `hinted` or `single`
  the reuse as the turn's own moves the call as before (`SttRequests._reused`). Speech after the
  stop leaves it unused, the next stop sending again with the whole turn. The streaming path
  needed no code of its own: the reuse sits above `StreamedRequests`, so the close takes the
  stop's commit with no second `Transcribing` (it used to hand one and re-read the commit). The
  call report times a kept turn's `stt_ms` from its close (`TurnLog.kept`), and a kept request's
  failure, never handed before, is told at the turn's transcript. D-120 amended inline (the
  owner's words; "is cancelled" corrected: it ran out unhanded); the setting's description,
  `docs/generated/settings.md`, the guide (concepts, latency) and the team-agent example's
  docstring updated. Tests: `tests/t2_agentic_voice/voice/test_stt_kept_at_stop.py` (one
  request in flight or answered, speech after the pause, complete unchanged, the setting off,
  `classified` late and in hand, `detected` with its twin), the stream's close test rewritten
  for the new behaviour, and the report's time and the failure in
  `voice/session/test_talker_early_at_stop.py`. Two mutants (the close not taking the kept
  request; `TurnLanguages.kept` a no-op) fail them. The gate also failed on two leftovers of
  W13's c554646b in this branch's base, not Fix 1's: `ruff format` of `agent/waiting_talker.py`
  and `tests/t2_agentic_voice/agent/test_waiting_talker.py` (quotes only, `poe fmt`), and two
  asserts in `tests/t2_agentic_voice/agent/test_while_waiting_answer.py` still expecting the
  old "has finished" note, now its "is ready and is said right after your reply". Plan 016's
  worktree rewrites the same lines in work not yet committed: at the merge, take plan 016's.
  Gate, under the test lock: format, lint, types, arch and docs pass; 13,525 tests passed and
  one failed, `test_stt_bridge.py`'s real-time check that a turn closes at least 50 ms after
  the detector's stop (39 ms on a laptop loaded by other sessions' gates; a call with no early
  start, so not Fix 1's path; it passed in the first gate), which then passed 6 of 6 runs.
- 2026-12-09: **Block 2 (Fix 2) built**, as D-159 says. `domain/pause_words.py`: the lists,
  English and Arabic (Saudi forms among them, `\u` escapes), `pause_verdict` complete, open or
  the model's; `domain/pause_check.py`: the model's request (the overlap's model at low effort,
  the end of the agent's last line and the words as data, 1 s) and its one word. The Pipecat
  side: `voice/stt_look.py`'s `PauseLooks` in the bridge, `second_look_ms` after the stop of a
  pause whose request Fix 1 keeps, waits for that answer and hands it as the new `PauseWords`
  event (speech, the close and the call's end drop it); `TurnSTTBridge.paused` says whether the
  turn is still at that pause with no speech since; `voice/turn_hold.py`'s `PauseEnd`, bound to
  `HeldTurnStop`, ends such a pause at once on the `_late` path the longer wait uses (never with
  a hold, a longer end due, or speech since); `CallPipeline` wires them only with the talker,
  the stop's request and the setting, and carries out the session's new `EndPause` command
  through both checks (`second_look_end`). The session: `voice/session/pause_ask.py`'s
  `PauseAsks` (call.py, call_life.py): excluded (the call over, the turn closed, an overlap,
  dropped, a read-back awaiting its answer) keeps waiting; a failed request keeps waiting; text
  from silence ends the turn (`empty`); the lists' complete ends it, open keeps waiting; else
  the model, in a cancel scope of its own through `model_word`, landed under the session's
  lock, `complete` ending the turn; the turn's close and the call's end cancel it. One
  `second_look` line a look, the words at DEBUG under `logging.content` only. Settings
  `turns.second_look` (false) and `turns.second_look_ms` (1200), refused on without
  `early_at_stop`; `.env.example` and `docs/generated/settings.md` regenerated; the guide
  (concepts' "The end of a turn" and its table, latency's turn-end bullets) updated. Tests: the
  lists and the request (domain), the session's every way on fake models and the virtual clock
  (the 1 s timeout, a failure, the close's cancel, an overlap and a read-back excluded, the
  words' logging), the bridge's look in real time (its time, late words, speech before and
  after, the close, complete, overlap, off), the strategy's end (once, speech again, a hold, a
  longer wait), one chain through the real turn processors and the bridge, the pipeline's
  wiring and `EndPause`, and the settings. The registry tests (`test_io.py`,
  `test_session_fakes.py`) list the new event and command; `test_settings_checks.py`'s
  characterization of the turn defaults leaves the two new ones to
  `test_settings_second_look.py` (that file is at the size cap). The first gate caught two
  things: `test_session_bridge.py`'s every-command test, which now carries out `EndPause`, and
  the no-item-in-source check (evaluation.md), which found a golden item (`n31_moment_please`)
  pasted into the Arabic wait list: it is out, «لحظة» alone stays, and the lists
  hold no golden item, so the measurement is not taught. The new real-time tests
  (`test_stt_look.py`, `test_turn_hold_look.py`, `test_pipeline_look.py`) passed 5 of 5 runs.
  Gate, under the test lock: format, lint, types, arch and docs pass; 13,639 tests passed, 3
  skipped, coverage 98.63%. Next: Block 3, the review by agents that did not write it.
- 2026-12-09: **The offline second look's arm built** (Block 4's measurement), as `poe eot
  --second-look` (`eot_look.py`, its scorer `eot_look_score.py`) on the library's new
  `pause_looks` (`testing/pause_looks.py`, its event reading `testing/pause_reads.py`,
  re-exported by `evals`). It runs the real mechanism, not a copy: each clip a file-fed talker
  call with `early_at_stop` and `second_look` on whatever the settings say, the settings'
  speech-to-text (each stop's request spends) and the look's requests on the settings' chat
  model; the talker answers every turn with one fixed line, sending nothing. Read from each
  call's events and commands: its turns, each pause Smart Turn called unfinished (a stop's
  request with no `TurnHeld` after it), and each look, its way read again with the session's
  rules (empty, list, model, or kept by list, model, failure), the session's `EndPause` and the
  turn's close. Each look judged by where its pause lay: a paused request's mark (300 ms
  tolerance), any later speech in another golden clip, or, in a recorded call (`--calls`, each
  caller's track whole after call_timeline.py's alignment check, held in the language most of
  its heard words are written in), its turn going on or the next turn within 2 s of the look's
  close (the live keep rule's cut). "How much sooner" is against the silence limit's close as
  the run measures it on the finished pauses a look left waiting. It appends no history line.
  Tests: `tests/t2_agentic_voice/testing/test_pause_looks.py` (the calls built, a call's events
  read, each way, the chat model's routing, a cancelled request) and
  `tests/ole5_voice/evals/test_eot_look.py` (each judgement, the summary, a run with a recorded
  call, the refusals). A smoke run on three dev clips with the configured providers worked end
  to end (a list, a model and a kept look). The first gate caught the facade's list
  (`facade_names.py`) and a public signature naming private classes (`LookCalls`, now a plain
  counter the calls fill). Gate, under the test lock: format, lint, types, arch and docs pass;
  13,665 tests passed, 3 skipped, coverage 98.63%. A run needs a clean tree, so the arm is
  committed before its numbers.
- 2026-12-09: **The offline second look's first numbers** (run `l1-dev` at 58b9092c, its folder
  outside the repo; the settings' providers, the look at 1200 ms). 276 golden dev clips (51
  paused requests, 225 secondary) and 7 of the 8 recorded calls (one refused by the alignment
  check, its caller's track 0.11 s past the call; fed apart by a scratch script: one unfinished
  pause, resumed before the look). 328 turns, 44 pauses called unfinished: 21 resumed before
  1.2 s, 23 got a look.
  - **Finished pauses ended early**: 16 (1 paused request at its mark, 13 secondary, 2 in
    calls), closed a median 1415 ms after the stop (p90 1522) against 3008 ms for the looks left
    waiting: a median 1593 ms sooner (p90 1811, range 1364-1817).
  - **Cuts**: none on the golden set; the registered expectation held (the paused requests' 8
    unfinished pauses: 7 resumed before the look, the 8th at its mark). One in a recorded call
    (`c7eS2Sdh`, an M2 echo call): "Yeah. What, what, what did you hear?", ended by the lists (a
    full question) 1205 ms after the stop; the caller spoke again ("However-", 0.4 s) 1495 ms
    after the stop, 290 ms after the close. Live, the same speech was one turn.
  - **Kept waiting**: 6, closed by the silence limit: 5 by the lists' wait words ("اممم" four
    times, "hold on"), 1 by the model ("Please.").
  - **The lists against the model**: the lists decided 11 of the 23 looks (6 ends, 5 waits), the
    model 12 (11 ends, 1 wait); of the 17 ends, the lists 6, the model 11.
  - **The model's time**: 12 requests, median 235 ms, p90 431 ms, range 164-451 ms; 11
    complete, 1 open; no failure, no timeout.
  - **Words**: every look had its words when due (1188-1221 ms after the stop): the request at
    the stop came back within 1.2 s each time.
  - **Failures**: none in the looks (no empty way, no failed one). The run itself raised after
    its last clip: it closed the providers in a second event loop, httpx's client raised "Event
    loop is closed", and `summary.json` was not written. The numbers above are `looks.jsonl`
    scored again with the arm's own `summary`; the speech-to-text's request count and billed
    seconds were lost. Fixed: the providers close in the loop that used them (`eot_look._fed`),
    with a test that fails on the old code. Gate, under the test lock: format, lint, types,
    arch and docs pass; 13,665 tests passed, 3 skipped, 1 failed: `test_calls.py`'s loop-stall
    timing (0.19 s against 0.1 s under the full run's load, a file this change does not touch),
    which then passed 5 of 5 runs alone.
  - Outside the look, as today: Smart Turn's own "complete" ended 10 of the 51 paused requests
    before their mark.
- 2026-12-09: **The review's five points fixed** (Block 3: three reviews by agents that did not
  write it found nothing call-breaking, and five minor points).
  1. *A failed kept request became the turn's own* (Fix 1's regression): when the request sent
     at the stop failed (a timeout, a 429) before the silence's close, the close reused it, so
     the caller heard the error notice and the words were lost. `HeldRequests.kept`
     (`voice/stt_held.py`) now takes it only while it is in flight or answered with no failure
     (`_failed`); a failed one leaves the close to send the turn's own request, its language
     decided as any close's, as before Fix 1. One still in flight at the close that fails later
     stays the turn's, the hold's standard. The second look's words path was checked: a failed
     request's answer reaches the session as `PauseWords` with no transcript, which it reads as
     the `failed` way and keeps the wait, never as the caller's words; unchanged. Tests:
     `test_stt_kept_at_stop.py`, a request failed before the close (a second request, its words
     the turn's) and one in flight then failing (kept as it is); `_Watched` in
     `test_stt_at_stop.py` takes a `ProviderError`.
  2. *`ends=True` was logged and recorded before the Pipecat side decided.* The `second_look`
     line (log and recording) now says `end_asked`; the outcome is the Pipecat side's
     `second_look_end` log line, as before, and in the recording a `second_look_end` line with
     `ended`, written by the session once it is known (`PauseAsks._came`; `closed` takes the
     `TurnClosed`): true when the turn then closed at that pause (its close's speech end is the
     look's stop, as the offline arm's `ended_ms` and `closed_ms` read it), false when it closed
     at a later stop or paused again first. The offline arm reads `EndPause` and the close, not
     the field, and the measurement above names no field: both unchanged. Test:
     `test_pause_ask.py`, the recording's lines (closed at the pause, closed later, paused
     again); the log tests read `end_asked`.
  3. *A trailing "well" or "oh" read complete*: both are now in the English words that leave a
     thought open (`_ENGLISH_ENDS`), so "Okay, well.", "Yes, well" and "No, oh" are open, while
     "Well, yes" and "Oh, okay" stay complete (`test_pause_words.py`).
  4. *Digits before a question mark read complete*: `pause_verdict` reads a last word of digits
     (Latin or Arabic-Indic) as open before the question rule, so "My number is 055?", "0 5 5?",
     "055 123?" and «رقمي ٠٥٥؟» are open; a real question ending in a number keeps today's wait
     (`test_pause_words.py`; the no-item-in-source check passes).
  5. *D-120's amended bullet contradicted itself*: its old "costs one more request (two under
     `detected`)" now says the one more request comes when the caller goes on, and that a
     failed request at the stop is not reused. D-159 updated for points 2-4, and latency.md's
     early-start bullet names the failed request.

  Gate, under the test lock: format, lint, types, arch and docs pass; 13,680 tests passed, 3
  skipped, coverage 98.63%, with no re-run.

## Decision log

- 2026-12-09: **The look reads words, not only sound.** Smart Turn already judged the sound;
  the words tell a whole question or a greeting from a thought cut off, which its sound did not.
  The silence limit stays as the last resort.
- 2026-12-09: **At 1.2 s of silence**, the owner's choice: past every golden mid-sentence pause
  (all resumed within 0.82 s).
- 2026-12-09 (the agent's, Block 1): **the kept turn's language is the stop's decision made
  again, never a new one.** Under `classified` a verdict may arrive between the stop and the
  close; deciding anew would name a language the turn's words were not asked in, so the close
  restores the decision the stop made (the plan's "set again").
- 2026-12-09 (the agent's, Block 2): **the look is split along the session's boundary.** The
  Pipecat side times it and fetches the words (`PauseWords`); the session judges them, since
  the model request needs the call's usage, its heard history (the agent's last line) and the
  read-back's state, and voice's session never imports Pipecat. The end goes back as a command
  (`EndPause`) naming the pause by its stop's time, and the Pipecat side checks the turn is
  still at that pause, so a stale verdict after new speech ends nothing.
- 2026-12-09 (the agent's, Block 2): **every language's lists read any words.** A request's
  named language is not always its words' (Whisper writes English heard in an Arabic call),
  and no word of one script is a word of the other, so the lists are joined, not picked.
- 2026-12-09 (the agent's, Block 2): **text from silence ends the turn even with the filter
  off, when it holds no letter.** The plan's "empty" is no words at all; the filter's
  threshold and captions apply as the call sets them.
- 2026-12-09 (the agent's, Block 1): **`Transcribed.kept` marks the turn.** The session sees no
  `Transcribing` of the turn's own and no held answer, so the report needs a flag to time it
  from the close rather than across the silence (or not at all), and to tell its failure once.
- 2026-12-09 (the agent's, the review's point 1): **a request at the stop that failed is never
  reused.** At the silence's close it is taken only in flight or answered with no failure; a
  failed one leaves the close to send the turn's own request, as before Fix 1, which usually
  succeeds, so the words are not lost to a passing error. One still in flight is taken as it
  comes, its failure then the turn's: the close never waits to see, the hold's standard.
- 2026-12-09 (the agent's, the review's point 2): **the recording's outcome of an end is the
  turn's close at that pause**, the session's own reading (no new event): it is what the keep
  rule counts and what the offline arm reads, and the Pipecat side's answer stays in the log.
