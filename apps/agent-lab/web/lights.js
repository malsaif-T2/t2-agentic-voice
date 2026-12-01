// The call's readiness lights (for call.js), rebuilt from the friend's three states and dot
// (web/src/features/builder/SlotCard.tsx, web/src/features/talk/TalkPanel.tsx): each light is a
// list item whose `data-light` is ready, wait or fault (none: off), its text saying it in words.
// Each MCP server's, by its label, follows `prepare`'s answer (its `servers`, by key):
// connected, or not reachable, or needing a token, which leaves Call on, since the call still
// starts and the server's tools tell the agent so; while prepare runs and none is known yet,
// connecting. Each ticked document group's, by the name it was ticked with, follows its
// `groups` (by id) the same way: ready; still indexing, the call searching what is ready;
// nothing to search yet; or not on this server, the call leaving it out; none of them turns
// Call off; checking while none is known. The builder has no light: Call's label and its reason
// say when it is not saved. Below them, the page's other visual marks (documents.js, groups.js):
// its icons, a count as a chip with a meter, More under a clamped text, a button with an icon,
// and numbers and bytes as the page writes them. Every text is set as text.

import { el } from "./form.js";
import { WORDS, fill } from "./texts.js";

// Each server state's light and line.
const SERVER_LIGHTS = {
  connected: ["ready", WORDS.serverConnected],
  not_reachable: ["fault", WORDS.serverNotReachable],
  needs_token: ["fault", WORDS.serverNeedsToken],
};

// Each group state's light (its line is WORDS.groupLights').
const GROUP_LIGHTS = { ready: "ready", indexing: "wait", empty: "fault", missing: "fault" };

// `element` lit `state` (none: off), saying `text`.
export function light(element, state, text) {
  if (state) element.dataset.light = state;
  else element.removeAttribute("data-light");
  element.textContent = text;
}

// The lights of `servers` (the saved agent's) in `list`, from `ready` (call.js' readiness: its
// state and the servers' states prepare answered, if any).
export function serverLights(list, servers, ready) {
  const known = ready.servers ?? null;
  const shown = known !== null || ready.state === "preparing" ? servers : [];
  list.replaceChildren(...shown.map((server) => {
    const [state, words] = SERVER_LIGHTS[known?.[server.key]] ?? ["wait", WORDS.serverPending];
    const item = el("li", { id: `light-server-${server.key}`, dir: "auto" });
    light(item, state, fill(words, { label: server.label || server.key }));
    return item;
  }));
  list.hidden = shown.length === 0;
}

// The lights of `groups` (the saved agent's ticked ones) in `list`, from `ready`, as the servers'.
export function groupLights(list, groups, ready) {
  const known = ready.groups ?? null;
  const shown = known !== null || ready.state === "preparing" ? groups : [];
  list.replaceChildren(...shown.map((group) => {
    const state = known?.[group.id];
    const lit = Object.hasOwn(GROUP_LIGHTS, state ?? "") ? state : "pending";
    const item = el("li", { id: `light-group-${group.id}`, dir: "auto" });
    light(item, GROUP_LIGHTS[lit] ?? "wait", fill(WORDS.groupLights[lit], { name: group.name }));
    return item;
  }));
  list.hidden = shown.length === 0;
}

// The page's icons, each a path on a 24 px grid stroked in the text's colour (documents.css'
// `.icon`), made as elements, never markup, and hidden from screen readers: each stands beside
// words, or its button's aria-label says what it does.
const ICONS = {
  folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  upload: "M12 15V4M7 9l5-5 5 5M5 15v4h14v-4",
  edit: "M4 20h4L19 9l-4-4L4 16zM14 6l4 4",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  file: "M7 3h7l5 5v13H7zM14 3v5h5",
  passages: "M5 6h14M5 10h14M5 14h10M5 18h7",
  agent: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM5 21a7 7 0 0 1 14 0",
  storage: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  warn: "M12 4 2 20h20zM12 10v4M12 17v.5",
  download: "M12 4v11M7 10l5 5 5-5M5 19h14",
};
const SVG = "http://www.w3.org/2000/svg";

export function icon(name) {
  const made = document.createElementNS(SVG, "svg");
  const attributes = { viewBox: "0 0 24 24", class: `icon icon-${name}`, "aria-hidden": "true", focusable: "false" };
  for (const [key, value] of Object.entries(attributes)) made.setAttribute(key, value);
  const path = document.createElementNS(SVG, "path");
  path.setAttribute("d", ICONS[name]);
  made.append(path);
  return made;
}

// A count as a chip (documents.js): its icon, `shown` short, a meter of `value` against `most`
// when both are numbers, and `said`, the whole in words, read by screen readers and its tooltip;
// the meter turns amber past three quarters of its cap and red past nine tenths.
export function stat(name, shown, said, value = null, most = null) {
  const parts = [icon(name), el("span", { className: "stat-shown", "aria-hidden": "true", text: shown })];
  if (Number.isFinite(value) && Number.isFinite(most) && most > 0) {
    const meter = el("meter", { min: 0, max: most, low: most * 0.75, high: most * 0.9, optimum: 0, "aria-hidden": "true" });
    meter.setAttribute("value", String(Math.min(value, most)));
    parts.push(meter);
  }
  return el("li", { className: "stat", title: said, "data-none": value === 0 ? "" : null },
    ...parts, el("span", { className: "sr", text: said }));
}

// More under `about`, a text clamped while it lacks the class "open" (documents.css), which
// shows it all in place, then Less; `shown` whether it starts open, `kept(on)` told each press.
export function more(about, id, shown, kept) {
  const made = el("button", { type: "button", className: "more", id, "aria-expanded": String(shown),
    "aria-controls": about.id, text: shown ? WORDS.less : WORDS.more });
  about.classList.toggle("open", shown);
  made.addEventListener("click", () => {
    const on = made.getAttribute("aria-expanded") !== "true";
    kept(on);
    about.classList.toggle("open", on);
    made.setAttribute("aria-expanded", String(on));
    made.textContent = on ? WORDS.less : WORDS.more;
  });
  return made;
}

// A button with `text` (none: an icon button, `label` its name) and the icon `glyph`, if any.
export function iconed(id, text, action, { glyph = null, label = null, className = null } = {}) {
  const made = el("button", { type: "button", id, className, "aria-label": label, title: label },
    ...(glyph ? [icon(glyph)] : []), ...(text ? [el("span", { className: "button-text", text })] : []));
  made.addEventListener("click", action);
  return made;
}

export function count(n) {
  return Number.isFinite(n) ? n.toLocaleString("en-GB") : "";
}

// `n` bytes in KB, MB or GB, to one decimal place at most.
export function bytes(n) {
  if (!Number.isFinite(n)) return "";
  const [unit, size] = n >= 1024 ** 3 ? ["GB", 1024 ** 3] : n >= 1024 ** 2 ? ["MB", 1024 ** 2] : ["KB", 1024];
  return `${count(Math.max(Number((n / size).toFixed(1)), n > 0 ? 0.1 : 0))} ${unit}`; // a few bytes: 0.1 KB
}
