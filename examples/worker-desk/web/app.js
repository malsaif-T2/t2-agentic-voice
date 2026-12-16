// The page's wiring (index.html): one call on the library's reference client, one text box, and
// the server's state asked twice a second (`api/state`) for the job beside them.
//
// The box says where its words go. During a call they go to the server, which hands them to the
// call, so spoken and typed words are one conversation; with no call they go straight to the job.
// Each carries the number of the question that was on the page as they were begun, so a late
// answer is never taken for the next question's. The buttons reach the job directly.

import { showJob, showOrders } from "./job.js";
import { Lines } from "./lines.js";
import { TEXTS } from "./texts.js";

const ASK_MS = 500;
const WAYS = ["caller", "talker", "both"];
const $ = (id) => document.getElementById(id);

let language = "en";
let state = null; // the server's, as last read
let call = null;
let starting = false;
let speaking = ""; // the call's own state
let begun = null; // { question }, from the first letter in the box until it is sent
const t = () => TEXTS[language];
const lines = new Lines($("lines"), $("empty"), () => t().typed);

async function post(path, body) {
  $("message").textContent = "";
  try {
    const response = await fetch(`api/${path}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    if (response.ok) return true;
    const refusal = await response.json().catch(() => ({}));
    $("message").textContent = t().failed + (typeof refusal.detail === "string" ? refusal.detail : response.status);
  } catch {
    $("message").textContent = t().failed + "network";
  }
  return false;
}

const press = async (what, number = 0, text = "") => {
  await post("press", { what, number, text });
  await read();
};

function show() {
  const text = t();
  const live = call !== null;
  $("call").textContent = starting ? text.starting : live ? text.end : state?.changing ? text.changing : text.start;
  $("call").disabled = starting || (state?.changing ?? true);
  $("call").classList.toggle("ending", live);
  $("quiet").hidden = !live;
  $("state").textContent = live ? (text.states[speaking] ?? "") : "";
  $("state").dataset.state = live ? speaking : "";
  if (!state) return;
  $("goes").textContent = text.goes[live ? "call" : state.typed_to];
  for (const way of WAYS) {
    $(`words-${way}`).setAttribute("aria-pressed", String(way === state.words));
    $(`words-${way}`).disabled = live || starting || state.changing;
  }
  $("way").textContent = text.way[state.words];
  $("reset").disabled = live || starting;
  showJob(state, text, language, press);
  showOrders(state.orders, text, language);
}

async function read() {
  try {
    const response = await fetch("api/state", { cache: "no-store" });
    if (!response.ok) return;
    const first = state === null;
    state = await response.json();
    if (first) lines.seed(state.lines);
  } catch {
    return; // the server is away: asked again at the next turn
  }
  show();
}

function speak(chosen) {
  language = chosen;
  document.documentElement.lang = chosen;
  document.documentElement.dir = chosen === "ar" ? "rtl" : "ltr";
  for (const element of document.querySelectorAll("[data-text]")) {
    element.textContent = t()[element.getAttribute("data-text")];
  }
  $("in-ar").setAttribute("aria-pressed", String(chosen === "ar"));
  $("in-en").setAttribute("aria-pressed", String(chosen === "en"));
  show();
}

async function start() {
  starting = true;
  $("message").textContent = "";
  lines.call();
  show();
  try {
    const { VoiceClient } = await import("./voice/client/1/t2v-client.js");
    call = await VoiceClient.start({
      base: "voice",
      language: language === "ar" ? "ar-SA" : "en",
      getToken: async () => "this-machine", // DevIdentity's: the server takes this machine alone
      on: {
        caption: (caption) => lines.caption(caption),
        state: (now) => {
          speaking = now.state;
          show();
        },
        notice: (notice) => { $("message").textContent = notice.text; },
        ended: () => {
          call = null;
          speaking = "";
          show();
        },
      },
    });
    if (call.closed) call = null;
  } catch (error) {
    call = null;
    $("message").textContent = t().failed + (error?.notice ?? error?.message ?? "");
  }
  starting = false;
  show();
}

// The box's first letter: which question is on the page now.
function began() {
  if (!$("text").value.trim()) begun = null;
  else begun ??= { question: state?.job?.open?.kind === "question" ? state.job.open.number : null };
}

async function send() {
  const text = $("text").value.trim();
  if (!text) return;
  began();
  const { question } = begun;
  $("text").value = "";
  begun = null;
  lines.typed(text, call !== null);
  if (!(await post("say", { text, question }))) $("text").value = text;
  await read();
}

$("call").addEventListener("click", () => (call ? call.hangup() : start()));
$("quiet").addEventListener("click", () => call?.stop());
$("send").addEventListener("click", send);
for (const event of ["input", "change"]) $("text").addEventListener(event, began);
$("text").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  send();
});
for (const what of ["pause", "resume", "stop"]) $(what).addEventListener("click", () => press(what));
$("drop-next").addEventListener("click", () => press("drop_next"));
for (const way of WAYS) {
  $(`words-${way}`).addEventListener("click", async () => {
    if (way === state?.words) return;
    state = { ...state, words: way, changing: true };
    show();
    await post("words", { words: way });
    await read();
  });
}
$("reset").addEventListener("click", async () => {
  if (await post("reset", {})) lines.seed([]);
  await read();
});
$("in-ar").addEventListener("click", () => speak("ar"));
$("in-en").addEventListener("click", () => speak("en"));

speak(language);
await read();
setInterval(read, ASK_MS);
