// The test console's Noise panel (dev-console.html, plan 017), served as dev/console-noise.js:
// the browser's own steps on the microphone (noise suppression, auto gain and echo
// cancellation, each on unless turned off; voice isolation asked for; a high-pass filter) and
// the server's noise switches (core/settings/noise.py: the level gate and its two numbers, the
// cleaner, the strict detector, Nearfield, the room rules), remembered in this browser. The
// console's Start hands them to the client as `microphone` and `noiseChoice`, which goes as POST
// dev/noise before the offer, so a call runs with exactly the panel's switches, in place of
// the server's own. Once the microphone is open the panel shows what the browser applied beside
// what was asked (a browser may ignore a request), and each call this page starts keeps a
// one-line label of its switches, for the calls list and the call's summary. Every text is set
// with textContent.

const $ = (id) => document.getElementById(id);
// Where this browser remembers the panel, and the labels of the calls this page started (the
// newest MOST_LABELS).
// The key's version changes with the defaults, so a choice stored before starts from the new ones.
const NOISE_KEY = "t2v.dev-console.noise.2";
const LABELS_KEY = "t2v.dev-console.noise-calls";
const MOST_LABELS = 50;
// The panel's defaults: the browser's steps as the client asks them by default, and the
// server's switches as NoiseSettings' defaults: Nearfield on, the rest off, the level gate too.
const DEFAULTS = {
  microphone: { noiseSuppression: true, autoGainControl: true, echoCancellation: true, voiceIsolation: false, highPassHz: 0 },
  noise: { gate: false, gate_above_room_db: 5, gate_below_caller_db: 12, cleaner: "off", strict_detector: false, nearfield: true, room_rules: false },
};
const HIGH_PASS = [0, 80, 120, 150];
const CLEANERS = ["off", "detector", "all"];
// The gate's numbers: their control, their field and the server's bounds (NoiseSettings').
const NUMBERS = [
  ["noise-gate-room", "gate_above_room_db", 0, 30],
  ["noise-gate-caller", "gate_below_caller_db", 0, 40],
];
// The switches: their control, their part of the choice and their field.
const SWITCHES = [
  ["noise-suppression", "microphone", "noiseSuppression"],
  ["noise-auto-gain", "microphone", "autoGainControl"],
  ["noise-echo", "microphone", "echoCancellation"],
  ["noise-isolation", "microphone", "voiceIsolation"],
  ["noise-gate", "noise", "gate"],
  ["noise-strict", "noise", "strict_detector"],
  ["noise-nearfield", "noise", "nearfield"],
  ["noise-room-rules", "noise", "room_rules"],
];
// The browser's steps as the applied list names them.
const STEPS = [
  ["noise suppression", "noiseSuppression"],
  ["auto gain", "autoGainControl"],
  ["echo cancellation", "echoCancellation"],
  ["voice isolation", "voiceIsolation"],
];

function stored(key) {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function store(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // no storage here (a private window, blocked site data): the panel still works
  }
}

// `value` when it is a number within [low, high], brought within when it is a number outside,
// else `fallback`.
function within(value, low, high, fallback) {
  const number = typeof value === "number" ? value : Number.parseFloat(value);
  return Number.isFinite(number) ? Math.min(high, Math.max(low, number)) : fallback;
}

// A whole choice from `given` (remembered, or read from the controls): each value of the
// right kind kept, any other the default's.
function choiceOf(given) {
  const microphone = { ...DEFAULTS.microphone };
  const noise = { ...DEFAULTS.noise };
  const parts = { microphone, noise };
  for (const [, part, field] of SWITCHES) {
    const value = given?.[part]?.[field];
    if (typeof value === "boolean") parts[part][field] = value;
  }
  const hz = Number(given?.microphone?.highPassHz);
  if (HIGH_PASS.includes(hz)) microphone.highPassHz = hz;
  if (CLEANERS.includes(given?.noise?.cleaner)) noise.cleaner = given.noise.cleaner;
  for (const [, field, low, high] of NUMBERS) {
    noise[field] = within(given?.noise?.[field], low, high, DEFAULTS.noise[field]);
  }
  return parts;
}

function read() {
  const given = { microphone: {}, noise: {} };
  for (const [id, part, field] of SWITCHES) given[part][field] = $(id).checked;
  given.microphone.highPassHz = $("noise-high-pass").value;
  given.noise.cleaner = $("noise-cleaner").value;
  for (const [id, field] of NUMBERS) given.noise[field] = $(id).value;
  return choiceOf(given);
}

function show(choice) {
  for (const [id, part, field] of SWITCHES) $(id).checked = choice[part][field];
  $("noise-high-pass").value = String(choice.microphone.highPassHz);
  $("noise-cleaner").value = choice.noise.cleaner;
  for (const [id, field] of NUMBERS) $(id).value = String(choice.noise[field]);
}

// The gate and its numbers, as words.
function gateWords(noise) {
  return `gate (room +${noise.gate_above_room_db} dB, caller −${noise.gate_below_caller_db} dB)`;
}

// The server's switches other than the gate that are on, as words.
function otherParts(noise) {
  const parts = [];
  if (noise.cleaner !== "off") parts.push(`cleaner: ${noise.cleaner === "all" ? "all audio" : "detector only"}`);
  if (noise.strict_detector) parts.push("strict detector");
  if (noise.nearfield) parts.push("Nearfield");
  if (noise.room_rules) parts.push("room rules");
  return parts;
}

// The server's switches that are on, as words.
function serverParts(noise) {
  return [...(noise.gate ? [gateWords(noise)] : []), ...otherParts(noise)];
}

// The server's switches that differ from the defaults, as words: the gate when it differs (off,
// or on with its numbers), Nearfield when off, and any other switch on.
function changedParts(noise) {
  const own = ["gate_above_room_db", "gate_below_caller_db"].some((f) => noise[f] !== DEFAULTS.noise[f]);
  const differs = noise.gate !== DEFAULTS.noise.gate || (noise.gate && own);
  const gate = !differs ? [] : noise.gate ? [gateWords(noise)] : ["gate off"];
  const others = otherParts(noise).filter((part) => part !== "Nearfield");
  return [...gate, ...(noise.nearfield ? [] : ["Nearfield off"]), ...others];
}

// One line naming what a call's choice turned on or off, against the defaults.
function labelOf(choice) {
  const m = choice.microphone;
  const parts = [
    m.noiseSuppression ? null : "noise suppression off",
    m.autoGainControl ? null : "auto gain off",
    m.echoCancellation ? null : "echo cancellation off",
    m.voiceIsolation ? "voice isolation" : null,
    m.highPassHz ? `high-pass ${m.highPassHz} Hz` : null,
    ...changedParts(choice.noise),
  ].filter(Boolean);
  return `Noise: ${parts.length ? parts.join(" · ") : "defaults"}`;
}

// The panel set from what this browser remembers (the defaults where it remembers nothing), each
// change remembered at once; returns the choice a call reads.
export function setUpNoise() {
  show(choiceOf(stored(NOISE_KEY)));
  const changed = () => {
    const choice = read();
    show(choice); // a number outside the server's bounds brought within
    store(NOISE_KEY, choice);
  };
  const ids = [...SWITCHES.map(([id]) => id), "noise-high-pass", "noise-cleaner", ...NUMBERS.map(([id]) => id)];
  for (const id of ids) $(id).addEventListener("change", changed);
  $("noise-defaults").addEventListener("click", () => {
    show(choiceOf(null));
    store(NOISE_KEY, choiceOf(null));
  });
  return read;
}

// The note under the server's switches: the server's own (T2V_NOISE__*), which a call from this
// page does not use.
export function showServerOwn(noise) {
  const own = noise ? serverParts(choiceOf({ noise }).noise) : null;
  $("noise-server-own").textContent = own === null
    ? "The server's own switches are not known (no setup)."
    : `The server's own: ${own.length ? own.join(" · ") : "none on"}. A call from this page runs with the panel's instead.`;
}

// What the browser applied to the call's microphone beside what was asked, a line a step; one
// the browser did not follow marked `differs`. With nothing applied yet (null), a line saying
// so.
export function showApplied(asked, applied) {
  if (applied === null) {
    const waiting = document.createElement("li");
    waiting.className = "muted";
    waiting.textContent = "Shown once a call from this page opens the microphone.";
    $("noise-applied").replaceChildren(waiting);
    return;
  }
  const word = (on) => (on ? "on" : "off");
  const lines = STEPS.map(([name, field]) => {
    const got = applied?.[field] ?? null;
    const text = `${name}: ${word(asked[field])} (applied: ${got === null ? "not reported" : String(got)})`;
    return [text, got !== null && got !== asked[field]];
  });
  const hz = applied?.highPassHz ?? null;
  const filter = asked.highPassHz ? `${asked.highPassHz} Hz` : "off";
  lines.push([`high-pass filter: ${filter} (applied: ${hz === null ? "none" : `${hz} Hz`})`, (hz ?? 0) !== asked.highPassHz]);
  $("noise-applied").replaceChildren(
    ...lines.map(([text, differs]) => {
      const item = document.createElement("li");
      item.textContent = text;
      if (differs) item.className = "differs";
      return item;
    }),
  );
}

// The labels of the calls this page started, by call ID, oldest first: read back from this
// browser, so a reload keeps them.
const labels = new Map(
  Object.entries(objectOf(stored(LABELS_KEY))).filter(([, label]) => typeof label === "string"),
);

function objectOf(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value : {};
}

// Keep the label of a call this page started, and remember the newest MOST_LABELS.
export function keepLabel(callId, choice) {
  labels.delete(callId);
  labels.set(callId, labelOf(choice));
  while (labels.size > MOST_LABELS) labels.delete(labels.keys().next().value);
  store(LABELS_KEY, Object.fromEntries(labels));
}

// The label of a call this page started, or null for any other.
export function labelFor(callId) {
  return labels.get(callId) ?? null;
}
