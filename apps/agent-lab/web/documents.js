// The Documents area beside Agents (for app.js; plan 013, D-149), on the document routes
// (agent_lab/documents_routes.py, their shapes agent_lab/documents_shapes.py): every group
// (`GET api/groups`) with its name, what it holds, its counts against its caps (its documents,
// its passages) and how many saved agents tick it, and its documents, each with its name, its
// type and size, and its status in words beside a light (uploading, reading, indexing, ready, or
// not indexed with why, in the server's words; one whose Arabic reads reversed on some pages
// says which), asked again every 2 s while one is on its way; the groups against their cap and
// the originals' bytes against theirs; and, while the search runs on keywords alone, why, in the
// server's words. New group and Edit open one form: a name on one line and what the group holds,
// which the model reads, posted, or put with no revision (the last save kept). Upload picks one
// or more files, sent one request each, in turn, as the raw body (form.js' `request`); a file
// past the cap is said and not sent, since a server that refuses a body it has not read may
// close the connection under the browser, which would tell it as unreachable. A document or a
// group is deleted only once the question that names it, and says how many saved agents tick its
// group, is answered "Delete it". A refusal is said in the lab's words: a group or a document
// gone in sentences of its own (the page's `not_found` sentence is an agent's), a name refused in
// the problem's. The area is drawn again only when what it shows changed, so a poll that changes
// nothing keeps the focus where it is. Every text is set as text.

import { el, place, problemsOf, request, said } from "./form.js";
import { REFUSALS, WORDS, fill } from "./texts.js";

const POLL_MS = 2000;
// A document's statuses while it is on its way to ready.
export const BUSY = new Set(["uploading", "reading", "indexing"]);
// Each status's light, wait for any other; each type's name (knowledge/parsed.py's `Format`).
const LIGHTS = { ready: "ready", failed: "fault" };
const TYPES = { pdf: "PDF", docx: "Word", text: "Text", markdown: "Markdown" };

export class Documents {
  list = null; // the lab's groups, null until read
  failed = false; // whether the last read failed
  #answer = null; // the last `GET api/groups` answer
  #seq = 0;
  #timer = null;
  #shown = null; // what the area last drew
  #editing = null; // the group the form edits, null for a new one
  #asked = null; // what the delete question names: {group, doc}
  #target = null; // the group the files picked go to
  #notes = new Map(); // each group's lines from its last upload, by id
  #fields;

  // `$` finds an element by id; `hooks.defaults()` is `GET api/defaults` (the caps among its
  // limits), `hooks.changed()` follows a change of the groups (the builder's section; app.js).
  constructor($, hooks) {
    Object.assign(this, { $, hooks });
    this.#fields = new Map(["name", "description"].map((path) =>
      [path, { control: $(`group-${path}`), note: $(`group-${path}-problem`) }]));
    $("new-group").addEventListener("click", () => this.#open(null));
    $("group-cancel").addEventListener("click", () => this.#close());
    $("group-save").addEventListener("click", () => this.#save());
    $("upload-file").addEventListener("change", () => this.#upload());
    $("documents-no").addEventListener("click", () => this.#closeAsk());
    $("documents-yes").addEventListener("click", () => this.#delete());
  }

  // The groups read again, the latest answer winning; asked again every 2 s while a document is
  // on its way.
  async load() {
    clearTimeout(this.#timer);
    const seq = ++this.#seq;
    try {
      const answer = await request("api/groups");
      if (seq !== this.#seq) return;
      if (this.failed) this.#note("");
      Object.assign(this, { list: Array.isArray(answer?.groups) ? answer.groups : [], failed: false });
      this.#answer = answer;
    } catch (error) {
      if (seq !== this.#seq) return;
      this.failed = true;
      this.#note(fill(WORDS.groupsReadFailed, { why: said(error) }));
    }
    this.render();
    this.hooks.changed();
    if (this.list?.some((group) => group.documents.some((doc) => BUSY.has(doc.status)))) {
      this.#timer = setTimeout(() => this.load(), POLL_MS);
    }
  }

  // The area drawn again, when what it shows changed: why the search runs on keywords alone, the
  // totals, the caps and every group.
  render() {
    const limits = this.hooks.defaults()?.limits ?? {};
    const shown = JSON.stringify([this.#answer, this.list, [...this.#notes], limits]);
    if (shown === this.#shown) return;
    this.#shown = shown;
    const why = this.#answer?.keywords_alone;
    const alone = this.$("keywords-alone");
    alone.hidden = typeof why !== "string" || why === "";
    alone.textContent = alone.hidden ? "" : fill(WORDS.keywordsAlone, { why });
    this.$("documents-totals").textContent = this.list === null ? "" : fill(WORDS.documentsTotals, {
      groups: count(this.list.length), most: count(limits.groups),
      used: bytes(this.#answer?.originals_bytes ?? 0), total: bytes(limits.originals_bytes) });
    this.$("upload-caps").textContent = fill(WORDS.uploadCaps, { size: bytes(limits.document_bytes), pages: count(limits.pdf_pages) });
    this.$("group-name-limit").textContent = fill(WORDS.titleLimit, { most: limits.group_name_characters });
    this.$("group-description-limit").textContent = fill(WORDS.upTo, { most: count(limits.group_description_characters) });
    const list = this.$("group-list");
    list.replaceChildren(...(this.list ?? []).map((group) => this.#group(group, limits)));
    if (this.list?.length === 0) list.append(el("li", { className: "muted", text: WORDS.noGroups }));
  }

  #group(group, limits) {
    const id = (part) => `group-${group.id}-${part}`;
    const counts = fill(WORDS.groupCounts, { documents: count(group.documents.length), most: count(limits.group_documents),
      chunks: count(group.chunks), chunksMost: count(limits.group_chunks), ticks: ticks(group.agents, WORDS.ticks) });
    const lines = this.#notes.get(group.id) ?? [];
    return el("li", { className: "group", id: id("item") },
      el("h3", { dir: "auto", text: group.name }),
      el("p", { className: "group-description", dir: "auto", text: group.description }),
      el("p", { className: "agent-meta", text: counts }),
      el("p", { className: "actions" }, button(id("upload"), WORDS.upload, () => this.#pick(group)),
        button(id("edit"), WORDS.editGroup, () => this.#open(group)),
        button(id("delete"), WORDS.deleteGroup, () => this.#ask(group, null), "danger")),
      el("ul", { className: "group-notes", id: id("notes"), role: "status" },
        ...lines.map((line) => el("li", { dir: "auto", text: line }))),
      group.documents.length === 0 ? el("p", { className: "muted", text: WORDS.noDocuments })
        : el("ul", { className: "document-list" }, ...group.documents.map((doc) => this.#document(group, doc))));
  }

  #document(group, doc) {
    const status = doc.status === "failed" ? fill(WORDS.notIndexed, { why: doc.why || WORDS.unread })
      : WORDS.statuses[doc.status] ?? "";
    const pages = Array.isArray(doc.reversed_pages) ? doc.reversed_pages : [];
    const reversed = pages.length > 0 ? [el("small", { text: fill(WORDS.reversed, { pages: pages.join(", ") }) })] : [];
    return el("li", { className: "document", id: `document-${doc.id}` },
      el("span", { className: "document-name", dir: "auto", text: doc.name }),
      el("span", { className: "mark", "data-light": LIGHTS[doc.status] ?? "wait", dir: "auto", text: status }),
      el("span", { className: "agent-meta", text: [TYPES[doc.type], bytes(doc.size)].filter(Boolean).join(" · ") }),
      ...reversed, button(`document-${doc.id}-delete`, WORDS.deleteDocument, () => this.#ask(group, doc), "danger"));
  }

  // The file picker opened for an upload to `group`.
  #pick(group) {
    this.#target = group;
    this.$("upload-file").click?.();
  }

  // The files picked sent to their group, one request each, in turn (the module's notes).
  async #upload() {
    const input = this.$("upload-file");
    const files = [...(input.files ?? [])];
    input.value = "";
    const group = this.#target;
    if (group === null || files.length === 0) return;
    const most = this.hooks.defaults()?.limits?.document_bytes ?? Infinity;
    const lines = [];
    this.#notes.set(group.id, lines);
    for (const file of files) {
      const name = file.name;
      if (file.size > most) {
        lines.push(fill(WORDS.uploadRefused, { name, why: REFUSALS.file_too_large }));
        continue;
      }
      lines.push(fill(WORDS.uploading, { name }));
      this.render();
      try {
        await request(`api/groups/${encodeURIComponent(group.id)}/documents`, { method: "POST", file });
        lines.pop();
      } catch (error) {
        lines[lines.length - 1] = fill(WORDS.uploadRefused, { name, why: told(error, WORDS.groupGone) });
      }
      await this.load();
    }
    this.render();
  }

  // The group form opened, for a new group (null) or to edit `group`.
  #open(group) {
    this.#editing = group;
    this.$("group-name").value = group?.name ?? "";
    this.$("group-description").value = group?.description ?? "";
    this.$("group-form-title").textContent = group ? fill(WORDS.editGroupTitle, { name: group.name }) : WORDS.newGroupTitle;
    this.$("group-save").textContent = group ? WORDS.saveGroup : WORDS.makeGroup;
    this.$("group-form-note").textContent = "";
    place(this.#fields, []);
    this.$("group-form").hidden = false;
    this.$("new-group").setAttribute("aria-expanded", "true");
    this.$("group-name").focus?.();
  }

  #close() {
    this.#editing = null;
    this.$("group-form").hidden = true;
    this.$("new-group").setAttribute("aria-expanded", "false");
  }

  // The form's group posted, or put over the one it edits; its problems shown at their fields.
  async #save() {
    const editing = this.#editing;
    const body = { name: this.$("group-name").value, description: this.$("group-description").value };
    const save = this.$("group-save");
    save.disabled = true;
    try {
      const path = editing ? `api/groups/${encodeURIComponent(editing.id)}` : "api/groups";
      const group = await request(path, { method: editing ? "PUT" : "POST", body });
      this.#close();
      this.#note(fill(editing ? WORDS.groupSaved : WORDS.groupMade, { name: group?.name ?? body.name }));
      await this.load();
    } catch (error) {
      const rest = place(this.#fields, problemsOf(error)).map((p) => p.message);
      const sentence = said(error, error?.code === "not_found" ? WORDS.groupGone : null);
      this.$("group-form-note").textContent = [sentence, ...rest].join(" ");
    } finally {
      save.disabled = false;
    }
  }

  // The question before `doc` of `group` is deleted, or `group` itself (`doc` null).
  #ask(group, doc) {
    this.#asked = { group, doc };
    const n = group.documents.length;
    const documents = n === 1 ? WORDS.itsDocument : fill(WORDS.itsDocuments, { n: count(n) });
    const asked = ticks(group.agents, WORDS.ticksAsk);
    this.$("documents-question").textContent = doc
      ? fill(WORDS.deleteDocumentAsk, { name: doc.name, group: group.name, ticks: asked })
      : fill(WORDS.deleteGroupAsk, { name: group.name, documents, ticks: asked });
    this.$("documents-ask").hidden = false;
    this.$("documents-no").focus?.();
  }

  #closeAsk() {
    this.#asked = null;
    this.$("documents-ask").hidden = true;
  }

  // What the question names deleted, once it is answered "Delete it".
  async #delete() {
    const asked = this.#asked;
    if (asked === null) return;
    this.#closeAsk();
    const { group, doc } = asked;
    const path = `api/groups/${encodeURIComponent(group.id)}`;
    try {
      await request(doc ? `${path}/documents/${encodeURIComponent(doc.id)}` : path, { method: "DELETE" });
      this.#note(fill(WORDS.deleted, { title: (doc ?? group).name }));
    } catch (error) {
      this.#note(told(error, doc ? WORDS.documentGone : WORDS.groupGone));
    }
    await this.load();
  }

  #note(text) {
    this.$("documents-note").textContent = text;
  }
}

// A refusal of the document routes in the lab's words: a name refused in its problems' own, a
// group or a document gone in `gone`, a body past the proxy's limit as a file past the cap.
function told(error, gone) {
  const problems = problemsOf(error).map((p) => p.message);
  if (problems.length > 0) return said(error, problems.join(" "));
  return said(error, error?.code === "not_found" ? gone : error?.status === 413 ? REFUSALS.file_too_large : null);
}

// How many saved agents tick a group, in `words` (none, one or many).
function ticks(n, words) {
  return fill(n === 1 ? words.one : n > 0 ? words.many : words.none, { n: count(n) });
}

function button(id, text, action, className = null) {
  const made = el("button", { type: "button", id, text, className });
  made.addEventListener("click", action);
  return made;
}

function count(n) {
  return Number.isFinite(n) ? n.toLocaleString("en-GB") : "";
}

// `n` bytes in KB, MB or GB, to one decimal place at most.
function bytes(n) {
  if (!Number.isFinite(n)) return "";
  const [unit, size] = n >= 1024 ** 3 ? ["GB", 1024 ** 3] : n >= 1024 ** 2 ? ["MB", 1024 ** 2] : ["KB", 1024];
  return `${count(Number((n / size).toFixed(1)))} ${unit}`;
}
