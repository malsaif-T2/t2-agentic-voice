// The captions of a call (for call.js): what was heard and said, from the library client's own
// `caption` events, in a bounded log (its last MAX_LINES lines) laid out as the friend's
// transcript (web/src/features/talk/Transcript.tsx): each line who spoke, then what was said, the
// agent's reply by its clauses in their order, and "cut short" on a reply cut off as it played;
// the caption code is the flight page's `caption()` (apps/flight-voice-agent/web/app.js), copied
// with its reasons: a caller's turn and an agent's reply each one line, by their ids, each clause
// in its place as it comes; a progress line (a caption marked `progress`, said while a tool ran)
// is a small line of its own before its reply's words, not one of them. Each tool call is one
// folded row (`tool`, from the server's watch, watch.js), after its caller's line and that
// turn's earlier rows, else at the end: its summary
// the tool's name, its outcome (the server's, worked out there) and its time, its fold what it
// was given and what came back (or its error), each pretty when it is JSON, with a mark where
// the server cut it, and for a search of documents (a finished line carrying `titles`) the
// passages' titles it found, whole, in rank order, or that it found nothing, its query being
// what it was given; a row still running when the call's lines end says no result was reported
// (`settle`: a tool cut off with its call reports none). The log follows the newest line while
// the reader is at its end, and stops while they scroll up to read older lines; its scroll waits
// for the next frame where requestAnimationFrame is there, and runs at once where it is not. Every
// text is set as text.

import { el } from "./form.js";
import { WORDS, fill } from "./texts.js";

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

  // One caption in its line; a progress line in a line of its own.
  add(c) {
    const agent = c.speaker === "agent";
    const aside = agent && c.progress === true;
    const key = agent ? `${aside ? "progress" : "agent"} ${c.reply_id}` : `caller ${c.turn_id}`;
    if (!this.#shown.has(key)) {
      const spoken = el("span", { className: "said", dir: "auto" });
      const cut = el("span", { className: "cut-note", text: WORDS.cutShort, hidden: true });
      const who = el("span", { className: "who", dir: "auto", text: agent ? this.#agent || WORDS.agent : WORDS.you });
      const kind = aside ? "progress" : agent ? "agent" : "caller";
      const item = el("li", { className: kind }, ...(aside ? [] : [who]), spoken, cut);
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

  // One tool call's line from the watch, started or finished, in its row.
  tool(e) {
    if (typeof e?.tool_call_id !== "string" || typeof e.tool !== "string") return;
    const key = `tool ${e.tool_call_id}`;
    if (!this.#shown.has(key)) {
      const summary = el("summary", { dir: "auto" });
      const fold = el("div", { className: "tool-fold" });
      const item = el("li", { className: "tool", "data-turn": e.turn_id }, el("details", {}, summary, fold));
      this.#place(item, e.turn_id);
      this.#shown.set(key, { item, summary, fold, tool: e.tool, running: true });
      this.#bound();
    }
    const shown = this.#shown.get(key);
    if (!shown.running) return; // its finish is drawn: a late start changes nothing
    const finished = e.kind === "finished";
    shown.running = !finished;
    const outcome = finished ? WORDS.toolOutcomes[e.outcome] ?? WORDS.toolOutcomes.failed : WORDS.toolRunning;
    const timed = finished && Number.isFinite(e.ms) ? [fill(WORDS.toolMs, { ms: Math.round(e.ms) })] : [];
    shown.summary.textContent = [shown.tool, outcome, ...timed].join(" · ");
    const parts = this.#shownText(WORDS.toolArguments, e.arguments, e.arguments_cut);
    if (finished && Array.isArray(e.titles)) parts.push(...found(e.titles));
    if (finished) {
      const worked = e.outcome === "worked";
      const error = worked ? null : errorOf(e.result); // the words the model was told
      const label = worked ? WORDS.toolResult : WORDS.toolError;
      parts.push(...this.#shownText(label, error ?? e.result, error === null && e.result_cut));
    }
    shown.fold.replaceChildren(...parts);
    this.#follow();
  }

  // Each row still running when the call's lines ended, said to have no result reported.
  settle() {
    for (const shown of this.#shown.values()) {
      if (shown.running !== true) continue;
      shown.running = false;
      shown.summary.textContent = `${shown.tool} · ${WORDS.toolNoResult}`;
    }
  }

  // A labelled text of a row's fold, pretty when it is JSON, its cut marked.
  #shownText(label, text, cut) {
    const said = typeof text === "string" ? text : "";
    return [
      el("p", { className: "tool-label", text: label }),
      el("pre", { dir: "auto", text: cut === true ? said : pretty(said) }),
      ...(cut === true ? [el("p", { className: "cut-note", text: WORDS.toolCut })] : []),
    ];
  }

  // `item` after the caller's line of turn `turn` and that turn's rows, else at the end.
  #place(item, turn) {
    const lines = [...this.log.children];
    const caller = this.#shown.get(`caller ${turn}`)?.item;
    let at = caller ? lines.indexOf(caller) : -1;
    if (at < 0) {
      this.log.append(item);
      return;
    }
    while (lines[at + 1]?.classList.contains("tool") && lines[at + 1].getAttribute("data-turn") === String(turn)) at += 1;
    lines.splice(at + 1, 0, item);
    this.log.replaceChildren(...lines);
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

// A search's titles (its line's `titles`), numbered, or that it found nothing.
function found(titles) {
  const shown = titles.filter((title) => typeof title === "string");
  const list = shown.length === 0 ? el("p", { text: WORDS.toolFoundNone })
    : el("ol", { className: "tool-titles" }, ...shown.map((title) => el("li", { dir: "auto", text: title })));
  return [el("p", { className: "tool-label", text: WORDS.toolFound }), list];
}

// `text` pretty-printed when it is JSON, else as it is.
function pretty(text) {
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return text;
  }
}

// The error a result told the model (`{"error": "..."}`), or null.
function errorOf(text) {
  try {
    const told = JSON.parse(text);
    return typeof told?.error === "string" ? told.error : null;
  } catch {
    return null;
  }
}
