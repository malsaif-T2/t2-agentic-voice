# The browser client

`t2v-client.js` is the library's reference client for the browser: one ES module with no
dependency and no build step, speaking the protocol `t2v/1` ([serving.md](serving.md)). The
runtime serves it at `<prefix>/client/1/t2v-client.js`; a page on another origin may import it
from there or keep a copy on its own site. This page covers the call, its events, Stop and Esc,
the agent's voice lowered while the caller speaks over it, cut captions, the talker's cards and
the `thinking` and `confirming` states, push-to-talk and the browser's own noise steps; and, for
engineers, the dev page and the test console, with its speech-to-text pickers and its Noise
panel.

## Starting a call

Import it as a module, from where the runtime serves it (`"/voice"` here is the router's prefix):

```js
import { VoiceClient } from "/voice/client/1/t2v-client.js";
```

Call `VoiceClient.start(options)` inside the click that starts the call, so the browser lets the
page play the agent's audio. It resolves with the call, or rejects with a `VoiceClientError`.

| Option | What it is |
| --- | --- |
| `base` | The router's address: `"/voice"` on the same origin, or a full URL |
| `token` or `getToken` | A join token, or an async function that returns one |
| `language` | Optional: the caller's pick, `ar-SA`, `ar` or `en`; with none, the token's `locale`, then the agent's first language |
| `on` | Listeners by event name (below) |
| `audio` | Optional: an `<audio>` element to play the agent in; a new one otherwise |
| `escape` | `false` leaves Esc unbound |
| `pushToTalk` | `true` starts the call with push-to-talk on (below); off otherwise |
| `microphone` | Optional: `{ echoCancellation, noiseSuppression, autoGainControl, voiceIsolation, highPassHz }`, each optional: the browser's echo cancellation, noise suppression and auto gain, each on unless `false`; its voice isolation, asked for only when `true`; and a high-pass filter at `highPassHz` hertz (at most 1000; none at 0 or left out). Left out, the microphone is opened as it always was ("Noise in the room", below) |
| `choice` | Optional: `{ stt, model, voice, agent }`, the ids of your app's offers this call runs on and the name of an agent your app registered, each optional, sent before the offer; served only where the server turned `server.call_choices` on ("Letting the page choose a call's providers", below) |

It opens the microphone first, with the browser's echo cancellation, noise suppression and gain
control (unless `microphone` turns one off), and only then asks `getToken` for a token, so a
missing, busy or refused microphone spends no token. Then it joins, sends its offer, and sends
its ICE candidates once the offer is answered. The Ole5 widget starts its call so, in
[widget.js](../../apps/ole5-voice-agent/web/widget.js) (a JavaScript sample, which `poe docs`
does not compare with its file):

```js
    const call = await VoiceClient.start({
      base: "voice",
      language: page.language,
      getToken: token,
      pushToTalk: $("push-to-talk").checked,
      on: {
        state: (s) => state(words().states[s.state] ?? "", s.state),
        caption,
        card,
        notice: (n) => message(n.text),
        ended,
      },
    });
```

## Events

`call.on(name, listener)` adds a listener and returns a function that removes it; a listener
that throws is logged to the console and the others still run.

| Event | What the listener gets |
| --- | --- |
| `hello` | `{call_id, languages}`, once the data channel opens: the call's languages, its own first |
| `state` | `{state}`: `listening`; `thinking`, while a reply asked for has no audio yet (the talker or one of its tools at work) or a turn's transcript is awaited; `speaking` (below, "The agent thinking"); or `confirming`, while an action's read-back waits for the caller's answer and nothing plays ([tools-and-actions.md](tools-and-actions.md)) |
| `caption` | `{speaker, text, final, turn_id, reply_id, clause, cut}`: the caller's turn once heard (`speaker` `caller`, named by `turn_id`), or the agent's reply clause by clause as each starts playing (`agent`, named by `reply_id` and `clause`); `cut` is true for an agent's clause a stop cut while it played, sent again with the mark (below); under `session.model_progress_line`, `progress: true` marks a progress line, which a page may show apart from the reply's words (absent otherwise) |
| `card` | `{title, steps, rows, source, slot, links}`: an extra a tool of your own returned, for a client with a screen, its steps a list of text in order (empty when its source lists none), its `rows` the options it lists, each `{title, detail, value, mark, link}` (empty when it lists none; `link` a row's own `{label, url}`, `null` when it has none, D-130), `source` the document it comes from, `null` when there is none, `slot` the page segment it names (D-110), `null` when it names none, and `links` its links, each `{label, url}` (empty when it has none, D-126) (below, "Cards") |
| `duck` | `{level}`: the caller is speaking over the agent, whose voice now plays at `level` (0 to 1) of its volume until the session decides |
| `unduck` | `{}`: the session has decided, and the agent's voice is back to full volume |
| `volume` | `{level}`: the client changed the agent's volume, 1 at full; the client's own event, sent on each change, whatever caused it |
| `notice` | `{kind, text}`: `error` (a turn's transcript failed, or a reply's speech with none of it heard), `cut_off` (a reply's speech failed after the caller heard some of it, told at the reply's end) or `ended` (the call ended at a limit), its text in the call's language. A talker's failure, or a sentence the output guard held back, is told inside the reply instead: the `error` notice's text, or `cut_off`'s after words already said, said and captioned as one of its clauses |
| `ended` | `{reason}`: `hangup`, `caller_left`, `max_call`, `idle`, `transport` or `server` |
| `connection` | `{state}`: the peer connection's state as the browser reports it |
| `error` | A `VoiceClientError` from sending candidates, while the call goes on |

Show every text the session sends as text (`textContent`), never as HTML: captions hold what
the caller said.

## Stop, Esc and hanging up

- `call.stop()` makes the agent drop what it was saying and listen again, its voice back at full
  volume: the Stop button. Esc does the same unless `escape: false`.
- `call.hangup()` ends the call; the session says so with `ended`, or the call closes after
  3 s.
- `call.closed` says whether the call has ended; `call.callId` and `call.languages` are set as
  the call starts.

## The agent's voice lowered while the caller speaks

Under the runtime's `interruptions.mode` `two_step`, the default, the caller can stop the agent
by speaking over it ([concepts.md](concepts.md)). As soon as the server hears the caller over a
reply it sends `duck`, and the client plays the agent at `level` times the volume its audio
element had when the call started (the server's `interruptions.duck_level`, 0.25 by default):
the agent keeps talking, quieter, while the server decides from the caller's words whether to
stop. `unduck` follows once it has decided, whatever it decided, and the client plays the agent
at full volume again.

The client also brings the volume back to full on its own `stop()`, on the first caption of a new
reply, and when the call ends, so no reply plays lowered whatever reaches it. Each change is a
`volume` event; the page need do nothing with it, and may show it (the dev page shows a
percentage). If you pass your own `audio` element, the client sets its volume during the call,
from the volume it had at the start. Under the `drop` mode the server sends neither message.

## Cut captions

Under `two_step`, when a stop cuts a clause while it plays (the server's, or the caller's Stop
button or Esc), the server sends that clause's caption again with `cut: true`. Show it as cut:
the caller heard only its start. Ole5's widget shows a cut clause muted and ended by an ellipsis,
keeping each clause in an element of its own so the mark lands on the right one. A caller's
caption is never cut.

## Words typed on the page

The client has no method for typing into a call: your page sends the words to your own server,
which hands them on with `LiveCall.typed` ([concepts.md](concepts.md), "Turns your app starts").
The session then sends them back as the caller's caption, like words it heard, once their turn
begins. If your page shows typed words as they are sent, skip that caption or it shows them twice.
A turn the talker starts itself sends no caller's caption: the agent's captions simply come.

## Cards

A talker's reply says every step of its answer aloud, and nothing the caller needs is only on a
screen, which they may not have (D-075). A `card` is an extra for a client with one: a title,
its steps in order, and the document they come from. Only a tool of your own shows one, by
returning a `ToolResult` with a `card`; the knowledge tool shows none
([concepts.md](concepts.md), "Cards"). The session sends a card only once the output guard has
read its text, as it reads a clause's.

The client hands the page each card as one `card` event, and drops a message that is not one
(no title, steps that are not text). A card's option `rows` (a tool's `CardRow`s: the flights or
plans a reply listed, at most 8) come each as `{title, detail, value, mark, link}`: a title of up
to 80 characters, a detail of up to 120 and a value of up to 40, each text or `null`, a `mark` of
`best`, `chosen` or `unavailable`, or `null`, and the row's own `link` (D-130) or `null`. The client drops a row that is not one and keeps
the rest; a card from a session that sends no rows has an empty list. A card may name its
`slot` on the page (D-110): lowercase letters and `_`, at most 20 of them (`outbound`, say), or
`null`, `null` too from a session that sends none, and the client drops a card whose slot is of
another shape. A page with segments of its own puts the card in the one its slot names (the
flight page has three); a page that knows no such slot shows it where it shows every card. A
card's `links` (a tool's `CardLink`s, at most 2, D-126) come each as `{label, url}`: a label of
1 to 40 characters with no digit, and an https url with a host, of at most 2048 characters of
printable ASCII; the client drops a link that is not one, and a card from a session that sends
none has an empty list. Show each as a link of its label (as text) to its url, opened in a new
tab (`target="_blank"`, `rel="noopener noreferrer"`), and never build a link from a card's
text; the dev page and the dev console do so below the card. A row's own `link` (D-130), when it
has one, is checked the same way (`null` when it is not one, the row kept); the dev page and the
dev console show it after the row's texts. Map a mark to a style
(Ole5's widget and the dev page set it as the line's `data-mark`), never to markup, and show a
row's texts as text, as every other text of the card. Show it beside the captions, a new card in place of the
last, and every text as text (`textContent`): a passage's steps are the knowledge base's words,
not your page's. Ole5's widget shows the card above the captions, so the captions growing below
never move it, with its steps numbered and each line in the direction of its own first strong
character (`dir="auto"`): an Arabic step reads right to left and an English one left to right,
in a call of either language. A new call clears it. Its card, in
[widget.js](../../apps/ole5-voice-agent/web/widget.js):

```js
// The newest card in place of the last, or none (`null`, a new call's).
function card(c) {
  const steps = (c?.steps ?? []).map((text) => {
    const step = document.createElement("li");
    step.dir = "auto";
    step.textContent = text;
    return step;
  });
  $("card-title").textContent = c?.title ?? "";
  $("card-steps").replaceChildren(...steps);
  $("card-source-name").textContent = c?.source ?? "";
  $("card-source").hidden = !c?.source;
  $("card").hidden = !c;
}
```

## The agent thinking

`state` is `thinking` while a reply has been asked for and has no audio yet: the talker waiting
on the model, a tool running with nothing left to play, or a turn's transcript still to come.
It turns `speaking` when the reply's first audio plays, and back to `thinking` when the reply has
played all it has while the model still writes or a tool still runs; `listening` once it is
done. A search whose answer takes long gets a progress line ("Let me check the guide."),
which plays as `speaking`. Show it plainly: Ole5's widget says "Thinking" («يفكر») beside a
pulsing dot, so a caller who hears nothing for a second knows the agent is at work.

## Push-to-talk

When the agent's voice comes back through a laptop's speakers past the browser's echo
cancellation, push-to-talk keeps the microphone off except while the caller holds a key or a
button. It is off by default:

- `pushToTalk: true` among the options starts the call with it on; the `call.pushToTalk`
  property turns it on or off during the call, and lets go of any hold.
- `call.talk(true)` as the page's key or button goes down, and `call.talk(false)` as it comes up.
  While push-to-talk is on, the microphone's track sends sound only between the two, and silence
  otherwise; the call goes on either way. With it off, `talk` changes nothing.

The server is not told: it hears silence while nothing is held. Ole5's widget has a switch the
caller turns on before or during the call, then holds Space or a Talk button to speak. It sets
`call.pushToTalk` from the switch again once `start` resolves, in case it was flipped while the
call started; the button is usable only once the call exists, so a hold begun while the call
starts is not lost; and the hold ends when the window loses focus. Its hold, in
[widget.js](../../apps/ole5-voice-agent/web/widget.js):

```js
// Push-to-talk's hold: the microphone on while Space or the talk button is held.
function talk(held) {
  $("talk").setAttribute("aria-pressed", String(held));
  page.call?.talk(held);
}

// Space holds the microphone open while push-to-talk is on, and then neither clicks a focused
// button nor flips the switch.
function space(event) {
  if (event.code !== "Space" || !page.call || !$("push-to-talk").checked) return;
  event.preventDefault();
  if (event.type === "keyup") talk(false);
  else if (!event.repeat) talk(true);
}
```

## Errors

A `VoiceClientError` has a `code`, a `message`, and, from the server, its HTTP `status`, a
`notice` to show (a client of another protocol version gets one) and a `reference` the server
logged. Its codes are the server's (`join_rejected`, `protocol_mismatch`, `forbidden` and the
rest: [serving.md](serving.md)) or the client's own:

| Code | Why |
| --- | --- |
| `microphone_missing` | No microphone was found |
| `microphone_busy` | Another program holds the microphone |
| `microphone_refused` | The browser refused the page the microphone |
| `microphone_failed` | It could not be opened, or the page is not HTTPS or this machine's own address |
| `network` | The voice server could not be reached |
| `http_error` | The server refused a request with no error body of its own (a proxy's page, say): `status` holds its HTTP status |
| `no_token` | `getToken` gave no token |
| `ended` | The call ended while it was starting |

## Tokens and consent

Your page shows its consent screen before the call starts, then passes the consent text's
version and the caller's recording choice to whatever mints the token: your own route, behind
your sign-in. The token carries the consent, and no later message can change it. The Ole5
widget's `getToken` asks its token route for one, sending the owner's access code and the
consent its screen recorded, in
[widget.js](../../apps/ole5-voice-agent/web/widget.js):

```js
    response = await fetch("token", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        code: $("code").value,
        consent: { version: CONSENT_VERSION, record_audio: $("record").checked },
      }),
      cache: "no-store",
    });
```

## What the client reports

Once connected, the client sends `client_stats` (the selected candidate's type, the time to
connect; whether echo cancellation, noise suppression, auto gain and voice isolation applied,
as the microphone's track says, each null where the browser does not say; and the high-pass
filter's frequency, null when none runs) and again when the first audio plays, and a
`playback` report as each clause of the agent's reply starts and ends playing, read from the
level of the agent's audio. The session keeps them in the call's report; the page does nothing
for them. A page that wants to show what the browser applied reads `call.microphone`: the same
five, as `{ echoCancellation, noiseSuppression, autoGainControl, voiceIsolation, highPassHz }`.

## Noise in the room

A browser cleans the microphone before the call hears it: echo cancellation (the agent's own
voice, back through the speakers, taken out), noise suppression (steady noise lowered) and auto
gain (the level evened out), each on by default. The `microphone` option turns each off, asks
for the browser's voice isolation where it has one, and puts a high-pass filter after them,
which takes out hum and rumble below its frequency:

```js
const call = await VoiceClient.start({
  base: "/voice",
  getToken,
  microphone: { noiseSuppression: true, voiceIsolation: true, highPassHz: 120 },
});
```

A browser may ignore what it is asked: Chrome on Windows may not know voice isolation, and a
device may keep its own noise suppression on. What it applied is in `call.microphone` and in
the call's `client_stats`, so compare them with what you asked. Turning echo cancellation off
lets the agent hear itself through a laptop's speakers. The filter runs on the page's own
AudioContext (made in the click that starts the call): the call sends the filter's output, the
microphone's own track still ends the call when it is unplugged, push-to-talk turns both off,
and the call's end stops both. With no Web Audio, the call sends the microphone unfiltered and
reports no filter. The server's own noise switches (`T2V_NOISE__GATE`, off by default like the
others in [.env.example](../../.env.example)) work on what the call receives; the test console tries
both kinds for one call ("Trying the noise switches in the dev console", below).

One of them, `T2V_NOISE__NEARFIELD` (on by default since a measurement of 2026-12-14, D-161; `false` turns it off), runs Nearfield, a small
model that keeps the voice nearest the microphone and turns down noise and voices farther away,
on all the audio the call hears: the speech detector, speech-to-text and Smart Turn hear its
output, 48 ms later, so a colleague talking behind the caller is turned down for the
turn-taking and the words alike; the call's recording keeps the audio as it came, and the level gate stands aside
while Nearfield runs. The call never waits on the model: should the server fall behind (a piece
waiting for it), it filters all the audio waiting in one go, about five times as fast as it is
spoken; only audio that waited more than 0.5 s passes as it came, and Nearfield starts again at
once, logged as `noise_nearfield_caught_up`; should more than 2 s of the last 10 s of the
caller's audio have passed so, Nearfield pauses for 10 s of the caller's audio (each later pause
in the call twice as long), the audio passing as it came, then starts again: it logs
`noise_nearfield_stopped` and emits the event `NearfieldStopped` with `back_in_s`, then
`noise_nearfield_resumed` and `NearfieldResumed`; the test console and Agent Lab show the pause
in red and Nearfield back in amber. At each call's end `noise_nearfield_waited` gives the longest
waits, the catch-ups and the pauses. It comes with the library's `nearfield` extra, which is not on PyPI, so a
team adds the extra and its source:

```toml
[project]
dependencies = ["t2-agentic-voice[nearfield]"]

[tool.uv.sources]
nearfield = { git = "https://github.com/ground-state-foundry/nearfield", tag = "v2.3.1" }
```

Without the extra a call logs `noise_nearfield_skipped` and runs without it.

## Browsers

Chrome and Edge are the supported browsers (D-018). A page needs a secure context to open a
microphone: HTTPS, or `localhost` or `127.0.0.1` on the caller's own machine.

## The dev page

`<prefix>/dev` is a call page with no code of its own: a join token field (any text for the dev
caller), a language, Start, Stop and Hang up, push-to-talk (a switch and a Talk button held), the
call's state (`thinking` while the talker or a tool works), the agent's volume, the newest card
above the captions (its title, its steps numbered, its source), its captions (a clause a stop cut
marked `[cut]`) and its notices. It loads only the client and its own stylesheet,
`<prefix>/dev.css` (the test console's look, light or dark as the browser is set), under a
policy that takes scripts and styles from the server alone, and answers only under `env` dev,
with the dev page on, to a browser on the same machine ([quickstart.md](quickstart.md)).

## The test console

`<prefix>/dev/console` is a page for the engineers who test an agent (D-083): every call on the
runtime, turn by turn, read from the runtime's own events. It comes with the dev page, so `t2v
dev` serves it, and so does an app's server under `env` dev with `T2V_SERVER__DEV_PAGE=true`: for
Ole5, `http://127.0.0.1:7861/voice/dev/console`, and for the flight agent
`http://127.0.0.1:7862/voice/dev/console`. It shows calls made from any page on that runtime,
and can make its own.

To start a call from the console, leave **Join token** empty and press **Start call**. When your
app declares a dev caller (below), the console makes a signed join token for that caller
(`POST dev/token`) and joins with it: the same kind of token your own page gets, verified once
by your identity source, so the call runs as one from your page. It needs no access code, and
your app's own limits never count it. When the app declares none, or the server holds no join key
that signs (`T2V_JOIN__KEYS` and `T2V_JOIN__CURRENT_KID`), the console joins with `dev`, which
`t2v dev` takes. Under `t2v dev` with no identity source of your own, `DevIdentity` takes any
token and always gives the caller `dev` and a consent that keeps no audio, so the dev caller
shows only on a server that verifies signed tokens, as Ole5's does. A token typed in the field
is used as typed. **Keep the call's audio**, off
unless ticked, is the consent the console's token carries; the audio is kept only when
`privacy.record_audio` is on too ([data-and-privacy.md](data-and-privacy.md)).

The dev caller is `server.dev_caller`: a caller of your app's, its subject and its attributes,
which nothing in a request can change. Declare it in code:

```python
settings = VoiceSettings.from_env(
    server={"dev_caller": {"subject": "tester", "attributes": {"department": "support"}}}
)
```

or as JSON in `T2V_SERVER__DEV_CALLER`. It is read only under `env` dev with the dev page on.
Ole5 declares its demo customer under `env` dev, so a call the console starts makes and reads
that customer's tickets, as a call from the widget does: open the console with `T2V_ENV=dev`
and `T2V_SERVER__DEV_PAGE=true`, leave the token empty and press Start.

For each turn it shows:

- what speech-to-text heard;
- the time of each step from the end of the caller's speech, as numbers and as bars: Smart
  Turn's "complete", the end of the turn, the transcript, the model's first token, a progress
  line, the first audio (the time to first audio) and its playback in the browser; Whisper's and
  Orpheus's own times; and the time the tools took ([latency.md](latency.md));
- each tool call: its name, whether it succeeded or what failed, how long it ran, the arguments
  the model wrote and what the tool returned;
- an action's read-back with the draft it read, the yes rule's decision and whether its lists
  (`words`) or the model decided, and the write: done, failed or unknown, how long after the
  yes, and the write's result (for Ole5, the ticket's number);
- what the agent said, how much of it played, interruptions and what decided them, guard
  blocks and provider failures; and the requests and tokens the turn used.

Beside the turns: the call's median and worst time to first audio, each model's usage, the record
of completed actions, the connection and how the call ended; under them, every event in order,
filtered by kind. **Export JSON** saves the call's events, with the agent's setup, to attach to a
bug report. **Setup** shows what the agent runs with: its tools and actions, its languages, its
models and voices, and the settings that shape a turn's timing, with no secret.

The page reads `GET dev/feed?after=N`, which answers once a new event comes, or after 10 s with
none. The runtime saves every call's events, since these are development calls: one JSON line
per event in `dev-console/<call ID>.jsonl` under the data folder (`storage.var_dir`), which
nothing deletes, so delete the folder to clear it. After a restart the console shows the
newest 20 calls again, read back from there; the page holds the last 20 calls, and the files
hold them all. None of it goes to a log. Since the events hold what callers said and what tools
returned, and its token starts a call as your dev caller, every route of the console answers
only under `env` dev, to a browser on this machine that names it `localhost`, `127.0.0.1` or
`[::1]`; any other request gets a plain 404. The token itself never goes to a log: the line
`dev_token_minted` says only whether its consent keeps the audio.

## Letting the page choose a call's providers

An app may let its own page choose, call by call, the speech-to-text, the chat model and the
voice among offers the app gives in code (D-140). Each offer has an id of the app's own; the
page sends ids alone, never a provider's or a model's name, so a call runs only on what the app
offers. Each voice offer's `languages` are its own provider's voices, here Orpheus' from
`TtsSettings(provider="groq")`; the bare `TtsSettings()` holds ElevenLabs'. From
[test_call_options.py](../../tests/t2_agentic_voice/api/test_call_options.py):

```python
from t2_agentic_voice import TtsSettings, VoiceRuntime
from t2_agentic_voice.server import CallOptions, ModelOffer, SttOffer, VoiceOffer

orpheus = TtsSettings(provider="groq").languages
options = CallOptions(
    stt=(
        SttOffer(id="whisper", provider="groq", model="whisper-large-v3"),
        SttOffer(id="scribe", provider="elevenlabs", model="scribe_v3"),
    ),
    models=(ModelOffer(id="gpt-5.5", model="gpt-5.5", reasoning_effort="none"),),
    voices=(VoiceOffer(id="orpheus", provider="groq", languages=orpheus),),
)
runtime = VoiceRuntime(agent, settings=settings, identity=tokens, call_options=options)
```

Then turn `server.call_choices` on (`T2V_SERVER__CALL_CHOICES=true`; off by default, and with
it off the routes are not mounted and the options are ignored). The offers are checked against
the settings when the router is built, so a wrong pair stops the server there, never a call: a
speech-to-text model its provider does not take, a model with an effort it does not take
(OpenAI's models take function tools only with `none`), or a voice missing one of the presets
`tts.languages` holds. The setting on with no options stops it too, naming the setting.

The router then serves two routes:

- **`GET choices`**, the menu: each group's offers, by id, with their providers and models, and
  `default`, the offer each group runs on when nothing is chosen (the settings' own; `null` when
  no offer is). It lists Groq's offers and the settings' own providers always, and another
  provider's only when the server holds its key (`T2V_ELEVENLABS__API_KEY`,
  `T2V_OPENAI__API_KEY`, `T2V_TELNYX__API_KEY`, or their `_FILE` forms), so a page never offers
  what would fail. It never names a key, a key's file or a voice's ID, and needs no token.
- **`POST choices`**, one call's choice, which the client sends for you when `VoiceClient.start`
  is given `choice: { stt, model, voice }`: after the join, before the offer, with the call's ID
  and offer secret. An id the menu does not list in its group is refused with a plain error that
  repeats nothing sent, and the call does not start; an id that is the group's default counts as
  no choice, and a `choice` with no id sends nothing, so a page that changed nothing costs the
  call no request.

The first call that chooses a voice opens it: its fixed phrases are made once, which takes a few
seconds on a new machine and milliseconds after, from their files; a voice that cannot be
opened refuses the choice (400, "That voice could not be opened just now"), and the next choice
of it tries again. The client waits for the choice's answer before the offer; an offer sent
while the voice opens runs on the server's own, and the choice is then refused (409
`already_offered`), never kept. Each chosen voice keeps its own clause cache, under
`<agent>/choices/<id>/clauses` in the data folder. A chosen OpenAI model writes the talker's
replies; the library's own short checks (the yes rule's, an uncertain overlap's) stay on Groq's
`openai/gpt-oss-120b` whatever is chosen.

`runtime.call_choice(call_id)` names what each call ran on, by ids (None for a call with no
choice), for your records, for the last 200 calls; each call's usage in its report names the
models it really used, its speech-to-text's among them. The flight agent is the example: its
offers in `flight_voice/choices.py`, its menus under Options in `web/choices.js`, and its call
log's setup per call.

### Choosing the call's agent

When your app registers agents beside its runtime's own while it runs
([serving.md](serving.md), "One server, several agents"), the page names the one a call runs on
by the name the app put it under, beside the other ids:

```js
const call = await VoiceClient.start({
  base: "voice",
  getToken: token,
  choice: { agent: "lab-k3m9x2pq", voice: "orpheus" },
});
```

The client sends `agent` only when it names one, in the same `POST choices`. The call greets
with that agent's greeting and keeps its instructions, tools and languages to its end; a choice
of the agent alone runs it on the server's own speech-to-text, model and voice. A name the app
has not put, or has removed, is refused as an id not offered, naming nothing sent; `GET
choices` never lists agents, so the page knows its agents from your app. An agent new on a voice
has its fixed phrases made first: the choice waits for them up to 30 s, then is refused (400,
"That agent is still getting ready on this voice: start the call again in a few seconds."),
the making going on, so the next press finds them; an app avoids the wait with
`runtime.call_agents.prepare(name, voice=...)` once the agent is put. `call_choice(call_id)`
names the agent a call ran on (`agent`), beside the ids.

## Trying speech-to-text providers in the dev console

The test console can hear each of its own calls with another speech-to-text provider and model,
so you and a teammate can try them side by side without changing the server's settings.
ElevenLabs' Scribe v3 is the default for every other call (D-105), and Groq's Whisper the
fallback ([the comparison of 2026-11-16](../project/stt-report-2026-11-16.md) says why).

**1. Paste the keys** you have into the `.env` at the repository's root (never committed), one
line each, each the key string itself as its provider's dashboard shows it (the team keeps keys
this way, the owner's choice of 2026-11-16; a `_FILE` form naming a file that holds the key also
works). A provider with no key is simply not offered:

```bash
T2V_GROQ__API_KEY=gsk_...                       # always needed: the chat model and the voice
T2V_ELEVENLABS__API_KEY=sk_...                  # needed: Scribe v3, the default speech-to-text
T2V_SPEECHMATICS__API_KEY=...                   # the ar_en pack (T2V_SPEECHMATICS__REGION=eu)
T2V_COHERE__API_KEY=...                         # Transcribe Arabic
T2V_SONIOX__API_KEY=...                         # stt-async-v6
T2V_TELNYX__API_KEY=...                         # HUMAIN's Arabic engine (humain/realtime) and Telnyx's batch models
T2V_NABRAH__API_KEY=...                         # Nabrah's Saudi Arabic model
T2V_ENV=dev                                     # the test console runs only under dev
T2V_SERVER__DEV_PAGE=true
```

Every provider the library takes is listed with its key's name in
[the settings reference](../generated/settings.md); each one added later is offered the same way
once its key is set.

**2. Start the dev console.** With those two lines in the `.env` and the app's own ones (for
Ole5, its README's table: the access code, the join key and the knowledge base's sign-in;
[.env.example](../../.env.example) lists every line), start your app's server on this machine; for Ole5,
`uv run python -m ole5_voice.server --env-file .env`, and open
`http://127.0.0.1:7861/voice/dev/console` (with `t2v dev`, `http://127.0.0.1:7860/voice/dev/console`).
The server logs `stt_choices_offered` with the providers it offers, never a key.

**3. Pick, then press Start call.** Beside the join token: **Speech-to-text** (the providers this
server has a key for), **Model** (the ones that provider takes: Groq's `whisper-large-v3` and
`whisper-large-v3-turbo`, one each for the others), and **Language mode** (the call's language
`session`, none for the provider to detect `auto`, and the others `stt.live_language` has). The
pickers start on the server's own settings, and your last pick is remembered in this browser.
The choice applies to the call you start, and only to it; the line under the pickers says what
the server's own settings are. Each turn then reads **Heard by** the provider and model that
heard it, with the time its request took, and the console's saved records (`dev-console/` under
the data folder) carry the same `heard_by`, so two calls can be compared turn by turn.

A choice the server does not offer is refused with a plain error before the call starts. Only
this console may choose this way: its routes (`GET` and `POST dev/stt`) answer only under `env`
dev, to a browser on this machine, and no join token can set a call's speech-to-text (your
app's own page may, among your offers, with `server.call_choices`: above). Should both choose
for one call, the app's page's choice is the one it runs on; the console's **Heard by** names
only its own choice or the server's settings, so for a call your page chose it still names the
server's own (TD-159).
A chosen call's audio goes to that provider; what each keeps is in
[data-and-privacy.md](data-and-privacy.md). The measured comparison of the providers on the
golden set, with the numbers to choose by, will be the speech-to-text bake-off's report.

## Trying the noise switches in the dev console

The test console's **Noise** panel, under its controls, sets the noise switches of each call
you start from it (plan 017), so you can play noise from a phone while you talk to the laptop
and compare the switches one by one and together, with no restart:

- **Browser**: **Noise suppression**, **Auto gain** and **Echo cancellation** (each on; echo
  cancellation off lets the agent hear itself through the speakers), **Voice isolation** (off;
  asked for when on, and Chrome on Windows may ignore it) and a **High-pass filter** (off, 80,
  120 or 150 Hz): the client's `microphone` option ("Noise in the room", above).
- **Server**: the **Level gate** (off, the library's default), with **Louder than the room, dB**
  (5) and **Below the caller, dB** (12); the **Cleaner** (off, detector only, or all audio); the **Strict
  detector** (off); **Nearfield (the nearest voice)** (off); and the **Room rules** (off): the
  `noise` settings
  ([the settings reference](../generated/settings.md)). The client sends them as its
  `noiseChoice`, `POST dev/noise` with the call's ID and offer secret, before the offer, as the
  speech-to-text pickers' choice goes; the line under them names the server's own, which a
  call from the console does not use.

The panel is remembered in this browser; **Back to defaults** sets it back. Press **Start call**
as before. Once the microphone is open, **Applied by the browser** lists each browser switch as
asked and as the microphone's track applied it, for example "noise suppression: off (applied:
true)", a line the browser did not follow marked; it stays after the call ends. Each call you
start is labelled with what it changed from the defaults, for example "Noise: high-pass 120 Hz ·
gate off" or "Noise: gate (room +5 dB, caller −8 dB)", in the calls list and at the top of the call's summary, and the
label is remembered in this browser for your newest 50 calls, so the tries can be compared
afterwards.
The summary's **Connection** shows, for every call, what its browser reported applying.

Like the speech-to-text choice, the panel's choice is the console's alone: `POST dev/noise`
answers only under `env` dev, to a browser on this machine, and applies to the one call it
names, taken once by its offer.
