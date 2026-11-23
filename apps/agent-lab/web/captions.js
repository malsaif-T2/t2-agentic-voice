// The captions of a call (for call.js): what was heard and said, from the library client's own
// `caption` events, in a bounded log (its last MAX_LINES lines) laid out as the friend's
// transcript (web/src/features/talk/Transcript.tsx): each line who spoke, then what was said, the
// agent's reply by its clauses in their order, and "cut short" on a reply cut off as it played;
// the caption code is the flight page's `caption()` (apps/flight-voice-agent/web/app.js), copied
// with its reasons: a caller's turn and an agent's reply each one line, by their ids, each clause
// in its place as it comes. The log follows the newest line while the reader is at its end, and
// stops while they scroll up to read older lines; its scroll waits for the next frame where
// requestAnimationFrame is there, and runs at once where it is not. Every text is set as text.

import { el } from "./form.js";
import { WORDS } from "./texts.js";

const MAX_LINES = 200;

export class Captions {
  #shown = new Map();
  #following = true;
  #lastScroll = 0;
  #agent = "";

  // `log` is the list the lines go in.
  constructor(log) {
    this.log = log;
    log.addEventListener("scroll", () => this.#scrolled());
  }

  // An empty log for a new call with the agent titled `agent`.
  clear(agent) {
    this.#shown.clear();
    this.log.replaceChildren();
    this.#following = true;
    this.#agent = agent;
  }

  // One caption in its line.
  add(c) {
    const agent = c.speaker === "agent";
    const key = agent ? `agent ${c.reply_id}` : `caller ${c.turn_id}`;
    if (!this.#shown.has(key)) {
      const spoken = el("span", { className: "said", dir: "auto" });
      const cut = el("span", { className: "cut-note", text: WORDS.cutShort, hidden: true });
      const who = el("span", { className: "who", dir: "auto", text: agent ? this.#agent || WORDS.agent : WORDS.you });
      const item = el("li", { className: agent ? "agent" : "caller" }, who, spoken, cut);
      this.log.append(item);
      this.#shown.set(key, { item, spoken, cut, parts: [] });
      this.#bound();
    }
    const shown = this.#shown.get(key);
    const index = agent && Number.isInteger(c.clause) ? c.clause : 0;
    if (!shown.parts[index]) {
      shown.parts[index] = document.createElement("span");
      const parts = shown.parts.filter(Boolean);
      shown.spoken.replaceChildren(...parts.flatMap((part, at) => (at ? [" ", part] : [part])));
    }
    shown.parts[index].textContent = typeof c.text === "string" ? c.text : "";
    shown.parts[index].classList.toggle("cut", c.cut === true);
    if (c.cut === true) shown.cut.hidden = false;
    this.#follow();
  }

  // The log kept to its last MAX_LINES lines.
  #bound() {
    const lines = [...this.log.children];
    if (lines.length <= MAX_LINES) return;
    const kept = new Set(lines.slice(-MAX_LINES));
    this.log.replaceChildren(...kept);
    for (const [key, shown] of this.#shown) if (!kept.has(shown.item)) this.#shown.delete(key);
  }

  #follow() {
    if (!this.#following) return;
    const down = () => {
      this.log.scrollTop = this.log.scrollHeight;
      this.#lastScroll = this.log.scrollTop;
    };
    if (typeof globalThis.requestAnimationFrame === "function") globalThis.requestAnimationFrame(down);
    else down();
  }

  #scrolled() {
    const log = this.log;
    if (log.scrollHeight - log.scrollTop - log.clientHeight < 40) this.#following = true;
    else if (log.scrollTop < this.#lastScroll - 1) this.#following = false;
    this.#lastScroll = log.scrollTop;
  }
}
