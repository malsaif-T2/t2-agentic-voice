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
// say when it is not saved. Every text is set as text.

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
