// A built-in agent in the builder (for builder.js; D-146): its read-only view (`GET
// api/agents/{id}` of it: its title, languages, greetings, its tools' names and descriptions and
// the model offer its calls use) shown as text in the form's place, never as a field, so nothing
// of it is edited, checked, saved, exported or copied. The call reads it as a saved agent with no
// unsaved change (`draftOf`): its title and languages, the voice kept for it (`view.voice`, null
// for the server's own), no tool or server the page could change. Its voice alone is picked, in
// Options as a saved agent's, and kept on the server at once (`keepVoice`), since it has no Save. The builder shows one of its three panels at a time
// (`panel`): the empty note, the form, or this view. Every text is set as text.

import { el, request, said } from "./form.js";
import { LANGUAGES, WORDS, fill } from "./texts.js";

const PANELS = ["builder-empty", "form", "built-in"];

// The builder's panel of `id` shown, the other two hidden; `$` finds an element by id.
export function panel($, id) {
  for (const each of PANELS) $(each).hidden = each !== id;
}

// What the call reads of a built-in agent's `view`, as the draft of a saved agent.
export function draftOf(view) {
  const languages = Array.isArray(view.languages) ? [...view.languages] : [];
  const greetings = view.greetings && typeof view.greetings === "object" ? { ...view.greetings } : {};
  const voice = typeof view.voice === "string" && view.voice !== "" ? view.voice : null;
  return { title: view.title ?? view.id, languages, greetings, voice, tools: [], mcp_servers: [] };
}

// The saved agent the builder keeps for `view`, its draft `draft` (`draftOf`'s).
export function savedOf(view, draft) {
  const model = typeof view.model === "string" ? view.model : null;
  return { id: view.id, revision: view.revision, state: "saved", builtIn: true, model, has_token: {}, definition: structuredClone(draft) };
}

// The view drawn as text in its panel, the model by `name` (an offer's name on the page).
export function showBuiltIn($, view, name) {
  const draft = draftOf(view);
  const pairs = [[WORDS.builtInTitle, draft.title]];
  pairs.push([WORDS.builtInLanguages, draft.languages.map((tag) => LANGUAGES[tag] ?? tag).join(", ")]);
  for (const tag of draft.languages) {
    pairs.push([fill(WORDS.greetingIn, { language: LANGUAGES[tag] ?? tag }), draft.greetings[tag] ?? ""]);
  }
  const tools = (Array.isArray(view.tools) ? view.tools : []).filter((tool) => tool && typeof tool.name === "string");
  const rows = pairs.flatMap(([term, said]) => [el("dt", { text: term }), el("dd", { dir: "auto", text: said })]);
  rows.push(el("dt", { text: WORDS.builtInTools }));
  for (const tool of tools) {
    rows.push(el("dd", {}, el("code", { text: tool.name }), el("span", { dir: "auto", text: ` ${tool.description ?? ""}` })));
  }
  if (typeof view.model === "string") rows.push(el("dt", { text: WORDS.builtInModel }), el("dd", { text: name(view.model) }));
  $("built-in-view").replaceChildren(...rows);
  panel($, "built-in");
}

// The built-in agent's voice, just picked in `builder`'s draft, kept on the server (`PUT
// api/agents/{id}/voice`): the saved agent takes it at once, so the call sends it and nothing is
// left unsaved; a refusal puts the pick back and says why under the select.
export async function keepVoice(builder) {
  const { saved, draft, $ } = builder;
  const voice = draft.voice ?? null;
  const was = saved.definition.voice ?? null;
  if (voice === was) return;
  saved.definition.voice = voice;
  voiceProblem($, "");
  builder.hooks.changed();
  try {
    await request(`api/agents/${encodeURIComponent(saved.id)}/voice`, { method: "PUT", body: { voice } });
  } catch (error) {
    if (builder.saved !== saved || (saved.definition.voice ?? null) !== voice) return; // picked again since
    saved.definition.voice = was;
    draft.voice = was;
    builder.choices.showVoice(draft);
    voiceProblem($, said(error));
    builder.hooks.changed();
    $("voice").dispatchEvent(new Event("change")); // the call prepares the voice put back
  }
}

// `text` said under the voice's select, hidden when empty.
export function voiceProblem($, text) {
  $("voice-problem").textContent = text;
  $("voice-problem").hidden = text === "";
}
