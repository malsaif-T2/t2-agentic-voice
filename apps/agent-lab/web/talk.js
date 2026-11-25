// A saved agent's talk page (talk.html), on the library's reference client, loaded at the first
// call from where the server serves it (`./voice/client/1/t2v-client.js`, relative, as every URL
// of the page): one agent, named by the id in the page's address (`talk?agent=<id>`, the
// store's pattern or a built-in agent's own), called on its saved voice with the server's own
// speech-to-text and model, a built-in agent on the model offer its calls use (D-146), in the
// flight page's look (talk.css, orb.js). The agent is read (`GET api/agents/{id}`) beside
// the server's menu (`GET voice/choices`, choices.js' `menuOf`); its voice and a built-in agent's
// model are sent only when the menu offers them and they are not the server's own (`voiceFor`,
// `modelFor`). It is then made ready on that voice (ready.js' `prepared`): Call stays off, saying
// so, until it is, and a refusal leaves Call on to try again. The cards a call shows (the flight
// agent's flights and their links to book) stand under the call, each in its segment (cards.js,
// copied from the flight page's), cleared as a call starts. An MCP server of the agent's that is not connected is told in one line that
// names none: the call still starts. A two-language agent gets a button for each language, the
// one picked the call's language to start in. Call is one round button that then ends the call,
// Mute beside it while the call runs; the orb and the state line follow the call's state, the
// orb its sound too; what was heard and said fills the folded conversation (captions.js). An
// address with no agent's id, an agent that is not there and one that cannot be called each get
// one sentence and the link back to the lab, and no token is asked. Nothing of the builder is
// shown (no instructions, tools, servers, addresses or tokens): the agent's title alone. Every
// text is set as text.

import { Captions } from "./captions.js";
import { Cards } from "./cards.js";
import { menuOf, modelFor, voiceFor } from "./choices.js";
import { ApiError, el, request, said } from "./form.js";
import { Orb } from "./orb.js";
import { TokenError, prepared, token } from "./ready.js";
import { TALK } from "./talk_texts.js";
import { SHORT_LANGUAGES, WORDS, fill } from "./texts.js";

const CLIENT = "./voice/client/1/t2v-client.js";
// A saved agent's id, as the store makes it (agent_lab/store.py's ID, `lab-` and eight letters or
// digits), or a built-in agent's own (its agent's name): both the library's rule for the name of
// an agent a call chooses (api/call_agents.py's CHOSEN_NAME); the server answers any other 404.
const AGENT_ID = /^[a-z][a-z0-9-]{0,39}$/;

const $ = (id) => document.getElementById(id);

class TalkPage {
  #agent = null; // {id, title, languages, voice, model}, once read
  #language = ""; // the call's language to start in
  #ready = "idle"; // then preparing, ready or refused
  #asked = 0; // the newest prepare's number
  #call = null;
  #starting = false;
  #muted = false;
  #said = ""; // the state line's text, unmuted

  constructor() {
    this.orb = new Orb($("orb"));
    this.captions = new Captions($("captions"));
    this.cards = new Cards($("cards"), $("cards-section"), () => TALK.marks);
    $("call-button").addEventListener("click", () => this.press());
    $("mute").addEventListener("click", () => this.#mute(!this.#muted));
  }

  // The agent of the page's address read, then made ready (the module's comment).
  async open() {
    const id = new URL(location.href).searchParams.get("agent");
    if (id === null || !AGENT_ID.test(id)) return this.#gone(TALK.missing);
    this.#state(TALK.reading, "");
    const [read, menu] = await Promise.all([this.#read(id), this.#menu()]);
    if (typeof read === "string") return this.#gone(read);
    const { title, languages, voice } = read.built_in ? read : read.definition;
    const model = modelFor(menu, read.built_in ? read.model ?? null : null);
    this.#agent = { id, title, languages, voice: voiceFor(menu, voice ?? null), model };
    document.title = fill(TALK.pageTitle, { title });
    $("agent-title").textContent = title;
    this.#languages();
    return this.#prepare();
  }

  // The saved agent of `id`, or the sentence that says why it cannot be called.
  async #read(id) {
    let saved;
    try {
      saved = await request(`api/agents/${encodeURIComponent(id)}`);
    } catch (error) {
      return error instanceof ApiError && error.status === 404 ? TALK.unknown : fill(TALK.unread, { why: said(error) });
    }
    if (saved?.state === "newer") return TALK.newer;
    if (saved?.built_in === true && saved.state === "saved") return saved;
    return saved?.state === "saved" && saved.definition ? saved : TALK.needsFix;
  }

  // The server's menu, or null where it offers no choice (the agent's voice then not sent).
  async #menu() {
    try {
      const response = await fetch("voice/choices", { cache: "no-store" });
      return menuOf(response.ok ? await response.json() : null);
    } catch {
      return null;
    }
  }

  // The agent ready on its voice: whether it is, once known.
  async #prepare() {
    const asked = ++this.#asked;
    const { id, title, voice } = this.#agent;
    this.#ready = "preparing";
    this.#state(fill(TALK.preparing, { title }), "");
    this.render();
    const got = await prepared(id, voice, () => asked === this.#asked, (servers) => this.#servers(servers));
    if (got === null) return false;
    this.#ready = got.state;
    this.#servers(got.servers);
    const ready = got.state === "ready";
    this.#state(ready ? TALK.ready : fill(TALK.notReady, { title }), "");
    this.render();
    return ready;
  }

  // The buttons drawn again: Call, or End while a call runs, with Mute beside it; the languages
  // fixed while a call starts or runs.
  render() {
    const live = this.#call !== null;
    const button = $("call-button");
    button.textContent = live ? TALK.end : TALK.call;
    button.classList.toggle("end", live);
    button.classList.toggle("primary", !live);
    button.disabled = this.#agent === null || this.#starting || (!live && this.#ready === "preparing");
    $("mute").hidden = !live;
    for (const each of $("languages").children) each.disabled = live || this.#starting;
  }

  // The round button pressed: the agent called (made ready again first after a refusal), or the
  // call ended.
  async press() {
    if (this.#call) {
      this.#call.hangup();
      return;
    }
    if (this.#agent === null || this.#starting || this.#ready === "preparing") return;
    const audio = new Audio(); // made in the click, before any await: the page may play it
    this.orb.begin(audio);
    this.#message("");
    this.#starting = true;
    this.render();
    try {
      if (this.#ready === "ready" || (await this.#prepare())) await this.#start(audio);
      else this.orb.end();
    } finally {
      this.#starting = false;
      this.render();
    }
  }

  async #start(audio) {
    let client;
    try {
      client = await import(CLIENT);
    } catch {
      this.orb.end();
      this.#message(WORDS.callFailed);
      return;
    }
    const { id, title, voice, model } = this.#agent;
    this.captions.clear(title);
    this.cards.clear();
    this.#state(WORDS.connecting, "connecting");
    try {
      const call = await client.VoiceClient.start({
        choice: { agent: id, ...(model === null ? {} : { model }), ...(voice === null ? {} : { voice }) },
        base: "voice",
        language: this.#language || undefined,
        getToken: token,
        audio,
        on: {
          state: (s) => this.#state(WORDS.states[s.state] ?? "", s.state),
          caption: (c) => this.captions.add(c),
          card: (c) => this.cards.add(c),
          notice: (n) => this.#message(n.text),
          ended: (e) => this.#ended(e),
        },
      });
      this.#call = call.closed ? null : call;
      if (this.#call) this.orb.listen();
    } catch (error) {
      this.orb.end();
      this.#state(TALK.ready, "");
      const known = error instanceof client.VoiceClientError || error instanceof TokenError;
      this.#message(known && error.message ? error.message : WORDS.callFailed);
    }
  }

  #ended(e) {
    this.#call = null;
    this.orb.end();
    this.#mute(false); // a new call starts unmuted
    this.#state(e?.reason === "transport" ? WORDS.lost : WORDS.ended, "");
    this.render();
  }

  #mute(on) {
    this.#muted = on;
    if (this.#call) this.#call.pushToTalk = on; // muted: push to talk, never held
    this.orb.hush = on;
    const words = on ? WORDS.unmute : WORDS.mute;
    for (const [name, value] of [["aria-pressed", String(on)], ["aria-label", words], ["title", words]]) {
      $("mute").setAttribute(name, value);
    }
    this.#showState();
  }

  // The state line's `text` and the orb's look, by the call's state `now` ("" for none).
  #state(text, now) {
    this.#said = text;
    $("state").dataset.state = now;
    this.orb.state = now;
    this.#showState();
  }

  #showState() {
    $("state").textContent = this.#said && this.#muted ? `${this.#said} · ${WORDS.muted}` : this.#said;
  }

  #message(text) {
    $("message").textContent = text;
  }

  // One line when any of the agent's MCP servers is not connected, naming none of them.
  #servers(servers) {
    const states = servers && typeof servers === "object" ? Object.values(servers) : [];
    const down = states.some((state) => state !== "connected");
    $("servers").textContent = down ? TALK.serversDown : "";
    $("servers").hidden = !down;
  }

  // A button for each language of a two-language agent, the first picked.
  #languages() {
    const { languages } = this.#agent;
    this.#language = languages[0] ?? "";
    const shown = languages.length > 1;
    $("languages").hidden = !shown;
    $("languages").replaceChildren(...(shown ? languages.map((tag) => this.#languageButton(tag)) : []));
  }

  #languageButton(tag) {
    const picked = String(tag === this.#language);
    const text = SHORT_LANGUAGES[tag] ?? tag;
    const button = el("button", { type: "button", className: "language", "data-language": tag, "aria-pressed": picked, text });
    button.addEventListener("click", () => {
      if (this.#call || this.#starting) return;
      this.#language = tag;
      for (const each of $("languages").children) {
        each.setAttribute("aria-pressed", String(each.dataset.language === tag));
      }
    });
    return button;
  }

  // The page with no agent to call: `sentence`, beside the link back to the lab.
  #gone(sentence) {
    $("gone-why").textContent = sentence;
    $("gone").hidden = false;
    for (const name of ["callable", "fold"]) $(name).hidden = true;
  }
}

new TalkPage().open();
