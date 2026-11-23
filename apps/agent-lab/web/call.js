// The call (for app.js), on the library's reference client, loaded from where the server serves
// it (`./voice/client/1/t2v-client.js`, relative, as every URL of the page) at the first call. It
// calls the saved agent in the builder, with the three menus (choices.js) and the language to
// start in (one of the agent's). Picking them asks `POST api/agents/{id}/prepare` for the voice
// the call would run on: while it runs the panel says "Getting <voice> ready", then "Ready"; a
// 202 (the server held the ask about 20 s) is asked again at once, six times in a row, then
// every 30 s. Readiness lights, rebuilt from the friend's (web/src/features/builder/SlotCard.tsx,
// web/src/features/talk/TalkPanel.tsx): the builder (problems: fault; unsaved: wait; saved:
// ready) and the voice (getting ready: wait; ready; refused: fault, in the server's words). The
// Call button is off with its reason in words, and reads Save and talk while the draft is
// unsaved, ported from their builder (BuilderPage.tsx): one press saves the draft (posted, or put
// with its revision), has it ready and starts the call, `choice: {agent, ...}`; a refusal starts
// nothing and says why. During a call the builder, the list and the menus are off (app.js's
// `lock`), "Hang up to change the agent." Then Hang up, Mute, the state and the captions of what
// was heard and said (captions.js); under `env` dev the test console's link, shown once the
// first call asks whether the server serves it. Every text is set as text.

import { Captions } from "./captions.js";
import { el, problemsOf, request, said, same } from "./form.js";
import { LANGUAGES, WORDS, fill } from "./texts.js";

const CLIENT = "./voice/client/1/t2v-client.js";
// The 202s in a row asked again at once, and the pause after them.
const AT_ONCE = 6;
const PAUSE_MS = 30_000;
// The join token's consent: no consent text is versioned here, and no audio is recorded.
const CONSENT = { version: null, record_audio: false };
const IDLE = { key: null, state: "idle", voice: null, why: "", done: Promise.resolve(false) };

class TokenError extends Error {}

export class CallPanel {
  #ready = IDLE;
  #call = null;
  #busy = ""; // saving, preparing or starting, while a press runs
  #locked = false;
  #muted = false;
  #agent = null; // the id the menus were last set for
  #voicePicked = false; // the voice menu picked since the agent in hand was loaded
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
    $("choice-voice").addEventListener("change", () => {
      this.#voicePicked = true;
      this.prepare();
    });
    this.captions = new Captions($("captions"));
  }

  // The agent in the builder changed: the voice menu set from its default voice when another
  // agent is in hand (`reset`), a pick kept through the draft's first save, and the agent prepared.
  agentChanged(reset) {
    const saved = this.builder.saved;
    const id = saved?.id ?? null;
    if (reset || id !== this.#agent) {
      const kept = !reset && this.#agent === null && this.#voicePicked; // the draft's first save
      this.#agent = id;
      if (!kept) {
        this.choices.startOn(saved?.definition?.voice ?? null);
        this.#voicePicked = false;
      }
    }
    const voice = saved?.definition?.voice ?? null;
    const offered = this.choices.voices();
    this.$("voice-gone").hidden = voice === null || offered.includes(voice);
    this.$("voice-gone").textContent = fill(WORDS.voiceGone, { voice: this.choices.name(voice ?? "") });
    this.prepare();
  }

  // The saved agent ready on the call's voice: whether it is, once known.
  prepare() {
    const saved = this.builder.saved;
    if (!saved?.definition || saved.state !== "saved") {
      this.#ready = IDLE;
      this.render();
      return IDLE.done;
    }
    const voice = this.choices.voice();
    const key = `${saved.id} ${saved.revision} ${voice ?? ""}`;
    if (this.#ready.key === key && this.#ready.state !== "refused") {
      this.render();
      return this.#ready.done;
    }
    const ready = { key, state: "preparing", voice, why: "", done: null };
    this.#ready = ready;
    ready.done = this.#ask(ready, saved.id, 0);
    this.render();
    return ready.done;
  }

  // The button, its reason, the lights and the agent's line, drawn again.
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
    this.$("call-agent").textContent = draft === null ? WORDS.callAgentNone
      : fill(this.builder.dirty() ? WORDS.callAgentUnsaved : WORDS.callAgent, { title: draft.title });
    this.#languages();
    this.#light("light-builder", ...BUILDER_LIGHTS[state]);
    const name = this.choices.voiceName();
    const voice = { idle: ["", WORDS.voiceIdle], preparing: ["wait", fill(WORDS.voicePreparing, { voice: name })],
      ready: ["ready", fill(WORDS.voiceReady, { voice: name })], refused: ["fault", WORDS.voiceRefused] }[this.#ready.state];
    this.#light("light-voice", ...voice);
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
    const preparing = fill(WORDS.preparing, { voice: this.choices.voiceName() });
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

  // One ask of `prepare` for `ready`, asked again while the server answers 202.
  async #ask(ready, id, asked) {
    let answer;
    try {
      answer = await request(`api/agents/${encodeURIComponent(id)}/prepare`, { method: "POST", body: { voice: ready.voice } });
    } catch (error) {
      if (this.#ready !== ready) return false;
      ready.state = "refused";
      ready.why = problemsOf(error).find((p) => p.path === "voice")?.message ?? said(error);
      this.render();
      return false;
    }
    if (this.#ready !== ready) return false;
    if (answer?.state === "ready") {
      ready.state = "ready";
      this.render();
      return true;
    }
    if (asked + 1 < AT_ONCE) return this.#ask(ready, id, asked + 1);
    await new Promise((done) => setTimeout(done, PAUSE_MS));
    return this.#ready === ready ? this.#ask(ready, id, 0) : false;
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
    if (!this.#probed) {
      this.#probed = true; // served under env dev alone: its link shown only where it answers
      fetch("voice/dev/console", { cache: "no-store" })
        .then((response) => (this.$("console-line").hidden = !response.ok))
        .catch(() => {});
    }
    this.#lock(true);
    this.#stateLine(WORDS.connecting);
    try {
      const call = await client.VoiceClient.start({
        choice: this.choices.picked(saved.id),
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
    } catch (error) {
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
    this.hooks.ended();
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

  #light(id, light, text) {
    if (light) this.$(id).dataset.light = light;
    else this.$(id).removeAttribute("data-light");
    this.$(id).textContent = text;
  }
}

// Each builder state's light and line.
const BUILDER_LIGHTS = {
  none: ["", WORDS.lightNone],
  unavailable: ["fault", WORDS.lightUnavailable],
  problems: ["fault", WORDS.lightProblems],
  unsaved: ["wait", WORDS.lightUnsaved],
  saved: ["ready", WORDS.lightSaved],
};

// A join token from the token route, open: no access code, no audio recorded.
async function token() {
  try {
    const answer = await request("token", { method: "POST", body: { consent: CONSENT } });
    if (typeof answer?.token === "string" && answer.token !== "") return answer.token;
  } catch {
    // said below, in the page's words
  }
  throw new TokenError(WORDS.tokenFailed);
}
