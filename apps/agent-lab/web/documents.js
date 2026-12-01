// The Documents area under the bench (for app.js; plan 013, D-149), on the document routes
// (agent_lab/documents_routes.py, documents_shapes.py), as cards (documents.css): each group
// (`GET api/groups`) one, its name and actions (Upload; Edit and Delete as named icon buttons) in
// a header row, what it holds clamped with More (opened in place), its counts as chips (lights.js'
// `stat`), its documents as rows: a type badge, the name, the size, the status (a dot alone for
// ready, a busy ring and its word on the way, "Not indexed" with why under it, in the server's
// words; reversed Arabic pages said), asked again every 2 s while one is on its way; the totals
// as chips; why the search runs on keywords alone, when it does; the (i) closed by Escape or a
// press outside. A document's name opens its original in a new tab (a PDF, a text or Markdown
// file; the route shows it) and its download icon saves it, any type, once it is uploaded.
// Files dropped on a group's card are uploaded to it as picked ones are, the card lit while they
// are over it; a drop anywhere else on the page is let go of, never opened in place of the lab. New group and Edit open one form, posted or put with no revision. Upload sends
// each file picked as one raw request, in turn (form.js' `request`); one past the cap is said and
// not sent, as a server refusing a body it has not read may close the connection. A document or
// a group is deleted only once the question naming it and its ticking agents is answered "Delete
// it". A refusal is said in the lab's words: a group or a document gone in its own sentence
// (`not_found`'s is an agent's), a name refused in the problem's. The area is drawn again only
// when what it shows changed, so a poll keeps the focus. Every text is set as text.

import { el, place, problemsOf, request, said } from "./form.js";
import { bytes, count, icon, iconed, more, stat } from "./lights.js";
import { documentRow, droppable, letGoOfFiles } from "./rows.js";
import { REFUSALS, WORDS, fill } from "./texts.js";

const POLL_MS = 2000; // and BUSY, a document's statuses on its way to ready
export const BUSY = new Set(["uploading", "reading", "indexing"]);
// What a group holds is clamped to two lines; one longer than this, or of more lines, has More.
const LONG = 70;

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
  #expanded = new Set(); // the groups whose whole description is shown, by id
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
    for (const name of ["dragover", "drop"]) document.addEventListener(name, letGoOfFiles);
    const about = $("documents-about");
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") about.open = false; });
    document.addEventListener("click", (e) => { if (about.open && !about.contains(e.target)) about.open = false; });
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
    alone.textContent = alone.hidden ? "" : why;
    const n = this.list?.length ?? 0;
    const used = this.#answer?.originals_bytes ?? 0;
    this.$("documents-totals").replaceChildren(...(this.list === null ? [] : [
      stat("folder", `${count(n)} / ${count(limits.groups)}`,
        fill(WORDS.groupsTotal, { groups: count(n), most: count(limits.groups) }), n, limits.groups),
      stat("storage", `${bytes(used)} / ${bytes(limits.originals_bytes)}`,
        fill(WORDS.storageTotal, { used: bytes(used), total: bytes(limits.originals_bytes) }), used, limits.originals_bytes),
    ]));
    this.$("upload-caps").textContent = caps(limits);
    this.$("group-name-limit").textContent = fill(WORDS.titleLimit, { most: limits.group_name_characters });
    this.$("group-description-limit").textContent = fill(WORDS.upTo, { most: count(limits.group_description_characters) });
    const list = this.$("group-list");
    list.replaceChildren(...(this.list ?? []).map((group) => this.#group(group, limits)));
    if (this.list?.length === 0) list.append(el("li", { className: "empty" }, icon("folder"), el("span", { text: WORDS.noGroups })));
  }

  // A group's card: its header row, what it holds, its counts, its upload's notes, its documents.
  #group(group, limits) {
    const id = (part) => `group-${group.id}-${part}`;
    const n = group.documents.length;
    const stats = [
      stat("file", `${count(n)} / ${count(limits.group_documents)}`,
        fill(WORDS.documentsCount, { documents: count(n), most: count(limits.group_documents) })),
      stat("passages", `${count(group.chunks)} / ${count(limits.group_chunks)}`,
        fill(WORDS.passagesCount, { chunks: count(group.chunks), most: count(limits.group_chunks) }), group.chunks, limits.group_chunks),
      stat("agent", count(group.agents), ticks(group.agents, WORDS.ticks), group.agents),
    ];
    const about = el("p", { className: "group-description", id: id("about"), dir: "auto", text: group.description });
    const long = group.description.length > LONG || group.description.includes("\n");
    const lines = this.#notes.get(group.id) ?? [];
    const label = (words) => fill(words, { name: group.name });
    const item = el("li", { className: "group", id: id("item"), "data-drop": label(WORDS.dropHere) },
      el("div", { className: "group-head" }, icon("folder"),
        el("h3", { className: "group-name", dir: "auto", text: group.name }),
        el("p", { className: "group-actions" },
          iconed(id("upload"), WORDS.upload, () => this.#pick(group), { glyph: "upload" }),
          iconed(id("edit"), null, () => this.#open(group), { glyph: "edit", label: label(WORDS.editGroupTitle) }),
          iconed(id("delete"), null, () => this.#ask(group, null), { glyph: "trash", label: label(WORDS.deleteGroupLabel), className: "danger" }))),
      el("div", { className: "group-body" },
        el("div", { className: "group-about" }, about, ...(long ? [more(about, id("more"), this.#expanded.has(group.id),
          (on) => (on ? this.#expanded.add(group.id) : this.#expanded.delete(group.id)))] : [])),
        el("ul", { className: "stats", "aria-label": WORDS.groupStats }, ...stats),
        el("ul", { className: "group-notes", id: id("notes"), role: "status" },
          ...lines.map((line) => el("li", { dir: "auto", text: line })))),
      n === 0 ? el("p", { className: "empty" }, icon("file"),
        el("span", { text: WORDS.noDocuments }), el("small", { text: caps(limits) }))
        : el("ul", { className: "document-list" }, ...group.documents.map((doc) => documentRow(group, doc, () => this.#ask(group, doc)))));
    droppable(item, (files) => this.#send(group, files));
    return item;
  }

  // The file picker opened for an upload to `group`.
  #pick(group) {
    this.#target = group;
    this.$("upload-file").click?.();
  }

  // The files picked sent to their group.
  #upload() {
    const input = this.$("upload-file");
    const files = [...(input.files ?? [])];
    input.value = "";
    if (this.#target !== null && files.length > 0) this.#send(this.#target, files);
  }

  // `files`, picked or dropped, sent to `group`, one request each, in turn (the module's notes).
  async #send(group, files) {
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

// The files an upload takes, from the caps among `limits`.
function caps(limits) {
  return fill(WORDS.uploadCaps, { size: bytes(limits.document_bytes), pages: count(limits.pdf_pages) });
}
