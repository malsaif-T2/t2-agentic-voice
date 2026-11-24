// An agent's MCP servers in the builder (for builder.js), rebuilt from the friend's tools panel
// (web/src/features/builder/ToolsPanel.tsx and tools.ts): each server's key, label and address,
// with the line that everyone sees the address; its token, typed in a password field and sent
// with the next save alone (never with a check), after which the page shows "A token is saved"
// with Replace and Clear and who can use it, never the token (the saved agent's `has_token`);
// Find tools (`POST api/mcp/tools`, sending the names the agent's other tools hold), its
// refusals in our words at the address or the token, else under the button; and the server's
// tools, found or attached (found.js). Removing a server removes its tools from the draft; a
// key changed takes its tools along. A server just added has its heading focused. Under `env`
// dev alone, the demo notes server's button fills a new server with its address (`GET
// api/defaults`' `demo_mcp`); the token is still typed or pasted.

import { serverTools } from "./found.js";
import { el, problemsOf, request, said } from "./form.js";
import { WORDS, fill } from "./texts.js";

const DEMO = { key: "notes", label: "Demo notes" };

// `definition` with no server's token change in it: what a check is sent, and what is kept
// once a save has sent it.
export function withoutTokens(definition) {
  const kept = structuredClone(definition);
  for (const server of kept.mcp_servers ?? []) delete server.token;
  return kept;
}

// Whether each of `sent`'s servers holds a saved token once it is saved over `before` (the
// saved agent it edited, or null), as the server keeps them: a token set is held, a cleared one
// is not, and one kept only when the same server held one at the same address.
export function heldAfter(sent, before) {
  const was = new Map((before?.definition?.mcp_servers ?? []).map((s) => [s.key, s.address]));
  return Object.fromEntries((sent.mcp_servers ?? []).map((server) => [server.key,
    server.token?.set ? true : !server.token?.clear && Boolean(before?.has_token?.[server.key])
      && was.get(server.key) === server.address]));
}

export class Servers {
  #state = new Map(); // what the page knows of each server of the draft beyond it, by entry
  #arrived = null; // the server just added

  // `$` finds an element by id; `hooks.draft()`, `hooks.saved()` and `hooks.defaults()` are
  // the builder's, `hooks.restructure()` draws it again and checks it, `hooks.redraw()` draws it
  // again only.
  constructor($, hooks) {
    Object.assign(this, { $, hooks });
    $("add-server").addEventListener("click", () => this.#add(null));
    $("demo-server").addEventListener("click", () => this.#add(DEMO));
  }

  // A draft loaded: what the page knew of the last one's servers dropped.
  reset() {
    this.#state = new Map();
    this.#arrived = null;
  }

  // A save sent `draft`'s tokens: none kept in it, the tools found kept.
  sent(draft) {
    for (const server of draft?.mcp_servers ?? []) delete server.token;
    for (const state of this.#state.values()) state.replacing = false;
  }

  // Add a server off at the most servers, or while `locked`; the demo's under `env` dev alone.
  buttons(draft, locked, defaults) {
    const full = (draft?.mcp_servers?.length ?? 0) >= (defaults?.limits?.mcp_servers ?? 3);
    for (const id of ["add-server", "demo-server"]) this.$(id).disabled = locked || full || draft === null;
    this.$("demo-server").hidden = typeof defaults?.demo_mcp !== "string";
  }

  // Each server of `draft` as its editor, through the builder's `ui` (tools.js' notes, and
  // `toggle(control, action)`: its change acted on, then the builder drawn again).
  editors(draft, ui) {
    return (draft.mcp_servers ?? []).map((server, j) => this.#editor(draft, server, j, ui));
  }

  #of(server) {
    if (!this.#state.has(server)) {
      this.#state.set(server, { found: null, more: false, problem: null, finding: false,
        spare: new Map(), marks: new Map(), touched: new Set(), showOff: false, replacing: false });
    }
    return this.#state.get(server);
  }

  #add(demo) {
    const draft = this.hooks.draft();
    const keys = new Set((draft.mcp_servers ?? []).map((s) => s.key));
    let key = demo && !keys.has(demo.key) ? demo.key : "";
    for (let n = 1; key === ""; n += 1) if (!keys.has(`server${n}`)) key = `server${n}`;
    const server = { key, label: demo?.label ?? "", address: demo ? this.hooks.defaults()?.demo_mcp ?? "" : "" };
    draft.mcp_servers = [...(draft.mcp_servers ?? []), server];
    this.#arrived = server;
    this.hooks.restructure();
  }

  #remove(draft, server) {
    draft.tools = draft.tools.filter((tool) => !(tool.kind === "mcp" && tool.server === server.key));
    draft.mcp_servers = draft.mcp_servers.filter((each) => each !== server);
    if (draft.mcp_servers.length === 0) delete draft.mcp_servers; // as a definition with none
    this.hooks.restructure();
  }

  #rekey(draft, server, key) {
    for (const tool of draft.tools) if (tool.kind === "mcp" && tool.server === server.key) tool.server = key;
    server.key = key;
  }

  // Whether the saved agent holds a token for `server`, at its address.
  #held(server) {
    const saved = this.hooks.saved();
    const before = saved?.definition?.mcp_servers?.find((each) => each.key === server.key);
    return Boolean(saved?.has_token?.[server.key]) && before?.address === server.address;
  }

  #editor(draft, server, j, ui) {
    const at = `mcp_servers[${j}]`;
    const id = (part) => `server-${j}-${part}`;
    const state = this.#of(server);
    const text = (part, value) => el("input", { type: "text", id: id(part), dir: "auto", autocomplete: "off", spellcheck: "false", value });
    const key = text("key", server.key);
    ui.watch(key, () => this.#rekey(draft, server, key.value));
    const label = text("label", server.label);
    ui.watch(label, () => (server.label = label.value));
    const address = text("address", server.address);
    ui.watch(address, () => {
      server.address = address.value;
      state.problem = null;
    });
    const held = this.#held(server); // a key or an address changed may leave the saved token
    for (const control of [key, address]) {
      control.addEventListener("change", () => this.#held(server) !== held && this.hooks.redraw());
    }
    const heading = el("legend", { id: id("heading"), tabindex: "-1", text: fill(WORDS.serverHeading, { n: j + 1 }) });
    if (this.#arrived === server) {
      this.#arrived = null;
      setTimeout(() => heading.focus(), 0); // once it is in the page
    }
    const find = ui.button(id("find"), WORDS.findTools, () => this.#find(draft, server), state.finding);
    const limits = ui.limits;
    return el("li", { className: "server", id: id("editor") }, el("fieldset", { className: "unit" },
      heading,
      ui.field(`${at}.key`, WORDS.serverKey, key, small(fill(WORDS.serverKeyLimit, { most: limits.server_key_characters }))),
      ui.field(`${at}.label`, WORDS.serverLabel, label, small(fill(WORDS.serverLabelLimit, { most: limits.label_characters }))),
      ui.field(`${at}.address`, WORDS.serverAddress, address, small(WORDS.addressNote), problemOf(state, "address", id)),
      this.#token(server, state, ui, id, at),
      el("p", { className: "actions" }, find),
      el("p", { className: "note", id: id("found-note"), role: "status", text: foundNote(state) }),
      ...serverTools(draft, server, state, ui, id, () => this.hooks.redraw()),
      ui.note(at, id("problem")),
      el("p", {}, ui.button(id("remove"), WORDS.removeServer, () => this.#remove(draft, server)))));
  }

  // The token's field: a password field, or "A token is saved" with Replace and Clear.
  #token(server, state, ui, id, at) {
    const held = this.#held(server);
    const who = small(WORDS.tokenWho);
    if (held && !state.replacing && !server.token?.set) {
      const clearing = server.token?.clear === true;
      const buttons = clearing
        ? [ui.button(id("keep"), WORDS.tokenKeep, () => this.#keep(server, state))]
        : [ui.button(id("replace"), WORDS.tokenReplace, () => {
          state.replacing = true;
          this.hooks.redraw();
        }), ui.button(id("clear"), WORDS.tokenClear, () => {
          server.token = { clear: true };
          this.hooks.restructure();
        })];
      return el("div", { className: "field" },
        el("p", { id: id("token-saved"), text: clearing ? WORDS.tokenClearing : WORDS.tokenSaved }),
        el("p", { className: "actions" }, ...buttons), who, problemOf(state, "token", id),
        ui.note(`${at}.token`, id("token-problem")));
    }
    const input = el("input", { type: "password", id: id("token"), dir: "auto", autocomplete: "off", spellcheck: "false", value: server.token?.set ?? "" });
    ui.watch(input, () => {
      if (input.value === "") delete server.token;
      else server.token = { set: input.value };
      state.problem = null;
    });
    const keep = held ? [el("p", {}, ui.button(id("keep"), WORDS.tokenKeep, () => this.#keep(server, state)))] : [];
    return ui.field(`${at}.token`, WORDS.serverToken, input, small(WORDS.tokenNote), who, ...keep,
      problemOf(state, "token", id));
  }

  #keep(server, state) {
    delete server.token;
    state.replacing = false;
    this.hooks.restructure();
  }

  // The server's tools asked for, with the token typed, or else the saved one, which the
  // server uses only at the address it was saved for.
  async #find(draft, server) {
    const state = this.#of(server);
    const saved = this.hooks.saved();
    const most = this.hooks.defaults()?.limits?.tools ?? 8;
    const taken = draft.tools.filter((tool) => !(tool.kind === "mcp" && tool.server === server.key))
      .map((tool) => tool.name).filter((name) => name && name.length <= 128).slice(0, most);
    const body = { address: server.address, taken };
    if (server.token) body.token = server.token;
    else if (saved?.definition) Object.assign(body, { agent: saved.id, server: server.key });
    state.finding = true;
    state.problem = null;
    this.hooks.redraw();
    try {
      const answer = await request("api/mcp/tools", { method: "POST", body });
      state.found = answer?.tools ?? [];
      state.more = answer?.more === true;
    } catch (error) {
      const problem = problemsOf(error)[0];
      const field = ["address", "token"].includes(problem?.path) ? problem.path : null;
      state.problem = { field, message: problem?.message ?? said(error) };
    } finally {
      state.finding = false;
    }
    if (this.#state.get(server) === state) this.hooks.redraw();
  }
}

function foundNote(state) {
  if (state.finding) return WORDS.finding;
  if (state.problem && state.problem.field === null) return state.problem.message;
  if (state.found?.length === 0) return WORDS.foundNone;
  return state.more ? fill(WORDS.foundMore, { most: state.found.length }) : "";
}

// Discovery's refusal at `field` (the address or the token), beside the check's own problems.
function problemOf(state, field, id) {
  const said = state.problem?.field === field ? state.problem.message : "";
  return el("small", { className: "fault", id: id(`${field}-found`), role: "alert", text: said, hidden: said === "" });
}

function small(text) {
  return el("small", { text });
}
