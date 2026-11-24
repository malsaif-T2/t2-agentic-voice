// The call's tool lines on Agent Lab's page (for call.js): what each tool call was given and what
// came back, read from the server's watch of the call (agent_lab/watch_routes.py), loaded at the
// first call as the client is, so the page's first load asks for nothing more. A watch is made as
// its call starts and asks at once for a watch secret (`POST api/watch`); once the call has
// joined, it claims the call by its id with that secret (`POST api/calls/{id}/watch`: the first
// page's), then asks for the call's lines (`GET api/calls/{id}/events?after=N`, which the server
// holds about 20 s while there are none) until the server says the call ended, which `ended()`
// waits for after the call's own end, at most SETTLE_MS. The secret goes in a header alone,
// never the address, and is kept in this object alone. Any failure only leaves the lines out:
// the call and its captions go on as they were.

const HEADER = "X-Watch-Secret";
const PAUSE_MS = 1000; // after an answer with no line, before asking again
const SETTLE_MS = 5000; // after the call's end, the longest wait for the server to say so

export class Watch {
  #secret;
  #stopped = false;
  #abort = new AbortController();
  #finish = () => {};
  #done = new Promise((resolve) => (this.#finish = resolve));

  // A watch for the call that starts now: its secret asked for at once.
  constructor() {
    this.#secret = this.#asked("api/watch", { method: "POST" })
      .then((answer) => answer.json())
      .then((body) => (typeof body?.secret === "string" && body.secret ? body.secret : null))
      .catch(() => null);
  }

  // The call of `callId` claimed and followed until it ends, each line given to `line` in order.
  async follow(callId, line) {
    try {
      const secret = await this.#secret;
      if (secret === null || this.#stopped) return;
      const headers = { [HEADER]: secret };
      const path = `api/calls/${encodeURIComponent(callId)}`;
      await this.#asked(`${path}/watch`, { method: "POST", headers });
      let after = 0;
      while (!this.#stopped) {
        const body = await (await this.#asked(`${path}/events?after=${after}`, { headers })).json();
        const lines = Array.isArray(body?.events) ? body.events : [];
        for (const each of lines) if (!this.#stopped) line(each);
        after += lines.length;
        if (body?.ended === true) return;
        if (lines.length === 0) await new Promise((resolve) => setTimeout(resolve, PAUSE_MS));
      }
    } catch {
      // the lines are left out
    } finally {
      this.stop();
    }
  }

  // The call ended on the page: settled once the server says so, the watch stops or SETTLE_MS
  // pass, whichever comes first.
  ended() {
    const late = new Promise((resolve) => setTimeout(resolve, SETTLE_MS));
    return Promise.race([this.#done, late]).then(() => this.stop());
  }

  // No more asks: the one waiting is let go.
  stop() {
    if (!this.#stopped) this.#abort.abort();
    this.#stopped = true;
    this.#finish();
  }

  // An ask of the watch's routes; anything but a 2xx answer is a failure.
  async #asked(path, init) {
    const answer = await fetch(path, { ...init, cache: "no-store", signal: this.#abort.signal });
    if (!answer.ok) throw new Error(`watch ${answer.status}`);
    return answer;
  }
}
