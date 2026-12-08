# TeamAgent's switches and hooks

The reference beside [team-agents.md](team-agents.md), which shows how to give your LangGraph
agent a voice. This page names every switch of `TeamAgent` and what it refuses; what is said in
each mode, and how your text is said; what each hook sees and where it runs; what the restart
keeps; long runs and the call's limits; and how to fit an agent written for a screen, or one that
is no chat graph. A **root step** is a node of your top-level graph. The decisions are D-150 to
D-156.

## The switches

```text
TeamAgent(graph, *, speak=None, speak_nodes=None, answer=None, inputs=None, on_pause=None,
          on_progress=None, on_start=None, on_end=None, writes=(), config=None, context=None,
          timeout_s=90.0)
```

| Switch | Default | You need it when | More |
| --- | --- | --- | --- |
| `speak` | Picked by your graph | You want another way of speaking than your graph's default: `"stream"`, `"steps"` or `"final"`. | [What is said](#what-is-said) |
| `speak_nodes` | `model` for a `create_agent` agent, else every root step | You stream a hand-built graph: name the root steps whose model's words stream. It goes with `"stream"`. | [What is said](#what-is-said) |
| `answer(values) -> str \| None` | None | Your answer is kept in a state key, not in `messages`. It goes with `"final"`. | [`answer`](#answer) |
| `inputs(turn)` or `inputs(turn, values)` | The words as one user message | Your graph has no `messages`, or its input schema lacks them; or you reset or reshape its input each turn. | [`inputs`](#inputs) |
| `on_pause(value)` or `on_pause(value, context)` | None | Your agent calls `interrupt()`, or uses `HumanInTheLoopMiddleware`. | [`on_pause`](#on_pause) |
| `on_progress(event, turn) -> str \| None` | None | A long run should say what it does, in your words. | [Long runs](#long-runs) |
| `on_start(call, thread_id)`, `on_end(call, thread_id)` | None | You need something per call: a seed, the caller's id, a browser, a registry. | [Per-call setup](#per-call-setup) |
| `writes` | None named | Your agent changes the world: the names of those steps and tools, at any depth. | [Writes and the restart](#writes-and-the-restart) |
| `config` | None | Your graph reads keys of its own from its config. | [`config` and `context`](#config-and-context) |
| `context` | None | Your graph has a `context_schema`. | [`config` and `context`](#config-and-context) |
| `timeout_s` | 90.0 | One step of your agent may take longer than 90 s. | [`timeout_s`](#timeout_s) |

### `inputs`

- The default input is `{"messages": [{"role": "user", "content": words}]}`. `inputs` is
  required for a graph with no `messages` channel, and for one whose input schema lacks
  `messages` (`StateGraph(State, input_schema=Input)`): LangGraph's start drops every key its
  input lacks, so our default input would never reach it.
- After a cut, the results that close its tool calls go before the `messages` your input gives.
- It is where you set per-request keys fresh, for an agent built for one thread per request:
  every turn runs on the call's one thread, so every key your graph wrote stays for the next
  turn. Clear an answer kept in state here, and normalise spelled identifiers
  ([A screen-first agent](#a-screen-first-agent)).
- It is not called for a turn that answers your agent's pause: that turn resumes your graph with
  your `PauseVoice.answer`'s value (or, for a text pause said as it is, the caller's words). It
  is called when the pause is closed instead (a stop, a pause we cannot say).
- A graph whose input replaces a key: [A sentence cut in two](#a-sentence-cut-in-two).

### `on_pause`

It says a pause of your agent's (`interrupt()`), such as `HumanInTheLoopMiddleware`'s request,
and is asked first about every pause, a pause whose value is a text question
(`interrupt("Shall I file it?")`) included. It is a plain function: an async one is never
awaited, so it counts as None, and an approval request gets the fixed line. It returns
`PauseVoice(line, answer, after_stop=None)`, or None to leave the pause to the library
([When your agent asks the caller](team-agents.md#when-your-agent-asks-the-caller) shows a whole
one). `line` is
said: end it with the question ("... Shall I file it?"), since a short answer said early is held
only when the last sentence ends with "?" or "؟". `answer(words)` turns the caller's heard words
into the value your agent resumes with: whether they agree is your rule. The call waits on it,
so keep it quick. The example's
[approval.py](../../examples/team-agent/src/team_agent_example/approval.py):

```python
        def answer(words: str) -> object:
            if agreed(judge, line, words):
                return {"decisions": [{"type": "approve"} for _ in summaries]}
            return {"decisions": [{"type": "reject", "message": words} for _ in summaries]}
```

### `config` and `context`

- **`config`** is merged into each run's config. The library sets the thread, its run's tag and
  the turn's language (`configurable`, `"t2v_language"`); your own keys are kept. It is the same
  for every call: a key your graph reads per caller (langgraph-swarm's `user_id`) would be shared
  by all callers. Seed per-caller values into state with `on_start`, from `call.caller`.
- **`context`** is one fixed runtime context for every run (LangGraph's `context=`), for a graph
  with a `context_schema`: LangChain's ReAct template reads `runtime.context.model`.

### `timeout_s`

The longest time with no sign of the run at all before the error notice (90 s). Set it above
your longest single step ([Long runs](#long-runs)).

### Outside TeamAgent

- **`nostream`**: tag a model whose words must stay silent (a router, a grader) with
  `model.with_config(tags=["nostream"])`, in `"stream"`. In `"steps"` and `"final"` the tag does
  nothing: keep its output out of `messages` ([Drafts](#drafts)).
- **A line of your own**: from any step or tool, at any depth,
  `get_stream_writer()({"say": "..."})` says a line apart from the answer, in every mode.
- **The waiting lines' words**: `Language.saudi_arabic(greeting=..., progress={"working": ...,
  "still": ..., "cannot_say": ...})`. `working` and `still` are each a line or a list of lines
  said in turn; `cannot_say` is one line (of a list, the first is said). A key you leave out
  keeps the library's wording.
- **While your agent works**: `VoiceAgent(..., brain=..., while_waiting="talker")` has our own
  model answer the caller while a run is pending ("hello?", "how long?"), your run going on; it
  cancels the run on "never mind" and restarts it with the words joined on a change. The default,
  `"lines"`, restarts the run on the caller's new words
  ([While your agent works](team-agents.md#while-your-agent-works)).
- **One-word restarts**: `T2V_INTERRUPTIONS__MIN_WORDS=1` together with
  `T2V_INTERRUPTIONS__SHORT_WORDS=0` lets one word ("Jeddah") restart a run once part of the reply
  has played, for every agent of the runtime. With `MIN_WORDS=1` alone, a word said in under
  1.2 s still goes on.

### What TeamAgent refuses

Each refusal is a `ConfigurationError` in one line, when `TeamAgent` is made, so it stops your
app's start.

| The message | Fix |
| --- | --- |
| `TeamAgent needs langgraph 1.2.16 or newer; it is not installed`, or `...; you have 1.2.9` | Install langgraph 1.2.16 or newer in your project. |
| `TeamAgent takes a LangGraph agent that runs in this process (a create_agent agent or a compiled StateGraph); a hosted agent (RemoteGraph) is not supported` | A graph that is not compiled (a `StateGraph` builder) gets it too: pass `builder.compile()` (no checkpointer needed). A hosted agent: run your graph in the server's process. |
| `a graph whose input has no "messages" needs TeamAgent(..., inputs=...) to shape its input` | Give [`inputs`](#inputs). |
| `a graph with no "messages" channel needs TeamAgent(..., inputs=...) to shape its input` | Give [`inputs`](#inputs). |
| `a graph with no "messages" channel has no replies to say step by step: speak="stream", or "final" with TeamAgent(..., answer=...)` | Leave `speak` out, or use `"final"` with `answer`. |
| `a graph with no "messages" channel needs TeamAgent(..., answer=...) to speak "final"` | Give `answer`. |
| `TeamAgent speaks "steps", "stream" or "final"` | Fix the `speak` value. |
| `TeamAgent's speak_nodes names the steps whose words stream; it goes with speak="stream"` | Drop `speak_nodes`, or speak `"stream"`. |
| `TeamAgent's answer is said at the end of each run; it goes with speak="final"` | Drop `speak`, or speak `"final"`. |
| `TeamAgent's <hook> is a function` | Pass a function (or a callable object). |
| `TeamAgent's answer is a plain function, not an async one` (or `on_progress`) | Make it a plain `def`. |
| `TeamAgent's writes names steps or tools, such as writes=["send_email"]` | A list of names: never one string, an empty name or a value that is not text. |
| `TeamAgent's timeout_s is more than 0` | A positive number of seconds. |

## What is said

The default mode is decided once, when `TeamAgent` is made.

| Mode | What the caller hears | Your graph gets it by default when | Pick it for |
| --- | --- | --- | --- |
| `"stream"` | Your model's words as they come, from the speaking root steps; what it writes before a tool call, as that model call ends | `speak_nodes` is given; or it has a `model` step (`create_agent`: on that step); or it has no `messages` (on every root step) | The soonest first words |
| `"steps"` | Each reply a root step adds to `messages`, whole, as the step ends, in order | It has `messages` and no `model` step: a hand-built graph, LangGraph's prebuilt `create_react_agent` (steps `agent` and `tools`) included | A graph whose steps each write a reply |
| `"final"` | Every new reply of the run at its end, oldest first, each whole; or `answer`'s text | `answer` is given | An answer kept in state. Nothing plays before the run ends, so it answers later. |

- **`"stream"`** never says a message a step returns, a tool call, a tool's result, anything of
  an inner graph, a `nostream` model, or LangChain's own calls. A model call that opens with "{",
  "[" or "`" is held to its end, then dropped when it is wholly JSON, else said whole ("[1] See
  the guide." is said); any other call streams with no delay.
- **`"steps"`**: a reply is an AI message (or a dict with the role "assistant" or "ai", or an
  `("ai", text)` pair) with text, no tool call, not wholly JSON, and new in this run. A sub-agent
  run as a step gives its new replies in its step's update, and they are said; the ones your
  thread already held are skipped. Parallel branches are said as each ends. A model's streamed
  pieces never are.
- In every mode, your say lines and your pauses' questions are said. A run that ends well with
  nothing to say is silent; a failure says the error notice, after first words too.

### `answer`

`answer(values)` is for an answer kept in your state (`state["answer"]`, on a graph with or
without `messages`):
- It is called once at every run's end, a run that ends at a pause included, on a worker thread,
  with a read-only copy of your thread's values. Its text is said whole, before a pause's
  question. None or "" says nothing; anything else, or a raise, fails the run. It is not checked
  for JSON: your code chose it.
- Clear the key in `inputs`, so an earlier turn's answer is never said again before a new
  question: `inputs=lambda turn: {"task": turn.words, "answer": None}`, or the two-parameter
  form of [A sentence cut in two](#a-sentence-cut-in-two) when your input replaces a key.
- The library sends every turn to your agent, small talk included. An agent built for one request
  a run starts a new run on "Thanks, that is all", and says its facts again. Handling that (a
  route for closings, or a check in `inputs`) is your agent's design.

### Drafts

In `"steps"` and `"final"`, every reply a step adds to `messages` is said, so a draft and its
checked version are two replies. Keep drafts, rejected answers and a checker's notes out of
`messages`, in a key of your own, and add only the reply to say; or give `answer`.

### Streaming back, and the functional API

- **Streaming back.** A hand-built graph speaks `"steps"` by default. To stream its model step's
  words as they come, name that step: `TeamAgent(graph, speak="stream", speak_nodes=["agent"])`.
- **The functional API** (`@entrypoint`, `@task`) has no `messages` channel: give `inputs`, and
  it streams. A model called in an `@task` is said once. One called in the entrypoint's body runs
  again when a pause is resumed, and is said again: call your models in tasks.

## How your text is said

- **Plain speech, by rules only.** Markdown marks, list bullets, headings, table bars, code marks
  and emoji are taken out; a `<br>` (in a table's cell too) is a line break; a link becomes its
  words, and a bare URL is said as its site ("More at https://www.help.example.com/a?b=1." says
  "More at help.example.com."). The invisible marks that set a text's direction (bidi marks) are
  taken out first. Nothing else changes: no prompt is added, no translation, no number guard.
- **The voice by script.** A sentence with an Arabic letter is said in the call's Arabic voice; a
  sentence in Latin letters only, in the English voice when your agent speaks English. A quoted
  Arabic run inside an English sentence, between «» or double quotes, is said in the Arabic
  voice: 'Press «إرسال» to send.' is said in three parts, English, Arabic, English. A Latin name
  inside an Arabic sentence stays in the Arabic voice.
- **Digits.** In a call with a brain, a run of 5 digits or more is said digit by digit, as an
  ID, only:
  - when a cue says so ("ending in", «آخرها», «ينتهي ب»);
  - when a name comes right before it: "number", "no.", "#", "id", or «رقم» with its usual
    prefixes and suffixes, at most one word between, then maybe "is", "was", «هو» or «هي» and a
    colon ("order number: 20261202", «رقم الطلب هو 20261202»); or "ticket" right before it
    ("Ticket 4820193 was created.");
  - when a Latin letter or a hyphen is joined to it ("T-MOCK-20261202-0001", "INV20261202");
  - or when it starts with 0.

  Otherwise it is a number: "12000 units" is said "twelve thousand units". A glued range
  ("12000-15000") is read as two IDs, and a long ID with no cue as a number (TD-178): name the
  ID ("order number ..."), and write a range with "to".
- **Our own lines follow the turn's language**: the working line and the fixed pause line in the
  turn's language, a still line in that of the last thing said.

## Per-call setup

**`on_start(call, thread_id)`** seeds the call's thread:
- `call` is the `BrainCall`: its `call_id`, the verified `caller`, and the `language` the call
  joined in. Under `T2V_STT__LIVE_LANGUAGE=detected` the call can move later, so read each
  turn's `TeamTurn.language`. `thread_id` is the call's thread, also a key for a registry of
  your own.
- It starts when the call's brain is made, on its own daemon thread, `t2v-team-start` (context
  variables copied), so it runs while our greeting plays. An async one is awaited on the call's
  loop. The first run waits for it.
- It returns None, a mapping, or LangGraph's `StateUpdate(values, as_node=...)`
  (`langgraph.types`). A mapping is written as LangGraph picks the step, `__start__` on an empty
  thread, so it is your graph's input, and your START branches run on the seed. Only your input
  schema's keys are kept: any other is dropped with no error (with
  `StateGraph(State, input_schema=Input)`, a `user` key is lost, and with no `messages` in the
  input, the greeting too). To seed any other key, give `StateUpdate`, as the snippet below does.
  When your START routes (a router that reads the caller's message), give `StateUpdate` with a
  step that ends the graph, as Ole5 would with `as_node="finalize"`; else the router runs on the
  seed, and every turn fails.
- The seed is the thread's first checkpoint: a rollback never goes before it.
- A failed `on_start`, or a seed that cannot be written, fails every run of the call, so the
  caller hears the error notice each turn. It is logged once, by its type alone
  (`team_agent_on_start_failed`), and never retried.
- Writing your greeting into the seed, as your agent's first AI message, tells your agent it
  greeted: it then needs no "do not greet again" in its prompt.

```python
from langchain_core.messages import AIMessage
from langgraph.types import StateUpdate
from t2_agentic_voice.ports import BrainCall


def seed(call: BrainCall, thread_id: str) -> StateUpdate:
    """The caller's identity and our greeting, written as the step that ends the graph."""
    values = {"user": call.caller.subject, "messages": [AIMessage(content=GREETING)]}
    return StateUpdate(values, as_node="finalize")
```

**`on_end(call, thread_id)`** runs once, at the call's end: after our run is cancelled and the
thread deleted, and after `on_start` ended, on a worker thread (an async one is awaited), even
when `on_start` failed. A failure is logged by its type (`team_agent_on_end_failed`). It is
skipped when the call fails while it is set up, after its talker was built (so `on_start` had
begun) (TD-177).

## What your hooks see

| Hook | It gets | It runs on |
| --- | --- | --- |
| `inputs` | `turn`, and `values` when it takes two | a worker thread |
| `on_pause` | the pause's `value`, and `context` when it takes two | a worker thread |
| `PauseVoice.answer`, `after_stop` | the caller's heard words | a worker thread |
| `answer` | `values`, read only | a worker thread |
| `on_progress` | `event` (`TeamProgress`) and `turn` | the call's loop |
| `on_start`, `on_end` | `call` (`BrainCall`) and `thread_id` | its own thread; a worker thread |

- **`turn`** (`TeamTurn`): `words`, the words to send; `after_stop`; `language`; `call_id`;
  `caller`. Its `earlier` is empty: the library already joined it. After a cut, `words` depends
  on the cut run: when the thread was **rolled back** (nothing of it finished), it holds both
  turns' words joined (after a stop said alone, the new words alone); when the thread was
  **kept** (a tool of it finished, or a write you named began), the new words alone, since a
  thread of `messages` keeps the earlier ones.
- **`values`**: a read-only copy of a fresh read of your thread, taken after the rollback, if any,
  at the run's start. The "Stopped" results that close a cut run are not in it yet. Change your
  state through your input.
- **`context`** (`PauseContext`): the turn's `language`, the `caller`, the `call_id`, and the
  thread's `values` at the pause, read only. A fixed proposal can then be said in the turn's
  language.
- **One or two parameters** are read once, when `TeamAgent` is made: two or more positional
  parameters, or `*args`, mean two, so a defaulted second one counts (`def inputs(turn,
  values=None)` gets the values). Hooks of one parameter keep working.
- **A worker thread** is the loop's default executor: a model call or a database read there never
  holds the caller's audio. `inputs`, `on_start`, `on_end` and a `PauseVoice`'s `answer` and
  `after_stop` may be async: what they give is awaited on the call's loop. `on_pause`, `answer`
  and `on_progress` are plain functions: an async `on_pause` is never awaited
  ([`on_pause`](#on_pause)), and an async `answer` or `on_progress` is refused.
  `on_progress` runs on the call's loop as each part comes, so it is a quick lookup, with no I/O.
  Your hooks are trusted code in our process, as your agent is.

```python
from collections.abc import Mapping

from t2_agentic_voice import TeamTurn


def inputs(turn: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
    """The caller's words, at the step your tools moved the job to."""
    message = {"role": "user", "content": turn.words}
    return {"messages": [message], "step": values.get("step", "start")}
```

### A sentence cut in two

A caller who pauses mid-sentence ("Go to localhost port 7873, ... open the booking page") may
have the turn end at the pause, more so with `T2V_TURNS__SMART_TURN_STOP_MS=2000`. The second
part then cuts the run on the first. If that run's thread was kept, `turn.words` is the second
part alone. A graph of `messages` still holds the first part; a graph whose input replaces a key
(`task`) loses it. So in `inputs(turn, values)`, when `values` show the cut run had not finished,
put its request first. After a rollback, `values` are from before that run, and the words come
joined already.

**It needs one change to your graph**: a state key that says whether the last run finished.
Here it is `status`: your input sets it to `"running"`, and your graph's last step sets it to
`"done"`. If your graph has no such key, add `status: str` to your state (and to your input
schema, if you have one), and set it to `"done"` in your last step. LangGraph drops an input key
your state does not declare, with no error, so without it the check below never fires.

```python
from collections.abc import Mapping

from t2_agentic_voice import TeamTurn


def inputs(turn: TeamTurn, values: Mapping[str, object]) -> dict[str, object]:
    """The caller's words as the task; after a cut run that had not finished, its task first."""
    task, before = turn.words, values.get("task")
    cut = values.get("status") == "running" and isinstance(before, str) and bool(before)
    if cut and not turn.after_stop:
        task = f"{before} {turn.words}"
    return {"task": task, "status": "running", "answer": None}
```

- **After a stop said alone** (`turn.after_stop`), join nothing: the caller dropped that
  request. The library joins nothing then too. The owner's Web_Agent try does the same with
  Web_Agent's own `status` key, and keeps a stopped request in its history instead, so "go on"
  knows what was stopped.
- **After a failure or a timeout** with the thread kept, your last step never ran, so `status`
  is still `"running"` and this recipe puts the failed task first again. The caller says the
  request again after the error notice, so it is sent twice. Set `status` in your graph's own
  error handling, or accept that.

## Writes and the restart

Name them: `writes=["submit_ticket", "send_email"]`, the steps of your graph or of a graph it
runs, and the tools, that change the world. A tool called in node code puts no tool message in
the stream: name its node. Naming your writes, or giving `on_progress`, also turns on LangGraph's
`tasks` stream (a start and an end for each step, at every depth).

What the restart keeps ([When the caller speaks over your agent](team-agents.md#when-the-caller-speaks-over-your-agent)),
when new words, a stop, a failure or the time limit cut a run:
- **The thread is kept** when a tool finished at any depth (a sub-agent's included), or a write
  you named began, was called or finished, or is still due at the root. Each open tool call then
  gets the "Stopped" result, and the next run gets the new words alone. We never roll back after
  a write we saw or you named.
- **What finished inside a call.** When the open call's tool ran an agent of its own (deepagents'
  `task`), its "Stopped" result is followed by `Finished inside it: book_table returned
  "Booked Al Nakheel at 8 pm for 2."`: every result of a tool you named in `writes` (all of
  them), then the newest, up to five in all, with their text, each cut to 300 characters; then
  every other tool that finished, by name (`also finished: read_file (2), ls`). Without `writes`
  or `on_progress` the line cannot be placed on one call when more than one is open, and goes on
  each open one, as `Finished inside one of the calls still open:`.
- **An agent step that shares your thread** (langgraph-swarm's agents), cut after one of its
  tools finished: its own tool calls and results are kept in your thread, the deepest first, and
  an open call among them gets "Stopped". Its text reply is never kept: the caller never heard
  it. Both hold for what finished before a pause, when the run that resumed it is cut.
- **A resumed pause** that is cut is closed, never answered a second time: each open call gets
  "Stopped", then the new words alone when something wrote, else the turns' words joined, since
  the caller's answer never reached your thread as text.
- **Nothing written or named**: your agent's memory goes back to before the run. After new words
  the next run gets both turns' words joined; after a stop said alone, the new words alone.
- **A failure or a timeout** ends the turn: the failed turn's words are never sent again, so the
  next run gets the new turn's words alone, on the thread kept or rolled back by the rules above.
- **A graph whose input has no `messages`**: these results are written into its thread before
  the next run, as one of its root steps, and the input is your `inputs` alone.
- **A reply said twice.** In `"steps"`, a reply the caller heard, in a run then cut with nothing
  written, is rolled back with the run, so your agent may say it again (TD-179).

What we cannot see:
- A write in node code, or in a sub-agent a node invokes on fresh messages of its own, leaves no
  record in your root thread: no "Stopped" result reaches your model, and a live model may ask
  for the write again. Name it in `writes`, so the thread is kept, and keep a record of it in
  your state.
- A write inside a step our cancel cuts still happens: a sync step runs on in its thread, but
  its update is dropped, so your state never records it; a step that begins at the very moment
  of the cut can be missed (TD-176). Key each write outside the thread (an order id, the call's
  id and the request), so a second run finds the first.

The only text of ours that reaches your thread is that "Stopped" result, with its "Finished
inside" line.

## Long runs

- **Alive.** The end of any step at any depth, every custom part your code writes that is not a
  say line, and, with `on_progress`, each root step's start keep the run alive. `timeout_s`
  (90 s) is the longest time with no sign at all. One single call longer than it still times
  out: set `timeout_s` above your longest single step (a search that may take 260 s:
  `timeout_s=300`).
- **Waiting lines** back off ([as said](team-agents.md#what-happens-on-a-call)), and anything of
  yours said resets the gap to 10 s. A 200 s run kept alive that says nothing hears the working
  line at 2.5 s, then still lines at 12.5, 32.5, 72.5, 132.5 and 192.5 s.
- **The call's limits.** `T2V_LIMITS__MAX_CALL_S` (600 s) ends the call even while your agent
  works: a call of several runs of 1 to 2 minutes needs more (the Web_Agent try used 1800).
  `T2V_LIMITS__IDLE_S` (120 s) counts from the caller's last words and from the end of your
  agent's answer, and never ends the call while your agent works.
- **`on_progress(event, turn)`** gets a `TeamProgress(kind, name, data)`: kind `"step"`, a root
  step began (`name`, its name; `data`, its input, read only), or kind `"custom"`, a custom part
  your code wrote at any depth that is no `{"say": ...}` line (`name` empty; `data`, what it
  wrote). It returns a status line, or None.
- **A status line** is never said when it comes. It waits for our next waiting slot, the working
  line's or a still line's, and is said there in place of ours; a still slot then resets the gap
  to 10 s. Only the newest one waits; the same text as the last one said is dropped; your text, a
  say line or a pause drops it. It passes the speech rules, and is an ordinary clause: "say that
  again" replays it, and the turn's first audio is timed from it.
- `on_progress` runs on the call's loop, so it is a quick lookup with no I/O. An async one is
  refused; a raise is logged by its type and counts as None.

```python
from t2_agentic_voice import TeamProgress, TeamTurn

LABELS = {"search": "Searching the guides.", "submit_ticket": "Filing your ticket."}


def on_progress(event: TeamProgress, turn: TeamTurn) -> str | None:
    """A status line for the step that began, in your words."""
    return LABELS.get(event.name) if event.kind == "step" else None
```

## A screen-first agent

- **Never heard**: cards, buttons, previews, citations and sources your app shows. Only what
  your mode says, `answer`, say lines and your pauses' questions are. An answer kept elsewhere
  (a state key, a tool's arguments) needs `answer`.
- **Approval buttons** need a spoken line: give it in `on_pause` (`PauseVoice(line, answer)`), and
  turn the caller's words into your approval's value in `answer`.
- **Steps that need a screen** (a sign-in) cannot be done on a call: answer their pause in
  `on_pause` with a line that says the call goes on without it.
- **A page that speaks too.** If your app's page reads out its tasks or fillers in a voice of its
  own, keep it quiet while a call is on: the call already says the waiting lines and the answer.
- **Spelled identifiers** come as heard words ("ahmed at t2 dot sa"): normalise email addresses
  and codes in `inputs`, before your agent sees them.
- **Several replies a turn**: `"steps"` says each, in order, so write each to be heard alone,
  short, with no "see below".
- Markdown, links and tables are made plain, but text written to be read is long to hear: tell
  your model it speaks ([writing-for-voice.md](writing-for-voice.md)).

## Your own brain

`brain=` takes, besides a `TeamAgent`, an async function or an object of your own. Both get the
same waiting lines, voice by script, speech rules and short answers to your question as
`TeamAgent`. Unlike `TeamAgent`'s hooks, they get `turn.earlier` filled: after a restart it holds
the words of the turns the new words cancelled, oldest first. `turn.text` is those words and
`turn.words` joined; `turn.words` is the newest alone, to send when you kept the cut run's work.

**An async function** that takes the turn and yields the text to say, as it comes, for an agent
built with another library. It keeps no memory of the call: your agent keeps its own.
`my_agent.stream` stands for your library's streaming call:

```python
from collections.abc import AsyncIterator

from t2_agentic_voice import TeamTurn


async def brain(turn: TeamTurn) -> AsyncIterator[str]:
    """Your agent's answer to the caller's words, as it comes."""
    async for piece in my_agent.stream(turn.text):
        yield piece
```

`VoiceAgent(..., brain=brain)` plugs it in.

**A job-style agent** (a job queue, a workflow service): an object whose `for_call(call)` gives
the call's brain, whose `run(turn)` yields events as the job goes, and whose `aclose()` ends the
call. `Jobs` stands for your own client.

```python
import asyncio
from collections.abc import AsyncIterator

from t2_agentic_voice import TeamTurn
from t2_agentic_voice.ports import BrainCall, BrainEvent, BrainProgress, BrainText


class JobCall:
    """One call's brain: one job a turn."""

    def __init__(self, jobs: Jobs, call: BrainCall) -> None:
        self._jobs, self._call = jobs, call

    async def run(self, turn: TeamTurn) -> AsyncIterator[BrainEvent]:
        job = await self._jobs.start(turn.text, call_id=self._call.call_id)
        while (status := await self._jobs.status(job)).running:
            yield BrainProgress(line=status.label)  # alive; the label waits for a slot
            await asyncio.sleep(2.0)
        yield BrainText(text=status.answer, ends=True)

    async def aclose(self) -> None:
        await self._jobs.cancel_all(call_id=self._call.call_id)


class JobBrain:
    """A job service as the brain of every call."""

    timeout_s = 300.0  # the longest silence before the error notice

    def __init__(self, jobs: Jobs) -> None:
        self._jobs = jobs

    def for_call(self, call: BrainCall) -> JobCall:
        return JobCall(self._jobs, call)
```

- New words, a stop or the hang-up cancel the task reading `run` and close its stream. The cancel
  waits only 0.1 s, so stop the job without waiting for it, and repair at the next run.
- `BrainText` pieces are said as they come, and `ends=True` says what is pending at once.
  `BrainLine(text)` is a line apart. `BrainProgress()` keeps the run alive; its `line` is a
  status line. `BrainPause(line=question)` asks the caller, whose next turn answers;
  `BrainPause(line=None)` says the fixed pause line, and the next turn is yours to close it.
- `VoiceAgent(brain=JobBrain(jobs))` plugs it in. A brain object's `timeout_s` sets its silence
  limit; without one it is 90 s, as for a function.
