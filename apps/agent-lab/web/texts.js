// Every text the scripts of Agent Lab's page set (index.html holds its own), in English, by the
// owner's answer of 2026-11-23: our own words. A text that holds a name or a number takes it
// through `fill` ("{name}"), never as markup: each is set with textContent. The call choices'
// names (`CHOICE_NAMES`, by the server's offer ids, copied from the flight page's texts.js for the
// offers both serve) are the providers' and models' own; an id the page does not know shows as
// itself. `REFUSALS` holds a sentence for each code of Agent Lab's one error shape
// (agent_lab/answers.py), so each refusal is told in its own words (form.js's `said`).

const CHOICE_NAMES = {
  whisper: "Whisper (Groq)",
  scribe: "ElevenLabs Scribe",
  "gpt-oss-120b": "gpt-oss-120b (Groq)",
  "gpt-5.5": "GPT-5.5 (OpenAI)",
  "gpt-6-luna": "GPT-6 Luna (OpenAI)",
  "gpt-5.4-mini": "GPT-5.4 mini (OpenAI)",
  orpheus: "Canopy Labs Orpheus (Groq)",
  "orpheus-f": "Canopy Labs Orpheus, Noura and Hannah (Groq)",
  "eleven-v4-turbo": "ElevenLabs v4 Turbo",
  "eleven-v4": "ElevenLabs v4",
  "telnyx-bayan": "Telnyx Bayan (Jasem)",
  "telnyx-bayan-f": "Telnyx Bayan (Reem)",
  "telnyx-bayan-msa": "Telnyx Bayan, formal Arabic (Amir)",
};

// Each language an agent may speak, by its tag: in full, and short for the list.
export const LANGUAGES = { "ar-SA": "Saudi Arabic (Najdi)", ar: "Formal Arabic (MSA)", en: "English" };
export const SHORT_LANGUAGES = { "ar-SA": "Saudi Arabic", ar: "Formal Arabic", en: "English" };

export const WORDS = {
  // The agents
  noAgents: "No saved agents yet: press New to make one.",
  listFailed: "The saved agents could not be read just now: {why}",
  pickAgent: "Pick a saved agent",
  noCopies: "No saved agent to copy yet.",
  oneTool: "1 tool",
  tools: "{n} tools",
  savedAt: "saved {time}",
  needsFix: "Needs a fix: {fields}",
  newerMark: "Saved by a newer Agent Lab",
  wholeAgent: "the whole agent",
  copyTitle: "{title} (copy)",
  cannotRead: "This agent cannot be read here: it needs a fix, or a newer Agent Lab saved it.",
  exported: "Saved to the file {file}.",
  duplicated: "Duplicated as a new agent: {title}.",
  imported: "Imported as a new agent: {title}.",
  importTooLarge: "That file is over 256 KB: an agent's file is smaller. Pick another.",
  importNotJson: "That file is not an agent's JSON file. Pick another.",
  deleteAsk: "Delete {title}? This cannot be undone; calls already running keep it to their end.",
  deleted: "{title} was deleted.",
  // The builder
  builderEmpty: "Press New to make an agent, or pick one from the list.",
  builderNewer: "A newer Agent Lab saved this agent, so it is kept as it is and cannot be edited here.",
  builderNeedsFix: "This agent's saved definition no longer reads (at {fields}), so it cannot be edited here: delete it, or import a file of it.",
  titleLimit: "Up to {most} characters, on one line.",
  greetingIn: "Greeting in {language}",
  greetingLimit: "Up to {most} characters, on one line: said as it is written.",
  instructionsCount: "{characters} of {most} characters, about {tokens} tokens.",
  toldNone: "Shown once the draft has no problems.",
  toldTools: "With {tools} of {most} tools, whose descriptions and schemas take {characters} of {limit} characters.",
  toolsCount: "{tools} of {most} tools; their descriptions and schemas take {characters} of {limit} characters.",
  voiceNone: "None: the server's own",
  voiceNotHere: "{voice} (not offered on this server)",
  notChecked: "The draft could not be checked just now. {why}",
  saving: "Saving…",
  saved: "Saved.",
  savedNeedsFix: "Saved, but it cannot be called until it is fixed at: {fields}.",
  saveAsNew: "Save makes it again as a new agent.",
  newerLoaded: "Someone saved this agent during the call: their version is loaded.",
  // The tools
  toolHeading: "Mock tool {n}",
  toolName: "Name the model sees",
  toolNameLimit: "Letters, digits, _ and -, starting with a letter or _; at most 64.",
  toolDescription: "What it does, as the model reads it",
  upTo: "Up to {most} characters.",
  parameters: "Parameters",
  parametersLimit: "Up to {most}.",
  addParameter: "Add a parameter",
  removeParameter: "Remove this parameter",
  parameterName: "Name",
  parameterType: "Type",
  parameterRequired: "The model must give it",
  parameterDescription: "What it takes",
  types: { string: "Text", number: "Number", integer: "Whole number", boolean: "Yes or no" },
  toolReply: "Its answer",
  toolReplyLimit: "Up to {most} characters: JSON, or a text in which {name} is filled from the argument of that name.",
  toolDelay: "Answers after (seconds)",
  toolDelayLimit: "0 to {most} s. A tool still running after 1.5 s has the agent say a short line first.",
  removeTool: "Remove this tool",
  // The call
  call: "Call",
  saveAndTalk: "Save and talk",
  callAgentNone: "No agent in the builder yet.",
  callAgent: "Calls {title}.",
  callAgentUnsaved: "Calls {title} once it is saved.",
  callNone: "Press New, or pick a saved agent, to call it.",
  callNewer: "A newer Agent Lab saved this agent: call it there.",
  callNeedsFix: "This agent needs a fix before it can be called.",
  callProblems: "Fix what is marked in the builder first.",
  callUnsaved: "Saves the agent, then calls it.",
  callSaving: "Saving the agent…",
  callStarting: "Starting the call…",
  callReady: "Ready.",
  callFailed: "The call could not start. Try again.",
  preparing: "Getting {voice} ready for this agent: the first time only, up to about a minute.",
  voiceGone: "This agent's voice, {voice}, is not offered on this server: the server's own is used.",
  lightNone: "Builder: no agent yet",
  lightUnavailable: "Builder: needs a fix",
  lightProblems: "Builder: fix what is marked",
  lightUnsaved: "Builder: not saved yet",
  lightSaved: "Builder: saved",
  voiceIdle: "Voice: waiting for a saved agent",
  voicePreparing: "Voice: getting {voice} ready",
  voiceReady: "Voice: {voice} ready",
  voiceRefused: "Voice: not ready",
  connecting: "Connecting…",
  states: { listening: "Listening", thinking: "Thinking", speaking: "Speaking", confirming: "Waiting for a yes" },
  ended: "The call has ended.",
  lost: "The connection was lost.",
  mute: "Mute",
  unmute: "Unmute",
  muted: "Muted",
  tokenFailed: "The call could not get a join token. Reload the page and try again.",
  you: "You",
  agent: "Agent",
  cutShort: "cut short",
  reference: "Reference: {reference}.",
  choiceDefault: "(default)",
  choiceServer: "Server's own",
  choiceNames: CHOICE_NAMES,
};

// A sentence for each code a refusal carries (the module's notes).
export const REFUSALS = {
  invalid_request: "Not done: fix each problem at its field, then try again.",
  not_found: "There is no such agent: someone may have deleted it.",
  edited_meanwhile: "Someone saved this agent since you opened it, so it is reloaded with their changes: make yours again, then save.",
  full: "Agent Lab holds as many agents as it can: delete one, then save again.",
  newer: "A newer Agent Lab saved this agent, so this one leaves it as it is.",
  needs_fix: "This agent needs a fix before it can be called: fix what is marked and save it.",
  too_large: "Not done: this agent is too large to send. Shorten its instructions or its tools.",
  unsupported_media_type: "Not done: the page sent it in a form the server does not take. Reload the page and try again.",
  not_started: "Agent Lab is still starting: try again in a moment.",
  voice_unavailable: "That voice could not get the agent ready just now: try again, or pick another voice.",
  internal_error: "Something went wrong on the server: try again.",
  network: "The server could not be reached: check that Agent Lab is running, then try again.",
  failed: "That did not work: try again.",
};

// `text` with each "{key}" replaced by `values[key]`, as text.
export function fill(text, values) {
  return String(text).replace(/\{(\w+)\}/g, (whole, key) => (key in values ? String(values[key]) : whole));
}
