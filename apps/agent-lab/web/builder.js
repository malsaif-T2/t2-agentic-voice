// The builder of the agent in hand (for app.js), its draft checked as it is typed, ported from
// the friend's builder (web/src/features/builder/BuilderPage.tsx and SetupPanel.tsx): its title,
// its languages (one Arabic, Saudi Najdi or formal, or none, and English if ticked), a greeting
// for each language ticked, prefilled (`GET api/defaults`), its instructions with their count,
// "What the model is told" (the check route's `told`, told.js), its voice (whose select sits in
// the call's Options, drawn by choices.js' `showVoice`, a problem at it opening the fold), its
// mock tools (tools.js), its MCP servers with their tools (servers.js, found.js), which a
// re-save keeps as they are, and the document groups it searches (groups.js), drawn again alone
// when the lab's groups change (app.js). Each field shows its limit. The draft is checked (`POST
// api/agents/check`, nothing saved) on each change and 250 ms after typing stops, the latest
// answer winning (an AbortController and a sequence number); each problem shows at its field,
// the rest of them above Save; hints show beside their tool and never block. Save is off while the draft has
// problems, while it is unchanged, while it saves (app.js's `save`) and during a call. A check
// is sent the draft without its servers' tokens, which go with a save alone. A built-in agent
// (D-146) is shown read only, as text in the form's place, its voice alone picked in Options and
// kept as it is picked (builtin.js' `keepVoice`). Every text is set as text.

import { draftOf, keepVoice, panel, savedOf, showBuiltIn, voiceProblem } from "./builtin.js";
import { canonical, editorsUi, el, place, request, said, same } from "./form.js";
import { Groups } from "./groups.js";
import { Servers, withoutTokens } from "./servers.js";
import { LANGUAGES, WORDS, fill } from "./texts.js";
import { showCounts, showTold } from "./told.js";
import { blankTool, toolEditors } from "./tools.js";

const CHECK_AFTER_MS = 250;
// The controls the markup holds, turned off one by one during a call.
const CONTROLS = ["title", "arabic", "english", "instructions", "told-language", "voice", "add-tool"];

export class Builder {
  draft = null; // the definition being edited, or null
  saved = null; // the saved agent it edits ({id, revision, state, has_token, definition}), or null
  checked = null; // the check route's answer for the draft
  defaults = null; // GET api/defaults
  #fields = new Map(); // every field the problems show at, by path
  #own = new Map(); // the markup's fields
  #hints = new Map();
  #controls = [];
  #seq = 0;
  #controller = null;
  #timer = null;
  #spare = {};
  #saving = false;
  #locked = false;

  // `$` finds an element by id; `choices` is the call's menus (choices.js), the voice's among them;
  // `hooks.changed()` redraws what reads the builder, `hooks.save()` saves the draft,
  // `hooks.documents()` is the lab's groups (documents.js; app.js).
  constructor($, choices, hooks) {
    Object.assign(this, { $, choices, hooks });
    for (const [path, id] of [["title", "title"], ["languages", "arabic"], ["greetings", null],
      ["instructions", "instructions"], ["voice", "voice"], ["tools", null], ["mcp_servers", null],
      ["document_groups", null]]) {
      this.#own.set(path, { control: id && $(id), note: $(`${path}-problem`) });
    }
    this.#watch($("title"), () => (this.draft.title = $("title").value));
    this.#watch($("instructions"), () => (this.draft.instructions = $("instructions").value));
    this.#watch($("voice"), () => (this.draft.voice = $("voice").value || null));
    for (const id of ["arabic", "english"]) $(id).addEventListener("change", () => this.#languages());
    $("told-language").addEventListener("change", () => showTold($, this.checked?.told ?? null));
    $("add-tool").addEventListener("click", () => {
      this.draft.tools.push(blankTool());
      this.#restructure();
    });
    $("save").addEventListener("click", () => hooks.save());
    this.servers = new Servers($, { draft: () => this.draft, saved: () => this.saved, defaults: () => this.defaults,
      restructure: () => this.#restructure(), redraw: () => this.#restructure(false) });
    this.groups = new Groups($, { draft: () => this.draft, documents: () => hooks.documents(),
      defaults: () => this.defaults, restructure: () => this.#restructure() });
  }

  // `definition` in the builder: a saved agent's (`saved`: its id, revision, state and
  // `has_token`) or an unsaved draft's (none), `note` said under Save.
  load(definition, saved = null, note = "") {
    this.draft = canonical(definition);
    this.servers.reset();
    this.saved = saved && { ...saved, definition: structuredClone(this.draft) };
    this.checked = null;
    this.#spare = {};
    panel(this.$, "form");
    this.$("save-note").textContent = note;
    this.#render();
    this.check();
  }

  // A saved agent this page cannot edit (`detail`: one saved by a newer Agent Lab, or whose row
  // does not read), or none (`detail` null).
  unavailable(detail) {
    this.draft = null;
    this.checked = null;
    this.saved = detail && { id: detail.id, revision: detail.revision, state: detail.state, definition: null };
    const fields = (detail?.problems ?? []).map((p) => p.path || WORDS.wholeAgent).join(", ");
    this.$("builder-empty").textContent = detail === null ? WORDS.builderEmpty
      : detail.state === "newer" ? WORDS.builderNewer : fill(WORDS.builderNeedsFix, { fields });
    panel(this.$, "builder-empty");
    this.choices.showVoice(null);
    this.hooks.changed();
  }

  // A built-in agent's read-only `view` (builtin.js): kept as a saved agent with no unsaved
  // change, so the call takes it; nothing of it is edited, checked or saved but its voice.
  builtIn(view) {
    Object.assign(this, { draft: draftOf(view), checked: null });
    this.saved = savedOf(view, this.draft);
    showBuiltIn(this.$, view, (id) => this.choices.name(id));
    voiceProblem(this.$, "");
    this.choices.showVoice(this.draft);
    this.hooks.changed();
  }

  // Whether the draft differs from the agent it edits (always, for an unsaved one).
  dirty() {
    return this.draft !== null && (this.saved === null || !same(this.draft, this.saved.definition));
  }

  // none, unavailable (saved, but not callable as it stands), problems, unsaved or saved.
  state() {
    if (this.draft === null) return this.saved ? "unavailable" : "none";
    if (this.checked && !this.checked.ok) return "problems";
    if (this.dirty()) return "unsaved";
    return this.saved?.state === "saved" ? "saved" : "unavailable";
  }

  // Every control usable (`on`) or turned off, as during a call.
  able(on) {
    this.#locked = !on;
    for (const control of [...CONTROLS.map(this.$), ...this.#controls]) {
      control.disabled = !on || control.dataset.off === "true"; // a button off at its most stays off
    }
    this.groups.able(on);
    this.#buttons();
  }

  // The draft checked now, the latest answer winning.
  async check() {
    clearTimeout(this.#timer);
    if (this.draft === null) return;
    if (this.saved?.builtIn === true) return keepVoice(this); // nothing else of it changes
    this.#controller?.abort();
    const controller = new AbortController();
    this.#controller = controller;
    const seq = ++this.#seq;
    this.hooks.changed();
    try {
      const answer = await request("api/agents/check", { method: "POST", body: withoutTokens(this.draft), signal: controller.signal });
      if (seq === this.#seq) this.#show(answer);
    } catch (error) {
      if (seq !== this.#seq || error?.name === "AbortError") return;
      this.$("draft-problems").textContent = fill(WORDS.notChecked, { why: said(error) });
      this.$("draft-problems").hidden = false;
    }
  }

  // Whether a save of the draft runs (app.js's `save`): Save is off meanwhile.
  get saving() {
    return this.#saving;
  }

  set saving(on) {
    this.#saving = on;
    this.#buttons();
    this.hooks.changed();
  }

  // `text` said under Save.
  note(text) {
    this.$("save-note").textContent = text;
  }

  // A save sent its servers' tokens: none kept in the draft, each server drawn as the saved
  // agent now holds it (app.js sets `saved`).
  untoken() {
    this.servers.sent(this.draft);
    this.#restructure(false);
  }

  // A save's refusal that names fields: its problems shown at them.
  refused(problems) {
    this.#show({ ...this.checked, ok: false, problems });
  }

  // The check's answer shown: problems at their fields, hints, counts and what the model is told.
  #show(checked) {
    this.checked = checked;
    const rest = place(this.#fields, checked.problems ?? []);
    this.$("draft-problems").textContent = rest.map((p) => (p.path ? `${p.path}: ${p.message}` : p.message)).join(" ");
    this.$("draft-problems").hidden = rest.length === 0;
    if (!this.$("voice-problem").hidden) this.$("choices").setAttribute("open", ""); // shown, not folded
    for (const list of this.#hints.values()) list.replaceChildren();
    for (const hint of checked.hints ?? []) {
      this.#hints.get(hint.path)?.append(el("li", { text: hint.message, dir: "auto" }));
    }
    if (checked.counts) showCounts(this.$, checked.counts, this.defaults?.limits ?? {});
    showTold(this.$, checked.told ?? null);
    this.#buttons();
    this.hooks.changed();
  }

  // Every field drawn from the draft.
  #render() {
    const draft = this.draft;
    this.$("title").value = draft.title;
    this.$("arabic").value = draft.languages.find((tag) => tag !== "en") ?? "";
    this.$("english").checked = draft.languages.includes("en");
    this.$("instructions").value = draft.instructions;
    const limits = this.defaults?.limits ?? {};
    this.$("title-limit").textContent = fill(WORDS.titleLimit, { most: limits.title_characters });
    this.choices.showVoice(draft);
    this.#restructure(false);
  }

  // The greetings and the tools drawn again, the known problems kept at their fields; checked
  // again unless `checking` is false.
  #restructure(checking = true) {
    this.#fields = new Map(this.#own);
    this.#hints = new Map([["tools", this.$("tools-hints")]]);
    this.#controls = [];
    const limits = this.defaults?.limits ?? {};
    this.$("greetings").replaceChildren(...this.draft.languages.filter((tag) => tag in LANGUAGES).map((tag) => {
      const control = el("input", { type: "text", id: `greeting-${tag}`, dir: "auto", autocomplete: "off", value: this.draft.greetings[tag] ?? "" });
      this.#watch(control, () => (this.draft.greetings[tag] = control.value));
      return this.#field(`greetings.${tag}`, fill(WORDS.greetingIn, { language: LANGUAGES[tag] }), control,
        el("small", { text: fill(WORDS.greetingLimit, { most: limits.greeting_characters }) }));
    }));
    const own = { field: (...given) => this.#field(...given), note: (path, id) => this.#note(path, id, null),
      watch: (control, read) => this.#watch(control, read), restructure: () => this.#restructure() };
    const ui = editorsUi(own, this.#controls, () => this.#locked, this.#hints, limits);
    this.$("tools").replaceChildren(...toolEditors(this.draft.tools, ui));
    this.$("servers").replaceChildren(...this.servers.editors(this.draft, ui));
    this.groups.draw();
    if (this.checked) this.#show(this.checked);
    else this.#buttons();
    if (checking) this.check();
  }

  #languages() {
    const arabic = this.$("arabic").value;
    const languages = [...(arabic ? [arabic] : []), ...(this.$("english").checked ? ["en"] : [])];
    const greetings = this.draft.greetings;
    for (const tag of Object.keys(greetings)) {
      if (languages.includes(tag)) continue;
      this.#spare[tag] = greetings[tag];
      delete greetings[tag];
    }
    for (const tag of languages) {
      if (!(tag in greetings)) greetings[tag] = this.#spare[tag] ?? this.defaults?.greetings?.[tag] ?? "";
    }
    this.draft.languages = languages;
    this.#restructure();
  }

  // A labelled field at `path`, its problems under it.
  #field(path, label, control, ...notes) {
    return el("p", { className: "field" }, el("label", { for: control.id, text: label }), control, ...notes,
      this.#note(path, `${control.id}-problem`, control));
  }

  #note(path, id, control) {
    const note = el("small", { className: "fault", id, hidden: true });
    if (control) control.setAttribute("aria-describedby", id);
    this.#fields.set(path, { control, note });
    return note;
  }

  // `control`'s edits read into the draft by `read`: checked at once on a change, 250 ms after
  // typing stops on an input.
  #watch(control, read) {
    this.#controls.push(control);
    control.disabled = this.#locked;
    control.addEventListener("change", () => {
      read();
      this.check();
    });
    control.addEventListener("input", () => {
      read();
      clearTimeout(this.#timer);
      this.#timer = setTimeout(() => this.check(), CHECK_AFTER_MS);
      this.hooks.changed();
    });
  }

  // Save on or off (the module's notes), and Add a mock tool off at the most tools (one fewer
  // while a group is ticked: its search takes a slot).
  #buttons() {
    const most = (this.defaults?.limits?.tools ?? 8) - (this.draft?.document_groups ? 1 : 0);
    this.$("save").disabled = this.#locked || this.#saving || this.draft === null
      || this.state() === "problems" || !this.dirty();
    this.$("add-tool").disabled = this.#locked || (this.draft?.tools.length ?? 0) >= most;
    this.servers.buttons(this.draft, this.#locked, this.defaults);
  }
}
