// A document's row and a group card's drop, for documents.js (plan 013): the row a type badge
// (knowledge/parsed.py's `Format`; by the name's extension until the server has read it), the
// name, the size, the status (a dot whose word screen readers read for ready, a busy ring and its
// word on the way, "Not indexed" with why under it), a download icon and Delete; once uploaded,
// the name opens the original in a new tab when a browser shows its type (a PDF, a text or
// Markdown file, which the route serves inline) and the icon saves it, any type
// (documents_routes.py's file route). A card takes files dropped on it, lit ("dropping", its
// `data-drop` words over it) while they are over it; a drag of anything but files is left alone.
// Every text is set as text.

import { el } from "./form.js";
import { bytes, icon, iconed } from "./lights.js";
import { WORDS, fill } from "./texts.js";

// Each status's light, wait for any other; each type's name, its badge, the type by its
// extension; the types a browser shows (a Word file is only saved).
const LIGHTS = { ready: "ready", failed: "fault" };
const TYPES = { pdf: "PDF", docx: "Word", text: "Text", markdown: "Markdown" };
const BADGES = { pdf: "PDF", docx: "DOCX", text: "TXT", markdown: "MD" };
const EXTENSIONS = { pdf: "pdf", docx: "docx", txt: "text", md: "markdown", markdown: "markdown" };
const SHOWN = new Set(["pdf", "text", "markdown"]);

// `doc` of `group`'s row; `ask()` asks before it is deleted.
export function documentRow(group, doc, ask) {
  const status = doc.status === "failed" ? WORDS.notIndexed : WORDS.statuses[doc.status] ?? "";
  const pages = Array.isArray(doc.reversed_pages) ? doc.reversed_pages : [];
  const reversed = pages.length > 0
    ? [el("small", { className: "document-reversed" }, icon("warn"), fill(WORDS.reversed, { pages: pages.join(", ") }))] : [];
  const why = doc.status === "failed"
    ? [el("p", { className: "document-why", id: `document-${doc.id}-why`, dir: "auto", text: doc.why || WORDS.unread })] : [];
  const ready = doc.status === "ready";
  const type = doc.type ?? EXTENSIONS[doc.name.split(".").pop().toLowerCase()];
  const kept = doc.status !== "uploading"; // its original whole, to open or save
  const file = `api/groups/${encodeURIComponent(group.id)}/documents/${encodeURIComponent(doc.id)}/file`;
  const name = kept && SHOWN.has(type)
    ? el("a", { className: "document-name", href: file, target: "_blank", rel: "noopener",
      title: fill(WORDS.openDocument, { name: doc.name }), dir: "auto", text: doc.name })
    : el("span", { className: "document-name", dir: "auto", text: doc.name });
  const label = fill(WORDS.downloadDocument, { name: doc.name });
  const save = kept ? [el("a", { className: "get", id: `document-${doc.id}-download`, href: file,
    download: doc.name, "aria-label": label, title: label }, icon("download"))] : [];
  return el("li", { className: "document", id: `document-${doc.id}`, "data-status": doc.status },
    el("span", { className: "type", "data-type": type, title: TYPES[type] ?? null, text: BADGES[type] ?? "FILE" }),
    el("span", { className: "document-main" }, name, ...reversed),
    el("span", { className: "document-size", text: doc.size > 0 ? bytes(doc.size) : "" }),
    el("span", { className: "mark status", "data-light": LIGHTS[doc.status] ?? "wait", title: ready ? status : null },
      el("span", { className: ready ? "sr" : null, text: status })),
    iconed(`document-${doc.id}-delete`, null, ask,
      { glyph: "trash", label: fill(WORDS.deleteDocumentLabel, { name: doc.name }), className: "danger" }),
    ...save, ...why);
}

// A drag of files anywhere on the page let go of (on the document), so a file dropped beside a
// card is never opened in place of the lab; text dragged into a field drops as it always does.
export function letGoOfFiles(e) {
  if ([...(e.dataTransfer?.types ?? [])].includes("Files")) e.preventDefault();
}

// `item`, a group's card, takes files dropped on it: `take(files)`.
export function droppable(item, take) {
  let depth = 0; // dragenter and dragleave come for each child crossed
  const files = (e) => [...(e.dataTransfer?.types ?? [])].includes("Files");
  const lit = (on) => item.classList.toggle("dropping", on);
  item.addEventListener("dragenter", (e) => {
    if (!files(e)) return;
    e.preventDefault();
    depth += 1;
    lit(true);
  });
  item.addEventListener("dragover", (e) => {
    if (!files(e)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
  });
  item.addEventListener("dragleave", () => {
    depth = Math.max(0, depth - 1);
    if (depth === 0) lit(false);
  });
  item.addEventListener("drop", (e) => {
    e.preventDefault();
    depth = 0;
    lit(false);
    const dropped = [...(e.dataTransfer?.files ?? [])];
    if (dropped.length > 0) take(dropped);
  });
}
