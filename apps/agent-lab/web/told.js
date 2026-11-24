// What the builder shows of a draft's check (for builder.js): the counts (the instructions'
// characters and about how many tokens they make, the tools and their descriptions' and
// schemas' characters, each against its limit) and "What the model is told", the check route's
// `told` in each of the agent's languages, picked with the language select, its pick kept. Every
// text is set as text.

import { el } from "./form.js";
import { LANGUAGES, WORDS, fill } from "./texts.js";

// The check's `counts` against `limits` (`GET api/defaults`), through `$`.
export function showCounts($, counts, limits) {
  $("instructions-count").textContent = fill(WORDS.instructionsCount, {
    characters: number(counts.instructions_characters),
    most: number(limits.instructions_characters),
    tokens: number(counts.instructions_tokens),
  });
  const tally = { tools: counts.tools, most: limits.tools, characters: number(counts.tool_characters), limit: number(limits.tool_characters) };
  $("tools-count").textContent = fill(WORDS.toolsCount, tally);
  $("told-tools").textContent = fill(WORDS.toldTools, tally);
}

// The check's `told` (null while the draft has problems), through `$`.
export function showTold($, told) {
  const select = $("told-language");
  const tags = told ? Object.keys(told) : [];
  const kept = select.value;
  select.replaceChildren(...tags.map((tag) => el("option", { value: tag, text: LANGUAGES[tag] ?? tag })));
  select.value = tags.includes(kept) ? kept : tags[0] ?? "";
  $("told-language-field").hidden = tags.length === 0;
  $("told-text").textContent = told ? told[select.value] ?? "" : WORDS.toldNone;
}

function number(value) {
  return Number(value ?? 0).toLocaleString("en");
}
