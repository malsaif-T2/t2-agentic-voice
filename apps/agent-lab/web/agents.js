// The saved agents (for app.js), rebuilt from the friend's agents list and its inline delete
// confirm (web/src/features/agents/AgentsPage.tsx and SetupPanel.tsx): each agent by its title,
// languages, tool count and the time it was saved (`GET api/agents`), one that needs a fix
// marked with the fault light and the fields at fault, one saved by a newer Agent Lab marked so;
// a press opens it in the builder. New offers a blank agent, the shipped examples
// (`GET api/examples`) and a copy of a saved one, each filling an unsaved draft titled
// "<title> (copy)", so only Save adds an agent and an example is never listed, edited or
// deleted. The agent in the builder can be exported to a file (`<id>.agent.json`, its draft's
// shape, never its id, revision or a token), duplicated (exported and imported in one press) or
// deleted, only after the question that names it is answered "Delete it"; Import posts a chosen
// file (at most 256 KB) as a new agent. A saved agent in the builder, unchanged and callable (no
// fix needed), links its talk page (`talk?agent=<id>`, in a new tab). Every text is set as text.

import { el, problemsOf, request, said } from "./form.js";
import { SHORT_LANGUAGES, WORDS, fill } from "./texts.js";

const MAX_FILE_BYTES = 256 * 1024;
// The controls the markup holds, turned off during a call.
const CONTROLS = ["new", "import", "new-blank", "agent-pick", "export", "duplicate", "delete", "delete-yes", "delete-no"];

export class Agents {
  list = []; // the saved agents' summaries
  examples = [];
  #asked = null; // the agent the delete question names
  #locked = false;

  // `$` finds an element by id; `hooks.current()` is the saved agent in the builder (or null),
  // `hooks.dirty()` whether its draft has unsaved changes, `hooks.open(id)` opens one,
  // `hooks.fill(definition)` fills an unsaved draft (null: a blank one), `hooks.deleted(id)`
  // follows a delete.
  constructor($, hooks) {
    Object.assign(this, { $, hooks });
    $("new").addEventListener("click", () => this.#menu($("new-menu").hidden));
    $("new-blank").addEventListener("click", () => {
      this.#menu(false);
      hooks.fill(null);
    });
    $("agent-pick").addEventListener("change", () => {
      if ($("agent-pick").value) hooks.open($("agent-pick").value);
    });
    $("import").addEventListener("click", () => $("import-file").click?.());
    $("import-file").addEventListener("change", () => this.#import());
    $("export").addEventListener("click", () => this.#export());
    $("duplicate").addEventListener("click", () => this.#duplicate());
    $("delete").addEventListener("click", () => this.#ask());
    $("delete-no").addEventListener("click", () => this.#closeAsk());
    $("delete-yes").addEventListener("click", () => this.#delete());
  }

  async load() {
    try {
      const body = await request("api/agents");
      this.list = Array.isArray(body?.agents) ? body.agents : [];
    } catch (error) {
      this.#note(fill(WORDS.listFailed, { why: said(error) }));
    }
    this.render();
  }

  async loadExamples() {
    try {
      const body = await request("api/examples");
      this.examples = Array.isArray(body?.examples) ? body.examples : [];
    } catch {
      this.examples = [];
    }
    this.render();
  }

  // The list, its select row, the New menu's picks and the agent's actions, drawn again.
  render() {
    const current = this.hooks.current();
    this.$("agent-list").replaceChildren(...this.list.map((agent) => this.#item(agent, current)));
    if (this.list.length === 0) this.$("agent-list").append(el("li", { className: "muted", text: WORDS.noAgents }));
    const pick = this.$("agent-pick");
    pick.replaceChildren(el("option", { value: "", text: WORDS.pickAgent }), ...this.list.map((agent) =>
      el("option", { value: agent.id, text: agent.title ?? agent.id })));
    pick.value = this.list.some((agent) => agent.id === current?.id) ? current.id : "";
    this.$("examples").replaceChildren(...this.examples.map((example) =>
      this.#pick("pick-example", example, () => this.#fromExample(example.slug))));
    const copies = this.list.filter((agent) => agent.state === "saved");
    this.$("copies").replaceChildren(...copies.map((agent) => this.#pick("pick-copy", agent, () => this.#copy(agent.id))));
    if (copies.length === 0) this.$("copies").append(el("li", { className: "muted", text: WORDS.noCopies }));
    this.$("agent-actions").hidden = !current;
    this.talk();
    if (current?.id !== this.#asked) this.#closeAsk();
    for (const id of CONTROLS) this.$(id).disabled = this.#locked;
  }

  // The talk page's link, shown for a saved agent in the builder with no unsaved changes and no
  // fix needed, else hidden (the draft changes without the list drawn again).
  talk() {
    const current = this.hooks.current();
    const link = this.$("talk-link");
    link.hidden = current?.state !== "saved" || this.hooks.dirty();
    if (!link.hidden) link.setAttribute("href", `talk?agent=${encodeURIComponent(current.id)}`);
  }

  // Every control usable (`on`) or turned off, as during a call.
  able(on) {
    this.#locked = !on;
    this.render();
  }

  #item(agent, current) {
    const fields = (agent.problems ?? []).map((p) => p.path || WORDS.wholeAgent).join(", ");
    const mark = agent.state === "needs_fix" ? el("span", { className: "mark", "data-light": "fault", text: fill(WORDS.needsFix, { fields }) })
      : agent.state === "newer" ? el("span", { className: "mark", "data-light": "wait", text: WORDS.newerMark }) : null;
    const meta = [
      (agent.languages ?? []).map((tag) => SHORT_LANGUAGES[tag] ?? tag).join(", "),
      agent.tools === 1 ? WORDS.oneTool : fill(WORDS.tools, { n: agent.tools ?? 0 }),
      fill(WORDS.savedAt, { time: when(agent.saved_at) }),
    ].filter(Boolean).join(" · ");
    const button = el("button", { type: "button", className: "agent-open", "aria-current": agent.id === current?.id ? "true" : null, disabled: this.#locked },
      el("span", { className: "agent-title", dir: "auto", text: agent.title ?? agent.id }),
      el("span", { className: "agent-meta", text: meta }), ...(mark ? [mark] : []));
    button.addEventListener("click", () => this.hooks.open(agent.id));
    return el("li", { className: "agent", "data-state": agent.state }, button);
  }

  #pick(kind, shown, action) {
    const meta = (shown.languages ?? []).map((tag) => SHORT_LANGUAGES[tag] ?? tag).join(", ");
    const button = el("button", { type: "button", className: kind, disabled: this.#locked },
      el("span", { dir: "auto", text: shown.title ?? shown.id }), el("span", { className: "agent-meta", text: meta }));
    button.addEventListener("click", action);
    return el("li", {}, button);
  }

  #menu(open) {
    this.$("new-menu").hidden = !open;
    this.$("new").setAttribute("aria-expanded", String(open));
  }

  async #fromExample(slug) {
    try {
      const body = await request(`api/examples/${encodeURIComponent(slug)}`);
      this.#menu(false);
      this.hooks.fill({ ...body.definition, title: fill(WORDS.copyTitle, { title: body.definition.title }) });
    } catch (error) {
      this.#note(said(error));
    }
  }

  async #copy(id) {
    const detail = await this.#read(id);
    if (!detail) return;
    this.#menu(false);
    this.hooks.fill({ ...detail.definition, title: fill(WORDS.copyTitle, { title: detail.definition.title }) });
  }

  // A saved agent read with its definition, or null, said, when it has none to give.
  async #read(id) {
    try {
      const detail = await request(`api/agents/${encodeURIComponent(id)}`);
      if (detail?.definition) return detail;
      this.#note(WORDS.cannotRead);
    } catch (error) {
      this.#note(said(error));
    }
    return null;
  }

  async #export() {
    const current = this.hooks.current();
    const detail = current && (await this.#read(current.id));
    if (!detail) return;
    const url = URL.createObjectURL(new Blob([`${JSON.stringify(detail.definition, null, 2)}\n`], { type: "application/json" }));
    const link = el("a", { href: url, download: `${detail.id}.agent.json`, hidden: true });
    this.$("agents").append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    this.#note(fill(WORDS.exported, { file: `${detail.id}.agent.json` }));
  }

  async #duplicate() {
    const current = this.hooks.current();
    const detail = current && (await this.#read(current.id));
    if (detail) await this.#create(detail.definition, WORDS.duplicated);
  }

  async #import() {
    const input = this.$("import-file");
    const file = input.files?.[0];
    if (!file) return;
    input.value = "";
    if (file.size > MAX_FILE_BYTES) return this.#note(WORDS.importTooLarge);
    let definition;
    try {
      definition = JSON.parse(await file.text());
    } catch {
      return this.#note(WORDS.importNotJson);
    }
    await this.#create(definition, WORDS.imported);
  }

  // `definition` posted as a new agent, which the server mints an id for, then opened.
  async #create(definition, done) {
    try {
      const summary = await request("api/agents", { method: "POST", body: definition });
      this.#note(fill(done, { title: summary.title ?? summary.id }));
      await this.load();
      this.hooks.open(summary.id);
    } catch (error) {
      const problems = problemsOf(error).map((p) => (p.path ? `${p.path}: ${p.message}` : p.message));
      this.#note([said(error), ...problems].join(" "));
    }
  }

  #ask() {
    const current = this.hooks.current();
    if (!current) return;
    const title = this.list.find((agent) => agent.id === current.id)?.title ?? current.id;
    this.#asked = current.id;
    this.$("delete-question").textContent = fill(WORDS.deleteAsk, { title });
    this.$("delete-ask").hidden = false;
    this.$("delete-no").focus?.();
  }

  #closeAsk() {
    this.#asked = null;
    this.$("delete-ask").hidden = true;
  }

  async #delete() {
    const id = this.#asked;
    if (!id) return;
    const title = this.list.find((agent) => agent.id === id)?.title ?? id;
    this.#closeAsk();
    try {
      await request(`api/agents/${encodeURIComponent(id)}`, { method: "DELETE" });
      this.#note(fill(WORDS.deleted, { title }));
      this.hooks.deleted(id);
    } catch (error) {
      this.#note(said(error));
    }
    await this.load();
  }

  #note(text) {
    this.$("agents-note").textContent = text;
  }
}

// An ISO time as the list says it, in the page's own time zone.
function when(iso) {
  const time = new Date(iso);
  if (Number.isNaN(time.getTime())) return "";
  return time.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}
