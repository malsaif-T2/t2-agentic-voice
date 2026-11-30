// The builder's Documents section (for builder.js; plan 013): a compact row for each of the lab's
// groups (documents.js' list, `GET api/groups`), at most 10 ticked: its tick and name, its state
// from its documents as a short lit mark (Ready, Indexing, Empty; the whole state in its tooltip
// and for screen readers), and what it holds on one clamped line (documents.css; whole in its
// tooltip), so the agent searches the ticked ones through its one tool; a ticked group the lab
// does not list (deleted, or an agent imported from another server) shown as "Not on this
// server: <name>", by the name it was ticked with, with its Untick, and every ticked one by its
// name alone while the lab's groups cannot be read. A tick adds the group's id and its name as it
// is now to the draft's `document_groups`; unticking the last leaves the field out, as a
// definition with none; the builder then checks the draft again, and shows its problems at the
// section. The section is drawn again only when what it shows changed, so the lab's groups asked
// again every 2 s while one indexes never take the focus from a tick. Every text is set as text.

import { BUSY } from "./documents.js";
import { el } from "./form.js";
import { WORDS, fill } from "./texts.js";

// Each state's light.
const LIGHTS = { ready: "ready", indexing: "wait", empty: "fault" };

// `group`'s state from its documents: indexing while one is on its way, else ready once one is,
// else empty.
export function stateOf(group) {
  const statuses = (group.documents ?? []).map((each) => each.status);
  if (statuses.some((status) => BUSY.has(status))) return "indexing";
  return statuses.includes("ready") ? "ready" : "empty";
}

export class Groups {
  #locked = false;
  #shown = null; // what the section last drew

  // `$` finds an element by id; `hooks.draft()` and `hooks.defaults()` are the builder's,
  // `hooks.documents()` the lab's groups (documents.js: `list`, null until read, and `failed`),
  // `hooks.restructure()` draws the builder again and checks it.
  constructor($, hooks) {
    Object.assign(this, { $, hooks });
  }

  // Every tick usable (`on`) or turned off, as during a call.
  able(on) {
    this.#locked = !on;
    this.draw();
  }

  // The section drawn from the draft and the lab's groups, when what it shows changed.
  draw() {
    const draft = this.hooks.draft();
    if (draft === null) return;
    const documents = this.hooks.documents();
    const lab = documents?.list ?? null;
    const ticked = draft.document_groups ?? [];
    const most = this.hooks.defaults()?.limits?.document_groups ?? 10;
    const seen = lab?.map((group) => [group.id, group.name, group.description, stateOf(group)]) ?? null;
    const shown = JSON.stringify([this.#locked, ticked, seen, documents?.failed === true, most]);
    if (shown === this.#shown) return;
    this.#shown = shown;
    const on = new Set(ticked.map((group) => group.id));
    const full = ticked.length >= most;
    const listed = new Set((lab ?? []).map((group) => group.id));
    this.$("groups").replaceChildren(...(lab ?? []).map((group) => this.#tick(group, on.has(group.id), full)),
      ...ticked.filter((group) => !listed.has(group.id)).map((group) => this.#gone(group, lab !== null)));
    this.$("groups-note").textContent = documents?.failed ? WORDS.groupsUnread
      : lab?.length === 0 ? WORDS.groupsNone : fill(full ? WORDS.groupsFull : WORDS.groupsLimit, { most });
  }

  // A group of the lab's with its tick, off at the most ticked unless it is one of them.
  #tick(group, on, full) {
    const id = `group-tick-${group.id}`;
    const box = el("input", { type: "checkbox", id, checked: on, disabled: this.#locked || (!on && full) });
    box.addEventListener("change", () => this.#ticked(group, box.checked));
    const state = stateOf(group);
    return el("li", { className: "group-tick" },
      el("label", { className: "box", for: id }, box, el("span", { dir: "auto", text: group.name })),
      el("span", { className: "mark", "data-light": LIGHTS[state], "data-state": state, title: WORDS.groupTips[state] },
        el("span", { "aria-hidden": "true", text: WORDS.groupMarks[state] }), el("span", { className: "sr", text: WORDS.groupTips[state] })),
      el("small", { className: "group-description", dir: "auto", title: group.description, text: group.description }));
  }

  // A ticked group the lab does not list (`known`: its groups were read), with its Untick.
  #gone(group, known) {
    const button = el("button", { type: "button", id: `group-untick-${group.id}`, text: WORDS.untick, disabled: this.#locked });
    button.addEventListener("click", () => this.#ticked(group, false));
    const said = known ? fill(WORDS.groupMissing, { name: group.name }) : group.name;
    return el("li", { className: "group-tick", id: `group-gone-${group.id}` },
      el("span", { className: "mark", "data-light": known ? "fault" : null, dir: "auto", text: said }), button);
  }

  #ticked(group, on) {
    const draft = this.hooks.draft();
    const kept = (draft.document_groups ?? []).filter((each) => each.id !== group.id);
    if (on) kept.push({ id: group.id, name: group.name });
    if (kept.length > 0) draft.document_groups = kept;
    else delete draft.document_groups; // as a definition with none
    this.hooks.restructure();
  }
}
