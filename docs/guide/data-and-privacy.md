# Data and privacy

What the library itself stores and sends during a call, so a team can say what happens to its
callers' voices and words. Groq's own terms (what it keeps, and where) are not covered here: the
owner explains them to each team that adopts the library, and whether they suit your data is your
team's call (D-018). The rules behind this page are [SECURITY.md](../SECURITY.md)'s invariants,
8 (audio is kept only with consent) above all.

## What it stores

Everything the library keeps is under one data folder, `storage.var_dir` (`var` by default,
relative to the working folder), on the machine that runs the runtime. It deletes none of it
but two kinds: the used-token store prunes a token's row once it could no longer verify, and the
clause cache removes its own takes past its bound. There is no purge command yet.

| Under `var_dir` | What it holds | Call content |
| --- | --- | --- |
| `runtime.lock` | The lock that keeps one process on the folder | None |
| `<agent name>/phrases/` | The audio of the agent's fixed phrases (each language's greeting, echo frame, spoken notices and its tools' progress lines), synthesized once at start | None: words heard in a call are never cached |
| `<agent name>/clauses/` | With `tts.cache_clauses` on (on by default; `T2V_TTS__CACHE_CLAUSES=false` turns it off) and an agent whose calls run the talker: the audio of every clause the agent said in a call, one file a clause, named by a hash of its exact text, language, voice and adapter, so the same clause plays again with no request. At most `tts.clause_cache_mb` (512 MB by default); past it, the clauses played longest ago are removed. No consent is asked: it holds only the agent's own voice (D-087) | The agent's words of each call, as audio: answers, a read-back of what a caller asked, an outcome line with its ticket number. Never the caller's audio, and never the echo's words said back |
| `<agent name>/used_tokens.sqlite3` | Each used join token's ID (`jti`) and the last instant it could verify, pruned after that instant | None |
| `reports/<call ID>.json` | Each call's report in numbers: when it started and ended and why, its turns' outcomes and times, each model's usage, the browser's connection type and timings, the consent version | None: no word heard or said |
| `recordings/<call ID>/` | Only when recording is allowed (below): `caller.wav`, `agent.wav`, and `timeline.jsonl`, which holds the words heard and each clause's text | All of it |
| `dev-console/<call ID>.jsonl` | Only under `env` dev with the dev page on: each call's events, one JSON line each, which the test console reads back after a restart ([browser-client.md](browser-client.md), "The test console") | What was heard and said, each tool's arguments and result, a read-back's draft and a write's result; no audio |

Logs hold no call content at INFO and above, and `logging.content`, which lets lines with
addresses and SDP through, is refused outside `env` dev ([tracing-and-logs.md](tracing-and-logs.md)).
The full report, with what was heard and said, goes only to your own code, in the process: an
observer of `CallEnded` (`@runtime.on(CallEnded)`, from the `events` facade).

## Recording, and the consent behind it

A call's audio is stored only when **both** allow it:

- **the setting** `privacy.record_audio` is on (it is off by default), and
- **the caller's consent**, carried in a signed join token that the runtime verified, says
  `record_audio: true`.

Both are read once, as the call starts; nothing said or sent in the call can turn recording on.
A consent built anywhere else, the dev caller's or one from a verifier of your own, never lets a
call be recorded. So a page shows its consent screen before the call, and passes the consent
text's version and the caller's recording choice to whatever mints the token
([browser-client.md](browser-client.md)); with `privacy.consent_version` set, `/join` refuses a
token whose consent names another version ([serving.md](serving.md)). The version is stamped
on the call's report and traces.

## What it sends

| To | What |
| --- | --- |
| Groq (`groq.base_url`, `https://api.groq.com` by default) | Each caller turn's audio, one Whisper request a turn (at most 30 s), with the Whisper prompt: your vocabulary's terms and the command words, unless `stt.send_prompt` is off ([languages.md](languages.md)); with a talker, one to three chat requests a turn, each holding the system prompt (your instructions among it), the call as the caller heard it, the turn's words, your tools' schemas and their results of the last 4 turns; with `tts.provider = "groq"`, the text the agent says, in Orpheus requests (the echo sends back the words it heard; with `tts.cache_clauses` on, a talker's clause said before plays from the clause cache and is not sent again); the fixed phrases, once, at the first start; the key, with each request |
| ElevenLabs (`https://api.elevenlabs.io`), only with `stt.provider = "elevenlabs"`, a provider measured beside Groq (D-100) | Instead of Whisper's request, each caller turn's audio as one Scribe request, the language the call names, and the Whisper prompt's terms as its keyterms (at most 100); the `elevenlabs` group's key, with each request. With `stt.streaming` (off by default) each turn's audio as it comes, from its pre-roll, speech said over the agent included, and silence in place of the microphone's sound between turns, over one Scribe v3 Live WebSocket a call (`wss://api.elevenlabs.io/v1/speech-to-text/realtime`), with the call's language and the prompt's terms as keyterms (at most 50), the key in its handshake; each turn's own requests then go there, and the rest as before. Turn its training off (its Data use page) before the first request; its `DataFlow` says where it processes and keeps them |
| Speechmatics (`https://eu1.asr.api.speechmatics.com`, or us1 by `speechmatics.region`), only with `stt.provider = "speechmatics"`, a provider measured beside Groq (D-100) | Instead of Whisper's request, each caller turn's audio as one batch job in its `ar_en` pack (no prompt); the `speechmatics` group's key, with each request. The adapter deletes each job once its transcript is read; leave its training opt-in off |
| Cohere (`https://api.cohere.com`), only with `stt.provider = "cohere"`, a provider measured beside Groq (D-100) | Instead of Whisper's request, each caller turn's audio as one Transcribe Arabic request and the language the call names (Arabic when it names none; no prompt); the `cohere` group's key, with each request. Set its Data Controls toggle to Off before the first request; it keeps its logs 30 days |
| Soniox (`https://api.soniox.com`), only with `stt.provider = "soniox"`, a provider measured beside Groq (D-100) | Instead of Whisper's request, each caller turn's audio as one uploaded file and one async job, with the agent's two languages as hints and the Whisper prompt's terms as its context (at most 100); the `soniox` group's key, with each request. The adapter deletes the file and the job once the transcript is read; processed in the US |
| Telnyx (`wss://api.telnyx.com` for HUMAIN's engine, `https://api.telnyx.com` for its batch models), only with `stt.provider = "telnyx"`, a provider measured beside Groq (D-100) | Instead of Whisper's request, each caller turn's audio: with `telnyx.stt_model = "humain/realtime"` (the default) over one WebSocket a turn to HUMAIN's Arabic engine, run through Telnyx, at twice real time, code-switching whatever language the call names, and 1.5 s of silence after it; with a batch model, one request a turn; no prompt; the `telnyx` group's key, with each turn. Telnyx trains on none of it without a written opt-in, but HUMAIN's engine is a third party's, under HUMAIN's own terms, which are not public: send callers' audio only once the owner has confirmed HUMAIN trains on none of it (D-100). Where Telnyx and HUMAIN process and keep the audio is not stated |
| Nabrah (`wss://api.nabrah.ai`), only with `stt.provider = "nabrah"`, a provider measured beside Groq (D-100) | Instead of Whisper's request, each caller turn's audio at 16 kHz over one WebSocket a turn, with the Whisper prompt's terms as its priority words (at most 100); the `nabrah` group's key, in the session's first message. Nabrah trains its models on customer data unless the customer opts out by email: opt out before callers' audio goes (D-100). It stores data primarily in Saudi Arabia, kept as its retention controls are set |
| ElevenLabs (`https://api.elevenlabs.io`), by default (`tts.provider = "elevenlabs"`, D-114; with `"groq"`, Orpheus speaks instead) | The text the agent says, one streamed request a clause, with its language code and the voice `tts.languages` names; with `tts.stream_replies` on, the talker's clauses go instead on one WebSocket a call (`wss://api.elevenlabs.io/v1/text-to-dialogue/stream-input`, D-121), the same text, language code and voice; the `elevenlabs` group's key, with each request and on each socket's handshake. It keeps each take in the account's history unless zero retention (Enterprise) is on, and serves this laptop from its EU region (`x-region: europe-west4`, 2026-11-17); its `DataFlow` says the rest |
| Telnyx (`wss://api.telnyx.com/v2/text-to-speech/speech`, and `https://api.telnyx.com` for an Ultra voice), only with `tts.provider = "telnyx"`, a voice measured beside the default (D-114) | Instead of ElevenLabs' requests, the text the agent says, one WebSocket a clause, in the Bayan (or HUMAIN) voice `tts.languages` names, or one streamed request a clause for a Telnyx Ultra voice (D-143); the `telnyx` group's key, with each take. Telnyx keeps the takes it made in its text-to-speech cache and answers the same text from it; it trains on none of it without a written opt-in |
| Your trace backend (`tracing.endpoint`), or your own tracer provider | The spans of each turn and call, with what the caller said, the agent's replies and its tool calls with their results unless `tracing.include_transcripts` is off, after `tracing.redact`'s patterns: never audio or a secret ([tracing-and-logs.md](tracing-and-logs.md)) |
| The caller's browser | The agent's audio over WebRTC, and the captions, state, cards and notices on the data channel |

Nothing else: the library contacts no STUN server unless `server.ice_servers` names one (the
backend's peer and the browser then both use it), and sends nothing home. Your tools and your knowledge base adapter are your app's code: what they
reach is yours to say, and what they return goes to the chat model as data, and to the caller's
screen when it is a card. The browser's audio goes straight to your backend over WebRTC, with no
media server between.

## How long Phoenix keeps transcripts

Traces carry what callers and the agent said by default, and Phoenix keeps them **forever unless a retention
is set**: `PHOENIX_DEFAULT_RETENTION_POLICY_DAYS` is 0 by default, which means no limit. Set it
where Phoenix runs, or turn transcripts off with `T2V_TRACING__INCLUDE_TRANSCRIPTS=false`.

**For Ole5's owner tests** (the owner's ruling of 2026-11-03): the traces go to the local
Phoenix plan 002 ran on this laptop, on 127.0.0.1, with no retention setting, so they are kept
until the owner deletes the project. A test call the owner chooses to record, in the widget's recording box, is kept
under `var/` on this laptop until the owner deletes it.
