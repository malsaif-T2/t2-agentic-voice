// The builder's tools (for builder.js), rebuilt from the friend's tools panel
// (web/src/features/builder/ToolsPanel.tsx and tools.ts): each mock tool of the draft as its
// editor, its name (the one the model sees), its description, its parameters (a name, a type,
// whether the model must give it, and a description each), the reply the tool answers (JSON, or a
// text in which `{name}` is filled from that argument) and its delay; each field with its limit
// (`GET api/defaults`), its problems beside it (each field registered by its path, as the check
// route names it: `tools[1].parameters[0].name`), and the tool's hints, which never block a save,
// beside the tool. An MCP tool of the draft is drawn with its server (servers.js), so a mock tool
// is numbered among the mock tools alone, its path still its place among all of them. Every text
// is set as text; a tool or a parameter added or removed redraws the list (`ui.restructure`).

import { el } from "./form.js";
import { WORDS, fill } from "./texts.js";

const TYPES = ["string", "number", "integer", "boolean"];

// A new mock tool, as the draft holds one.
export function blankTool() {
  return { kind: "mock", name: "", description: "", parameters: [], reply: "", delay_s: 0 };
}

function blankParameter() {
  return { name: "", type: "string", required: true, description: "" };
}

// Each mock tool of `tools` as its editor, through `ui`: `field(path, label, control, ...notes)` a
// labelled field registered at `path`, `note(path, id)` a problems line registered at `path`,
// `watch(control, read)` its edits read into the draft, `button(id, text, action, off)`,
// `restructure()`, `hints` (each tool's hints list by its path) and `limits`.
export function toolEditors(tools, ui) {
  const mocks = tools.map((tool, index) => [tool, index]).filter(([tool]) => tool.kind !== "mcp");
  return mocks.map(([tool, index], n) => editor(tools, tool, index, n, ui));
}

function editor(tools, tool, index, n, ui) {
  const at = `tools[${index}]`;
  const id = (part) => `tool-${index}-${part}`;
  const limits = ui.limits;
  const name = el("input", { type: "text", id: id("name"), autocomplete: "off", spellcheck: "false", dir: "auto", value: tool.name });
  ui.watch(name, () => (tool.name = name.value));
  const description = el("textarea", { id: id("description"), rows: 3, dir: "auto", value: tool.description });
  ui.watch(description, () => (tool.description = description.value));
  const reply = el("textarea", { id: id("reply"), rows: 4, dir: "auto", value: tool.reply });
  ui.watch(reply, () => (tool.reply = reply.value));
  const delay = el("input", { type: "number", id: id("delay"), min: 0, max: limits.delay_s, step: 0.5, value: tool.delay_s });
  ui.watch(delay, () => (tool.delay_s = delay.value === "" ? 0 : Number(delay.value)));
  const hints = el("ul", { className: "hints", id: id("hints") });
  ui.hints.set(at, hints);
  const parameters = tool.parameters.map((parameter, j) => parameterRow(tool, parameter, j, `${at}.parameters[${j}]`, id, ui));
  const most = limits.parameters;
  const addParameter = ui.button(id("add-parameter"), WORDS.addParameter, () => {
    tool.parameters.push(blankParameter());
    ui.restructure();
  }, tool.parameters.length >= most);
  const remove = ui.button(id("remove"), WORDS.removeTool, () => {
    tools.splice(index, 1);
    ui.restructure();
  });
  return el("li", { className: "tool", id: id("editor") }, el("fieldset", { className: "unit" },
    el("legend", { text: fill(WORDS.toolHeading, { n: n + 1 }) }),
    ui.field(`${at}.name`, WORDS.toolName, name, small(WORDS.toolNameLimit)),
    ui.field(`${at}.description`, WORDS.toolDescription, description,
      small(fill(WORDS.upTo, { most: count(limits.tool_description_characters) }))),
    el("fieldset", { className: "field" },
      el("legend", { text: WORDS.parameters }),
      el("ol", { className: "parameters", id: id("parameters") }, ...parameters),
      el("p", {}, addParameter),
      small(fill(WORDS.parametersLimit, { most })),
      ui.note(`${at}.parameters`, id("parameters-problem"))),
    ui.field(`${at}.reply`, WORDS.toolReply, reply,
      small(fill(WORDS.toolReplyLimit, { most: count(limits.reply_characters) }))),
    ui.field(`${at}.delay_s`, WORDS.toolDelay, delay, small(fill(WORDS.toolDelayLimit, { most: limits.delay_s }))),
    hints,
    ui.note(at, id("problem")),
    el("p", {}, remove)));
}

function parameterRow(tool, parameter, j, at, id, ui) {
  const part = (name) => id(`parameter-${j}-${name}`);
  const name = el("input", { type: "text", id: part("name"), autocomplete: "off", spellcheck: "false", dir: "auto", value: parameter.name });
  ui.watch(name, () => (parameter.name = name.value));
  const type = el("select", { id: part("type"), value: parameter.type },
    ...TYPES.map((each) => el("option", { value: each, text: WORDS.types[each] })));
  ui.watch(type, () => (parameter.type = type.value));
  const required = el("input", { type: "checkbox", id: part("required"), checked: parameter.required });
  ui.watch(required, () => (parameter.required = required.checked));
  const description = el("input", { type: "text", id: part("description"), dir: "auto", autocomplete: "off", value: parameter.description });
  ui.watch(description, () => (parameter.description = description.value));
  const remove = ui.button(part("remove"), WORDS.removeParameter, () => {
    tool.parameters.splice(j, 1);
    ui.restructure();
  });
  return el("li", { className: "parameter" },
    ui.field(`${at}.name`, WORDS.parameterName, name),
    ui.field(`${at}.type`, WORDS.parameterType, type),
    el("p", { className: "field" }, el("label", { className: "box" }, required, ` ${WORDS.parameterRequired}`),
      ui.note(`${at}.required`, part("required-problem"))),
    ui.field(`${at}.description`, WORDS.parameterDescription, description),
    ui.note(at, part("problem")),
    el("p", {}, remove));
}

function small(text) {
  return el("small", { text });
}

function count(number) {
  return Number(number).toLocaleString("en");
}
