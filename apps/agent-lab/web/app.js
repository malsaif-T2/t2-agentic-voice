// Agent Lab's page (index.html; D-142), on its own routes (`api/...`), the token route (`token`)
// and the library's router (`voice/...`), every URL relative, so it serves under a sub-path
// behind a proxy too: the saved agents (agents.js), the builder of the agent in hand (builder.js),
// the call (call.js, its menus choices.js) and the Documents area (documents.js), wired here: the
// builder's Documents section reads the area's groups and is drawn again when they change, and
// the groups are read again after a save or a delete, so each says how many saved agents tick it. A save goes through `save`, since the
// list, the builder and the call each follow it: the draft is posted when new, or put with the
// revision it edited (`PUT api/agents/{id}?revision=N`), so a save over someone else's is
// refused (409), said, and the agent reloaded with their changes; one deleted meanwhile (404)
// leaves the draft to be saved as a new agent. After a call the agent is read again: a newer
// revision is loaded when the draft is unchanged, and the draft kept when it is not, so its save
// meets the 409. A save sends each MCP server's token change once: after it the draft holds no
// token, and the builder shows which servers hold one (`has_token`, beside a saved agent's
// definition; servers.js' `heldAfter` after a save). A built-in agent (D-146) opens read only
// (builder.js' `builtIn`), Think on the model offer its calls use while it is in hand (choices.js'
// `ownModel`). Nothing is kept in storage, a cookie or the address.

import { Agents } from "./agents.js";
import { Builder } from "./builder.js";
import { CallPanel } from "./call.js";
import { Choices } from "./choices.js";
import { Documents } from "./documents.js";
import { blankDraft, edited, problemsOf, request, said } from "./form.js";
import { heldAfter, withoutTokens } from "./servers.js";
import { WORDS, fill } from "./texts.js";

const $ = (id) => document.getElementById(id);
const choices = new Choices($, () => WORDS);
const builder = new Builder($, choices, { changed, save, documents: () => documents });
const documents = new Documents($, { defaults: () => builder.defaults, changed: () => builder.groups.draw() });
const agents = new Agents($, { current: () => builder.saved, open, fill: draft, deleted });
const call = new CallPanel($, choices, builder, { lock, ended, save });

// What reads the builder drawn again: the call, its talk page's button among it.
function changed() {
  call.render();
}

// The saved agent of `id` in the builder, `note` said under Save.
async function open(id, note = "") {
  try {
    const detail = await request(`api/agents/${encodeURIComponent(id)}`);
    if (detail.built_in === true) builder.builtIn(detail);
    else if (detail.definition === null) builder.unavailable(detail);
    else builder.load(detail.definition, savedOf(detail), note);
  } catch (error) {
    $("agents-note").textContent = said(error);
  }
  choices.ownModel(builder.saved?.model ?? null);
  agents.render();
  call.prepare();
}

// An unsaved draft of `definition` (null: a blank one) in the builder.
function draft(definition) {
  builder.load(definition ?? blankDraft(builder.defaults));
  choices.ownModel(null);
  agents.render();
  call.prepare();
}

// The draft saved (Save, and Save and talk): the saved agent, or null when refused, its refusal
// said, at its fields when it names them.
async function save() {
  if (builder.saving || builder.draft === null || builder.state() === "problems" || !builder.dirty()) return null;
  const editing = builder.saved?.definition ? builder.saved : null;
  const sent = structuredClone(builder.draft);
  builder.saving = true;
  builder.note(WORDS.saving);
  try {
    const path = editing ? `api/agents/${encodeURIComponent(editing.id)}?revision=${editing.revision}` : "api/agents";
    const summary = await request(path, { method: editing ? "PUT" : "POST", body: sent });
    const has_token = heldAfter(sent, editing);
    builder.saved = { id: summary.id, revision: summary.revision, state: summary.state, has_token, definition: withoutTokens(sent) };
    builder.untoken();
    const fields = summary.problems.map((p) => p.path || WORDS.wholeAgent).join(", ");
    builder.note(summary.state === "saved" ? WORDS.saved : fill(WORDS.savedNeedsFix, { fields }));
    agents.load();
    documents.load();
    call.prepare();
    return builder.saved;
  } catch (error) {
    builder.note(said(error));
    if (edited(error) && editing) await open(editing.id, said(error));
    else if (error?.code === "not_found" && editing) {
      builder.saved = null;
      builder.note(`${said(error)} ${WORDS.saveAsNew}`);
      agents.load();
      call.prepare();
    } else if (problemsOf(error).length > 0) builder.refused(problemsOf(error));
    return null;
  } finally {
    builder.saving = false;
  }
}

// A saved agent's detail as the builder keeps it, beside its definition.
function savedOf(detail) {
  return { id: detail.id, revision: detail.revision, state: detail.state, has_token: detail.has_token ?? {} };
}

function deleted(id) {
  documents.load();
  if (builder.saved?.id !== id) return;
  builder.unavailable(null);
  choices.ownModel(null);
  call.prepare();
}

// The builder and the list off during a call (`on`), the menus being the call's own.
function lock(on) {
  builder.able(!on);
  agents.able(!on);
}

// After a call: the agent read again (the module's notes), and the list.
async function ended() {
  const saved = builder.saved;
  if (saved?.definition) {
    try {
      const detail = await request(`api/agents/${encodeURIComponent(saved.id)}`);
      if (detail.revision !== saved.revision && detail.definition && !builder.dirty()) {
        builder.load(detail.definition, savedOf(detail), WORDS.newerLoaded);
        call.prepare();
      }
    } catch {
      // the draft stays as it is: a save says what changed
    }
  }
  agents.load();
}

async function boot() {
  call.render();
  const defaults = request("api/defaults").then((answer) => {
    builder.defaults = answer;
    choices.noted(answer?.voice_notes);
  }, () => null);
  await Promise.all([defaults.then(() => documents.load()), agents.load(), agents.loadExamples(), choices.load()]);
  choices.showVoice(builder.draft);
  call.prepare(); // an agent opened before the menu came is prepared on its voice now
}

boot();
