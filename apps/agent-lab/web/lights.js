// The call's readiness lights (for call.js), rebuilt from the friend's three states and dot
// (web/src/features/builder/SlotCard.tsx, web/src/features/talk/TalkPanel.tsx): each light is a
// list item whose `data-light` is ready, wait or fault (none: off), its text saying it in words.
// The builder's light follows its state; each MCP server's, by its label, follows `prepare`'s
// answer (its `servers`, by key): connected, or not reachable, or needing a token, which leaves
// Call on, since the call still starts and the server's tools tell the agent so; while prepare
// runs and none is known yet, connecting. Every text is set as text.

import { el } from "./form.js";
import { WORDS, fill } from "./texts.js";

// Each builder state's light and line.
export const BUILDER_LIGHTS = {
  none: ["", WORDS.lightNone],
  unavailable: ["fault", WORDS.lightUnavailable],
  problems: ["fault", WORDS.lightProblems],
  unsaved: ["wait", WORDS.lightUnsaved],
  saved: ["ready", WORDS.lightSaved],
};

// Each server state's light and line.
const SERVER_LIGHTS = {
  connected: ["ready", WORDS.serverConnected],
  not_reachable: ["fault", WORDS.serverNotReachable],
  needs_token: ["fault", WORDS.serverNeedsToken],
};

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
