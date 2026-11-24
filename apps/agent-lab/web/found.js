// An MCP server's tools in the builder (for servers.js), rebuilt from the friend's tools panel
// (web/src/features/builder/ToolsPanel.tsx and tools.ts, its tool rows, tally and fold): each
// tool the server listed (Find tools), or the agent attached, as one row. A tool is attached or
// left Off (the box), and marked Reads or Changes things (the select), the mark prefilled from
// its readOnlyHint (none: Changes things, since the MCP spec calls the hint untrusted) and
// editable; an attached tool that changes things says the write's line. An attached tool's name
// the model sees and its description are edited in the draft, each at its path (`tools[2].name`,
// as the check route names it), its hints beside it; every tool's parameters are read only, with
// "Not described." where the server gave none; one that cannot be attached says why and has no
// controls. The server's tally counts what is read, what changes things and what is off; past
// 8 tools, those Off and untouched are folded behind "Show the N tools that are off". A tool
// turned Off leaves the draft, so it is never saved, and is kept aside in the page (`spare`),
// its edits with it, until the draft is loaded again. Every text is set as text.

import { el } from "./form.js";
import { WORDS, fill } from "./texts.js";

const FOLD_PAST = 8;

// The server's tally, its tools' rows and the button that shows those folded, through the
// builder's `ui` (servers.js); `state` is what the page knows of the server beyond the draft,
// `id` its ids, and `redraw()` draws the builder again.
export function serverTools(draft, server, state, ui, id, redraw) {
  const rows = rowsOf(draft, server, state);
  if (rows.length === 0) return [];
  const folded = rows.length > FOLD_PAST && !state.showOff
    ? rows.filter((row) => !row.tool && !state.touched.has(remoteOf(row))) : [];
  const shown = rows.filter((row) => !folded.includes(row));
  const parts = [el("p", { className: "note", id: id("tally"), text: tally(rows) }),
    el("ol", { className: "tool-list", id: id("tools") },
      ...shown.map((row) => toolRow(draft, server, state, row, ui, (part) => id(`tool-${rows.indexOf(row)}-${part}`))))];
  if (folded.length > 0) {
    const label = folded.length === 1 ? WORDS.showOffOne : fill(WORDS.showOff, { n: folded.length });
    parts.push(el("p", {}, ui.button(id("show-off"), label, () => {
      state.showOff = true;
      redraw();
    })));
  }
  return parts;
}

function toolRow(draft, server, state, row, ui, id) {
  const found = row.found;
  const entry = row.tool ?? row.spare;
  const remote = remoteOf(row);
  const heading = [el("legend", { text: found?.title || remote, dir: "auto" }),
    small(fill(WORDS.onServer, { name: remote }))];
  const parameters = el("ul", { className: "parameters", id: id("parameters") }, ...parametersOf(found, entry));
  const unit = (...parts) => el("li", { className: "tool", id: id("row") }, el("fieldset", { className: "unit" }, ...heading, ...parts));
  if (found?.unattachable) {
    const why = el("p", { className: "fault", id: id("reason"), text: fill(WORDS.unattachable, { why: found.unattachable }) });
    return unit(why, ...paragraphs(found.description), parameters);
  }
  const mark = row.tool ? row.tool.changes_things !== false
    : state.marks.get(remote) ?? (entry ? entry.changes_things !== false : found.read_only !== true);
  const box = el("input", { type: "checkbox", id: id("attach"), checked: Boolean(row.tool) });
  ui.toggle(box, () => {
    state.touched.add(remote);
    if (box.checked) attach(draft, server, state, row, mark);
    else detach(draft, state, row);
  });
  const select = el("select", { id: id("mark"), value: mark ? "changes" : "reads" },
    el("option", { value: "reads", text: WORDS.reads }), el("option", { value: "changes", text: WORDS.changes }));
  ui.toggle(select, () => {
    state.touched.add(remote);
    state.marks.set(remote, select.value === "changes");
    if (row.tool) row.tool.changes_things = select.value === "changes";
  });
  const controls = el("p", { className: "row" }, el("label", { className: "box" }, box, ` ${WORDS.attach}`),
    el("label", { for: id("mark"), text: WORDS.mark }), select);
  if (!row.tool) {
    const hints = el("ul", { className: "hints" }, ...(found?.hints ?? []).map((hint) => el("li", { text: hint, dir: "auto" })));
    return unit(controls, ...paragraphs(found?.description ?? entry?.description ?? ""), parameters, hints);
  }
  const at = `tools[${row.index}]`;
  const tool = row.tool;
  const name = el("input", { type: "text", id: id("name"), autocomplete: "off", spellcheck: "false", dir: "auto", value: tool.name });
  ui.watch(name, () => (tool.name = name.value));
  const description = el("textarea", { id: id("description"), rows: 3, dir: "auto", value: tool.description });
  ui.watch(description, () => (tool.description = description.value));
  const hints = el("ul", { className: "hints", id: id("hints") });
  ui.hints.set(at, hints);
  const most = Number(ui.limits.tool_description_characters).toLocaleString("en");
  return unit(controls, ...(mark ? [small(WORDS.writeLine)] : []),
    ui.field(`${at}.name`, WORDS.toolName, name, small(WORDS.toolNameLimit)),
    ui.field(`${at}.description`, WORDS.toolDescription, description, small(fill(WORDS.upTo, { most }))),
    el("div", { className: "field" }, el("span", { text: WORDS.parameters }), parameters),
    hints, ui.note(at, id("problem")));
}

// The server's rows: the tools found, in the server's order, each with its entry in the draft
// when attached; then the attached tools it did not list; then those turned Off here.
function rowsOf(draft, server, state) {
  const attached = new Map();
  draft.tools.forEach((tool, index) => {
    if (tool.kind === "mcp" && tool.server === server.key) attached.set(tool.remote_name, { tool, index });
  });
  const rows = (state.found ?? []).map((found) => ({ found, ...(attached.get(found.remote_name) ?? {}) }));
  const listed = new Set(rows.map(remoteOf));
  for (const [remote, each] of attached) if (!listed.has(remote)) rows.push({ found: null, ...each });
  for (const [remote, spare] of state.spare) {
    if (!listed.has(remote) && !attached.has(remote)) rows.push({ found: null, spare });
  }
  return rows;
}

function remoteOf(row) {
  return row.found?.remote_name ?? row.tool?.remote_name ?? row.spare.remote_name;
}

function attach(draft, server, state, row, mark) {
  const remote = remoteOf(row);
  const found = row.found;
  const entry = row.spare ?? state.spare.get(remote) ?? { kind: "mcp", server: server.key, remote_name: remote,
    name: found.name, description: found.description, changes_things: mark, input_schema: found.input_schema };
  state.spare.delete(remote);
  draft.tools.push({ ...entry, server: server.key, changes_things: mark });
}

function detach(draft, state, row) {
  draft.tools.splice(row.index, 1);
  state.spare.set(row.tool.remote_name, row.tool);
}

function tally(rows) {
  const reads = rows.filter((row) => row.tool && row.tool.changes_things === false).length;
  const writes = rows.filter((row) => row.tool && row.tool.changes_things !== false).length;
  const values = { n: rows.length, reads, writes, off: rows.length - reads - writes,
    changing: writes === 1 ? WORDS.changingOne : WORDS.changingMany };
  return fill(rows.length === 1 ? WORDS.tallyOne : WORDS.tally, values);
}

// Each parameter of the tool as the server describes it ("Not described." where it does not).
function parametersOf(found, entry) {
  const listed = found ? found.parameters : Object.entries(entry?.input_schema?.properties ?? {})
    .map(([name, about]) => [name, typeof about?.description === "string" ? about.description : ""]);
  if (listed.length === 0) return [el("li", { text: WORDS.noParameters })];
  return listed.map(([name, description]) => el("li", { dir: "auto", text: `${name}: ${description || WORDS.notDescribed}` }));
}

function paragraphs(text) {
  return String(text).split(/\n\s*\n/).filter((part) => part.trim() !== "")
    .map((part) => el("p", { dir: "auto", text: part.trim() }));
}

function small(text) {
  return el("small", { text });
}
