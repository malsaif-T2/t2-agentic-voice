// The call's speech-to-text, model and voice on Agent Lab's page (for call.js and builder.js),
// copied from the flight page's choices.js (apps/flight-voice-agent/web/choices.js) with the
// agent added (D-141), read from the server's own menu (`GET voice/choices`, the library's call
// choices, D-140, which list only what the server holds a key for) and sent with each call (the
// client's `choice`, by the offers' ids, between its join and its offer). Hear and Think are two
// selects folded under Options, each starting on the server's own (marked "(default)"; "Server's
// own" first where no offer is), so a group is sent only when it is not the server's own. The
// voice is the agent's own, its select the third under Options (`showVoice`, shown with an agent
// in hand alone) and its pick the draft's, saved with the agent (builder.js), never a group: every
// call of the agent speaks it, sent when the menu offers it and it is not the server's own
// (`voiceFor`). A built-in agent's own model offer (D-146) is Think's pick while it is in hand
// (`ownModel`), Think back on the server's own after it, so a call of it sends it unless another
// is picked (`modelFor`). Options' summary names the three picks in short words and follows
// them. The agent, the saved one in the builder, is always sent. A server that offers no choice (the
// route's 404, or anything but the menu) leaves Options hidden, and no group is ever sent. Each
// voice shows its note beside its name, about how soon it starts speaking (Agent Lab's own,
// `voice_notes` in `GET api/defaults`; never sent with a choice). The choice lives in the selects
// and the agent alone, never in storage, a cookie or the address; every label is set with
// textContent. `menuOf` and `voiceFor` read a menu for any page that calls a saved agent,
// whatever selects it shows.

import { fill } from "./texts.js";

// The menu's three lists: each one's name in the server's menu, and its default's key.
const LISTS = [
  { list: "stt", key: "stt" },
  { list: "models", key: "model" },
  { list: "voices", key: "voice" },
];
// The groups the selects show (Hear and Think): the menu's key, the select's id. The voice is
// not one: a call sends the agent's saved voice, never the select's.
const GROUPS = [
  { key: "stt", id: "choice-stt" },
  { key: "model", id: "choice-model" },
];

// The offers of a menu's list that name an id, as text.
function offers(list) {
  return (Array.isArray(list) ? list : []).filter(
    (offer) => offer && typeof offer === "object" && typeof offer.id === "string" && offer.id !== "",
  );
}

// The server's menu (`GET voice/choices`' body) as the page reads it: {stt, model, voice}, each
// its offers, and `default`, each list's default id when it offers that id, else null; null for
// anything but a menu.
export function menuOf(body) {
  if (!body || typeof body !== "object") return null;
  const given = body.default && typeof body.default === "object" ? body.default : {};
  const menu = { default: {} };
  for (const { list, key } of LISTS) {
    menu[key] = offers(body[list]);
    menu.default[key] = menu[key].some((offer) => offer.id === given[key]) ? given[key] : null;
  }
  return menu;
}

// The voice a call sends for `voice` (an id, or null): the id when `menu` offers it and it is not
// the menu's default voice, else null, the server's own.
export function voiceFor(menu, voice) {
  if (!menu) return null;
  const offered = menu.voice.some((offer) => offer.id === voice);
  return offered && voice !== menu.default.voice ? voice : null;
}

// The model a call sends for `model` (an offer's id, a built-in agent's own, or null): the id when
// `menu` offers it and it is not the menu's default model, else null, the server's own.
export function modelFor(menu, model) {
  if (!menu) return null;
  const offered = menu.model.some((offer) => offer.id === model);
  return offered && model !== menu.default.model ? model : null;
}

export class Choices {
  #menu = null;
  #notes = {}; // each voice's note, by its offer's id
  #own = null; // the agent in hand's own model offer (a built-in agent's), or null

  // `$` finds an element by id; `words` gives the page's texts.
  constructor($, words) {
    this.$ = $;
    this.words = words;
    for (const id of [...GROUPS.map((group) => group.id), "voice"]) {
      $(id).addEventListener("change", () => this.#summary());
    }
  }

  // The server's menu, or none when it offers no choice (the module's comment).
  async load() {
    let menu = null;
    try {
      const response = await fetch("voice/choices", { cache: "no-store" });
      menu = menuOf(response.ok ? await response.json() : null);
    } catch {
      menu = null;
    }
    this.#menu = menu;
    this.render();
    this.#follow(null);
  }

  // The agent in hand's own model (`model`: a built-in agent's offer, or null), which Think
  // follows (the module's comment).
  ownModel(model) {
    const was = this.#own;
    this.#own = model ?? null;
    if (was !== this.#own) this.#follow(was);
  }

  // Think on the agent's own model when the menu offers it, else back on the server's own when
  // the agent before (`was`) had one of its own.
  #follow(was) {
    if (this.#menu === null) return;
    const own = modelFor(this.#menu, this.#own);
    if (own !== null) this.$("choice-model").value = own;
    else if (was !== null) this.$("choice-model").value = this.#menu.default.model ?? "";
    this.#summary();
  }

  // The voices' notes from the defaults' `notes`, the menus drawn again once loaded.
  noted(notes) {
    const given = notes && typeof notes === "object" ? Object.entries(notes) : [];
    this.#notes = Object.fromEntries(given.filter(([, note]) => typeof note === "string" && note !== ""));
    if (this.#menu !== null) this.render();
  }

  // Each menu, its value kept, else the default.
  render() {
    const menu = this.#menu;
    const lists = [...GROUPS.map((group) => group.key), "voice"];
    const shown = menu !== null && lists.some((key) => menu[key].length > 0);
    this.$("choices").hidden = !shown;
    if (!shown) return;
    const words = this.words();
    for (const group of GROUPS) {
      const select = this.$(group.id);
      const listed = menu[group.key];
      const fallback = menu.default[group.key];
      this.$(`${group.id}-field`).hidden = listed.length === 0;
      const kept = select.value;
      const options = [];
      if (fallback === null) options.push(this.#option("", words.choiceServer));
      for (const offer of listed) {
        const name = offer.id === fallback ? `${this.name(offer.id)} ${words.choiceDefault}` : this.name(offer.id);
        options.push(this.#option(offer.id, name));
      }
      select.replaceChildren(...options);
      const values = options.map((option) => option.value);
      select.value = values.includes(kept) && kept !== "" ? kept : fallback ?? "";
    }
    this.#summary();
  }

  // The menus usable (`on`) or not, as while a call runs.
  able(on) {
    for (const group of GROUPS) this.$(group.id).disabled = !on;
  }

  // The agent's voice select, from the menu's voices, on the voice of `draft` (the agent in hand;
  // null: none, the select hidden), one the menu no longer offers listed as not offered here.
  showVoice(draft) {
    const offered = this.voices();
    const voice = draft?.voice ?? null;
    const ids = voice && !offered.includes(voice) ? [...offered, voice] : offered;
    const words = this.words();
    this.$("voice").replaceChildren(this.#option("", words.voiceNone), ...ids.map((id) => this.#option(id,
      offered.includes(id) ? this.label(id) : fill(words.voiceNotHere, { voice: this.name(id) }))));
    this.$("voice").value = voice ?? "";
    this.$("voice-field").hidden = draft === null || offered.length === 0;
    this.#summary();
  }

  // Options' summary: each shown menu's pick by its short name, the server's own's where none is
  // picked, and the voice a call of the agent in hand speaks.
  #summary() {
    const menu = this.#menu;
    if (menu === null) return;
    const picks = GROUPS.filter((group) => menu[group.key].length > 0).map((group) => {
      const value = this.$(group.id).value;
      return value === "" ? this.words().choiceServer : this.short(value);
    });
    if (!this.$("voice-field").hidden) picks.push(this.voiceName(this.$("voice").value || null, true));
    this.$("choices-summary").textContent = fill(this.words().options, { picks: picks.join(" · ") });
  }

  // An offer's name on the page: its own when texts.js knows it, else its id, as text.
  name(id) {
    const names = this.words().choiceNames ?? {};
    return Object.hasOwn(names, id) ? names[id] : id;
  }

  // An offer's short name (the summary's), else its name.
  short(id) {
    const names = this.words().shortNames ?? {};
    return Object.hasOwn(names, id) ? names[id] : this.name(id);
  }

  // A voice's name with its note beside it, as its menus show it.
  label(id) {
    return this.#noted(id, this.name(id));
  }

  #noted(id, name) {
    return Object.hasOwn(this.#notes, id) ? fill(this.words().voiceNoted, { voice: name, note: this.#notes[id] }) : name;
  }

  // The voices the menu offers, by id (none when it offers no choice).
  voices() {
    return this.#menu === null ? [] : this.#menu.voice.map((offer) => offer.id);
  }

  // The voice a call of an agent on `voice` (an id, or null) runs on: its offer's id, or null for
  // the server's own.
  voice(voice) {
    return voiceFor(this.#menu, voice);
  }

  // That voice by name (`short`: its short name), the server's own's when it runs on that.
  voiceName(voice, short = false) {
    const id = this.voice(voice) ?? this.#menu?.default.voice ?? null;
    return id === null ? this.words().choiceServer : short ? this.short(id) : this.name(id);
  }

  // The call's choice: the `agent`, its `voice` when sent (`voiceFor`), and each group whose
  // value is neither the server's own nor the default.
  picked(agent, voice) {
    const choice = { agent };
    for (const group of GROUPS) {
      const value = this.#changed(group.key);
      if (value !== null) choice[group.key] = value;
    }
    const spoken = this.voice(voice);
    if (spoken !== null) choice.voice = spoken;
    return choice;
  }

  // A group's value when it is offered and not its default, else null.
  #changed(key) {
    const menu = this.#menu;
    if (menu === null) return null;
    const group = GROUPS.find((each) => each.key === key);
    const value = this.$(group.id).value;
    const offered = menu[key].some((offer) => offer.id === value);
    return offered && value !== menu.default[key] ? value : null;
  }

  #option(value, label) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    return option;
  }
}
