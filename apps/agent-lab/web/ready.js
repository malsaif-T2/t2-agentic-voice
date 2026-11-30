// A saved agent made ready for a call, and the call's join token, for each page that calls one
// (call.js; moved out of it, unchanged). `prepared` asks `POST api/agents/{id}/prepare` for the
// voice the call would run on: a 202 (the server held the ask about 20 s) is asked again at once,
// six times in a row, then every 30 s, until the server answers ready or refuses; each answer
// carries each MCP server's state, by key (`servers`), and each ticked document group's, by id
// (`groups`: ready, indexing, empty or missing). `still()` says the ask is still the
// page's: once it is not, the loop stops and gives null. `token` asks the token route for a join
// token, open: no access code, no audio recorded.

import { problemsOf, request, said } from "./form.js";
import { WORDS } from "./texts.js";

// The 202s in a row asked again at once, and the pause after them.
const AT_ONCE = 6;
const PAUSE_MS = 30_000;
// The join token's consent: no consent text is versioned here, and no audio is recorded.
const CONSENT = { version: null, record_audio: false };
// A page's readiness before any saved agent is asked for.
export const IDLE = { key: null, state: "idle", voice: null, why: "", done: Promise.resolve(false) };

// A join token that could not be had, said in the page's words.
export class TokenError extends Error {}

// The agent of `id` ready on `voice` (null: the server's own): {state: "ready" or "refused", why
// (the refusal's words, at the voice when it names it), servers and groups (the last answer's,
// or null)}, or null once `still()` is false. `heard(servers, groups)` is given each answer's
// as it comes.
export async function prepared(id, voice, still, heard = () => {}) {
  let servers = null;
  let groups = null;
  for (let asked = 1; ; asked += 1) {
    let answer;
    try {
      answer = await request(`api/agents/${encodeURIComponent(id)}/prepare`, { method: "POST", body: { voice } });
    } catch (error) {
      if (!still()) return null;
      const why = problemsOf(error).find((p) => p.path === "voice")?.message ?? said(error);
      return { state: "refused", why, servers, groups };
    }
    if (!still()) return null;
    servers = answer?.servers ?? null;
    groups = answer?.groups ?? null;
    heard(servers, groups);
    if (answer?.state === "ready") return { state: "ready", why: "", servers, groups };
    if (asked % AT_ONCE === 0) {
      await new Promise((done) => setTimeout(done, PAUSE_MS));
      if (!still()) return null;
    }
  }
}

// A join token from the token route, open: no access code, no audio recorded.
export async function token() {
  try {
    const answer = await request("token", { method: "POST", body: { consent: CONSENT } });
    if (typeof answer?.token === "string" && answer.token !== "") return answer.token;
  } catch {
    // said below, in the page's words
  }
  throw new TokenError(WORDS.tokenFailed);
}
