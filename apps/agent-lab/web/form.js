// The page's plumbing (for app.js, agents.js, builder.js, tools.js and call.js), ported from the
// friend's repository (their web/src/api/client.ts, its ApiError and refusal reading;
// web/src/components/ui/field.tsx, a field's problems and what ties them to its control;
// web/src/features/builder/draft.ts, `same` and `problemsAt`), on our one error shape: every
// refusal of Agent Lab's routes is `{code, message, reference, problems}` (agent_lab/answers.py),
// 400, 404, 409, 413 and 415 among them, so each is told in its own sentence (texts.js'
// REFUSALS, with its reference), at its field when it names one; theirs read FastAPI's `detail`
// and a 422 alone, and told every other status as "the server did not answer".
//
// - `request` sends JSON (and asks JSON back), never cached, and gives the answer's body, null
//   for a 204; a refusal throws `ApiError`, and a server that cannot be reached throws one coded
//   `network`; an aborted request throws its AbortError, which the caller ignores. Given a `file`
//   (an upload, documents.js), it sends the file as the raw body, `application/octet-stream`, its
//   name percent-encoded in the `X-Document-Name` header, never in the address.
// - `problemsOf` and `edited` read a refusal: its problems by field, and a save over another.
// - `blankDraft` is a new agent's draft, `canonical` a definition with every field present, and
//   `same` compares two;
// - `said` is a refusal in the page's words (or in `own`, a sentence of the caller's, with its
//   reference); `place` shows each problem at the field of the
//   longest path it is at or inside (`problemsAt`), through `bindField`, and gives back the
//   rest, the draft's own.
// - `el` builds an element with its text, never markup; `editorsUi` is the builder's kit for the
//   editors of its tools and servers (tools.js, servers.js, found.js).

import { REFUSALS, WORDS, fill } from "./texts.js";

const JSON_TYPE = "application/json";
const OCTET_TYPE = "application/octet-stream";
const NAME_HEADER = "X-Document-Name"; // documents_shapes.py's DOCUMENT_NAME_HEADER
// The code a refusal is read as when its body names none (a proxy's answer), by its status.
const BY_STATUS = {
  400: "invalid_request",
  404: "not_found",
  413: "too_large",
  415: "unsupported_media_type",
  500: "internal_error",
  503: "not_started",
};

export class ApiError extends Error {
  constructor(status, body) {
    const given = body && typeof body === "object" && !Array.isArray(body) ? body : {};
    const code = typeof given.code === "string" && given.code in REFUSALS ? given.code : null;
    super(code ?? BY_STATUS[status] ?? "failed");
    this.name = "ApiError";
    this.status = status;
    this.code = this.message;
    this.reference = typeof given.reference === "string" ? given.reference : null;
    this.problems = (Array.isArray(given.problems) ? given.problems : [])
      .filter((p) => p && typeof p.path === "string" && typeof p.message === "string")
      .map((p) => ({ path: p.path, message: p.message }));
  }
}

// `path`'s answer: `body` sent as JSON when given, or `file` as the raw body (the module's notes).
export async function request(path, { method = "GET", body, signal, file } = {}) {
  let response;
  const sent = file ? { "content-type": OCTET_TYPE, [NAME_HEADER]: encodeURIComponent(file.name), accept: JSON_TYPE }
    : body === undefined ? { accept: JSON_TYPE } : { "content-type": JSON_TYPE };
  try {
    response = await fetch(path, {
      method,
      headers: sent,
      body: file ?? (body === undefined ? undefined : JSON.stringify(body)),
      cache: "no-store",
      signal,
    });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiError(0, { code: "network" });
  }
  const answer = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, answer);
  return answer;
}

// A refusal's problems by field ([] for any other error).
export function problemsOf(error) {
  return error instanceof ApiError ? error.problems : [];
}

// Someone saved the agent since this page read it.
export function edited(error) {
  return error instanceof ApiError && error.status === 409 && error.code === "edited_meanwhile";
}

// `error` in the page's words: its code's sentence (or `own`), and its reference when it has one.
export function said(error, own = null) {
  const code = error instanceof ApiError ? error.code : "failed";
  const sentence = own ?? REFUSALS[code] ?? REFUSALS.failed;
  const reference = error instanceof ApiError ? error.reference : null;
  return reference ? `${sentence} ${fill(WORDS.reference, { reference })}` : sentence;
}

// Whether two drafts say the same thing, whatever order their keys are in.
export function same(a, b) {
  if (a === b) return true;
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((item, index) => same(item, b[index]));
  }
  if (isRecord(a) && isRecord(b)) {
    const keys = Object.keys(a);
    return keys.length === Object.keys(b).length && keys.every((key) => key in b && same(a[key], b[key]));
  }
  return false;
}

// A new draft from `defaults` (`GET api/defaults`): Saudi Arabic and English, their greetings
// prefilled.
export function blankDraft(defaults) {
  const greetings = defaults?.greetings ?? {};
  const languages = ["ar-SA", "en"];
  return {
    format: defaults?.format ?? 1,
    title: "",
    languages,
    greetings: Object.fromEntries(languages.map((tag) => [tag, greetings[tag] ?? ""])),
    instructions: "",
    voice: null,
    tools: [],
  };
}

// A definition as the builder holds it, every field present, so `same` reads two that mean the
// same as the same: its MCP servers and its document groups (each when it has any, as a
// definition with none leaves them out, so a loaded agent's ticks reach its next save) and its
// MCP tools kept as they are, a tool's schema among them.
export function canonical(given) {
  const servers = (given.mcp_servers ?? []).map((s) => ({ key: s.key ?? "", label: s.label ?? "", address: s.address ?? "" }));
  const groups = (given.document_groups ?? []).map((g) => ({ id: g.id ?? "", name: g.name ?? "" }));
  return {
    format: given.format,
    title: given.title ?? "",
    languages: [...(given.languages ?? [])],
    greetings: { ...(given.greetings ?? {}) },
    instructions: given.instructions ?? "",
    voice: given.voice ?? null,
    tools: (given.tools ?? []).map((tool) => (tool.kind === "mcp" ? mcpTool(tool) : mockTool(tool))),
    ...(servers.length > 0 ? { mcp_servers: servers } : {}),
    ...(groups.length > 0 ? { document_groups: groups } : {}),
  };
}

function mockTool(tool) {
  return {
    kind: tool.kind ?? "mock",
    name: tool.name ?? "",
    description: tool.description ?? "",
    parameters: (tool.parameters ?? []).map((p) => ({
      name: p.name ?? "",
      type: p.type ?? "string",
      required: p.required ?? true,
      description: p.description ?? "",
    })),
    reply: tool.reply ?? "",
    delay_s: tool.delay_s ?? 0,
    ...(tool.changes_things ? { changes_things: true } : {}), // a mock write keeps its mark
  };
}

function mcpTool(tool) {
  return {
    kind: "mcp",
    server: tool.server ?? "",
    remote_name: tool.remote_name ?? "",
    name: tool.name ?? "",
    description: tool.description ?? "",
    changes_things: tool.changes_things ?? true, // no mark: it changes things
    input_schema: structuredClone(tool.input_schema ?? {}),
  };
}

// The problems at the field of `path`, or anywhere inside it.
export function problemsAt(problems, path) {
  return problems.filter(
    (p) => p.path === path || p.path.startsWith(`${path}.`) || p.path.startsWith(`${path}[`),
  );
}

// A field (`{control, note}`) showing `problems`: its note says them, its control is marked.
export function bindField(field, problems) {
  const messages = problems.map((p) => p.message);
  if (field.control) field.control.setAttribute("aria-invalid", String(messages.length > 0));
  field.note.textContent = messages.join(" ");
  field.note.hidden = messages.length === 0;
}

// Each of `problems` at the field (of `fields`, by path) of the longest path it is at or
// inside; the problems no field takes are given back.
export function place(fields, problems) {
  const at = new Map([...fields.keys()].map((path) => [path, []]));
  const rest = [];
  for (const problem of problems) {
    let best = null;
    for (const path of fields.keys()) {
      const inside = problemsAt([problem], path).length > 0;
      if (inside && (best === null || path.length > best.length)) best = path;
    }
    if (best === null) rest.push(problem);
    else at.get(best).push(problem);
  }
  for (const [path, field] of fields) bindField(field, at.get(path));
  return rest;
}

// An element of `tag`: `text` as its text, `className`, `hidden`, `disabled` and `checked` as
// properties, any other option as an attribute (true: present), `value` set once its children
// are in, so a select keeps it.
export function el(tag, options = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(options)) {
    if (value === undefined || value === null || value === false || name === "value") continue;
    if (name === "text") node.textContent = value;
    else if (name === "className") node.className = value;
    else if (name === "hidden" || name === "disabled" || name === "checked") node[name] = true;
    else node.setAttribute(name, value === true ? "" : String(value));
  }
  node.append(...children);
  if (options.value !== undefined && options.value !== null) node.value = String(options.value);
  return node;
}

// The builder's kit for its editors: `own`'s `field`, `note`, `watch` and `restructure`, and a
// `toggle` and a `button` whose controls are kept in `controls` (turned off during a call) and
// made off while `locked()`; a toggle acts on its change, then the builder is drawn again.
export function editorsUi(own, controls, locked, hints, limits) {
  const toggle = (control, action) => {
    controls.push(control);
    control.disabled = locked();
    control.addEventListener("change", () => {
      action(); // on its change alone, never its input, which a box gives as well
      own.restructure();
    });
  };
  const button = (id, text, action, off = false) => {
    const most = off ? "true" : null;
    const made = el("button", { type: "button", id, text, disabled: off || locked(), "data-off": most });
    made.addEventListener("click", action);
    controls.push(made);
    return made;
  };
  return { ...own, toggle, button, hints, limits };
}

function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
