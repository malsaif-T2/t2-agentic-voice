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

- [ ] **Fix 1.** With `turns.early_at_stop` on, a pause called unfinished keeps its request; a
  turn the silence then closes with no new speech takes that request's words, with no second
  request, and the language that request decided. Speech resumed drops it, as today. Tests on
  fake providers prove one request and the right language.
- [ ] **Fix 2.** With the PROPOSED `turns.second_look` on (off by default, GP-18), a pause called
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
- [ ] **Measured before the owner's try** (the registered measurement below).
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

## Decision log

- 2026-12-09: **The look reads words, not only sound.** Smart Turn already judged the sound;
  the words tell a whole question or a greeting from a thought cut off, which its sound did not.
  The silence limit stays as the last resort.
- 2026-12-09: **At 1.2 s of silence**, the owner's choice: past every golden mid-sentence pause
  (all resumed within 0.82 s).
