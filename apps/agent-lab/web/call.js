// The call (for app.js), on the library's reference client, loaded from where the server serves
// it (`./voice/client/1/t2v-client.js`, relative, as every URL of the page) at the first call. It
// calls the saved agent in the builder, named in the column's heading, on the agent's own voice,
// with Hear and Think (choices.js) and the language to start in (one of the agent's). The agent
// in hand, or a voice picked in Options, asks `POST api/agents/{id}/prepare` for the saved
// revision on that voice (ready.js' `prepared`; a draft never saved prepares nothing until its
// save), so a voice saved again is the next call's: while it runs the panel says "Getting <voice>
// ready", then "Ready"; a 202 (the server held the ask about 20 s) is asked again at once, six
// times in a row, then every 30 s. Readiness lights (lights.js): the voice (getting ready: wait;
// ready; refused: fault, in the server's words), each MCP server and each ticked document group,
// from prepare's answer (one not reachable, needing a token, indexing, empty or missing leaves
// Call on, its light saying so: the call still starts).
// The dock under the conversation holds the Call button, off with its reason in words and reading
// Save and talk while the draft is unsaved, ported from their builder (BuilderPage.tsx): one
// press saves the draft (posted, or put with its revision), has it ready and starts the call,
// `choice: {agent, ...}`; a refusal starts nothing and says why. Beside it the button to the
// agent's talk page (`talk?agent=<id>`, a new tab), shown for a saved agent with no unsaved
// changes and no fix needed, and never during a call or while a press runs; this panel alone
// shows or hides it. During a call the builder, the list and the menus are off (app.js's
// `lock`), "Hang up to change the agent." Then Hang up, Mute, the state and the captions of what
// was heard and said (captions.js), each tool call folded in among them from the server's watch
// (watch.js, loaded at the first call; once the call ends, the rows still running are settled
// when the server says it ended), and a line when its Nearfield paused or stopped (red) or is back (amber, D-161); under `env` dev the test console's link, shown once the first
// call asks whether the server serves it. Every text is set as text.

import { Captions } from "./captions.js";
import { el, same } from "./form.js";
import { groupLights, light, serverLights } from "./lights.js";
import { IDLE, TokenError, prepared, token } from "./ready.js";
import { LANGUAGES, WORDS, fill } from "./texts.js";

const CLIENT = "./voice/client/1/t2v-client.js";
const WATCH = "./watch.js";

export class CallPanel {
  #ready = IDLE;
  #call = null;
  #watch = null; // the call's tool lines (watch.js), while followed
  #calls = 0; // the calls started, so a late watch never touches the next one's rows
  #busy = ""; // saving, preparing or starting, while a press runs
  #locked = false;
  #muted = false;
  #said = ""; // the state line's text, unmuted
  #probed = false; // whether the test console was asked for

  // `$` finds an element by id; `choices` the menus; `builder` the agent in hand (builder.js);
  // `hooks.lock(on)` turns the builder and the list off during a call, `hooks.ended()` follows
  // it, `hooks.save()` saves the draft (app.js).
  constructor($, choices, builder, hooks) {
    Object.assign(this, { $, choices, builder, hooks });
    $("call-button").addEventListener("click", () => this.press());
    $("hangup").addEventListener("click", () => this.#call?.hangup());
    $("mute").addEventListener("click", () => this.#mute(!this.#muted));
    $("voice").addEventListener("change", () => this.prepare()); // after the builder's own
    this.captions = new Captions($("captions"));
  }

  // The voice the agent in hand speaks: the draft's, a pick not saved yet included.
  #voice() {
    return this.builder.draft?.voice ?? null;
  }

  // The saved agent ready on the agent's voice (app.js asks again whenever the agent in hand
  // changes): whether it is, once known.
  prepare() {
    const saved = this.builder.saved;
    if (!saved?.definition || saved.state !== "saved") {
      this.#ready = IDLE;
      this.render();
      return IDLE.done;
    }
    const voice = this.choices.voice(this.#voice());
    const key = `${saved.id} ${saved.revision} ${voice ?? ""}`;
    if (this.#ready.key === key && this.#ready.state !== "refused") {
      this.render();
      return this.#ready.done;
    }
    const ready = { key, state: "preparing", voice, why: "", done: null };
    this.#ready = ready;
    const still = () => this.#ready === ready;
    ready.done = prepared(saved.id, voice, still, (servers, groups) => Object.assign(ready, { servers, groups })).then((got) => {
      if (got === null || !still()) return false;
      Object.assign(ready, got); // its state, why, each MCP server's state by key and each group's by id
      this.render();
      return got.state === "ready";
    });
    this.render();
    return ready.done;
  }

  // The heading, the buttons, the reason and the lights, drawn again.
  render() {
    const state = this.builder.state();
    const live = this.#call !== null;
    const { on, why } = this.#reason(state);
    const button = this.$("call-button");
    button.textContent = this.builder.dirty() ? WORDS.saveAndTalk : WORDS.call;
    button.disabled = !on || this.#busy !== "" || this.#locked;
    button.hidden = live;
    this.$("hangup").hidden = !live;
    this.$("mute").hidden = !live;
    this.$("call-why").textContent = live ? "" : why;
    const draft = this.builder.draft;
    this.$("call-agent").textContent = draft === null ? WORDS.callAgentNone : draft.title || WORDS.callAgentUntitled;
    this.#talk(live || this.#busy !== "" || this.#locked);
    this.#languages();
    this.#voiceGone();
    const name = this.choices.voiceName(this.#voice());
    const voice = { idle: ["", WORDS.voiceIdle], preparing: ["wait", fill(WORDS.voicePreparing, { voice: name })],
      ready: ["ready", fill(WORDS.voiceReady, { voice: name })], refused: ["fault", WORDS.voiceRefused] }[this.#ready.state];
    light(this.$("light-voice"), ...voice);
    serverLights(this.$("light-servers"), this.builder.saved?.definition?.mcp_servers ?? [], this.#ready);
    groupLights(this.$("light-groups"), this.builder.saved?.definition?.document_groups ?? [], this.#ready);
  }

  // The Call button pressed: saved first when the draft is unsaved, then ready, then called.
  async press() {
    if (this.#call || this.#busy || this.#locked) return;
    const audio = new Audio(); // made in the click, before any await: the page may play it
    this.#message("");
    try {
      if (this.builder.dirty()) {
        this.#busy = "saving";
        this.render();
        if (!(await this.hooks.save())) return;
      }
      this.#busy = "preparing";
      this.render();
      if (!(await this.prepare())) return;
      this.#busy = "starting";
      this.render();
      await this.#start(audio);
    } finally {
      this.#busy = "";
      this.render();
    }
  }

  #reason(state) {
    const preparing = fill(WORDS.preparing, { voice: this.choices.voiceName(this.#voice()) });
    if (this.#busy === "saving") return { on: false, why: WORDS.callSaving };
    if (this.#busy === "starting") return { on: false, why: WORDS.callStarting };
    if (state === "none") return { on: false, why: WORDS.callNone };
    if (state === "unavailable") {
      return { on: false, why: this.builder.saved?.state === "newer" ? WORDS.callNewer : WORDS.callNeedsFix };
    }
    if (state === "problems") return { on: false, why: WORDS.callProblems };
    if (state === "unsaved") return { on: true, why: WORDS.callUnsaved };
    if (this.#ready.state === "preparing") return { on: false, why: preparing };
    if (this.#ready.state === "refused") return { on: false, why: this.#ready.why };
    if (this.#ready.state === "ready") return { on: true, why: WORDS.callReady };
    return { on: false, why: WORDS.callNone };
  }

  async #start(audio) {
    const saved = this.builder.saved;
    let client;
    try {
      client = await import(CLIENT);
    } catch {
      this.#message(WORDS.callFailed);
      return;
    }
    this.captions.clear(this.builder.draft?.title ?? "");
    this.#nearfield(null);
    if (!this.#probed) {
      this.#probed = true; // served under env dev alone: its link shown only where it answers
      fetch("voice/dev/console", { cache: "no-store" })
        .then((response) => (this.$("console-line").hidden = !response.ok))
        .catch(() => {});
    }
    this.#lock(true);
    this.#stateLine(WORDS.connecting);
    const watching = this.#watching(); // its secret asked as the call starts, never waited for
    try {
      const call = await client.VoiceClient.start({
        choice: this.choices.picked(saved.id, saved.definition.voice ?? null),
        base: "voice",
        language: this.$("call-language").value || undefined,
        getToken: token,
        audio,
        on: {
          state: (s) => this.#stateLine(WORDS.states[s.state] ?? ""),
          caption: (c) => this.captions.add(c),
          notice: (n) => this.#message(n.text),
          ended: (e) => this.#ended(e),
        },
      });
      this.#call = call.closed ? null : call;
      this.#follow(watching, call.callId);
    } catch (error) {
      watching.then((watch) => watch?.stop());
      this.#lock(false);
      this.#stateLine("");
      const known = error instanceof client.VoiceClientError || error instanceof TokenError;
      this.#message(known && error.message ? error.message : WORDS.callFailed);
    }
  }

  #ended(e) {
    this.#call = null;
    this.#mute(false); // a new call starts unmuted
    this.#lock(false);
    this.#stateLine(e?.reason === "transport" ? WORDS.lost : WORDS.ended);
    this.#settled();
    this.hooks.ended();
  }

  // A watch (watch.js) for the call that starts now, the last one's stopped; null where it
  // cannot load, which leaves the tool rows out.
  #watching() {
    this.#watch?.stop();
    this.#watch = null;
    const n = ++this.#calls;
    return import(WATCH).then(({ Watch }) => (n === this.#calls ? new Watch() : null), () => null);
  }

  // The started call's tool lines followed into the captions; settled at once if it ended first.
  #follow(watching, callId) {
    const n = this.#calls;
    watching.then((watch) => {
      if (watch === null || n !== this.#calls) return watch?.stop();
      this.#watch = watch;
      watch.follow(callId, (e) => (e.kind.startsWith("nearfield_") ? this.#nearfield(e) : this.captions.tool(e)));
      if (this.#call === null) this.#settled();
    });
  }

  // The line of the call's Nearfield paused, stopped or back (`line`, the watch's), or none (null).
  #nearfield(line) {
    const back = line?.kind === "nearfield_resumed", said = back ? WORDS.nearfieldBack : line?.back_in_s != null ? fill(WORDS.nearfieldPaused, { s: line.back_in_s }) : WORDS.nearfieldModel;
    Object.assign(this.$("call-nearfield"), { hidden: line === null, textContent: line === null ? "" : said, className: back ? "flag back" : "flag" });
  }

  // The call ended: its rows still running settled once the server says it ended too.
  #settled() {
    const watch = this.#watch;
    const n = this.#calls;
    this.#watch = null;
    watch?.ended().then(() => {
      if (n === this.#calls) this.captions.settle();
    });
  }

  #lock(on) {
    this.#locked = on;
    this.$("call-locked").hidden = !on;
    this.$("call-language").disabled = on;
    this.choices.able(!on);
    this.hooks.lock(on);
    this.render();
  }

  #mute(on) {
    this.#muted = on;
    if (this.#call) this.#call.pushToTalk = on; // muted: push to talk, never held
    this.$("mute").textContent = on ? WORDS.unmute : WORDS.mute;
    this.$("mute").setAttribute("aria-pressed", String(on));
    this.#stateLine(this.#said);
  }

  #stateLine(text) {
    this.#said = text;
    this.$("call-state").textContent = text && this.#muted ? `${text} · ${WORDS.muted}` : text;
  }

  #message(text) {
    this.$("call-message").textContent = text;
  }

  // The talk page's button: shown for a saved agent with no unsaved changes and no fix needed,
  // unless `off` (a call runs, or a press).
  #talk(off) {
    const saved = this.builder.saved;
    const link = this.$("talk-link");
    link.hidden = off || saved?.state !== "saved" || this.builder.dirty();
    if (!link.hidden) link.setAttribute("href", `talk?agent=${encodeURIComponent(saved.id)}`);
  }

  // The agent's voice, when the menu does not offer it, said to fall back to the server's own.
  #voiceGone() {
    const voice = this.#voice();
    const gone = voice !== null && !this.choices.voices().includes(voice);
    this.$("voice-gone").hidden = !gone;
    this.$("voice-gone").textContent = gone ? fill(WORDS.voiceGone, { voice: this.choices.name(voice) }) : "";
  }

  // The language select from the agent's languages, its pick kept.
  #languages() {
    const languages = this.builder.draft?.languages ?? [];
    const select = this.$("call-language");
    const kept = select.value;
    if (!same([...select.children].map((option) => option.value), languages)) {
      select.replaceChildren(...languages.map((tag) => el("option", { value: tag, text: LANGUAGES[tag] ?? tag })));
    }
    select.value = languages.includes(kept) ? kept : languages[0] ?? "";
    this.$("call-language-field").hidden = languages.length === 0;
  }

}
