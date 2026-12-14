# 017 · Calls in a noisy room, with free tools only

Status: completed · Milestone: M9 · Started: 2026-12-09 · Completed: 2026-12-14

*Started on the owner's word of 2026-12-09 ("Start the free fixes"), after the study of
2026-12-08 (the side-session note `noise-and-background-tools-2026-12-08/report.md`) and its
addendum of 2026-12-09. Paths are under `packages/t2-agentic-voice/src/t2_agentic_voice/` unless
they start with `docs/`, `tests/` or `apps/`. Every name, default and number marked PROPOSED is
the agent's, not a measurement's (GP-16); each switch is off by default, so a call is as before
until the owner's tries say otherwise.*

## Goal

In a noisy room it is hard to hold a conversation with the agent. Other voices (a TV, a phone,
people nearby) and steady noise or clatter reach the speech detector: they stop the agent, get
answered as the caller's words, and keep a turn open. Paying for voice isolation is not an option
(the owner, 2026-12-09), so this plan builds the free tools, each as its own switch, so the owner
can try every one and every combination by playing noise from a phone while talking to the
laptop, and keep what works. It also stops a listening sound ("mm-hmm", «تمام») from cancelling a
running tool on our own talker.

## Acceptance criteria

- [x] Each switch below can be turned on for one call from the dev console's Noise panel, and for
  every call of a server through `T2V_NOISE__*` settings (the server-side ones); all are off by
  default, and a call with all off is as today (the existing tests pass unchanged).
- [x] **Level gate** (`noise.gate`): a sound starts speech only when it is clearly louder than the
  room's own level and not far below the caller's own speaking level; tests on synthetic audio
  show a quiet far voice gated and a near voice passed, with the caller's quieter tail kept.
- [x] **Cleaner** (`noise.cleaner`): a steady-noise cleaner (numpy, no download) on the speech
  detector's audio alone, or on all the audio the call hears; tests show steady noise lowered and
  a voice kept.
- [x] **Strict detector** (`noise.strict_detector`): the detector's floor and confidence raised.
- [x] **Room rules** (`noise.room_rules`): the overlap judge is told other voices may be audible,
  and an overlap the rule would stop on its words alone is confirmed by the judge first; a stop
  word said near-alone still stops at once.
- [x] **Browser switches** (the dev console's, per call): the browser's noise suppression, auto
  gain and echo cancellation each on or off, voice isolation asked for, and a high-pass filter;
  what the browser actually applied is shown for the call.
- [x] **A replay** (`poe noise-replay`): a recorded call's caller track through each server-side
  arm, printing each arm's speech starts and speech seconds, those before a given second counted
  as noise alone; no model, no spend.
- [x] A listening sound said while our talker's reply is in progress and none of it played no
  longer cancels it or its tool (D-150's rule extended to our talker).
- [x] The owner's tries: noise from a phone, each switch alone and in combination; the kept ones
  recorded in the decision log as the owner's.
- [x] `uv run poe check` passes, and the docs this plan touched are updated.

## Plan

Block 0, by one agent, merged before the tracks: the `noise` settings group, the per-call choice
(`POST dev/noise`, held like the speech-to-text choice and applied to the call's settings), and
the two hooks the tracks fill, `voice/noise.py`'s `noise_detector` and `noise_cleaner`, wired in
the call's pipeline and returning today's detector and no cleaner.

Then three tracks, each in its own worktree, then the owner's tries:

1. **Track G, the gate and the cleaner** (`voice/noise.py` and new modules beside it, the replay
   command): the level gate and the cleaner as a wrapper of the call's speech detector and a step
   after the caller's tap, a per-call summary logged at the end (`noise_summary`), and
   `poe noise-replay`.
2. **Track R, the rules** (`domain/uncertain_overlaps.py`, `domain/interruptions.py` or the
   session's overlap code, `voice/session/interrupter.py`): the room rules, and the listening
   sounds over our talker's reply in progress.
3. **Track B, the browser** (`api/static/t2v-client.js`, `api/static/dev-console.*`,
   `api/dev_console.py`): the client's `microphone` option, the applied settings in
   `client_stats`, and the dev console's Noise panel posting `dev/noise`.
4. **The owner's tries**, then the kept switches' defaults (each a behaviour change: GP-18).

Later, each only with the owner's word on its download (WORKING-RULES, third-party code):
a neural cleaner (GTCRN, MIT, an ONNX file run on the onnxruntime we have) on the server; an open
browser denoiser package (RNNoise or GTCRN in a worklet, MIT) in the client; a check of the
caller's own voice (an open speaker-embedding model), parked by the owner on 2026-12-09 (a handed-over
device must still be heard).

## Tracks

| Track | Owns | Reads | Tests |
| --- | --- | --- | --- |
| G | `voice/noise.py`, new `voice/noise_*.py`, the replay command and its poe row | `voice/pipeline.py`, `voice/turns.py`, `voice/session/recording.py` | `tests/t2_agentic_voice/voice/test_noise*.py` |
| R | `domain/uncertain_overlaps.py`, `domain/interruptions.py`, `voice/session/overlap*.py`, `voice/session/interrupter.py` | `core/settings/noise.py` | their existing test files, new `test_room_rules.py` |
| B | `api/static/t2v-client.js`, `api/static/dev-console.html`, `api/static/dev-console.js`, `api/dev_console.py` | `api/dev_noise.py` | `tests/t2_agentic_voice/api/test_dev_console.py`, new `test_dev_noise_panel.py` |

## The owner's decisions

- 2026-12-09: "Start the free fixes. We will target both voice and steady/clatter noise. Paying
  is not an option so we will have to look for alternatives. I can simulate noise by playing
  something on my phone and speaking to the laptop in order to test and verify the approaches. I
  can also test for each component or combination of them to qualify the best."
- 2026-12-09: "Lets focus on canceling other voices other than callers"
- 2026-12-09, on a check of the caller's own voice (a voiceprint learned from the first clear
  sentence): "This is not a good option because it limits who can speak when the device is handed
  over. Keep it as an option for later if we change our view."
- 2026-12-10, after the tries: "Do not do the side-talk, I don't see it as practical enough, our
  next move should be considering talker targeting." "Make the level-gate as a default. We
  haven't tested "Noise suppression" and whether it should be a default." "Before talker
  targeting, look into "NeoVAD" and if it will help us."
- 2026-12-10, on Nearfield: "Lets try the Nearfield first and if you can test it on our already
  recorded calls, my college sat about 1-2 meters away but he was loud. So the Nearfield might
  be helpful. Also push our current version". On the replay's results and the proposal of a
  switch to try live: "Build the switch" (D-160).

## Progress log

- 2026-12-09: plan written; Block 0 started on branch `plan-017-integration`.
- 2026-12-09: Block 0 built: the `noise` group (`core/settings/noise.py`), `POST dev/noise` and
  its store (`api/dev_noise.py`), the choice applied in `chosen_calls`, the two hooks in
  `voice/noise.py` wired in the pipeline; `tests/t2_agentic_voice/api/test_dev_noise.py` passes
  (`pytest -n 0`: 7 passed); lint, types, arch and docs pass. Next: tracks G, R and B.
- 2026-12-09: Block 0's full gate (`gate.py`, the test lock): 13498 passed, 2 failed: a
  number setting without its unit (`gate_above_room`, now `gate_above_room_db`, 5 dB, with `_db`
  allowed as a unit) and `NoiseSettings` not exported (now in the package root and the facades'
  list). The failed files and the route's tests rerun: 409 passed (`pytest -n 0`).
- 2026-12-09: the owner steered the plan to other voices, then parked a check of the caller's own
  voice (The owner's decisions). A study of free, speaker-agnostic ways is running; its first pass
  (every option that locks onto one voice: a voiceprint check, VoxLock, Alkove) is in the
  side-session note `other-voices-2026-12-09/report-v1-parked.md`.
- 2026-12-09: the level gate, the cleaner and the replay merged (`e9881f16`, its gate: 13539
  passed, 3 skipped): `voice/noise.py`, `noise_gate.py`, `noise_clean.py`, `noise_vad.py`,
  `noise_replay.py`, `scripts/noise_replay.py` (`poe noise-replay`), their tests; each constant
  PROPOSED. The gate's caller level falls only over the speech it follows, so a quiet caller's
  level is kept and a TV is not let in by their silence. The call's ID passed to the summary.
- 2026-12-09: the speaker-agnostic study done (side-session note
  `other-voices-2026-12-09/report.md`). No free tool removes a voice as loud and near as the
  caller's (the owner's phone at the laptop): expect partial results there. It found the gate
  as merged broke the owner's ruling: a loud first voice set the caller's level, and a quieter
  holder was refused for the rest of the call. Fixed (`f2f94899`): the level falls back by
  `CALLER_FALLBACK_DB_PER_S` (0.5, PROPOSED) for each second of speech the gate refuses or only
  just passes, never below where the room alone decides. Its next options wait for the owner:
  Scribe's diarization (a turn's other voice dropped), Nearfield (a 2.5 MB download, offline
  first), Scribe's live background filter (needs `stt.streaming`).
- 2026-12-09: review of the merged gate, cleaner and replay (three lenses, each finding checked
  by an agent asked to refute it): the wrapper with every switch off matched Silero alone frame
  for frame; the cleaner had no finding. One confirmed: a raised phrase (a shout 12-16 dB over
  the caller's voice) set the caller's level, and their normal voice was refused for 6-15 s.
  Fixed: the level rises by at most `CALLER_RISE_DB_PER_S` (2.0, PROPOSED); on the reviewer's
  replay with Silero the caller's next sentence is heard as with the gate off (21.84 s, was
  37.16 s). A TV 18 dB under the caller is still mostly refused after the caller has spoken; a
  holder 16 dB quieter than the first voice is heard after about 15 s.
- 2026-12-09: the browser's switches and the console's Noise panel merged (`f2aea808`, its gate:
  13528 passed, 3 skipped): `t2v-client.js`'s `microphone` option (the browser's own noise
  suppression, auto gain, echo cancellation, voice isolation, and a high-pass filter on the
  client's own audio context, sent unfiltered when it cannot run), `client_stats`' four optional
  fields, `dev-console-noise.js` and the panel, each call labelled with its switches. Verified in
  the fake browser only; real Chrome is the owner's try. `POST dev/noise`'s row added to
  docs/SECURITY.md. Lesson: the track agents shared one scratchpad and one overwrote another's
  commit message file (amended before any push); a brief names unique file names there.
- 2026-12-09: the browser part's review (three lenses: the microphone's path, the protocol, the
  console; 34-53 checks each): no finding.
- 2026-12-09: the room rules and the listening sounds merged (`9f0a3b54`, its gate: 13544
  passed, 3 skipped, after one wall-clock flake, TD-182). Room rules (`ROOM_LINE`,
  `is_unconfirmed_stop` with `NEAR_ALONE_WORDS` 3 and `NEAR_ALONE_FIRST` 2, PROPOSED) ask the
  judge on a talker's call with an overlap model, whether or not `ask_on_uncertain_overlaps` is
  on; the model's word overrides only the opposite action, and a go-on can be judged again when
  the turn's own words stop later. With the switch off the instruction is byte for byte as
  before (a test pins its hash). The listening sounds ("okay", "uh huh", «تمام») said while our
  talker's reply is in progress and nothing of it played no longer cancel it (a running
  search goes on); not a switch, as the plan's tool fix.
- 2026-12-09: its review (three lenses; each finding checked by an agent asked to refute it):
  three confirmed, all minor. Fixed: under room rules a window's stop left open for the whole
  overlap's is no longer lost when that transcript fails or has no words, the model confirms the
  window's words (`OverlapState.deferred`); a progress line due while a listening sound keeps the
  reply behind its turn is said as the reply is let out, not lost (`talker_progress.py`: dead air
  until a slow search's answer). Not fixed: on a brain's call the model's go_on cannot tell
  background from agreement (TD-183, the owner's call). Off by default, the switch-off paths
  matched today's in the review.
- 2026-12-09: the full gate on the integration branch (`gate.py`): 13615 passed, 3 skipped,
  coverage 98.63%, lint, arch and docs passed; types failed on one test import (`TalkerTurn`
  from `agent.talker`, not exported there). Fixed; `poe types` then passed over 1647 files and
  the file's tests passed. Lesson: a per-file mypy run missed the project's re-export rule; run
  `poe types` before a gate.
- 2026-12-10: the owner's tries, in Firefox with the browser's processing off, beside a colleague
  on a support call (the phone's sound was "mostly ignored", so the owner changed the test). All
  off (`1yFIYBunzV`): about five of the colleague's phrases answered. Gate (`F8VR2wvR2-`): the
  owner's best, "handling the noise while also staying responsive". Gate and room rules
  (`AN0qbl9vvb`): "sluggish with no real improvement". With the cleaner as detector
  (`j5wgDyXTUC`): "not much different". Measured: the colleague's phrases reached the microphone
  as loud as the owner's (90th percentile -27 to -31 dB against -26 to -33 dB), and replaying the
  all-off call through the gate (`poe noise-replay`) let every one of them through (14 speech
  starts, as with all off). The gate call had fewer of the colleague's words by timing, not by
  the gate; the gate cost nothing measurable (2.1 s of speech refused in 102 s). Room rules'
  sluggishness is their model's go_on: the owner's greeting over ours and their "تمام، شكرًا"
  were judged not theirs and left unanswered (7 s of silence after the greeting). Room rules act
  only over our speech, so the colleague's words in a silence still got answers. The strict
  detector, replayed, drops about three of the colleague's phrases and one of the owner's.
  Lesson: a second voice as near as the caller's cannot be told apart by level, nearness or a
  cleaner; only its words or its identity can tell it apart.
- 2026-12-10: the level gate on by default (the owner's ruling): `NoiseSettings.gate` defaults to
  true for every app's calls, the dev console's panel starts with it on, and a call's label there
  names only what differs from the defaults ("gate off", or the gate's own numbers). The browser's
  noise suppression was already on by default in the client; the owner's tries ran with it off.
- 2026-12-10: pushed to `origin/main` (`93a010d9`, the owner's ask). NeoVAD studied (four readers,
  three skeptics, nothing downloaded): not tried. It picks the louder, steadier voice, never
  trained with one as loud as the caller, needs torch and a pickle, and its call-long memory may
  be the voice-locking the owner parked. Nearfield v2.3.1 (the owner's OK; Apache-2.0, 2.5 MB
  ONNX, tag `6cf7da4`) replayed offline over the four tries' caller tracks, from a scratch clone,
  nothing installed: the owner's colleague sat 1-2 m away and spoke loudly. On the detector's audio,
  its fast model with no post-processing kept all 23 of the owner's labelled phrases and cut the
  colleague's from 11 to 6 (5 at a stricter count); the level gate alone kept all 11. The
  caller's detected speech fell from 79% to 54% of the phrases' time (edges trimmed). With the
  gate after it, 2 of the owner's phrases were lost. About a quarter of one core per call on
  this laptop. Phrases labelled by three independent agents (24 caller, 11 colleague, 12
  unclear, 1 mixed); the numbers are in the session's notes (`nearfield-replay-2026-12-10.md`).
- 2026-12-10: the Nearfield switch (D-160): `NoiseSettings.nearfield`, off, in the dev console's
  Noise panel and `T2V_NOISE__NEARFIELD`; voice/noise_near.py runs the model on the detector's
  audio alone, the gate hearing the audio before it; the library's `nearfield` extra, pinned to
  v2.3.1's tag (both models' SHA-256 checked after the install), installed by the `dev` group;
  `poe noise-replay` arms `nearfield` and `gate+nearfield`. The four tries replayed through the
  built switch, scored against the labelled phrases: `nearfield` kept all 23 of the owner's and
  let 6 of the colleague's 11 through, as the offline filter did; `gate+nearfield` kept 22 and
  let 5 through. The one it lost, «12 ديسمبر» (0.6 s, quiet), is refused by the gate's caller
  part: with `--gate-below-caller-db 0` it comes back, and the colleague's phrases stay as with
  Nearfield alone. The gate alone already halved it (0.3 s heard of 0.6). So the live try to
  make first is Nearfield with the gate off.
- 2026-12-13: the owner's live Nearfield call (`-zmhoQ0hGQE`, 2026-12-10, with the gate, the
  detector cleaner and room rules on; the browser's processing off, as the call's report shows): "great at isolating other
  voices, but the interruption seems not to work". The detector heard every barge-in (10 speech
  starts for 10 turns) and speech-to-text heard each one right; the misses were decided after
  the words. Two («لا، لا، خلاص، أعطني الثانية», «في أرخص؟») were stops by the rule that room
  rules sent to the model to confirm (`is_unconfirmed_stop`), which said go_on; with room rules
  off they stop at once. «أعطني الثانية» alone is short, and the uncertain-overlap model says
  go_on to it with or without room rules (asked again 10 times with the whole reply: 10/10);
  «تسمعني؟» is one word, which the rule lets go (run U's ruling). Room rules were on from the
  owner's own browser; the server's default is off.
- 2026-12-13: each setting replayed on the same audio (the four tries; agent speech from
  agent.wav; each labelled phrase cut as `stt_bridge.py` would and transcribed by Scribe v3). As
  built, Nearfield caught all 9 of the owner's barge-ins but about 0.2 s later than off (+60 to
  +360 ms), and missed the end of 4 of the owner's 23 phrases (0.9-2.4 s), so speech-to-text lost
  words there («إن شاء الله», «فيصل»); with the gate too, one quiet phrase was lost whole. In
  exchange, no colleague phrase or echo started over the agent's speech (8 with off, 5 with the
  gate), and 6 of the colleague's 11 phrases were taken (11 with off or the gate). Two causes,
  each tried as a scratch patch: the detector's loudness floor (`vad_min_volume`) read
  Nearfield's quieter output, so a start came late (read before the filter: +60 ms, -40 to
  +220); and Nearfield also decided a turn's end (a second Silero on the audio before the filter
  holding a started turn: the endings came back and no meaningful word was lost, Scribe's own
  variation aside, the colleague's phrases unchanged). The gate's caller part still loses the
  quiet phrase. Same-audio samples for the owner (three stretches, seven clips each) and the
  numbers are in the session's notes (`interruptions-2026-12-13.md`). Lesson: a filter on the
  detector's audio changes what Pipecat's loudness floor and its stop read, not only its
  confidence; replay the speech-to-text cut, not only the speech starts.
- 2026-12-13: the owner's two remarks on the samples: why speech-to-text does not hear the
  filtered audio, and that the turn-end hold risks "turns never ending in noisy environments".
  Offline on the four tries, five skeptic agents checking the findings against the result files.
  Clips with a colleague phrase over, right after, or under (continuous talk) each of the 23
  phrases: under, the turn was held 1 s or more past the owner's phrase in 14 of 23 with no
  filter, 2 with Nearfield, 9 with Nearfield and the hold (4 for 2 s or more), 9 with the hold
  limited to 0.8 s after Nearfield last heard speech (which never ran more than 0.84 s past
  Nearfield's own end, and won back one ending of four). Hysteresis on Nearfield's own
  confidence and its `best` model won back none: its confidence there is 0.01. The four "cut
  endings" were measured against the live raw detector's turn end: Nearfield's output is silent
  there, yet Scribe on it gives the owner's whole sentence, so no word of theirs is shown lost;
  the previous entry's "speech-to-text lost words" and "no meaningful word was lost" both took
  the raw transcripts as truth, and are withdrawn. What those stretches hold goes to the owner's
  ear (a listening sheet). Speech-to-text on Nearfield's output: the owner's phrases alone come
  out about even (within Scribe's own variation, some the same way wrong each time); with a
  colleague phrase over or right after theirs (16 clips), the colleague's words fall from 7-11 to
  0-5, the owner's words found stay level over and fall from 82 to 69 of 98 after; the raw mixed
  back at -20 dB keeps the fall (2, 5) and finds 75; at -12 dB the colleague is back. Continuous
  talk under the owner garbles both. A research workflow (web only): isolation before
  speech-to-text is the common design; no option has evidence for an equally loud second
  talker; NeoVAD not now. Lessons: the labelled spans are the live turns', so an ending "cut"
  against them is not a lost word; three "colleague" labels read like the owner's flight talk,
  so labels from transcripts need the owner's ear before they score a filter.
- 2026-12-13: the owner labelled 18 clips by ear. Every stretch Nearfield silenced at a "cut
  ending" is the colleague, every stretch it kept the owner: Nearfield ended those turns at the
  right moment, and the hold was holding them on the colleague. The six "colleague" phrases
  Nearfield let through are all the owner (five with the colleague in the background; the
  model labellers had read live transcripts that held the colleague's words). Re-scored,
  Nearfield started a turn on all 36 of the owner's phrases and on none of the 5 that are the
  colleague alone (the plain detector and the gate: 5 of 5). The live calls show the remaining
  path: in at least five of the owner's own turns the colleague's background words reached the
  agent, which answered them («عدم فتح التطبيق» -> «ما أقدر أساعدك بفتح التطبيق», «الجهاز اللي
  بتتعامل بيه» -> «ما أقدر أتكلم عن الجهاز»; «شكرًا، شكرًا، سؤال جيد» heard where the owner said
  «شوف لي الأسبوع الجاي»). The detector cannot stop that, as the owner rightly opens the turn.
  On those nine turns, three asks each, Nearfield's output with the raw mixed back at -20 dB
  removed the colleague's words and kept the owner's every time (j5wg t1, AN0q t11, AN0q t3,
  AN0q t4); the raw kept the colleague's, Nearfield's output alone garbled some of the owner's.
  Four quiet unlabelled phrases that Nearfield ignores went to the owner's ear too.
- 2026-12-13: D-161 built, on the owner's "Yes, build it": under the Nearfield switch one
  Nearfield a call runs in a step after the caller's tap (voice/noise.py's `NearfieldStep`,
  voice/noise_near.py's `NearTap`), and the speech detector, speech-to-text and Smart Turn all
  hear its output; the detector's volume floor and the gate hear the audio as it came; the gate
  does not decide while Nearfield runs; no hold. The owner then listened to Nearfield's output
  alone against it with the audio as it came mixed back at -20 dB, with Scribe's transcripts of
  each: "Filtered only seems better after my inspection", so nothing is mixed back. Over the four
  tries, `replay` through the built switch gives the scratch replay's stretches to the
  millisecond, with and without the gate (`nearfield` and `gate+nearfield` alike). Lesson: on
  Windows, Python's `Path.write_text` writes CRLF; the formatter caught it before a commit.
- 2026-12-13: correction: the live Nearfield call (`-zmhoQ0hGQE`) ran with the browser's echo
  cancellation, noise suppression and auto gain off, as every one of the owner's calls of
  2026-12-10 but two short ones did (the call reports' `client` fields, what the browser
  applied), so the entry of that call saying "the browser's processing on" was wrong (fixed
  there). Every measurement of this plan is on audio with the browser's processing off. Lesson:
  read what the browser applied from the call's report, not from the console's call label, which
  names only what differs from the defaults.
- 2026-12-13: the best settings for a call, the server's switches replayed through the built
  switch over the four tries and scored against the owner's labels by ear (their own voice with
  the colleague behind counted as theirs): Nearfield alone caught all 14 of the owner's
  interruptions, 60 ms later than no filter (median), started a turn on all 36 of the owner's
  phrases and on none of the 5 that are the colleague alone, and split 2 phrases (6 with no
  filter). With the cleaner on the detector: the same, 70-80 ms later. With the strict detector:
  one interruption missed, 200 ms later. The gate alone took all 5 of the colleague's. Room rules
  stay off (two of the owner's stops waited on the model in the live call). The browser's
  processing: every measurement was with it off; Nearfield's notes say it was trained on audio
  that phones and headsets had processed too. So the final call: Nearfield on (the server's
  `T2V_NOISE__NEARFIELD=true` for it), the gate at its default (it stands aside), cleaner,
  strict detector and room rules off, the browser as in the owner's tries.
- 2026-12-13: the owner's final calls under Nearfield: "There is a huge delay in the call when
  Nearfield is on. It is unbearable." Every one of the five Nearfield calls of the afternoon had
  replies heard later and later (the longest call: 2.6 s, then 8.8, 11.8, 16.4, 23.5 s), and both
  calls without it stayed at 2 to 4 s; the server's own times (TTFA) looked normal. The
  recordings showed why: the owner's audio reached the speech detector 1.7 s after they spoke at
  the first turn, 17.5 s by the fifth (without Nearfield, 0.25 s throughout), and the agent
  answered on time after audio that late. The step awaited its thread for every 20 ms piece: the
  model itself took 7 to 10 ms a piece (a fifth to half of a core, as busy as the laptop was,
  94% in the model's own run), and on the call's busy loop each round trip took longer than the
  20 ms it had, so the audio queued before the step and the wait only grew. A simulation of a
  busy loop gave that design waits of 0.4 and 1.5 s where a thread handed pieces without waiting
  stayed near 60 ms. Fixed so (D-161, amended): the step hands each piece over without waiting
  and lets the frames go in their order; the pieces while the model is made go on as they came;
  a piece waiting more than 0.3 s stops Nearfield for the rest of the call, logged; each call
  logs its longest wait (`noise_nearfield_waited`). The owner's call `JY8O2fxyUfLT3Hum` played
  as the microphone of a call through the server (the dev console, a fake microphone, its own
  storage folder): 5,791 pieces, the longest wait 141 ms, never stopped; the detector 0.2 to
  0.35 s behind the audio; the replies heard 1.5 to 2.8 s after the speech ended (one 4.8 s,
  Smart Turn's wait on an unfinished turn). Lesson: a step on the call's real-time path never
  awaits a thread for each frame, and a timing check of the path is a live call measured against
  its recording (the call's own times start after the detector, so they cannot see audio waiting
  before it); the replay of a recording feeds the model directly and showed nothing.
- 2026-12-14: the owner: "make a visible flag on the console when "noise_nearfield_stopped" so I
  can tell during the call". Nearfield's stop is now the call's public event `NearfieldStopped`
  (its reason, `behind` or `model`, and how long the piece waited), and the test console shows
  it in red above the page's call, as a badge in the calls list, at the top of the call's
  summary and in its event log. The step's waits are timed with `time.perf_counter` (the
  loop's clock moves in 15.6 ms steps on Windows, so a short wait read 0).
- 2026-12-14: the owner, after five calls: Nearfield "seems to work great, when it is actually
  working", but stops "more often than we desire"; the fix "has to work on other machines too".
  Two of the five stopped (302 and 303 ms, 3.5 s and 47 s in). Measured: three read-only studies
  (the model's cost, the pauses' sources, the rule) and a skeptic's review of them, then the
  owner's call `JY8O` replayed through the server with probes. Idle, the longest wait was 16 ms;
  with six of eight threads busy, 170 ms; with all eight busy, the waits grew to 5 s; a gen-2
  garbage collection under load paused the process 258 ms. The stops were single pauses, and
  the model's cost could not remove a pause (the Python around its run is 6% of it). So
  Nearfield now catches up (D-161, amended 2026-12-14): a piece that waited for its thread more
  than 0.2 s passes as it came, as late, the pieces after it too until one waited under 0.1 s,
  and the model starts again afresh, its delay bridged by the audio as it came; only the third
  catch-up within a minute stops it for the call. The same call replayed with the rule: idle, no
  catch-up (longest wait 22 ms); six threads busy, none (54 ms); ten spinners on the eight
  threads, none (74 ms). With four forced pauses of the whole process (0.3 to 0.56 s, as a
  garbage collection), the old rule would have stopped at two (327 and 564 ms); the new one
  passed 0.12 s of audio once and ran on to the end. Lesson: a guard on a real-time step judges
  the step's own backlog, measured where the step works, and recovers; a one-way stop on one
  late piece turns any pause of the server into the rest of the call without the feature.
- 2026-12-14: the owner: "I want the noise_nearfield_stopped indication to appear on agent lab
  too". Agent Lab's watch (the per-call feed of tool lines to the page that claimed the call)
  now carries `NearfieldStopped` as a `nearfield_stopped` line, and the lab page shows it as a
  red line above the call's state, kept until the next call starts. A lab server takes the
  switch from its environment (`T2V_NOISE__NEARFIELD=true`), as the flight server does.
- 2026-12-14: the owner, after calls on Agent Lab: "it failed every time in a short time too. I
  think because the machine is busy." Another session's full test run (`pytest -n auto --cov`)
  was running; Smart Turn took 469 ms (50 to 150 idle), and Nearfield caught up three times
  within half a second, which stopped it. Replayed through Agent Lab (the owner's call as the
  microphone, probes on the thread, the loop and garbage collection): idle, longest wait 23 ms;
  the test suite on five workers, 31 ms; with coverage on every core, 125 ms and no catch-up;
  with six spinners on top, stopped 2 s in. The model alone under that load took 20 to 29% of
  real time, and a model beside a busy Python thread showed nothing in a simulation, so the
  cost sits in the call's whole process being slow at the call's start. Raising the priority
  of Nearfield's thread stopped it at 15 s, of the whole server at 32 s; a give-up on the share
  of audio passed unfiltered (2 s of 10) still stopped it 6 s in, after 15 catch-ups. So it
  pauses instead (D-161, amended again): past 2 s of the last 10 s unfiltered, the audio passes
  as it came for 10 s of the caller's audio, then Nearfield tries again afresh, each later
  pause twice as long, at most 160 s; the events `NearfieldStopped` (with `back_in_s`) and
  `NearfieldResumed`, red then amber on the test console and Agent Lab.
- 2026-12-14: the owner: "level gate shouldn't be a default anymore". `NoiseSettings.gate` now
  defaults to off (the dev console's panel starts with it off too), so every noise switch is off
  by default; `T2V_NOISE__GATE=true` or the console's panel turns it on.
- 2026-12-14: the owner tried the pause on Agent Lab: "it works now, the STT is a bit worse",
  and closed the plan ("we have to wrap up here"). Merged into `main` with the two flight-fix
  commits main held (`bd20bed4`, `aa1a9f6a`); the merged branch's full gate: 13680 passed,
  3 skipped. Plan closed.

## Closing notes

- **What a team gets:** every noise switch (`T2V_NOISE__*`, the dev console's Noise panel per
  call), each off by default: the level gate, the cleaner, the strict detector, the room rules,
  the browser's switches, and Nearfield (D-160, D-161), the one that removes a near colleague's
  voice, which pauses and comes back on a busy server and is flagged on the test console and
  Agent Lab. `poe noise-replay` compares the server's arms on a recorded call.
- **Open, for a later plan:** speech-to-text hears Nearfield's output a little worse than the
  raw audio (the owner, 2026-12-14; the 2026-12-13 replays had seen the same on some phrases),
  so whether Nearfield becomes a default waits on a measured comparison of the words heard, with
  and without it. The browser's own noise suppression was never tried (the owner, 2026-12-10).
  A neural cleaner (GTCRN), a browser denoiser and a check of the caller's own voice stay parked
  (the Plan's last paragraph).

## Decision log

- 2026-12-14: the switches kept, from the owner's tries: all stay, each off by default. Nearfield
  is the one the owner calls with (`T2V_NOISE__NEARFIELD=true`); the level gate, on by default
  from 2026-12-10, is off again (the owner, 2026-12-14); side talk was dropped (the owner,
  2026-12-10). The owner's.

- 2026-12-10: Nearfield's `fast` model with none of its own post-processing, from the replay
  (the fewest of the colleague's phrases with every one of the caller's kept); the gate hears
  the audio before Nearfield, delayed alike, since on the filtered audio it lost two of the
  caller's phrases; the model is made at the call's first audio on the detector's own thread,
  not at its rate, which Pipecat sets on the event loop; a server without the extra skips it
  with a log line rather than failing the call. The agent's choices (D-160).

- 2026-12-09: every fix is a switch, off by default, settable per call from the dev console, so
  the owner's tries compare them without a restart (the owner's "test for each component or
  combination"). Server-wide settings (`T2V_NOISE__*`) cover pages that are not the dev console
  (Agent Lab's, Web_Agent's). The agent's choice.
- 2026-12-09: the gate and the cleaner act on the speech detector's audio first; the cleaner may
  also clean what speech-to-text hears (`cleaner = "all"`), an arm of its own, since the study
  found no clear winner on cleaned audio for speech-to-text. The caller's tap stays before both,
  so a recorded call keeps the browser's audio and can be replayed through every arm. The
  agent's choice.
- 2026-12-09: no download in Block 0 or the tracks: numpy and onnxruntime are installed; GTCRN,
  a browser denoiser package and a speaker model each wait for the owner's word.
- 2026-12-09: the gate's fallback is fast (6 dB in 12 s of refused speech) over the study's 60 s
  (LiveKit's), because the owner's ruling puts a handed-over device first: a TV talking on
  while the caller is silent may get in after about 16 s of its speech, and the caller's next
  words raise the level again. The owner's tries judge it. The agent's choice.
