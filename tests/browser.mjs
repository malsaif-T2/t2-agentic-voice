// A fake browser under Node for the suite's browser-side tests (tests/browser.py runs it): just
// enough DOM, media, fetch and WebRTC for a page's module to start a call and take t2v/1's
// messages, with nothing on the network and no audio. It reads one JSON object on stdin:
//   module    the file URL of the module to import (the client, or a page that imports it);
//   location  the page's address;
//   page      its elements in document order, each {tag, attrs, parent, text}, parent an index;
//   steps     what to do, in order, each {do, ...}: "click" an element, "set" an element's
//             value, "check" a box (its checked to `value`), "change" it (its change event),
//             "files" given to a file input (its `files`, each {name, size}), "drag" an
//             `event` (dragenter, dragover, dragleave or drop) on an element, carrying `files`
//             (each {name, size}) or, with none, text, "wait" `ms`
//             milliseconds of real time (a page's own timer, as a poll's), "microphone" (each
//             microphone track's enabled, oldest first), "tracks" (every audio track handed
//             out, the microphone's and a filter's, each its label, enabled and stopped),
//             "unplug" the newest microphone (its track's `ended`), "start" a
//             VoiceClient with listeners on every event (its `options` spread into the
//             client's, when given; a refused start is kept as `failed`), "open" the newest
//             data channel, "connect" the newest peer (its connection `connected`), "receive"
//             text on it, "snapshot" an element; an element is named
//             by its `id`, or by `query`, [selector, n], the nth the selector finds;
//   answers   optional: more routes' answers, by "METHOD last-segment", as ANSWERS holds them,
//             or {"sequence": [answer, ...]}: each request the next, the last kept;
//   storage   optional: the page's localStorage, as text by key (none given: no localStorage,
//             as a browser that blocks it);
//   applied   optional: what a microphone track's settings say in place of what was asked (a
//             browser that ignores a request), by constraint; null removes one;
//   webAudio  optional: true gives the page an AudioContext (none otherwise), whose nodes and
//             state are written back as `audio`.
// It writes one JSON object on stdout: each snapshot (a select's with its `value`, an input's with its
// `value` and `checked`), the events the started client gave, the
// messages the client sent, the requests it made (each its method, path, content type and JSON
// body, a file sent as the body as {file, size}, and an upload's X-Document-Name header as its
// `name`, when it has one), the microphone steps' track states, every console.error, and the localStorage left,
// the microphone's constraints asked (`constraints`), each transceiver's track (`transceivers`),
// the "tracks" steps' (`tracks`) and the AudioContexts' (`audio`), then exits, whatever timers
// the page left running.
// An element made in a namespace (an icon's svg) is one as any other.
// Writing markup (innerHTML, outerHTML, insertAdjacentHTML, document.write) throws, so a page
// that tried would fail its test.

const NO_MARKUP = () => {
  throw new Error("markup written: a page sets text only");
};
const EVENTS = ["hello", "state", "caption", "card", "duck", "unduck", "volume", "notice",
  "ended", "connection", "error"];
const out = { snapshots: [], events: [], sent: [], requests: [], errors: [], microphone: [],
  constraints: [], transceivers: [], tracks: [] };

class FakeNode extends EventTarget {
  parentNode = null;
  childNodes = [];
}

class FakeText extends FakeNode {
  constructor(text) {
    super();
    this.data = String(text);
  }

  get textContent() {
    return this.data;
  }
}

class FakeElement extends FakeNode {
  constructor(tag, attrs = {}) {
    super();
    this.localName = tag;
    this.attrs = new Map(Object.entries(attrs).map(([name, value]) => [name, value ?? ""]));
    this.value = attrs.value ?? "";
    this.checked = "checked" in attrs;
    this.dataset = new Proxy({}, {
      get: (_, key) => this.getAttribute(dataName(key)) ?? undefined,
      set: (_, key, value) => (this.setAttribute(dataName(key), value), true),
    });
    const classes = () => (this.getAttribute("class") ?? "").split(/\s+/).filter(Boolean);
    this.classList = {
      contains: (name) => classes().includes(name),
      toggle: (name, on = !classes().includes(name)) => {
        const kept = classes().filter((each) => each !== name);
        this.setAttribute("class", (on ? [...kept, name] : kept).join(" "));
        return on;
      },
    };
  }

  getAttribute(name) {
    return this.attrs.has(name) ? this.attrs.get(name) : null;
  }

  setAttribute(name, value) {
    this.attrs.set(name, String(value));
  }

  removeAttribute(name) {
    this.attrs.delete(name);
  }

  get textContent() {
    return this.childNodes.map((node) => node.textContent).join("");
  }

  set textContent(value) {
    this.replaceChildren(...(value === "" || value == null ? [] : [String(value)]));
  }

  append(...nodes) {
    for (const each of nodes) {
      const node = typeof each === "string" ? new FakeText(each) : each;
      if (node.parentNode) node.parentNode.childNodes.splice(node.parentNode.childNodes.indexOf(node), 1);
      node.parentNode = this;
      this.childNodes.push(node);
    }
  }

  replaceChildren(...nodes) {
    for (const node of this.childNodes) node.parentNode = null;
    this.childNodes = [];
    this.append(...nodes);
  }

  get children() {
    return this.childNodes.filter((node) => node instanceof FakeElement);
  }

  style = {};
  focus() {}
  scrollIntoView() {}
  setPointerCapture() {}
  set innerHTML(_) { NO_MARKUP(); }
  get innerHTML() { return NO_MARKUP(); }
  set outerHTML(_) { NO_MARKUP(); }
  insertAdjacentHTML() { NO_MARKUP(); }
}

// The attributes a page sets through properties, reflected as a browser does.
for (const name of ["id", "dir", "lang"]) {
  Object.defineProperty(FakeElement.prototype, name, {
    get() { return this.getAttribute(name) ?? ""; },
    set(value) { this.setAttribute(name, value); },
  });
}
Object.defineProperty(FakeElement.prototype, "className", {
  get() { return this.getAttribute("class") ?? ""; },
  set(value) { this.setAttribute("class", value); },
});
for (const name of ["hidden", "disabled"]) {
  Object.defineProperty(FakeElement.prototype, name, {
    get() { return this.attrs.has(name); },
    set(on) { if (on) this.setAttribute(name, ""); else this.removeAttribute(name); },
  });
}

function dataName(key) {
  return `data-${String(key).replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)}`;
}

function* tree(node) {
  for (const child of node.children) {
    yield child;
    yield* tree(child);
  }
}

// "[name]", "tag", ".class" and "tag.class": what the pages ask for.
function matches(element, selector) {
  const attribute = /^\[([a-z-]+)\]$/.exec(selector);
  if (attribute) return element.attrs.has(attribute[1]);
  const [tag, name] = selector.split(".");
  return (!tag || element.localName === tag) && (!name || element.classList.contains(name));
}

class FakeDocument extends EventTarget {
  constructor(elements) {
    super();
    const made = elements.map(({ tag, attrs }) => new FakeElement(tag, attrs));
    elements.forEach(({ parent, text }, at) => {
      if (parent !== null) made[parent].append(made[at]);
      if (text) made[at].append(text);
    });
    this.documentElement = made[0] ?? new FakeElement("html");
  }

  createElement(tag) {
    return new FakeElement(tag);
  }

  createElementNS(_, tag) {
    return new FakeElement(tag);
  }

  createTextNode(text) {
    return new FakeText(text);
  }

  getElementById(id) {
    for (const element of tree(this.root)) if (element.getAttribute("id") === id) return element;
    return null;
  }

  querySelectorAll(selector) {
    return [...tree(this.root)].filter((element) => matches(element, selector));
  }

  get root() {
    const holder = new FakeElement("#document");
    holder.childNodes = [this.documentElement];
    return holder;
  }

  write() { NO_MARKUP(); }
}

// A file a file input was given: its name and size alone, no bytes.
class FakeFile {
  constructor({ name, size }) {
    Object.assign(this, { name, size, type: "" });
  }
}

class FakeChannel extends EventTarget {
  readyState = "connecting";

  send(data) {
    out.sent.push(JSON.parse(data));
  }

  close() {
    this.readyState = "closed";
  }
}

const channels = [];
const peers = [];
const tracks = []; // every microphone track handed out, oldest first
const audioTracks = []; // every track handed out, a filter's too, oldest first
const contexts = [];

class FakePeer extends EventTarget {
  connectionState = "new";
  constructor() {
    super();
    peers.push(this);
  }
  addTransceiver(track, init = {}) {
    out.transceivers.push({ track: track.label, stream: init.streams?.[0]?.id ?? null });
    return { mid: "0" };
  }
  createDataChannel() {
    const channel = new FakeChannel();
    channels.push(channel);
    return channel;
  }
  async createOffer() { return { type: "offer", sdp: "v=0 offer" }; }
  async setLocalDescription() {}
  async setRemoteDescription() {}
  async getStats() { return new Map(); }
  close() { this.connectionState = "closed"; }
}

class FakeTrack extends EventTarget {
  kind = "audio";
  enabled = true;
  stopped = false;
  constructor(label, settings = {}) {
    super();
    this.label = label;
    this.settings = settings;
    audioTracks.push(this);
  }
  stop() { this.stopped = true; }
  getSettings() { return { ...this.settings }; }
}

// A stream of one track, named so a transceiver's stream can be told apart.
function fakeStream(track, id) {
  return { id, getAudioTracks: () => [track], getTracks: () => [track] };
}

// What a microphone's track says it applied: what was asked, unless the test's `applied` says
// otherwise (null: the browser leaves the setting out).
function appliedSettings(asked) {
  const settings = { channelCount: 1 };
  for (const name of ["echoCancellation", "noiseSuppression", "autoGainControl", "voiceIsolation"]) {
    if (typeof asked?.[name] === "boolean") settings[name] = asked[name];
  }
  for (const [name, value] of Object.entries(input.applied ?? {})) {
    if (value === null) delete settings[name];
    else settings[name] = value;
  }
  return settings;
}

// Web Audio's nodes as the client builds a filter with them: each written back by its kind,
// what it connects to and whether it was disconnected.
class FakeAudioContext {
  state = "running";
  nodes = [];
  constructor() { contexts.push(this); }
  resume() { return Promise.resolve(); }
  close() { this.state = "closed"; return Promise.resolve(); }
  node(kind, extra) {
    const node = { kind, connected: [], disconnected: false, ...extra };
    node.connect = (to) => (node.connected.push(to.kind), to);
    node.disconnect = () => { node.disconnected = true; };
    this.nodes.push(node);
    return node;
  }
  createMediaStreamSource(stream) { return this.node("source", { from: stream.id }); }
  createBiquadFilter() { return this.node("biquad", { type: "lowpass", frequency: { value: 350 }, Q: { value: 1 } }); }
  createMediaStreamDestination() {
    return this.node("destination", { stream: fakeStream(new FakeTrack("high-pass"), "high-pass") });
  }
}

function audioOf(context) {
  return {
    state: context.state,
    nodes: context.nodes.map((node) => ({
      kind: node.kind,
      connected: node.connected,
      disconnected: node.disconnected,
      ...(node.kind === "biquad" ? { type: node.type, frequency: node.frequency.value, q: node.Q.value } : {}),
      ...(node.kind === "source" ? { from: node.from } : {}),
    })),
  };
}

// The routes a call's start reaches: the app's token route, then the router's join and offer.
const ANSWERS = {
  "POST token": [200, { token: "made-up-token" }],
  "POST join": [200, { call_id: "c-1", offer_secret: "made-up-secret", ice_servers: [], protocol: 1 }],
  "POST offer": [200, { type: "answer", sdp: "v=0 answer" }],
  "PATCH offer": [204, null],
};

async function fetch(input, init = {}) {
  const url = new URL(String(input), globalThis.location.href);
  const method = init.method ?? "GET";
  const header = (wanted) => Object.entries(init.headers ?? {}).find(([name]) => name.toLowerCase() === wanted)?.[1];
  const sent = init.body instanceof FakeFile ? { file: init.body.name, size: init.body.size } : JSON.parse(init.body ?? "null");
  const named = header("x-document-name");
  out.requests.push({ method, path: url.pathname, type: header("content-type") ?? null, body: sent, ...(named === undefined ? {} : { name: named }) });
  const given = ANSWERS[`${method} ${url.pathname.split("/").pop()}`] ?? [404, {}];
  const [status, body] = given.sequence ? (given.sequence.length > 1 ? given.sequence.shift() : given.sequence[0]) : given;
  return { ok: status < 400, status, json: async () => body, headers: { get: () => null } };
}

function define(name, value) {
  Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
}

async function settle() {
  for (let round = 0; round < 20; round += 1) await new Promise((done) => setTimeout(done, 0));
}

function snapshot(node) {
  if (node instanceof FakeText) return { text: node.data };
  return {
    tag: node.localName,
    attrs: Object.fromEntries(node.attrs),
    children: node.childNodes.map(snapshot),
    ...(node.localName === "select" ? { value: node.value } : {}),
    ...(node.localName === "input" ? { value: node.value, checked: node.checked } : {}),
  };
}

const input = JSON.parse(Buffer.concat(await Array.fromAsync(process.stdin)).toString("utf8"));
Object.assign(ANSWERS, input.answers ?? {});
if (input.storage) {
  const kept = new Map(Object.entries(input.storage));
  define("localStorage", {
    getItem: (key) => (kept.has(key) ? kept.get(key) : null),
    setItem: (key, value) => kept.set(key, String(value)),
  });
  out.storage = kept;
}
define("location", { href: input.location });
define("navigator", {
  mediaDevices: { getUserMedia: async (constraints) => {
    out.constraints.push(constraints);
    const track = new FakeTrack("microphone", appliedSettings(constraints?.audio));
    tracks.push(track);
    return fakeStream(track, "microphone");
  } },
});
if (input.webAudio) define("AudioContext", FakeAudioContext);
define("fetch", fetch);
define("Node", FakeNode);
define("RTCPeerConnection", FakePeer);
define("Audio", class { autoplay = false; volume = 1; srcObject = null; play() { return Promise.resolve(); } });
define("addEventListener", () => {});
define("removeEventListener", () => {});
define("document", new FakeDocument(input.page));
console.error = (...said) => out.errors.push(said.map(String).join(" "));

const module = await import(input.module);
await settle();
for (const step of input.steps) {
  // The element a step names: by its id, or as the nth of a selector's ([selector, n]).
  const named = step.id !== undefined || step.query !== undefined;
  const element = step.id !== undefined
    ? globalThis.document.getElementById(step.id)
    : step.query && (globalThis.document.querySelectorAll(step.query[0])[step.query[1]] ?? null);
  if (named && !element) throw new Error(`no element ${JSON.stringify(step.id ?? step.query)}`);
  if (step.do === "click") element.dispatchEvent(new Event("click"));
  else if (step.do === "change") element.dispatchEvent(new Event("change"));
  else if (step.do === "set") element.value = step.value;
  else if (step.do === "check") element.checked = step.value === true;
  else if (step.do === "files") element.files = step.files.map((file) => new FakeFile(file));
  else if (step.do === "drag") {
    const event = new Event(step.event, { cancelable: true });
    const files = (step.files ?? []).map((file) => new FakeFile(file));
    event.dataTransfer = { types: step.files ? ["Files"] : ["text/plain"], files, dropEffect: "none" };
    element.dispatchEvent(event);
  } else if (step.do === "wait") await new Promise((done) => setTimeout(done, step.ms));
  else if (step.do === "microphone") out.microphone.push(tracks.map((track) => track.enabled));
  else if (step.do === "tracks") {
    out.tracks.push(audioTracks.map(({ label, enabled, stopped }) => ({ label, enabled, stopped })));
  } else if (step.do === "unplug") tracks.at(-1).dispatchEvent(new Event("ended"));
  else if (step.do === "start") {
    const on = Object.fromEntries(EVENTS.map((name) => [name, (value) => out.events.push([name, value])]));
    try {
      await module.VoiceClient.start({ base: "/voice", token: "made-up-token", escape: false, on, ...(step.options ?? {}) });
    } catch (error) {
      if (!step.options) throw error;
      out.failed = String(error?.code ?? error);
    }
  } else if (step.do === "open") {
    const channel = channels.at(-1);
    channel.readyState = "open";
    channel.dispatchEvent(new Event("open"));
  } else if (step.do === "connect") {
    const peer = peers.at(-1);
    peer.connectionState = "connected";
    peer.dispatchEvent(new Event("connectionstatechange"));
  } else if (step.do === "receive") {
    channels.at(-1).dispatchEvent(new MessageEvent("message", { data: step.data }));
  } else if (step.do === "snapshot") out.snapshots.push(snapshot(element));
  else throw new Error(`no step ${step.do}`);
  await settle();
}
if (out.storage) out.storage = Object.fromEntries(out.storage);
out.audio = contexts.map(audioOf);
process.stdout.write(JSON.stringify(out), () => process.exit(0));
