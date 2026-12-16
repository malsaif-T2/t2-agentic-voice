# Voice for your LangGraph agent

You already have an agent: a LangChain `create_agent` agent or a compiled LangGraph `StateGraph`
(hand-built, with sub-agents, or the functional API). Give it, unchanged, to `TeamAgent`, and
that to your `VoiceAgent` as its `brain`. The library then hears the caller, judges when they
finished, speaks your agent's words, fills its silences and lets the caller speak over it. Your
agent decides what is said: its prompt, its tools, its language and its writes stay yours.

Every switch and hook of `TeamAgent` is on [team-agents-reference.md](team-agents-reference.md).

**Status.** Tested on fake models, and in the owner's live calls: the example help desk, then on
2026-12-06 four public agents, Ole5's agent on its real knowledge base and Web_Agent in its own
page ([Why it works this way](#why-it-works-this-way)).

## Quick start: your agent's first call

1. **Get the library into your project.** No tagged version exists yet. Either work inside this
   repository's workspace, as [examples/team-agent](../../examples/team-agent/) does (its
   [pyproject.toml](../../examples/team-agent/pyproject.toml) has
   `t2-agentic-voice = { workspace = true }`), or install the library editable from a checkout
   (`uv pip install -e <checkout>/packages/t2-agentic-voice`) into your agent's own venv, as the
   owner's Web_Agent try did. You need Python 3.12 ([is-this-for-you.md](is-this-for-you.md))
   and your own LangGraph, 1.2.16 or newer: the library never installs LangGraph.
   - **Only if your agent uses langchain-groq**, override its pin of groq below 1.0, since the
     library needs groq 1.7.0 or newer: in a uv project, `override-dependencies =
     ["groq>=1.7.0"]` under `[tool.uv]` in your root `pyproject.toml`, as this repository does;
     in a venv, `uv pip install -r requirements.txt --overrides overrides.txt`, the file holding
     `groq>=1.7.0` (plain pip has no such option).
2. **Set the keys.** In Git Bash (in PowerShell, `$env:T2V_ENV = "dev"`, and so on):

   ```bash
   export T2V_ENV=dev
   export T2V_GROQ__API_KEY_FILE=/full/path/to/groq_api_key   # read at the runtime's start
   export T2V_ELEVENLABS__API_KEY_FILE=/full/path/to/elevenlabs_api_key   # speech-to-text, voice
   # or, on the Groq key alone (accept each Orpheus model's terms in Groq's console first):
   # export T2V_STT__PROVIDER=groq T2V_TTS__PROVIDER=groq
   ```

   - `t2v dev` reads only your shell's variables, never a `.env` file.
   - The library reads only `T2V_*` variables. Your agent keeps reading its own (for example
     `GROQ_API_KEY`), so set both when both use one key.
3. **Wrap your graph.** In a module of your project, say `voice_app.py`:

   ```python
   from t2_agentic_voice import Language, TeamAgent, VoiceAgent, VoiceRuntime, VoiceSettings
   from t2_agentic_voice.identity import DevIdentity

   from my_agent import graph  # your create_agent agent or compiled StateGraph, unchanged


   def make_runtime() -> VoiceRuntime:
       """Your agent with a voice, for calls from this machine (env dev)."""
       agent = VoiceAgent(
           name="my-agent",
           # add Language.saudi_arabic(greeting=...) here if callers may speak Arabic too
           languages=[Language.english(greeting="Hi, this is the help desk. How can I help?")],
           brain=TeamAgent(graph),
       )
       return VoiceRuntime(agent, settings=VoiceSettings.from_env(), identity=DevIdentity())
   ```

   `brain=TeamAgent(graph)` is the one line. A `VoiceAgent` with a brain declares no
   `instructions` and no `tools`: your prompt and your tools live in your agent. `TeamAgent`
   checks your graph and its switches when it is made, so a wrong one fails at your app's start,
   never in a call. Check
   [Pick your case](#pick-your-case) for a switch your agent needs: an agent that pauses for
   approval needs `on_pause`.
4. **Run it:**

   ```bash
   uv run t2v dev voice_app:make_runtime
   ```

   It serves on 127.0.0.1:7860, with the dev page, under `env` dev only. For real callers, serve
   it as any agent ([serving.md](serving.md)).
5. **Call it.** Open `http://127.0.0.1:7860/voice/dev` in Chrome or Edge on the same machine,
   press **Start**, allow the microphone, then speak and pause
   ([quickstart.md](quickstart.md#talk-to-it-in-english-then-in-saudi-arabic) shows the page).

**What you will hear.** Your greeting. After you speak and pause, your agent's answer: a
`create_agent` agent's first sentence plays as soon as it is written. When your agent has said
nothing 2.5 s after you stopped, "One moment."; during a long run, "Still on it, thanks for
waiting." Say "stop" over it, and it stops at once.

Or run the example first: [The example help desk](#the-example-help-desk).

## Words you will meet

| Word | What it means |
| --- | --- |
| turn | What the caller says until the library judges they finished. Your agent runs once a turn. |
| Smart Turn | The small model that judges, at each pause, whether the caller finished. After 3 s of silence the turn ends anyway. |
| speech-to-text | Turns the caller's audio into words: ElevenLabs' Scribe by default, or Groq's Whisper. Your agent gets words only. |
| the voice | Turns your agent's text into audio: ElevenLabs by default, or Groq's Orpheus. |
| run | One pass of your graph over one turn. |
| speaking over | The caller talks while a reply plays. The voice is lowered at once. |
| restart | The caller's new words cancel your agent's run, and it runs again on the new words. |
| stop words | "stop", "wait", "hold on", and in a call with a brain «استنى», «شوي» and «ثواني». |
| waiting lines | Our lines while your agent works: "One moment.", then "Still on it, thanks for waiting." |
| status line | Your own words in place of a waiting line, from `on_progress`. |
| say line | A line a tool or step of yours says apart from the answer: `get_stream_writer()({"say": ...})`. |
| pause | Your agent stops to ask the caller: LangGraph's `interrupt()`, which `HumanInTheLoopMiddleware` uses. |
| error notice | "Something went wrong on our side. Could you say that again?" |
| dev page | The page at `/voice/dev` to call your agent from the same machine, under `env` dev. |

## Pick your case

| Your agent | What to add | More |
| --- | --- | --- |
| A `create_agent` agent | Nothing. | |
| A `StateGraph` whose input takes `messages` | Nothing: by default it says each step's reply whole. To stream its model's words: `speak="stream", speak_nodes=["agent"]`, naming its model step. | [What is said](team-agents-reference.md#what-is-said) |
| A state with `messages`, an input schema without them (`StateGraph(State, input_schema=Input)`) | `inputs=` (required). | [inputs](team-agents-reference.md#inputs) |
| No `messages` at all (a `task`, a `topic`), or the functional API | `inputs=` (required). It streams its model's words, or give `answer=`. | [inputs](team-agents-reference.md#inputs) |
| Its input replaces a key each turn (`task`) | `inputs(turn, values)` that puts a cut run's request first. It reads a state key that says the run finished (`status`, set to `"done"` by your last step): if your graph has none, add it, the one change to your graph. | [A sentence cut in two](team-agents-reference.md#a-sentence-cut-in-two) |
| Keeps its answer in a state key | `answer=`, and clear that key in `inputs`. | [answer](team-agents-reference.md#answer) |
| Built for one thread per request | Set its per-request keys fresh in `inputs`. | [inputs](team-agents-reference.md#inputs) |
| Asks for approval (`HumanInTheLoopMiddleware`) or calls `interrupt()` | `on_pause=`, a plain function that returns `PauseVoice(line, answer)`. | [When your agent asks the caller](#when-your-agent-asks-the-caller) |
| Has a slow tool | A say line as the tool starts. | [Your own waiting lines](#your-own-waiting-lines) |
| Runs for a minute or more | `timeout_s=` above its longest single step, `on_progress=`, and a longer call. | [Long runs](#long-runs) |
| Works long enough that callers talk to it meanwhile ("hello?", "how long?") | `while_waiting="talker"` on your `VoiceAgent`: our model answers them, and your run goes on. | [While your agent works](#while-your-agent-works) |
| Needs something per call (the caller's id, a browser, a registry) | `on_start=` and `on_end=`. | [Per-call setup](team-agents-reference.md#per-call-setup) |
| Reads a per-user key from `config` | Seed it into state with `on_start`, from `call.caller`: `config` is one value for every call. | [config and context](team-agents-reference.md#config-and-context) |
| Changes the world (tickets, emails, bookings) | `writes=[...]`, and key each write outside the thread. | [Writes and the restart](team-agents-reference.md#writes-and-the-restart) |
| Was written for a screen | A few changes. | [A screen-first agent](team-agents-reference.md#a-screen-first-agent) |
| Is built with another library | `brain=` an async function that yields the text to say. | [Your own brain](team-agents-reference.md#your-own-brain) |
| Is a job service, not a chat graph | A small brain class. | [Your own brain](team-agents-reference.md#your-own-brain) |

## Settings for your server

Each of these is off in the library by default. Set them in your server's environment, or in the
`.env` file your loader reads:

```bash
T2V_WARMUP__AT_START=true
T2V_WARMUP__AT_JOIN=true
T2V_WARMUP__AFTER_CANCEL=true
T2V_TURNS__SMART_TURN_THREADS=2
T2V_TURNS__EARLY_AT_STOP=true
T2V_SESSION__PROGRESS_BEAT_MS=100
T2V_STT__LIVE_LANGUAGE=detected   # or keep session: see "The call's language" below
T2V_LIMITS__MAX_CALL_S=1800       # only for runs of a minute or more: see "Long runs" below
```

| Setting | What it does |
| --- | --- |
| `T2V_WARMUP__AT_START` | The start loads a call's modules and makes the speech detector and Smart Turn ahead: the example's first call connected in 0.2 to 1.1 s, not 4.5 s. |
| `T2V_WARMUP__AT_JOIN` | Each call opens its speech-to-text and voice connections as it joins. |
| `T2V_WARMUP__AFTER_CANCEL` | Reopens the library's own chat connection after a cancel. It matters only when your `VoiceAgent` sets `ask_on_uncertain_overlaps` or `ask_on_unlisted_answers`; nothing warms your agent's own model. |
| `T2V_TURNS__SMART_TURN_THREADS` | Smart Turn judges each pause in about 40 ms, not 60. |
| `T2V_TURNS__EARLY_AT_STOP` | The turn's speech goes to speech-to-text as the caller stops, about 0.23 s sooner. Your agent still runs only once the turn has ended. |
| `T2V_SESSION__PROGRESS_BEAT_MS` | Your agent's words follow a waiting line after 0.1 s, not 0.4 s or more. |
| `T2V_TURNS__SMART_TURN_STOP_MS=2000` | Optional, the example's choice: a pause Smart Turn judges unfinished ends the turn after 2 s, not 3. The cost: a caller who pauses 2 s mid-sentence is answered on half a turn ([A sentence cut in two](team-agents-reference.md#a-sentence-cut-in-two)). |

None of these changes your agent's words or its run: they decide when a turn ends, and our
waiting lines. The language setting below does change which words your agent gets.

### The call's language

| Your callers | Set | What you get | What it costs |
| --- | --- | --- | --- |
| May switch language mid-call | `T2V_STT__LIVE_LANGUAGE=detected`, as Agent Lab does (D-103), and both languages in your `VoiceAgent` | A question or request in the other language moves the call there: its voice and our lines follow, and your agent gets the words as said. | A long turn costs a second speech-to-text request. After the call moves, a short reply in the first language (under 1.2 s, «إي نعم») is heard in the new language and gets its lines, since only a longer turn is detected. `T2V_WORDS__HOLD_REPLY_LANGUAGE` does nothing. |
| Stay in one language a call | Keep `session`, the default, and set `T2V_WORDS__HOLD_REPLY_LANGUAGE=true` | The call's language is fixed when it joins. A short turn ("Yes, please.", «إي نعم») gets our lines in the caller's last plain language. | Words in the other language may reach your agent already translated into the call's language, and be answered in it: in the owner's try, Arabic said in an English call reached Web_Agent in English. |

**List both languages.** The call moves only between the languages your `VoiceAgent` lists, not
the ones your agent can write: `languages=[Language.english(greeting=...),
Language.saudi_arabic(greeting=...)]`. The first is the call's language unless the caller or
the join token picks another.

Under `detected`, the call moves on a question or request in the other language, of 1.2 s of
speech and two words or more, or on a switch request said alone ("English please",
«بالعربي لو سمحت»). A short reply ("yes", «ايه», "thanks") never moves it. The library's
`switch_language` tool belongs to its own talker, so a brain has none. More in
[languages.md](languages.md#the-call-follows-the-caller-into-the-other-language).

### Long runs

| Set | When | Default |
| --- | --- | --- |
| `TeamAgent(timeout_s=...)` | Above your longest single step: a run that shows no sign of life that long fails. | 90 s |
| `T2V_LIMITS__MAX_CALL_S` | Above your longest call: it ends the call, even in the middle of a run. The Web_Agent try used 1800. | 600 s |
| `T2V_LIMITS__IDLE_S` | Raise it if callers think long between requests (the Web_Agent demo used 600). It counts from the caller's last words and from the end of your agent's answer, and never ends the call while your agent works. | 120 s |
| `TeamAgent(on_progress=...)` | For status lines in your words ([Long runs](team-agents-reference.md#long-runs)). | none |

## Your checklist

- **Write your prompt for the ear**: short plain sentences, no lists, links or markdown, one or
  two steps at a time ([writing-for-voice.md](writing-for-voice.md)). The library adds no prompt
  to your agent. The example's is `PROMPT` in its `helpdesk.py`
  ([The example help desk](#the-example-help-desk)).
- **Tell it to answer in the language of the caller's latest words.** The library never puts a
  language instruction into your agent (D-150). Each turn's language tag (`"ar-SA"`, `"ar"` or
  `"en"`) is in `TeamTurn.language` and in each run's config, under `configurable` and the key
  `TeamAgent.LANGUAGE_KEY` (`"t2v_language"`), for your hooks and your tools' lines. The tag is
  read from the turn's words (their script, a language the caller asked for, or a short turn's
  held one), not the language the turn was heard in; our lines use the same tag. Which words
  your agent gets depends on [the call's language](#the-calls-language) setting.
- **Tell it not to greet.** The call opens with your `Language` greeting, which is not in your
  agent's memory. Or write the greeting into its memory with `on_start`
  ([Per-call setup](team-agents-reference.md#per-call-setup)).
- **Your checkpointer is not used.** Each call runs a copy of your graph on the library's own
  in-memory checkpointer (with your checkpointer's serializer, if you compiled with one), one
  thread a call, deleted at hang-up. You may compile with none, as the example does. Your
  checkpointer and your threads are never read or written; your graph's `store` is kept, for
  memory across calls.
- **Reset per-request state.** Every turn runs on the call's one thread, so every key your graph
  wrote stays for the next turn. If your agent was built for one thread per request, set its
  per-request keys fresh in `inputs`. Clear an answer kept in state there too, or it is said
  again.
- **Answer small talk.** Every turn reaches your agent, "Thanks, that is all" included. An agent
  that treats every input as a new job runs again on it, and may say the same answer again. How
  it answers small talk is your design: for example, a first step that answers it briefly and
  ends.
- **End a question as the reply's last sentence**, with "?" or "؟", and nothing after it
  ([When your agent asks the caller](#when-your-agent-asks-the-caller)).
- **Give `on_pause`** for `HumanInTheLoopMiddleware` and for every `interrupt()` whose value is
  not a text question: `interrupt("Shall I file it?")` works without it. Whether the caller
  agreed is your rule: the library's yes rule does not apply to your agent.
- **Name your writes** in `writes`, and key each write outside the thread (an order id, the
  call's id and the request), so a second run finds the first.
- **Make no blocking calls in async steps.** Your agent runs on the call's event loop, so an
  async step or tool that blocks (a sync HTTP client, `time.sleep`) holds the caller's audio
  too. Put slow sync work in a sync step or tool, which LangGraph runs on a thread.
- **Keep a client bound to one thread on that thread.** LangGraph runs each sync step or tool on
  any worker thread, so a client whose objects work only on the thread that made them
  (Playwright's sync API) fails there. Start it in `on_start` on a thread of your own, run every
  use of it on that thread, and close it in `on_end`.
- **Say IDs with a cue.** No guard checks your numbers. A run of 5 digits or more is read digit
  by digit only after a cue word ("ticket 4820193", "order number: 20261202", «رقم الطلب»),
  with a letter or hyphen joined to it, or with a leading 0; else it is a number. Write a range
  with "to" ([the full rule](team-agents-reference.md#how-your-text-is-said)).

## What happens on a call

- **Turns.** The caller's turn ends as for any agent ([concepts.md](concepts.md)). Then your
  agent runs once over its words, sent as one user message (or as your `inputs` shape them). It
  never runs on a guess before the turn ends, so your tools are never called early.
- **What is said.** Your agent's replies, as your graph writes them. A `create_agent` agent
  streams: its first sentence plays before it has finished, and what its model writes before a
  tool call is said as that model call ends. A hand-built graph with `messages` says each reply
  a step adds, whole, as the step ends; one with no `messages` streams its model's words
  ([the three modes](team-agents-reference.md#what-is-said)). Never said: a tool call, a tool's
  result, a model inside a tool, LangChain's own model calls (a summary of the history), and a
  model output that is wholly JSON.
- **Plain speech, by rules only.** Markdown, bullets, headings, table bars, code marks and emoji
  are taken out; a link becomes its words, and a bare URL is said as its site. Nothing else of
  your text changes: no prompt is added, no translation, no number guard.
- **The voice by script.** A sentence with an Arabic letter is said in the call's Arabic voice; a
  sentence in Latin letters only, in the English voice when your agent speaks English. A quoted
  Arabic run in an English sentence ('Press «إرسال» to send.') is said in the Arabic voice.
- **Waiting lines.** When your agent has said nothing 2.5 s after the caller stopped (and at
  least 1.5 s into its run), a working line plays in the turn's language: "One moment.", "Let me
  check." or "Just a second.", in turn. While it still works, "Still on it, thanks for waiting."
  comes 10 s after the last thing said, then after 20 s, 40 s and every 60 s. Once any of your
  agent's words came (text with a letter or a digit, a line, a pause's question), even while its
  first sentence is still being written, the working line is not said; a still line still comes
  after 10 s of silence.
- **Speaking over.** The caller can speak at any moment: a stop word stops your agent, and new
  words restart it ([When the caller speaks over your agent](#when-the-caller-speaks-over-your-agent)).
- **Failures.** An error in your agent, or `timeout_s` (90 s) with no sign of its run, says the
  error notice, after its first words too, and the call goes on. A failed run is never retried.
  A run that ends well with nothing to say (its last step a write) is silent.
- **"Say that again"**, said while your agent is silent, replays what the caller heard without
  asking your agent again.
- **The call's limits.** The call ends, with "The call has ended. Thank you for calling.", at
  `T2V_LIMITS__MAX_CALL_S` (600 s) even in the middle of a run, or after `T2V_LIMITS__IDLE_S`
  (120 s) with nothing heard, never while your agent works ([Long runs](#long-runs)).
- **Hang-up.** The run still going is cancelled, and the call's memory is deleted; then your
  `on_end` runs, if you gave one.

## When the caller speaks over your agent

The caller's voice lowers your agent's at once. What happens next depends on the words.

**Does it restart your agent?**

| When | The caller says | Your agent's run |
| --- | --- | --- |
| Nothing of the reply has played yet (no waiting line, no line, no words) | Any words but listening sounds ("uh huh") | Restarts |
| Any time | "Stop", "wait" or "hold on", alone | Is cancelled; the cancelled turn's words join no later turn |
| Part of the reply has played | Listening sounds, one word ("hello?", a lone "no"), or two words said in under 1.2 s with no "no" and no question ("okay fine") | Goes on |
| Part of the reply has played | Three words or more, or two that take 1.2 s or more, hold a "no" or ask a question | Restarts |

To let one word ("Jeddah") restart a run, set `T2V_INTERRUPTIONS__MIN_WORDS=1` and
`T2V_INTERRUPTIONS__SHORT_WORDS=0`, for every agent of the runtime
([the two-step rule](concepts.md#the-two-step-interruption)).

**What the next run gets.**

| In the cut run | Your agent's memory | The next run gets |
| --- | --- | --- |
| Nothing finished: no tool finished at any depth, and no write named in `writes` began | Goes back to before that run | Both turns' words as one message; after a stop said alone, the new words alone |
| A tool finished at any depth, or a write named in `writes` began | Kept. Each tool call still open gets the result "Stopped: the caller spoke before this returned. It may have run; check before running it again." | The new words alone |
| It had resumed a pause (the caller had answered your agent's question) | Kept; the pause is closed, never answered a second time | The new words, joined to the earlier ones when nothing wrote; your agent asks again if it still needs to |
| It failed, or timed out | As in the first two rows | The new words alone: the failed turn's words are not sent again, and the caller says them again |

**What you do about it.** Name your writes, and key each write outside the thread: a write that
begins at the very moment of the cut can be missed, and a sync step cancelled half way runs on
in its thread (TD-176). If your graph's input replaces a key, put the cut run's request first
([A sentence cut in two](team-agents-reference.md#a-sentence-cut-in-two)). When the caller cuts
your agent's finished answer while it plays, the answer stays whole in your agent's memory.
Details: [Writes and the restart](team-agents-reference.md#writes-and-the-restart).

## While your agent works

By default, anything the caller says while your agent works restarts its run (the tables
above). A caller who says "hello?" during a 40-second search costs that search, and the wait
starts again. With one setting, our own model answers the caller instead, and your agent's run
goes on:

```python
agent = VoiceAgent(
    name="my-agent",
    languages=[Language.english(greeting="Hi, this is the help desk. How can I help?")],
    brain=TeamAgent(graph),
    while_waiting="talker",  # the default is "lines": the restart above
)
```

**What the caller hears while your agent works.**

| The caller says | They hear | Your agent's run |
| --- | --- | --- |
| "Hello?", "what did you find?", "thanks" | A short reply of ours ("I'm here, it's still being checked."), then your agent's answer when it comes | Goes on. Your agent never sees these words. |
| "How long?", "what is it doing?" | How long your agent has worked and its latest status line ("It's been about a minute, and it's reading the page now."), never when it will finish | Goes on. |
| A change or more detail ("actually make it Jeddah", "and add my email") | A short yes ("Okay, I'll add that.") | Restarts with the words joined, as the restart does ([What the next run gets](#when-the-caller-speaks-over-your-agent)) |
| "Never mind", "cancel it" | "Okay, it's cancelled." | Is cancelled. Its next turn comes after a stop. |
| "Stop" or "hold on", alone, or the page's Stop | Nothing | Is cancelled |

**What our model knows.** Only the words your agent works on, how long ago they were asked, and
your latest status line from `on_progress`. It never sees your agent's thread, steps or tools, so
it never gives an answer, a price or a finish time. When your answer is ready as the caller
speaks, our model says a few words and your answer follows them.

**Your answer is never lost.** It is said after our reply, once, and never over the caller. Words
of yours the caller did not hear (they were speaking, or they cut them while your agent still
worked) are said in the next reply, a cut sentence again whole. Once your agent's answer has
ended, a caller who cuts it with new words is heard as without the setting: the rest is dropped,
and the new words go to your agent. A change said once your answer is ready goes to your agent at
once, and your answer is said first. A change said in two quick parts ("actually make it
Jeddah", "and for two people") reaches your agent whole.

**What it needs.** The runtime's chat model (`T2V_LLM__*`, Groq's `openai/gpt-oss-120b` by
default), at medium effort whatever the call's own: one or two short requests each time the
caller speaks while your agent works. A runtime with no chat model refuses the setting at its
start, naming `while_waiting`. A brain of your own ([Your own
brain](team-agents-reference.md#your-own-brain)) can use it too.

## When your agent asks the caller

This covers your agent's text questions and its pauses: LangGraph's `interrupt()`, and
LangChain's `HumanInTheLoopMiddleware` approvals, which use it.

**End the reply with the question, and put nothing after it.** Its last sentence, your agent's
text or the line your `on_pause` gives, ends with "?" or "؟". After "Shall I file it? Say yes or
no.", a quick "yes" is dropped, and the caller has to say it again.

| The caller says | What happens |
| --- | --- |
| A short answer (a word or two: «ايه», "yes please", "two"), begun over the question's last clause or in the 0.3 s after it | Held until the reply ends, then sent as the caller's next turn: a user message after a text question, or through your `PauseVoice.answer` after a pause. There is no yes list: whether it agrees is your rule. |
| Two short answers | The last one counts («ايه» then «لا» answers «لا»). A listening sound after a word keeps that word. |
| "Stop", "wait", "hold on", «استنى» (Whisper's «استنا»), «شوي» or «ثواني», alone, after the question | The question is closed. A pause gives each open tool call the "Stopped" result, and the caller's next words are a new turn. |
| The same, after a pause your `on_pause` voiced with `after_stop=` | The pause is resumed once with `after_stop(words)`, built from the caller's next words. That value is all your agent gets: carry the words in it if it needs them (`{"approved": False, "text": words}`). |
| A stop word inside a longer turn | The reply stops, and the caller's whole words reach your agent as one turn («حجمه كبير شوي»). |

Our own voice heard back is never held. This holds under the default interruption mode,
`two_step`.

**Voice every pause with `on_pause`.** It is asked first about every pause, a pause whose value
is a text question (`interrupt("Shall I file it?")`) included, and returns
`PauseVoice(line, answer)`: `line` is said, and `answer(words)` turns the caller's words into the
value your agent resumes with. Make it a plain function: an async one is never awaited. A whole
one, for a graph that calls `interrupt({"email": ...})`:

```python
from t2_agentic_voice import PauseVoice, TeamAgent


def on_pause(value: object) -> PauseVoice | None:
    """The email's approval, said as a question; any other pause left to the library."""
    if not (isinstance(value, dict) and "email" in value):
        return None

    def answer(words: str) -> dict[str, bool]:
        return {"approved": words.strip().lower().startswith("yes")}

    return PauseVoice("The email is ready. Shall I send it?", answer)


brain = TeamAgent(graph, on_pause=on_pause)
```

`value` is what your graph passed to `interrupt()`. What `answer` returns is what `interrupt()`
returns in your graph: here `{"approved": True}` or `{"approved": False}`. This yes check is the
simplest, and English only. The example's
[approval.py](../../examples/team-agent/src/team_agent_example/approval.py) asks its own model
whether the caller agreed, so «ايه» counts too, and voices `HumanInTheLoopMiddleware`'s approval
([on_pause](team-agents-reference.md#on_pause)).

When `on_pause` gives no voice (it returns None, or there is none), a pause whose value is text,
or a mapping with a text `question`, is said as it is, and the caller's words resume it. Any
other is closed after a fixed line in the reply's language: "I can't finish that on this call."
in English, and the library's Saudi and MSA wordings.

**One at a time.** When several pauses wait at once, the first is said and answered alone; the
others ask again as your agent goes on.

## Your own waiting lines

Our waiting lines are fixed words, said only to fill a silence. Your agent can fill the wait with
its own words instead:

- **Your model's sentence before a tool call** ("Let me look that up.") is said as soon as that
  model call ends, before the tool runs, with or without a full stop, when your graph streams.
  Within one model call, English is said a whole sentence at a time. Some models write nothing
  in the call that calls a tool: a tool's own line is the sure way.
- **A tool's own line** (a say line), written as the tool starts with LangGraph's
  `get_stream_writer()({"say": ...})`, is said at once, apart from the answer, in every way of
  speaking, in the voice of its language. Read the turn's language with `get_config()` to word
  it, as the example's search in
  [helpdesk.py](../../examples/team-agent/src/team_agent_example/helpdesk.py) does (its
  `_language()` reads `get_config()["configurable"].get(TeamAgent.LANGUAGE_KEY, "")`):

  ```python
  @tool
  async def search_guides(question: str) -> str:
      """Search the help desk's guides for how to do something: a password, the VPN, work
      email on a phone, a printer. Takes a few seconds."""
      line = SEARCHING.get(_language())
      if line is not None:
          get_stream_writer()({"say": line})
      await sleep(SEARCH_S)
  ```

  Outside a call the key is missing, so the tool writes no line and works as before in a chat or
  a test. The key is never written in your agent's messages.
- **Status lines** from `on_progress`: your own words for our next waiting slot, so a long job
  says what it is doing, at our pace ([Long runs](team-agents-reference.md#long-runs)).
- **Your wording of our lines**: `Language.english(greeting=..., progress={"working": ...,
  "still": ..., "cannot_say": ...})` ([Outside TeamAgent](team-agents-reference.md#outside-teamagent)).

## The example help desk

[examples/team-agent](../../examples/team-agent/) is a help desk built with `create_agent` on
gpt-oss-120b through LangChain's `ChatGroq`, in Saudi Arabic and English:
- [helpdesk.py](../../examples/team-agent/src/team_agent_example/helpdesk.py) is the team's
  part: its prompt; three tools (a guides' search that takes 6 s and says its own line as it
  starts, a ticket's status, and `create_ticket`, its one write); LangChain's
  `HumanInTheLoopMiddleware` before the write; no checkpointer.
- [approval.py](../../examples/team-agent/src/team_agent_example/approval.py) is its `on_pause`:
  it says the approval step and decides, with the team's own model, whether the caller agreed.
- [app.py](../../examples/team-agent/src/team_agent_example/app.py) plugs it in, with the Groq
  key from the library's settings (`T2V_GROQ__API_KEY`).
- [server.py](../../examples/team-agent/src/team_agent_example/server.py) serves it. It turns on
  the three warm-ups, `SMART_TURN_THREADS=2`, `EARLY_AT_STOP`, `SMART_TURN_STOP_MS=2000`,
  `PROGRESS_BEAT_MS=100` and `HOLD_REPLY_LANGUAGE`, each unless the environment or `.env` sets
  it. It leaves `T2V_STT__LIVE_LANGUAGE` at `session`, for calls in one language (set `detected`
  in `.env` to let callers switch), and `T2V_LIMITS__MAX_CALL_S` at 600.

Run it with `uv run poe team-agent`, from the repository's root. It also reads the root's `.env`,
so put `T2V_ENV=dev` and the keys of step 2 there. It serves on 127.0.0.1:7865; the dev page is
`http://127.0.0.1:7865/voice/dev`.

## Test it with no key

A test holds a call in text with `TextCall` (`t2_agentic_voice.evals`): the real session runs
your real graph, on a fake chat model, with no audio, no key and no network. From the example's
[test_helpdesk.py](../../tests/team_agent_example/test_helpdesk.py):

```python
    async def scene() -> list[str]:
        async with TextCall(voice, language="en") as call:
            turn = await call.user("How do I reset my password?")
            await call.advance(10.0)
            assert turn.fate == "answered"
            return [clause.text for clause in turn.clauses]
```

Here `voice` is the help desk's `VoiceAgent` on a fake chat model. That fake, `FakeAgent` and
`fake_chat_model`, lives in this repository's tests
(`tests/t2_agentic_voice/team_agent/fake_agent.py`), which your project cannot import: copy it
into your own tests. The rest of the kit is [testing.md](testing.md).

**Measure it.** On the dev page, "Model's first token" (`llm_first_token_ms`) is when your
agent's first words came, from the end of the caller's speech. The time to first audio
(`ttfa_ms`) less that is our time to end the first sentence and voice it. The call's usage counts
each run as one request of `brain` ([latency.md](latency.md)).

## Troubleshooting

For a call that never connects, or no audio at all, start with the quickstart's
[checklist](quickstart.md#when-the-first-call-does-not-work).

| What you see | Why | Fix |
| --- | --- | --- |
| The start fails: `TeamAgent needs langgraph 1.2.16 or newer; ...` | LangGraph is missing or old in the server's environment. | Install langgraph 1.2.16 or newer in your project. |
| The start fails: `a graph whose input has no "messages" needs TeamAgent(..., inputs=...) ...`, or `a graph with no "messages" channel needs ...` | LangGraph's start drops every key its input lacks, so our default input would never reach your graph. | Give `inputs` ([Pick your case](#pick-your-case)). |
| The start fails: `TeamAgent takes a LangGraph agent that runs in this process ...` | A graph that is not compiled (a `StateGraph` builder), or a hosted agent (`RemoteGraph`). | Pass `builder.compile()` (no checkpointer needed). A hosted agent is [not supported](#not-supported): run your graph in the server's process. |
| Any other one-line start error about `TeamAgent` | A switch that does not fit your graph. | The [refusals table](team-agents-reference.md#what-teamagent-refuses). |
| The start names `T2V_GROQ__API_KEY`, though `GROQ_API_KEY` is set | The library reads only `T2V_*` variables. | Set `T2V_GROQ__API_KEY_FILE` too. |
| A key in `.env` is reported missing under `t2v dev` | `t2v dev` reads only your shell's variables. | Export it in the shell, or pass the file to your own loader: `VoiceSettings.from_env(env_file=...)`. |
| The caller hears "I can't finish that on this call." | Your agent paused, and `on_pause` gave no `PauseVoice`: it is missing, async (never awaited), raised, or returned None. | Give a plain-function `on_pause` that returns `PauseVoice(line, answer)`. |
| The caller hears "Something went wrong on our side. Could you say that again?" | Your agent raised, or gave no sign of life for `timeout_s` (90 s; `brain_timed_out` in the log). | Read the log. Fix the error, or set `timeout_s` above your longest single step. |
| Nothing is said after a run | The answer is in a state key, not in `messages`; or the run's last step was a write. | Give `answer=`; make your agent reply after the write. |
| The same answer is said again | `answer=` reads a key your `inputs` did not clear; or your agent ran its whole job again on "thanks"; or, in `steps`, a reply the caller heard was rolled back by a cut (TD-179). | Clear the key in `inputs`; give your agent a way to answer small talk. |
| Your agent got only the end of a sentence ("open the booking page" without "Go to localhost port 7873") | A pause mid-sentence ended the turn, and the rest cut the first run. Its thread was kept, so only the new words were sent, and your input replaces a key. | [A sentence cut in two](team-agents-reference.md#a-sentence-cut-in-two). |
| Arabic said in an English call reached your agent in English, and was answered in English | `T2V_STT__LIVE_LANGUAGE=session` fixes the call's language at the join. | Set `detected`, and list both languages in your `VoiceAgent` ([The call's language](#the-calls-language)). |
| Under `detected`, the call never moves to the other language | Your `VoiceAgent` lists one language: the call moves only between the ones it lists. | Add the other preset to `languages` ([The call's language](#the-calls-language)). |
| "The call has ended. Thank you for calling." in the middle of a run, or at 10 minutes | `T2V_LIMITS__MAX_CALL_S` (600 s). | Raise it above your longest call. |
| The call ended after a long silence | `T2V_LIMITS__IDLE_S` (120 s) after the caller's last words or your agent's last answer. | Raise it if callers think long between requests. |
| JSON with text around it, a router's or a grader's words, or a draft are said | In `steps` and `final`, every reply a step adds to `messages` is said (only a reply that is wholly JSON is dropped), and the `nostream` tag acts only in `stream`. | Keep them out of `messages`, in a key of your own ([Drafts](team-agents-reference.md#drafts)). |
| Your agent greets a second time | The call's greeting is not in your agent's memory. | Tell it not to greet, or seed the greeting with `on_start`. |
| A write ran twice | The write was not named, began at the very moment of a cut, or ran on in a cancelled sync step (TD-176). | Name it in `writes`, and key it outside the thread. |
| The caller's audio breaks up while your agent works | A blocking call in an async step or tool. | Make it async, or move it to a sync step or tool. |
| A quick "yes" over your agent's question is ignored | The question was not the reply's last sentence, or did not end with "?" or "؟". | End the reply with the question. |

## Not supported

- A hosted agent (LangGraph's `RemoteGraph`, a LangSmith deployment): `TeamAgent` refuses it at
  start, since a local cancel does not stop a server's run.
- Continuing a thread of your own, such as a caller's chat history.
- Your agent on a thread or event loop of its own.
- A per-turn `config` or runtime `context`: each is one value for every run.

## Why it works this way

- **The decisions** are in [decisions.md](../design/decisions.md): D-150 (a team's agent as the
  call's brain), D-151 (LangGraph stays your dependency, never the library's), D-152 (writes
  after a restart), D-153 (what is said, and long runs), D-154 (the per-call hooks), D-155 (a
  short answer over a question), D-156 (the speech rules for your text) and D-157 (the agent
  zoo).
- **History.** The owner tried the example help desk in live calls (plan 014, closed
  2026-12-03). Plan 015 made it hold for hand-built graphs, sub-agents, long jobs, approvals and
  answers kept in state, tested on fake models and run through real public agents (the agent
  zoo, D-157). On 2026-12-06 the owner tried them in live calls: langgraph-swarm, deepagents and
  react-agent worked; data-enrichment said the same facts again and again, since it runs its
  research again on every sentence, "Thanks, that is all" included; Ole5's agent on its real
  knowledge base found an earlier test ticket by its own duplicate check, and opened none;
  Web_Agent in its own page worked, but under `session` answered Arabic in English, so its try
  now runs under `detected`. From those tries came the language choice above, the idle limit that
  starts again when your agent's answer ends, and the recipe for a sentence cut in two.
- **Versions.** Our tests run on langgraph 1.2.22, langchain 1.4.6 and langchain-core 1.6.12; the
  zoo ran langgraph 1.2.25, langchain 1.5.2 and langchain-core 1.8.5.
- **Measurements.** In the owner's calls Smart Turn judged two whole questions unfinished, so
  each waited 3 s: hence the example's 2 s. gpt-oss-120b on Groq wrote its "Let me look that
  up." as its answer's first sentence, after the search, in each of 20 tries, so the example's
  prompt leaves the announcing to its search's say line.
- **Known debt**: TD-174 (the groq override: langchain-groq calls only groq's chat completions,
  which groq 1.7.0 keeps), TD-176 (a write at the very moment of a cut),
  TD-177 (`on_end` skipped when a call fails while it is set up), TD-178 (digits in your text),
  TD-179 (a `steps` reply said twice after a cut).
